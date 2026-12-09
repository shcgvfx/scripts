"""FK/IK chain builder with switch buttons and IK spline handles.

The dialog works from selections only:

* Skeleton group + Controls group + exactly three joints of one chain
      Builds an FK joint chain with FK controllers, an IK joint chain with an
      RP handle, an IK end controller and a pole vector controller, blend
      constraints on the three selected driver joints, and an FK/IK switch with
      FK / IK / R viewport buttons.
* Skeleton group + Controls group + three or more joints of one chain
      Builds a duplicated spline chain, a curve, an IK spline handle and one
      controller per joint, and constrains the selected driver joints to it.

activate_all() rebinds the buttons of the current scene. install_auto_activate()
adds permanent scene script jobs and install_user_setup() appends the matching
startup block to Maya's userSetup.py, so the buttons keep working after Maya is
restarted.
"""
import json
import math
import os
import re

import maya.cmds as cmds
import maya.api.OpenMaya as om
from maya import OpenMayaUI
from PySide6 import QtWidgets
from shiboken6 import wrapInstance

MODULE_NAME = 'fkik_chain_builder'
RIG_ATTRIBUTE = 'seamlessRig'
POSE_ATTRIBUTE = 'seamlessPoses'
LEGACY_RIG_ATTRIBUTE = 'mcaSeamlessRig'
LEGACY_POSE_ATTRIBUTE = 'mcaSeamlessPoses'
SWITCH_ATTRIBUTE = 'IK_FK_Switch'
JOINT_SUFFIXES = ('_drv_jnt', '_FK_jnt', '_IK_jnt', '_rev_jnt', '_spline_jnt', '_jnt')
COLORS = {'FK': 6, 'IK': 13, 'PV': 17, 'SWITCH': 17, 'SPLINE': 18}
NAME_PATTERN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
USER_SETUP_BEGIN = '# BEGIN_MCA_FKIK_AUTO_ACTIVATE'
USER_SETUP_END = '# END_MCA_FKIK_AUTO_ACTIVATE'


# ---------------------------------------------------------------------------
# Node helpers
# ---------------------------------------------------------------------------
def leaf(node):
    return node.rsplit('|', 1)[-1].rsplit(':', 1)[-1]


def resolve_transform(node, what='transform'):
    matches = cmds.ls(node, long=True, type='transform') or []
    if len(matches) != 1:
        raise ValueError('Expected one {} for {!r}; found {}.'.format(what, node, len(matches)))
    return matches[0]


def resolve_joint(node):
    matches = cmds.ls(node, long=True, type='joint') or []
    if len(matches) != 1:
        raise ValueError('Expected one joint for {!r}; found {}.'.format(node, len(matches)))
    return matches[0]


def created_path(node, what='created transform'):
    return resolve_transform(node, what)


def joint_base(name):
    base = leaf(name)
    for suffix in JOINT_SUFFIXES:
        if base.lower().endswith(suffix.lower()) and len(base) > len(suffix):
            return base[:-len(suffix)]
    return base


def world_position(node):
    return cmds.xform(node, query=True, worldSpace=True, translation=True)


def world_matrix(node):
    return cmds.xform(node, query=True, worldSpace=True, matrix=True)


def translation_matrix(position):
    return [1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            float(position[0]), float(position[1]), float(position[2]), 1.0]


def chain_length(nodes):
    total = 0.0
    for first, second in zip(nodes, nodes[1:]):
        a = om.MVector(*world_position(first))
        b = om.MVector(*world_position(second))
        total += (b - a).length()
    return total


def chain_from_selection(joints, minimum=3):
    """Return the given joints ordered from root to tip along one chain."""
    resolved = [resolve_joint(node) for node in joints]
    unique = list(dict.fromkeys(resolved))
    if len(unique) != len(resolved):
        raise ValueError('Select each joint only once.')
    if len(unique) < minimum:
        raise ValueError('Select at least {} joints of one chain; got {}.'.format(
            minimum, len(unique)))
    ordered = sorted(unique, key=lambda path: path.count('|'))
    for parent, child in zip(ordered, ordered[1:]):
        if not child.startswith(parent + '|'):
            raise ValueError('{} is not below {}. Select joints of a single chain.'.format(
                leaf(child), leaf(parent)))
    return ordered


def driving_constraints(node):
    found = []
    for kind in ('parentConstraint', 'pointConstraint', 'orientConstraint', 'aimConstraint'):
        found.extend(cmds.listConnections(node, source=True, destination=False, type=kind) or [])
    return found


def require_chain_in_skeleton(chain, skeleton):
    for joint in chain:
        if not joint.startswith(skeleton + '|'):
            raise ValueError('{} is not inside the skeleton group {}.'.format(
                leaf(joint), leaf(skeleton)))
        if driving_constraints(joint):
            raise ValueError('{} is already driven by a constraint. Remove it before building.'.format(
                leaf(joint)))


def require_free_name(parent, name):
    if not NAME_PATTERN.match(name):
        raise ValueError('Name must be a valid Maya name: ' + name)
    if cmds.objExists(parent + '|' + name):
        raise ValueError('{} already exists under {}. Choose another name.'.format(
            name, leaf(parent)))


# ---------------------------------------------------------------------------
# Shapes and controls
# ---------------------------------------------------------------------------
def attach_circle_shape(target, radius, normal=(0.0, 1.0, 0.0), color=17):
    curve = cmds.circle(normal=normal, radius=max(float(radius), 0.001),
                        constructionHistory=False, name=leaf(target) + 'Shape#')[0]
    for shape in cmds.listRelatives(curve, shapes=True, fullPath=True) or []:
        shape = cmds.parent(shape, target, shape=True, relative=True)[0]
        cmds.setAttr(shape + '.overrideEnabled', 1)
        cmds.setAttr(shape + '.overrideColor', int(color))
    cmds.delete(curve)


def make_control(name, parent, matrix, radius, color, normal=(0.0, 1.0, 0.0)):
    """Create placement > offset > control at a world matrix; return the control."""
    placement = created_path(cmds.createNode('transform', name=name + '_placement', parent=parent))
    cmds.xform(placement, worldSpace=True, matrix=matrix)
    offset = created_path(cmds.createNode('transform', name=name + '_offset', parent=placement))
    control = created_path(cmds.createNode('transform', name=name + '_ctl', parent=offset))
    attach_circle_shape(control, radius, normal=normal, color=color)
    return control


def letter_strokes(char, letter_x, letter_height, spacing, stroke):
    if char == 'F':
        return [((letter_x, 0, 0), letter_height, 90),
                ((letter_x + stroke * 0.15, letter_height * 0.42, 0), spacing * 0.68, 0),
                ((letter_x + stroke * 0.08, 0, 0), spacing * 0.52, 0)]
    if char == 'I':
        return [((letter_x, 0, 0), letter_height, 90),
                ((letter_x, letter_height * 0.46, 0), spacing * 0.58, 0),
                ((letter_x, -letter_height * 0.46, 0), spacing * 0.58, 0)]
    if char == 'R':
        return [((letter_x - spacing * 0.22, 0, 0), letter_height, 90),
                ((letter_x, letter_height * 0.45, 0), spacing * 0.46, 0),
                ((letter_x, 0, 0), spacing * 0.46, 0),
                ((letter_x + spacing * 0.22, letter_height * 0.23, 0), letter_height * 0.44, 90),
                ((letter_x + spacing * 0.10, -letter_height * 0.23, 0), letter_height * 0.55, -55)]
    return [((letter_x - stroke * 0.15, 0, 0), letter_height, 90),
            ((letter_x + stroke * 0.08, letter_height * 0.18, 0), letter_height * 0.58, 48),
            ((letter_x + stroke * 0.08, -letter_height * 0.18, 0), letter_height * 0.58, -48)]


def create_switch_buttons(parent, name, label_scale, color):
    """Create the FK, IK and R mesh buttons under parent; return {action: path}."""
    label_scale = max(float(label_scale), 0.05)
    stroke = label_scale * 0.14
    letter_height = label_scale * 0.90
    spacing = label_scale * 0.48
    group = created_path(cmds.createNode('transform', name=name + '_FK_IK_mesh', parent=parent))
    buttons = {}
    for mode, word, center_x in (('FK', 'FK', -label_scale * 0.48),
                                 ('IK', 'IK', label_scale * 0.48),
                                 ('RESTORE', 'R', 0.0)):
        mesh_name = name + '_' + mode + '_Mesh'
        label = created_path(cmds.createNode('transform', name=mesh_name, parent=group))
        for char_i, char in enumerate(word):
            letter_x = center_x + (char_i - (len(word) - 1) * 0.5) * spacing
            strokes = letter_strokes(char, letter_x, letter_height, spacing, stroke)
            for stroke_i, (position, length, angle) in enumerate(strokes):
                bar = cmds.polyCube(
                    name='{}_{}_stroke_{}_{}'.format(mesh_name, mode, char_i + 1, stroke_i + 1),
                    width=length, height=stroke, depth=stroke, constructionHistory=False)[0]
                bar = created_path(cmds.parent(bar, group, relative=True)[0])
                if mode == 'RESTORE':
                    position = (position[0], position[1] - label_scale * 1.2, position[2])
                cmds.setAttr(bar + '.translate', position[0], position[1], position[2],
                             type='double3')
                cmds.setAttr(bar + '.rotateZ', angle)
                cmds.makeIdentity(bar, apply=True, translate=True, rotate=True, scale=True,
                                  normal=True)
                for shape in cmds.listRelatives(bar, shapes=True, fullPath=True,
                                               type='mesh') or []:
                    shape = cmds.parent(shape, label, shape=True, relative=True)[0]
                    shape = cmds.rename(shape, '{}Shape{}'.format(
                        mesh_name, char_i * 4 + stroke_i + 1))
                    cmds.setAttr(shape + '.overrideEnabled', 1)
                    cmds.setAttr(shape + '.overrideColor', int(color))
                cmds.delete(bar)
        buttons[mode] = label
    return buttons


# ---------------------------------------------------------------------------
# Joint chains
# ---------------------------------------------------------------------------
def strip_inputs(node):
    """Remove constraints and incoming transform connections from a duplicate."""
    for constraint in driving_constraints(node):
        if cmds.objExists(constraint):
            cmds.delete(constraint)
    for attr in ('translate', 'rotate', 'scale', 'jointOrient'):
        plug = node + '.' + attr
        if not cmds.objExists(plug):
            continue
        for source in cmds.listConnections(plug, source=True, destination=False,
                                           plugs=True) or []:
            try:
                cmds.disconnectAttr(source, plug)
            except RuntimeError:
                pass


def duplicate_chain(chain, parent, suffix):
    """Duplicate the joints parent-only into a new chain under parent."""
    result = []
    previous = parent
    for joint in chain:
        wanted = joint_base(joint) + suffix
        duplicate = cmds.duplicate(joint, parentOnly=True, name=wanted)[0]
        duplicate = resolve_joint(duplicate)
        if leaf(duplicate) != wanted:
            raise ValueError('Could not create {}: that name is already used.'.format(wanted))
        strip_inputs(duplicate)
        duplicate = resolve_joint(cmds.parent(duplicate, previous, absolute=True)[0])
        result.append(duplicate)
        previous = duplicate
    return result


def pole_direction(start, middle, end):
    """Return the bend direction perpendicular to the start-end line."""
    start_v = om.MVector(*start)
    middle_v = om.MVector(*middle)
    end_v = om.MVector(*end)
    span = end_v - start_v
    if span.length() < 1e-8:
        raise ValueError('Cannot place a pole vector: the chain start and end are coincident.')
    axis = span.normal()
    centre = start_v + axis * ((middle_v - start_v) * axis)
    direction = middle_v - centre
    if direction.length() < 1e-8:
        for fallback in (om.MVector(0.0, 0.0, 1.0), om.MVector(0.0, 1.0, 0.0)):
            direction = fallback - axis * (fallback * axis)
            if direction.length() > 1e-8:
                break
    if direction.length() < 1e-8:
        raise ValueError('Cannot place a pole vector for a straight chain.')
    return centre, direction.normal()


def pole_position(start, middle, end, distance):
    centre, direction = pole_direction(start, middle, end)
    point = centre + direction * float(distance)
    return (point.x, point.y, point.z)


# ---------------------------------------------------------------------------
# FK/IK chain build
# ---------------------------------------------------------------------------
def build_fkik_chain(skeleton_group, controls_group, joints, name=None, size=1.0,
                     switch_distance=0.35):
    """Build FK and IK chains, controllers, constraints and a switch for 3 joints."""
    skeleton = resolve_transform(skeleton_group, 'skeleton group')
    controls_root = resolve_transform(controls_group, 'controls group')
    chain = chain_from_selection(joints, 3)
    if len(chain) != 3:
        raise ValueError('The FK/IK builder needs exactly three joints; got {}.'.format(len(chain)))
    require_chain_in_skeleton(chain, skeleton)
    name = (name or joint_base(chain[0])).strip()
    container_name = name + '_FKIK_grp'
    require_free_name(controls_root, container_name)
    bases = [joint_base(joint) for joint in chain]
    reach = chain_length(chain)
    if reach < 1e-6:
        raise ValueError('The selected chain has no length.')
    radius = max(reach * 0.15, 0.05) * float(size)

    container = created_path(cmds.createNode('transform', name=container_name,
                                             parent=controls_root))
    fk_group = created_path(cmds.createNode('transform', name=name + '_FK_grp',
                                            parent=container))
    ik_group = created_path(cmds.createNode('transform', name=name + '_IK_grp',
                                            parent=container))
    fk_joints = duplicate_chain(chain, fk_group, '_FK_jnt')
    ik_joints = duplicate_chain(chain, ik_group, '_IK_jnt')

    # FK controllers follow the FK joint chain.
    fk_controls = []
    parent = fk_group
    for base, fk_joint in zip(bases, fk_joints):
        control = make_control(base + '_FK', parent, world_matrix(fk_joint), radius,
                               COLORS['FK'])
        cmds.parentConstraint(control, fk_joint, maintainOffset=True)
        fk_controls.append(control)
        parent = control

    # IK handle, end controller and pole vector.
    handler_group = created_path(cmds.createNode('transform', name=name + '_IK_Handler_grp',
                                                  parent=ik_group))
    handle = cmds.ikHandle(startJoint=ik_joints[0], endEffector=ik_joints[2],
                           solver='ikRPsolver', name=name + '_RP_IKH')[0]
    handle = created_path(cmds.parent(handle, handler_group, absolute=True)[0])
    ik_control = make_control(bases[2] + '_IK', ik_group, world_matrix(ik_joints[2]),
                              radius, COLORS['IK'])
    cmds.parentConstraint(ik_control, handle, maintainOffset=True)
    cmds.parentConstraint(ik_control, ik_joints[2], maintainOffset=True,
                          skipTranslate=['x', 'y', 'z'])
    positions = [world_position(joint) for joint in chain]
    pv_point = pole_position(positions[0], positions[1], positions[2], reach * 0.5)
    pv_control = make_control(name + '_PV', ik_group, translation_matrix(pv_point),
                              radius * 0.6, COLORS['PV'])
    cmds.poleVectorConstraint(pv_control, handle)

    # Switch control with the blend attribute and the viewport buttons.
    centre, direction = pole_direction(positions[0], positions[1], positions[2])
    switch_point = centre + direction * (reach * float(switch_distance))
    label_scale = max(reach * 0.12, 0.05) * float(size)
    switch_control = make_control(name + '_IK_FK_switch', container,
                                  translation_matrix((switch_point.x, switch_point.y, switch_point.z)),
                                  label_scale * 1.65, COLORS['SWITCH'])
    cmds.addAttr(switch_control, longName=SWITCH_ATTRIBUTE, attributeType='double',
                 minValue=0, maxValue=1, defaultValue=0, keyable=True)
    switch_placement = (cmds.listRelatives(switch_control, parent=True, fullPath=True) or [None])[0]
    switch_placement = (cmds.listRelatives(switch_placement, parent=True, fullPath=True)
                        or [None])[0]
    buttons = create_switch_buttons(switch_placement, name, label_scale, COLORS['SWITCH'])

    # Weights: the switch drives the IK weight, a reverse node drives the FK weight.
    reverse = cmds.createNode('reverse', name=leaf(switch_control) + '_FK_weight_REV')
    cmds.connectAttr(switch_control + '.' + SWITCH_ATTRIBUTE, reverse + '.inputX')
    cmds.connectAttr(reverse + '.outputX', fk_group + '.visibility')
    cmds.connectAttr(switch_control + '.' + SWITCH_ATTRIBUTE, ik_group + '.visibility')
    for driver, fk_joint, ik_joint in zip(chain, fk_joints, ik_joints):
        constraint = cmds.parentConstraint(fk_joint, ik_joint, driver, maintainOffset=True)[0]
        aliases = cmds.parentConstraint(constraint, query=True, weightAliasList=True) or []
        targets = cmds.parentConstraint(constraint, query=True, targetList=True) or []
        if len(aliases) != 2 or len(targets) != 2:
            raise ValueError('Unexpected blend constraint on ' + leaf(driver))
        fk_alias = aliases[next(i for i, node in enumerate(targets)
                                if leaf(node).lower() == leaf(fk_joint).lower())]
        ik_alias = aliases[next(i for i, node in enumerate(targets)
                                if leaf(node).lower() == leaf(ik_joint).lower())]
        cmds.connectAttr(reverse + '.outputX', constraint + '.' + fk_alias, force=True)
        cmds.connectAttr(switch_control + '.' + SWITCH_ATTRIBUTE,
                         constraint + '.' + ik_alias, force=True)

    controls = fk_controls + [ik_control, pv_control, switch_control]
    limb = {
        'name': name,
        'switch': _uuid(switch_control),
        'fk': [[_uuid(control), _uuid(joint), _uuid(driver)]
               for control, joint, driver in zip(fk_controls, fk_joints, chain)],
        'ik': [[_uuid(ik_control), _uuid(ik_joints[2]), _uuid(chain[2])]],
        'observe': [_uuid(driver) for driver in chain],
        'controls': [_uuid(control) for control in controls],
        'pole': [_uuid(pv_control)] + [_uuid(driver) for driver in chain],
        'buttons': {action: _uuid(node) for action, node in buttons.items()},
    }
    metadata = {
        'version': 2,
        'controls': [_uuid(control) for control in controls],
        'global_controls': [],
        'global_buttons': {},
        'limbs': [limb],
    }
    write_rig_metadata(container, metadata, controls)
    activate_all()
    return {
        'container': container,
        'fk_group': fk_group,
        'ik_group': ik_group,
        'fk_joints': fk_joints,
        'ik_joints': ik_joints,
        'fk_controls': fk_controls,
        'ik_control': ik_control,
        'pv_control': pv_control,
        'switch': switch_control,
        'buttons': buttons,
        'drivers': chain,
    }


# ---------------------------------------------------------------------------
# Rig metadata and poses
# ---------------------------------------------------------------------------
def _uuid(node):
    matches = cmds.ls(node, uuid=True) or []
    if len(matches) != 1:
        raise ValueError('Cannot identify rig node: ' + str(node))
    return matches[0]


def _node(identifier):
    matches = cmds.ls(identifier, long=True) or []
    if len(matches) != 1:
        raise ValueError('Saved rig node is missing or ambiguous: ' + str(identifier))
    return matches[0]


def pose_library_update(serialized, name, snapshot):
    if not isinstance(name, str) or not name.strip():
        raise ValueError('Pose name must not be empty.')
    try:
        library = json.loads(serialized or '{}')
    except (TypeError, ValueError) as exc:
        raise ValueError('Invalid pose library JSON.') from exc
    if not isinstance(library, dict) or not isinstance(snapshot, list):
        raise ValueError('Invalid pose library or snapshot.')
    library[name.strip()] = snapshot
    return json.dumps(library, ensure_ascii=False, allow_nan=False, sort_keys=True)


def pose_library_get(serialized, name):
    try:
        library = json.loads(serialized or '{}')
    except (TypeError, ValueError) as exc:
        raise ValueError('Invalid pose library JSON.') from exc
    if not isinstance(library, dict):
        raise ValueError('Invalid pose library.')
    result = library[name]
    if not isinstance(result, list):
        raise ValueError('Invalid saved pose.')
    return result


def filter_pose(snapshot, control_ids):
    wanted = set(control_ids)
    if not wanted:
        raise ValueError('Select at least one control.')
    result = [entry for entry in snapshot if entry.get('uuid') in wanted]
    if not result:
        raise ValueError('The selected controls are not present in this pose.')
    return result


def capture_pose(nodes):
    """Capture keyable scalar values of the given controls."""
    result = []
    seen = set()
    for node in nodes:
        matches = cmds.ls(node, long=True, type='transform') or []
        if len(matches) != 1:
            raise ValueError('Expected one pose control for {!r}; found {}.'.format(node, len(matches)))
        path = matches[0]
        identifier = _uuid(path)
        if identifier in seen:
            continue
        seen.add(identifier)
        values = {}
        for attr in cmds.listAttr(path, keyable=True, scalar=True, unlocked=True) or []:
            plug = path + '.' + attr
            if not cmds.getAttr(plug, settable=True):
                continue
            value = cmds.getAttr(plug)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('Unsupported or non-finite pose value: ' + plug)
            values[attr] = value
        result.append({'uuid': identifier, 'path': path, 'values': values})
    return result


def prepare_pose_restore(snapshot):
    if not isinstance(snapshot, list):
        raise ValueError('Invalid pose snapshot: expected a list of controls.')
    writes, seen = [], set()
    for entry in snapshot:
        if not isinstance(entry, dict) or not isinstance(entry.get('uuid'), str):
            raise ValueError('Invalid pose control record.')
        values = entry.get('values')
        if not isinstance(values, dict):
            raise ValueError('Invalid pose channel record.')
        matches = cmds.ls(entry['uuid'], long=True, type='transform') or []
        if len(matches) != 1:
            raise ValueError('Saved pose control is missing or ambiguous: {}'.format(
                entry.get('path', entry['uuid'])))
        for attr, value in values.items():
            if (not isinstance(attr, str) or not attr or
                    not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError('Invalid saved pose channel or value.')
            plug = matches[0] + '.' + attr
            if plug in seen:
                raise ValueError('Duplicate saved pose channel: ' + plug)
            seen.add(plug)
            if not cmds.objExists(plug) or not cmds.getAttr(plug, settable=True):
                raise ValueError('Saved pose channel is missing or cannot be set: ' + plug)
            writes.append((plug, value))
    return writes


def apply_pose(snapshot, key=False):
    writes = prepare_pose_restore(snapshot)
    if not writes:
        return
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya undo before restoring a pose.')
    cmds.undoInfo(openChunk=True, chunkName='Restore FKIK Pose')
    changed = False
    try:
        for plug, value in writes:
            cmds.setAttr(plug, value)
            changed = True
            if key:
                cmds.setKeyframe(plug)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if changed:
            cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)


def control_target_matrix(control, driven, target):
    """Map a control through a fixed driven-node world offset (row matrices)."""
    matrices = [list(m) for m in (control, driven, target)]
    if any(len(m) != 16 or not all(math.isfinite(float(v)) for v in m) for m in matrices):
        raise ValueError('Expected three finite 4x4 matrices.')
    rows = [[float(driven[4 * r + c]) for c in range(4)] +
            [float(r == c) for c in range(4)] for r in range(4)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-12:
            raise ValueError('Driven matrix is singular.')
        rows[col], rows[pivot] = rows[pivot], rows[col]
        factor = rows[col][col]
        rows[col] = [v / factor for v in rows[col]]
        for r in range(4):
            if r != col:
                factor = rows[r][col]
                rows[r] = [a - factor * b for a, b in zip(rows[r], rows[col])]
    inverse = [rows[r][c + 4] for r in range(4) for c in range(4)]

    def multiply(a, b):
        return [sum(a[4 * r + k] * b[4 * k + c] for k in range(4))
                for r in range(4) for c in range(4)]

    return multiply(multiply(matrices[0], inverse), matrices[2])


def world_matrices_match(before, after, tolerance=1e-5):
    if len(before) != 16 or len(after) != 16 or tolerance <= 0:
        raise ValueError('Expected two 4x4 matrices and a positive tolerance.')
    if not all(math.isfinite(float(v)) for v in list(before) + list(after)):
        raise ValueError('Matrix values must be finite.')
    return all(abs(a - b) <= tolerance for a, b in zip(before, after))


def read_saved_attribute(node, name, legacy):
    """Return (plug, value) for a saved attribute, preferring the current name."""
    failure = None
    for attr in (name, legacy):
        plug = node + '.' + attr
        try:
            return plug, cmds.getAttr(plug)
        except Exception as exc:
            failure = exc
    raise ValueError('Missing saved attribute on {}: {} ({})'.format(node, name, failure))


def rig_roots():
    """Return every node that stores rig metadata, current name first."""
    roots = []
    for pattern in ('*.' + RIG_ATTRIBUTE, '*.' + LEGACY_RIG_ATTRIBUTE):
        for plug in cmds.ls(pattern, long=True, recursive=True) or []:
            root = plug.rsplit('.', 1)[0]
            if root not in roots:
                roots.append(root)
    return roots


def write_rig_metadata(root, metadata, controls):
    """Store the rig bindings and the original pose on the built container."""
    for attr in (RIG_ATTRIBUTE, POSE_ATTRIBUTE):
        if not cmds.attributeQuery(attr, node=root, exists=True):
            cmds.addAttr(root, longName=attr, dataType='string')
    cmds.setAttr(root + '.' + RIG_ATTRIBUTE, json.dumps(metadata), type='string')
    library = pose_library_update('', 'original', capture_pose(controls))
    cmds.setAttr(root + '.' + POSE_ATTRIBUTE, library, type='string')
    for attr in (LEGACY_RIG_ATTRIBUTE, LEGACY_POSE_ATTRIBUTE):
        try:
            if cmds.attributeQuery(attr, node=root, exists=True):
                cmds.deleteAttr(root + '.' + attr)
        except Exception:
            # A leftover copy is still readable, so a failed cleanup is harmless.
            pass
    return metadata


# ---------------------------------------------------------------------------
# Seamless switching
# ---------------------------------------------------------------------------
def switch_fk(switch_plug, bindings, observed_joints, key=False):
    """Match the FK controls in parent-first order, then verify the driven pose."""
    if not bindings or not observed_joints:
        raise ValueError('FK matching requires controls and observed joints.')
    if abs(cmds.getAttr(switch_plug)) < 1e-8:
        return
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya undo before switching modes.')
    target = {joint: world_matrix(joint) for joint in observed_joints}
    for _, _, driver in bindings:
        if driver not in target:
            target[driver] = world_matrix(driver)
    cmds.undoInfo(openChunk=True, chunkName='FKIK FK Switch')
    changed = False
    try:
        for control, fk_joint, driver in bindings:
            desired = control_target_matrix(world_matrix(control), world_matrix(fk_joint),
                                            target[driver])
            cmds.xform(control, worldSpace=True, matrix=desired)
            changed = True
            if key:
                for channel in ('translateX', 'translateY', 'translateZ',
                                'rotateX', 'rotateY', 'rotateZ'):
                    plug = control + '.' + channel
                    if cmds.getAttr(plug, settable=True):
                        cmds.setKeyframe(plug)
        cmds.setAttr(switch_plug, 0.0)
        changed = True
        if key:
            cmds.setKeyframe(switch_plug)
        for joint in observed_joints:
            if not world_matrices_match(target[joint], world_matrix(joint)):
                raise ValueError('FK switch could not preserve the pose at ' + joint)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if changed:
            cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)


def pole_vector_position(start, middle, end, current, distance=None):
    """Return a stable pole-vector position for a three-joint limb."""
    def sub(a, b):
        return tuple(x - y for x, y in zip(a, b))

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    def length(v):
        return math.sqrt(dot(v, v))

    def perpendicular(v, axis):
        along = dot(v, axis)
        return tuple(x - along * y for x, y in zip(v, axis))

    start, middle, end, current = [tuple(float(x) for x in p)
                                   for p in (start, middle, end, current)]
    if any(len(p) != 3 or not all(math.isfinite(x) for x in p)
           for p in (start, middle, end, current)):
        raise ValueError('Pole-vector positions must contain three finite coordinates.')
    upper, lower, span = sub(middle, start), sub(end, middle), sub(end, start)
    total, span_length = length(upper) + length(lower), length(span)
    epsilon = max(total, 1.0) * 1e-8
    if min(length(upper), length(lower), span_length) <= epsilon:
        raise ValueError('Cannot match the pole vector: limb joints are coincident.')
    axis = tuple(x / span_length for x in span)
    projection = dot(sub(middle, start), axis)
    center = tuple(a + projection * b for a, b in zip(start, axis))
    direction = perpendicular(sub(middle, center), axis)
    if length(direction) <= epsilon:
        direction = perpendicular(sub(current, center), axis)
    direction_length = length(direction)
    if direction_length <= epsilon:
        raise ValueError('Cannot match a straight limb with its pole vector on the limb axis.')
    if distance is None:
        distance = length(perpendicular(sub(current, center), axis))
        distance = max(distance, total * 0.5)
    distance = float(distance)
    if not math.isfinite(distance) or distance <= epsilon:
        raise ValueError('Pole-vector distance must be a positive finite value.')
    return tuple(c + distance * d / direction_length for c, d in zip(center, direction))


def switch_ik(switch_plug, bindings, observed_joints, pole=None, key=False, passes=3):
    """Fit the IK controls to the cached driven matrices and validate the pose."""
    if not bindings or not observed_joints or not 1 <= passes <= 20:
        raise ValueError('IK matching requires controls, joints and a valid pass count.')
    if abs(cmds.getAttr(switch_plug) - 1.0) < 1e-8:
        return
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya undo before switching modes.')
    target = {joint: world_matrix(joint) for joint in observed_joints}
    for _, _, driver in bindings:
        if driver not in target:
            target[driver] = world_matrix(driver)
    pole_position = None
    if pole:
        if len(pole) != 4:
            raise ValueError('Pole matching needs a control and three joints.')
        pv, start, middle, end = pole
        positions = [world_position(node) for node in (start, middle, end, pv)]
        pole_position = pole_vector_position(*positions)
    cmds.undoInfo(openChunk=True, chunkName='FKIK IK Switch')
    changed = False
    try:
        if pole_position is not None:
            cmds.xform(pv, worldSpace=True, translation=pole_position)
            changed = True
        for _ in range(passes):
            for control, ik_joint, driver in bindings:
                desired = control_target_matrix(world_matrix(control), world_matrix(ik_joint),
                                                target[driver])
                cmds.xform(control, worldSpace=True, matrix=desired)
                changed = True
            if pole_position is not None:
                cmds.xform(pv, worldSpace=True, translation=pole_position)
        cmds.setAttr(switch_plug, 1.0)
        changed = True
        for joint in observed_joints:
            if not world_matrices_match(target[joint], world_matrix(joint)):
                raise ValueError('IK switch could not preserve the pose at ' + joint)
        if key:
            nodes = [control for control, _, _ in bindings] + ([pv] if pole else [])
            for control in dict.fromkeys(nodes):
                for channel in ('translateX', 'translateY', 'translateZ',
                                'rotateX', 'rotateY', 'rotateZ'):
                    plug = control + '.' + channel
                    if cmds.getAttr(plug, settable=True):
                        cmds.setKeyframe(plug)
            cmds.setKeyframe(switch_plug)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if changed:
            cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)


# ---------------------------------------------------------------------------
# Viewport buttons
# ---------------------------------------------------------------------------
class MeshClickDispatcher:
    """Dispatch registered mesh-button selections during this Maya session."""

    def __init__(self, handler):
        self.handler = handler
        self.actions = {}
        self.job = None
        self.busy = False
        self.previous_selection = []

    def register(self, mesh_transform, action):
        paths = cmds.ls(mesh_transform, long=True, type='transform') or []
        if len(paths) != 1:
            raise ValueError('Expected one mesh button transform: ' + str(mesh_transform))
        shapes = cmds.listRelatives(paths[0], shapes=True, noIntermediate=True,
                                    fullPath=True, type='mesh') or []
        if not shapes:
            raise ValueError('Button transform has no polygon mesh: ' + paths[0])
        identifiers = cmds.ls(paths[0], uuid=True) or []
        if len(identifiers) != 1:
            raise ValueError('Cannot identify mesh button: ' + paths[0])
        self.actions[identifiers[0]] = action

    def start(self):
        if self.job is None or not cmds.scriptJob(exists=self.job):
            self.previous_selection = cmds.ls(selection=True, long=True, objectsOnly=True) or []
            self.job = cmds.scriptJob(event=['SelectionChanged', self._selection_changed])

    def stop(self):
        if self.job is not None and cmds.scriptJob(exists=self.job):
            cmds.scriptJob(kill=self.job)
        self.job = None

    def _selection_changed(self):
        if self.busy:
            return
        selected = cmds.ls(selection=True, long=True, objectsOnly=True) or []
        if len(selected) != 1:
            self.previous_selection = selected
            return
        node = selected[0]
        if cmds.nodeType(node) == 'mesh':
            node = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
        if not node:
            return
        identifiers = cmds.ls(node, uuid=True) or []
        if len(identifiers) != 1 or identifiers[0] not in self.actions:
            self.previous_selection = selected
            return
        self.busy = True
        try:
            cmds.select(node, deselect=True)
            self.handler(self.actions[identifiers[0]], list(self.previous_selection))
        finally:
            self.busy = False


def _delegate_global_action(payload, selected_before_click):
    """Hand RESET_ALL and BOOKMARK to the seamless builder when it is importable."""
    try:
        import seamless_fkik_builder as builder
    except ImportError as exc:
        raise ValueError('This button needs controller/seamless_fkik_builder.py, '
                         'which is not importable.') from exc
    builder.seamless_execute_action(payload, selected_before_click)


def execute_action(payload, selected_before_click=None):
    """Run the action of a clicked viewport button."""
    try:
        root_id, limb_index, action = payload
        root = _node(root_id)
        _, raw = read_saved_attribute(root, RIG_ATTRIBUTE, LEGACY_RIG_ATTRIBUTE)
        metadata = json.loads(raw or '{}')
        key = bool(getattr(cmds, '_seamless_key',
                           getattr(cmds, '_mca_seamless_key', False)))
        if action in ('FK', 'IK', 'RESTORE'):
            if limb_index is None:
                raise ValueError('A limb button must identify its limb.')
            limb = metadata['limbs'][limb_index]
        if action in ('FK', 'IK'):
            switch_plug = _node(limb['switch']) + '.' + SWITCH_ATTRIBUTE
            bindings = [tuple(_node(identifier) for identifier in entry)
                        for entry in limb[action.lower()]]
            observed = [_node(identifier) for identifier in limb['observe']]
            if action == 'FK':
                switch_fk(switch_plug, bindings, observed, key=key)
            else:
                pole = tuple(_node(identifier) for identifier in limb['pole'])
                switch_ik(switch_plug, bindings, observed, pole=pole, key=key)
            return
        if action == 'RESTORE':
            _, library = read_saved_attribute(root, POSE_ATTRIBUTE, LEGACY_POSE_ATTRIBUTE)
            pose = pose_library_get(library or '{}', 'original')
            apply_pose(filter_pose(pose, limb['controls']), key=key)
            return
        _delegate_global_action(payload, selected_before_click)
    except Exception as exc:
        QtWidgets.QMessageBox.warning(None, 'FK/IK chain', str(exc))


def activate_all():
    """Rebind every FK/IK button of the current scene; safe to call again."""
    previous = (getattr(cmds, '_seamless_dispatcher', None) or
                getattr(cmds, '_mca_seamless_dispatcher', None))
    if previous:
        try:
            previous.stop()
        except Exception:
            pass
    dispatcher = MeshClickDispatcher(execute_action)
    for root in rig_roots():
        try:
            _, raw = read_saved_attribute(root, RIG_ATTRIBUTE, LEGACY_RIG_ATTRIBUTE)
            metadata = json.loads(raw or '{}')
        except (TypeError, ValueError):
            continue
        if not isinstance(metadata, dict) or metadata.get('version') != 2:
            continue
        try:
            root_id = _uuid(root)
        except ValueError:
            continue
        for index, limb in enumerate(metadata.get('limbs') or []):
            if not isinstance(limb, dict):
                continue
            for action, button_id in (limb.get('buttons') or {}).items():
                try:
                    dispatcher.register(_node(button_id), (root_id, index, action))
                except ValueError:
                    continue
        for action, button_id in (metadata.get('global_buttons') or {}).items():
            try:
                dispatcher.register(_node(button_id), (root_id, None, action))
            except ValueError:
                continue
    dispatcher.start()
    cmds._seamless_dispatcher = dispatcher
    return dispatcher


# ---------------------------------------------------------------------------
# Automatic activation across scenes and Maya restarts
# ---------------------------------------------------------------------------
def _deferred_activate(*args):
    try:
        import maya.utils as utils
        utils.executeDeferred(activate_all)
    except Exception:
        pass


def install_auto_activate():
    """Add permanent script jobs that rebind the buttons whenever a scene loads."""
    for flag in ('_fkik_jobs', '_mca_fkik_jobs'):
        for job in getattr(cmds, flag, None) or []:
            try:
                if cmds.scriptJob(exists=job):
                    cmds.scriptJob(kill=job, force=True)
            except RuntimeError:
                pass
    jobs = [cmds.scriptJob(event=[event, _deferred_activate], permanent=True)
            for event in ('SceneOpened', 'PostSceneRead', 'NewSceneOpened')]
    cmds._fkik_jobs = jobs
    _deferred_activate()
    return jobs


def user_setup_block(module_path=None):
    """Return the startup block that installs the scene script jobs."""
    module_path = module_path or os.path.dirname(os.path.abspath(__file__)).replace('\\', '/')
    return '\n'.join([
        USER_SETUP_BEGIN,
        'import sys as _mca_fkik_sys',
        "_mca_fkik_path = r'" + module_path + "'",
        'if _mca_fkik_path not in _mca_fkik_sys.path:',
        '    _mca_fkik_sys.path.insert(0, _mca_fkik_path)',
        'try:',
        '    import maya.utils as _mca_fkik_utils',
        '    import ' + MODULE_NAME + ' as _mca_fkik_module',
        '    _mca_fkik_utils.executeDeferred(_mca_fkik_module.install_auto_activate)',
        'except Exception as _mca_fkik_error:',
        "    print('fkik_chain_builder auto activation failed:', _mca_fkik_error)",
        USER_SETUP_END,
        '',
    ])


def install_user_setup(path=None):
    """Append or refresh the auto activation block in Maya's userSetup.py."""
    path = path or os.path.join(cmds.internalVar(userScriptDir=True), 'userSetup.py')
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            text = handle.read()
    except FileNotFoundError:
        text = ''
    newline = '\r\n' if '\r\n' in text else '\n'
    block = user_setup_block().replace('\n', newline)
    start = text.find(USER_SETUP_BEGIN)
    end = text.find(USER_SETUP_END)
    if start != -1 and end != -1 and end > start:
        text = text[:start] + block + text[end + len(USER_SETUP_END):].lstrip('\r\n')
    elif text and not text.endswith(('\n', '\r')):
        text += newline + block
    else:
        text += block
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        handle.write(text)
    return path


# ---------------------------------------------------------------------------
# IK spline build
# ---------------------------------------------------------------------------
def _cluster_handle(curve, index, name):
    result = cmds.cluster('{}.cv[{}]'.format(curve, index), name=name) or []
    for node in result:
        matches = cmds.ls(node, long=True, type='transform') or []
        if len(matches) == 1:
            return matches[0]
    raise ValueError('Could not resolve the cluster handle for ' + name)


def build_ik_spline(skeleton_group, controls_group, joints, name=None, size=1.0):
    """Build a spline chain, curve, IK spline handle and one control per joint."""
    skeleton = resolve_transform(skeleton_group, 'skeleton group')
    controls_root = resolve_transform(controls_group, 'controls group')
    chain = chain_from_selection(joints, 3)
    require_chain_in_skeleton(chain, skeleton)
    name = (name or joint_base(chain[0])).strip()
    container_name = name + '_Spline_grp'
    require_free_name(controls_root, container_name)
    bases = [joint_base(joint) for joint in chain]
    reach = chain_length(chain)
    radius = max(reach / max(len(chain) - 1, 1) * 0.15, 0.05) * float(size)

    container = created_path(cmds.createNode('transform', name=container_name,
                                             parent=controls_root))
    spline_joints = duplicate_chain(chain, container, '_spline_jnt')
    points = [world_position(joint) for joint in spline_joints]
    curve = cmds.curve(degree=min(3, len(points) - 1), point=points,
                       name=name + '_spline_CRV')
    curve = created_path(cmds.parent(curve, container, absolute=True)[0])
    handle = cmds.ikSplineHandle(startJoint=spline_joints[0],
                                 endEffector=spline_joints[-1], curve=curve,
                                 name=name + '_spline_IKH')[0]
    handle = created_path(cmds.parent(handle, container, absolute=True)[0])

    controls = []
    for index, (base, spline_joint) in enumerate(zip(bases, spline_joints)):
        control = make_control(base + '_spline', container, world_matrix(spline_joint),
                               radius, COLORS['SPLINE'])
        cluster = _cluster_handle(curve, index, '{}_{}_cluster'.format(name, index + 1))
        cmds.xform(cluster, worldSpace=True, translation=world_position(spline_joint))
        cluster = created_path(cmds.parent(cluster, container, absolute=True)[0])
        cmds.parentConstraint(control, cluster, maintainOffset=True)
        controls.append(control)

    for driver, spline_joint in zip(chain, spline_joints):
        cmds.parentConstraint(spline_joint, driver, maintainOffset=True)
    return {
        'container': container,
        'curve': curve,
        'handle': handle,
        'spline_joints': spline_joints,
        'controls': controls,
        'drivers': chain,
    }


# ---------------------------------------------------------------------------
# Dialog
# ---------------------------------------------------------------------------
class Dialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('mcaFkikChainBuilderDialog')
        self.setWindowTitle('FK/IK Chain Builder')
        self.resize(680, 420)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(
            'Load the skeleton group and the controls group, then select the joints of '
            'one chain. Three joints build FK, IK, constraints and a switch with '
            'buttons. Three or more joints build an IK spline handle.'))
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.fields = {}
        for key, title in (('skeleton', 'Skeleton group'), ('controls', 'Controls group')):
            row = QtWidgets.QHBoxLayout()
            field = QtWidgets.QLineEdit()
            field.setPlaceholderText('Load selected, or paste a path')
            self.fields[key] = field
            load_button = QtWidgets.QPushButton('Load selected')
            load_button.clicked.connect(lambda checked=False, k=key: self.load_group(k))
            clear_button = QtWidgets.QPushButton('Clear')
            clear_button.clicked.connect(lambda checked=False, k=key: self.fields[k].clear())
            row.addWidget(field)
            row.addWidget(load_button)
            row.addWidget(clear_button)
            form.addRow(title, row)
        self.name_field = QtWidgets.QLineEdit()
        self.name_field.setPlaceholderText('Empty: use the first joint name')
        form.addRow('Chain name', self.name_field)
        self.size = QtWidgets.QDoubleSpinBox()
        self.size.setRange(0.1, 10.0)
        self.size.setSingleStep(0.1)
        self.size.setValue(1.0)
        form.addRow('Control size', self.size)

        build_row = QtWidgets.QHBoxLayout()
        fkik_button = QtWidgets.QPushButton('Build FK/IK (3 joints)')
        fkik_button.clicked.connect(self.build_fkik)
        spline_button = QtWidgets.QPushButton('Build IK spline (3+ joints)')
        spline_button.clicked.connect(self.build_spline)
        build_row.addWidget(fkik_button)
        build_row.addWidget(spline_button)
        layout.addLayout(build_row)

        service_row = QtWidgets.QHBoxLayout()
        activate_button = QtWidgets.QPushButton('Activate buttons')
        activate_button.clicked.connect(self.activate_buttons)
        auto_button = QtWidgets.QPushButton('Install auto activation')
        auto_button.clicked.connect(self.install_auto)
        setup_button = QtWidgets.QPushButton('Write userSetup block')
        setup_button.clicked.connect(self.write_user_setup)
        close_button = QtWidgets.QPushButton('Close')
        close_button.clicked.connect(self.close)
        for button in (activate_button, auto_button, setup_button, close_button):
            service_row.addWidget(button)
        layout.addLayout(service_row)

        self.status = QtWidgets.QLabel('')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

    def load_group(self, key):
        selection = cmds.ls(selection=True, long=True, type='transform') or []
        if len(selection) != 1:
            QtWidgets.QMessageBox.warning(self, 'Load selected', 'Select exactly one group.')
            return
        self.fields[key].setText(selection[0])

    def group(self, key):
        text = self.fields[key].text().strip()
        if not text:
            raise ValueError('Fill the {} group field with Load selected.'.format(key))
        return text

    def joints(self):
        return cmds.ls(selection=True, long=True, type='joint') or []

    def build_fkik(self):
        try:
            result = build_fkik_chain(self.group('skeleton'), self.group('controls'),
                                      self.joints(), self.name_field.text().strip() or None,
                                      self.size.value())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Build FK/IK', str(exc))
            return
        self.status.setText('Built {} with {} FK controls, IK handle and switch buttons.'.format(
            leaf(result['container']), len(result['fk_controls'])))

    def build_spline(self):
        try:
            result = build_ik_spline(self.group('skeleton'), self.group('controls'),
                                     self.joints(), self.name_field.text().strip() or None,
                                     self.size.value())
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Build IK spline', str(exc))
            return
        self.status.setText('Built {} with {} spline controls.'.format(
            leaf(result['container']), len(result['controls'])))

    def activate_buttons(self):
        try:
            activate_all()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Activate buttons', str(exc))
            return
        self.status.setText('Buttons are active for this scene.')

    def install_auto(self):
        try:
            jobs = install_auto_activate()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Install auto activation', str(exc))
            return
        self.status.setText('Added {} scene script jobs.'.format(len(jobs)))

    def write_user_setup(self):
        try:
            path = install_user_setup()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Write userSetup block', str(exc))
            return
        self.status.setText('Wrote the startup block to ' + path)


_dialog = None


def show():
    """Open the dialog, replacing an earlier instance."""
    global _dialog
    if _dialog is not None:
        try:
            _dialog.close()
            _dialog.deleteLater()
        except RuntimeError:
            pass
    ptr = OpenMayaUI.MQtUtil.mainWindow()
    parent = wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None
    _dialog = Dialog(parent)
    _dialog.show()
    return _dialog


if __name__ == '__main__':
    show()
