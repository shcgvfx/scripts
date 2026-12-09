"""Build a controller hierarchy with embedded, procedural Maya curve shapes.

The active dialog workflow uses only selected skeleton and system groups. It
does not inspect or require a reference controls group or external shape data.
"""
import ast
import json
import math
import os
import re
import sys
import maya.cmds as cmds
import maya.api.OpenMaya as om
from maya import OpenMayaUI
from PySide6 import QtWidgets
from shiboken6 import wrapInstance


def leaf(node):
    return node.rsplit('|', 1)[-1].rsplit(':', 1)[-1]


def root_path(node):
    matches = cmds.ls(node, long=True, type='transform') or []
    if len(matches) != 1:
        raise ValueError('Load one unambiguous transform group: ' + node)
    return matches[0]


def default_group_paths():
    """Return only existing, exact paths in the working character rig."""
    result = {}
    for role, path in (('skeleton', '|CHARACTER_RIG_GRP|SKELETON_GRP'),
                       ('system', '|CHARACTER_RIG_GRP|SYSTEM_GRP')):
        matches = cmds.ls(path, long=True, type='transform') or []
        if len(matches) == 1:
            result[role] = matches[0]
    return result


def full_transform_path(node):
    """Resolve a Maya transform name to its unique absolute DAG path."""
    matches = cmds.ls(node, long=True, type='transform') or []
    if len(matches) != 1:
        raise ValueError('Expected one transform after creation: {}; found {}'.format(node, len(matches)))
    return matches[0]




def joint_index(group, suffix):
    nodes = cmds.listRelatives(root_path(group), allDescendents=True, fullPath=True, type='joint') or []
    result = {}
    for node in nodes:
        name = leaf(node)
        # Twist/roll joint systems are handled separately from the main rig.
        if (re.search(r'(?:^|_)(?:twist|roll)(?:_|$)', name, re.I) or
                any(re.search(r'(?:^|_)(?:twist|roll)(?:_|$)', leaf(part), re.I)
                    for part in node.split('|')[:-1] if part)):
            continue
        if name.lower().endswith(suffix.lower()):
            key = name[:-len(suffix)].lower()
            result.setdefault(key, []).append(node)
    return result


def controls_parent(skeleton_group, system_group):
    """Place the generated controls beside the selected rig groups."""
    skeleton = root_path(skeleton_group)
    system = root_path(system_group)
    skeleton_parent = (cmds.listRelatives(skeleton, parent=True, fullPath=True) or [None])[0]
    system_parent = (cmds.listRelatives(system, parent=True, fullPath=True) or [None])[0]
    if skeleton_parent and skeleton_parent == system_parent:
        return skeleton_parent
    raise ValueError('Skeleton and system groups must share the same character parent.')


def find(index, name, required=True):
    values = index.get(name.lower(), [])
    if not values and 'sholder' in name.lower():
        values = index.get(name.lower().replace('sholder', 'shoulder'), [])
    elif not values and 'shoulder' in name.lower():
        values = index.get(name.lower().replace('shoulder', 'sholder'), [])
    if len(values) > 1 or (required and not values):
        raise ValueError('{}: expected one joint, found {}.'.format(name, len(values)))
    return values[0] if values else None


def world_position(node):
    return om.MVector(*cmds.xform(node, q=True, ws=True, translation=True))


def spine_chain(skeleton_group, suffix):
    index = joint_index(skeleton_group, suffix)
    pelvis, chest = find(index, 'M_pelvis'), find(index, 'M_chest')
    chain, current = [], chest
    while current:
        if cmds.nodeType(current) == 'joint':
            chain.append(current)
        if current == pelvis:
            break
        current = (cmds.listRelatives(current, parent=True, fullPath=True) or [None])[0]
    if current != pelvis or len(chain) < 2:
        raise ValueError('Chest must descend from pelvis through at least two joints.')
    return list(reversed(chain))


def fit_spine_curve(curve_transform, joints):
    world_inverse = om.MMatrix(cmds.xform(curve_transform, q=True, ws=True, matrix=True)).inverse()
    points = []
    for joint in joints:
        point = om.MPoint(*cmds.xform(joint, q=True, ws=True, translation=True)) * world_inverse
        points.append((point.x, point.y, point.z))
    if any(om.MVector(*(points[i+1][j] - points[i][j] for j in range(3))).length() < 1e-8
           for i in range(len(points)-1)):
        raise ValueError('Consecutive spine joints occupy the same position.')
    temp = cmds.curve(degree=min(3, len(points)-1), editPoint=points, name='spineCurveBuildTemp#')
    shape = (cmds.listRelatives(temp, shapes=True, fullPath=True, type='nurbsCurve') or [None])[0]
    if not shape:
        raise ValueError('Failed to create the interpolated spine curve.')
    cmds.parent(shape, curve_transform, shape=True, relative=True)
    cmds.delete(temp)
    shape = (cmds.listRelatives(curve_transform, shapes=True, fullPath=True,
                               noIntermediate=True, type='nurbsCurve') or [None])[0]
    selection = om.MSelectionList()
    selection.add(shape)
    curve_fn = om.MFnNurbsCurve(selection.getDagPath(0))
    for joint in joints:
        point = om.MPoint(*cmds.xform(joint, q=True, ws=True, translation=True))
        closest, _ = curve_fn.closestPoint(point, space=om.MSpace.kWorld)
        if point.distanceTo(closest) > 1e-5:
            raise ValueError('Spine spline does not pass through joint pivot: ' + leaf(joint))


def _spine_spline_handle(joints):
    """Return the single existing handle and its inclusive chain span, if any."""
    chain = [cmds.ls(node, long=True, type='joint')[0] for node in joints]
    indices = {node: index for index, node in enumerate(chain)}
    matches = []
    for handle in cmds.ls(type='ikHandle', long=True) or []:
        try:
            solver = cmds.ikHandle(handle, query=True, solver=True)
            if _ik_solver_type(solver).lower() != 'iksplinesolver':
                continue
            start = cmds.ikHandle(handle, query=True, startJoint=True)
            start_matches = cmds.ls(start, long=True, type='joint') or []
            effector = cmds.ikHandle(handle, query=True, endEffector=True)
            end = (cmds.listRelatives(effector, parent=True, fullPath=True) or [None])[0]
            if not start_matches or end not in indices or start_matches[0] not in indices:
                continue
            first, last = indices[start_matches[0]], indices[end]
            if first > last:
                first, last = last, first
            if first == last:
                raise ValueError('Spline handle has a zero-length spine span: ' + handle)
            matches.append((handle, first, last))
        except (RuntimeError, TypeError, IndexError):
            continue
    if len(matches) > 1:
        details = ', '.join('{} (chain joints {}-{})'.format(*item) for item in matches)
        raise ValueError('Multiple spline handles overlap the spine; cannot choose one: ' + details)
    return matches[0] if matches else None


def _connect_spine_curve(handle, curve_transform):
    shapes = cmds.listRelatives(curve_transform, shapes=True, fullPath=True,
                                noIntermediate=True, type='nurbsCurve') or []
    if len(shapes) != 1:
        raise ValueError('Expected one output curve shape under: ' + curve_transform)
    destination = handle + '.inCurve'
    source = shapes[0] + '.worldSpace[0]'
    incoming = cmds.listConnections(destination, source=True, destination=False,
                                    plugs=True) or []
    for old_source in incoming:
        if old_source != source:
            cmds.disconnectAttr(old_source, destination)
    if not cmds.isConnected(source, destination):
        cmds.connectAttr(source, destination, force=True)


def pv_geometry(start, middle, end, distance):
    a, b, c = map(world_position, (start, middle, end))
    l1, l2, span = (b-a).length(), (c-b).length(), (c-a).length()
    total = l1 + l2
    eps = max(total, 1.0) * 1e-7
    if min(l1, l2, span) < eps:
        raise ValueError('Invalid PV chain joint positions: ' + middle)
    axis = (c-a).normal()
    centre = a + axis * ((l1*l1-l2*l2+span*span) / (2.0*span))
    radial = b-centre
    radial -= axis * (radial*axis)
    radius = radial.length()
    if radius < eps:
        raise ValueError('PV direction is undefined for a straight chain: ' + middle)
    up = (a-c).normal()
    forward = (radial.normal() - up * (radial.normal()*up)).normal()
    right = (up ^ forward).normal()
    forward = (right ^ up).normal()
    pos = centre + forward * (radius + total*distance)
    return pos, [right.x,right.y,right.z,0,up.x,up.y,up.z,0,
                 forward.x,forward.y,forward.z,0,pos.x,pos.y,pos.z,1]


def pv_position(start, middle, end, distance):
    return pv_geometry(start, middle, end, distance)[0]


def match_pv_placement_to_locator(placement, locator_or_matrix):
    """Match placement translate, rotate, and scale to a PV locator or matrix."""
    temporary = not isinstance(locator_or_matrix, str)
    locator = cmds.spaceLocator(name='pvPlacementTemp#')[0] if temporary else locator_or_matrix
    try:
        if temporary:
            cmds.xform(locator, ws=True, matrix=locator_or_matrix)
        elif not cmds.objExists(locator):
            raise ValueError('PV driver locator does not exist: ' + locator)
        cmds.matchTransform(placement, locator, position=True, rotation=True, scale=True)
    finally:
        if temporary and cmds.objExists(locator):
            cmds.delete(locator)


def color_limb_curves(target):
    name = leaf(target).lower()
    color = 9 if name.startswith('l_') else 21 if name.startswith('r_') else 17
    for shape in cmds.listRelatives(target, shapes=True, fullPath=True, type='nurbsCurve') or []:
        cmds.setAttr(shape + '.overrideEnabled', 1)
        cmds.setAttr(shape + '.overrideColor', color)


def make_pv_aim_shape(target, size):
    """Create an Aim Target curve at the control's local origin."""
    outlines = []
    for radius, count in ((0.39, 48), (0.13, 32)):
        outlines.append([(size * radius * math.cos(2 * math.pi * i / count),
                          size * radius * math.sin(2 * math.pi * i / count), 0.0)
                         for i in range(count + 1)])
    outlines.extend([[(0, size * .47, 0), (0, size * .19, 0)],
                     [(0, -size * .19, 0), (0, -size * .47, 0)],
                     [(size * .19, 0, 0), (size * .47, 0, 0)],
                     [(-size * .19, 0, 0), (-size * .47, 0, 0)]])
    for points in outlines:
        curve = cmds.curve(degree=1, point=points, name='pvAimShapeTemp#')
        for shape in cmds.listRelatives(curve, shapes=True, fullPath=True,
                                        type='nurbsCurve') or []:
            cmds.parent(shape, target, shape=True, relative=True)
        cmds.delete(curve)
    color_limb_curves(target)


def setup_help_group(controls_root):
    prefix = leaf(controls_root)
    suffix = '_CONTROLS_GRP'
    if prefix.upper().endswith(suffix):
        prefix = prefix[:-len(suffix)]
    setup_name = prefix + '_SETUP_GRP'
    setups = cmds.ls(setup_name, long=True, type='transform') or []
    if len(setups) > 1:
        raise ValueError('Multiple setup groups match: ' + setup_name)
    setup = setups[0] if setups else cmds.createNode('transform', name=setup_name)
    helps = [node for node in (cmds.listRelatives(setup, children=True, fullPath=True,
                                                  type='transform') or [])
             if leaf(node).lower() == 'help']
    if len(helps) > 1:
        raise ValueError('Multiple Help groups found under ' + setup_name)
    return helps[0] if helps else cmds.createNode('transform', name='Help', parent=setup)


def create_pv_driver_locator(help_group, name, matrix, size):
    path = help_group + '|' + name
    if cmds.objExists(path):
        raise ValueError('PV driver locator already exists: ' + path)
    locator = cmds.spaceLocator(name='pvDriverTemp#')[0]
    cmds.xform(locator, ws=True, matrix=matrix)
    locator = cmds.parent(locator, help_group, absolute=True)[0]
    locator = cmds.rename(locator, name)
    shape = (cmds.listRelatives(locator, shapes=True, fullPath=True, type='locator') or [None])[0]
    if not shape:
        raise ValueError('Could not create PV driver locator: ' + name)
    for axis in 'XYZ':
        cmds.setAttr(shape + '.localScale' + axis, size)
    cmds.setAttr(shape + '.overrideEnabled', 1)
    cmds.setAttr(shape + '.overrideColor', 17)
    return locator


def plan(skeleton_group, system_group, suffix, prefix, distance, switch_distance=0.35):
    if not suffix:
        raise ValueError('Enter the skeleton joint suffix.')
    if prefix and not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', prefix):
        raise ValueError('Prefix must be a valid Maya name or blank.')
    top = (prefix.rstrip('_') + '_' if prefix else '') + 'CONTROLS_GRP'
    parent = controls_parent(skeleton_group, system_group)
    if cmds.objExists(parent + '|' + top):
        raise ValueError('Top controls group already exists: ' + parent + '|' + top)
    skeleton = joint_index(skeleton_group, suffix)
    spine_nodes = spine_chain(skeleton_group, suffix)
    fk = joint_index(system_group, '_FK_jnt')
    ik = joint_index(system_group, '_IK_jnt')
    reverse = joint_index(system_group, '_rev_jnt')
    left_hip, right_hip = find(skeleton, 'L_hip', False), find(skeleton, 'R_hip', False)
    pelvis_joint = find(skeleton, 'M_pelvis', False)
    controls, pivots = [], []
    limb_keys = set()
    for side in ('L_', 'R_'):
        for part, fk_roles, ik_roles in (
                ('Arm', ('sholder', 'elbow', 'wrist'), ('sholder', 'elbow', 'wrist')),
                ('Leg', ('hip', 'knee', 'ankle'), ('hip', 'knee', 'ankle', 'ball', 'toe'))):
            # System chains are optional; partial chains are an error.
            all_roles = set(fk_roles + ik_roles)
            present = any(find(fk, side + role, False) or find(ik, side + role, False) for role in all_roles)
            if not present:
                continue
            if part == 'Arm':
                scapula = find(skeleton, side + 'scapula', False)
                if scapula:
                    for channel in ('translate', 'rotate'):
                        for axis in 'XYZ':
                            plug = scapula + '.' + channel + axis
                            if cmds.connectionInfo(plug, sourceFromDestination=True):
                                raise ValueError(
                                    'Scapula must inherit its parent without existing transform inputs: '
                                    + plug)
            fk_nodes = [find(fk, side + role) for role in fk_roles]
            ik_nodes = [find(ik, side + role) for role in ik_roles]
            skeleton_fk = [find(skeleton, side + role) for role in fk_roles]
            skeleton_ik = [find(skeleton, side + role) for role in ik_roles]
            limb_keys.update((side + role).lower() for role in all_roles)
            # Skeleton joints may spell the shoulder joint either way. Both
            # spellings belong to the arm chain, so neither gets a separate
            # body control under all_body_ctl_grp.
            limb_keys.update((side + role).lower().replace('sholder', 'shoulder')
                             for role in all_roles)
            prev = None
            for role, node, system_joint in zip(fk_roles, skeleton_fk, fk_nodes):
                name = side + role + '_FK'
                entry = dict(name=name, node=node, area=side + part + '_FK',
                             parent=prev, style='fk', system_fk_joint=system_joint)
                controls.append(entry)
                prev = name
            end_role = 'wrist' if part == 'Arm' else 'ankle'
            end_control = dict(name=side + end_role + '_IK', node=skeleton_ik[2],
                               area=side + part + '_IK', parent=None,
                               style='ik' if part == 'Arm' else 'foot',
                               system_ik_joint=ik_nodes[2])
            if part == 'Leg':
                end_control.update(placement_name=side + 'ankle_placement',
                                   offset_name=side + 'ankle_offset', ctrl_name=side + 'ankle_ctl')
            controls.append(end_control)
            if part == 'Leg':
                for role, index in (('hip', 0), ('ball', 3)):
                    entry = dict(name=side + role + '_IK', node=skeleton_ik[index],
                                 area=side + part + '_IK', parent=None,
                                 system_ik_joint=ik_nodes[index],
                                 style='hip' if role == 'hip' else 'toe')
                    if role == 'ball':
                        entry.update(placement_name=side + 'ball_IK_ctl_placement',
                                     offset_name=side + 'ball_IK_ctl_offset',
                                     ctrl_name=side + 'ball_IK_ctl_grp',
                                     system_node_constraints=[
                                         ('parentConstraint', side + 'heel_rev_jnt')])
                    controls.append(entry)
                if find(reverse, side + 'heel', False):
                    controls.append(dict(name=side + 'foot_roll_IK', node=skeleton_ik[2],
                                         area=side + part + '_IK', parent=None, style='roll',
                                         orientation_node=skeleton_ik[3],
                                         placement_name=side + 'roll_IK_ctl_placement',
                                         offset_name=side + 'roll_IK_ctl_offset',
                                         ctrl_name=side + 'IK_roll_ctl'))
            start = world_position(skeleton_fk[0])
            reach = sum((world_position(b) - world_position(a)).length()
                        for a, b in zip(skeleton_fk, skeleton_fk[1:]))
            if reach < 1e-8:
                raise ValueError('Switch distance cannot be calculated for zero-length chain: ' + side + part)
            if part == 'Leg' and left_hip and right_hip:
                lateral = world_position(left_hip) - world_position(right_hip)
                lateral.y = 0
                if lateral.length() < 1e-8:
                    raise ValueError('Cannot determine horizontal left/right hip direction.')
                lateral = lateral.normal() * (1 if side == 'L_' else -1)
            elif pelvis_joint:
                lateral = start - world_position(pelvis_joint)
                lateral.y = 0
                if lateral.length() < 1e-8:
                    raise ValueError('Cannot determine outward direction from pelvis: ' + side + part)
                lateral.normalize()
            else:
                raise ValueError('A pelvis joint or both hips are needed to determine switch direction.')
            switch_pos = start + lateral * (reach * switch_distance)
            if part == 'Leg':
                switch_pos.y -= reach * switch_distance
            # Like the reference rig, scapula inherits the upchest driver;
            # the arm's FK/IK blend starts at the shoulder.
            blend_roles = list(all_roles)
            blend_links = []
            for role in blend_roles:
                driver_joint = find(skeleton, side + role, False)
                fk_joint = find(fk, side + role, False)
                ik_joint = find(ik, side + role, False)
                if driver_joint and (fk_joint or ik_joint):
                    axes = {'translate': ['x', 'y', 'z'],
                            'rotate': ['x', 'y', 'z']}
                    blend_links.append({
                        'driver': driver_joint,
                        'fk': fk_joint,
                        'ik': ik_joint,
                        'axes': axes,
                        # The source stores arm targets FK then IK, leg targets IK then FK.
                        'order': ('IK', 'FK') if part == 'Leg' and fk_joint else ('FK', 'IK'),
                    })
            controls.append(dict(name=side + part + '_IK_FK_switch', node=skeleton_fk[0],
                                 area=side + part, parent=None, style='switch', position=tuple(switch_pos),
                                 switch_driver=side + fk_roles[0] + '_FK',
                                 joint_blend_links=blend_links,
                                 label_size=max(reach * 0.12, 0.5),
                                 placement_name=(side + ('arm' if part == 'Arm' else 'Leg') +
                                                 '_IK_FK_switch_placement'),
                                 offset_name=(side + ('arm' if part == 'Arm' else 'Leg') +
                                              '_IK_FK_switch_offset'),
                                 ctrl_name=(side + ('arm_IK_FK_switch' if part == 'Arm' else
                                                    'Leg_IK_FK_switch_ctl'))))
            pv_pos, pv_matrix = pv_geometry(skeleton_fk[0], skeleton_fk[1], skeleton_fk[2], distance)
            total_length = sum((world_position(b) - world_position(a)).length()
                               for a, b in zip(skeleton_fk, skeleton_fk[1:]))
            pv_name = side + ('elbow_IK' if part == 'Arm' else part + '_PV')
            controls.append(dict(name=pv_name, node=skeleton_fk[1],
                                 area=side + part + '_IK', parent=None, style='locator',
                                 pv_matrix=pv_matrix, pv_role=part, pv_size=max(total_length * 0.10, 0.001),
                                 position=tuple(pv_pos),
                                 ctrl_name=(side + 'elbow_IK_ctl' if part == 'Arm' else
                                            side + 'Leg_PV_ctl')))
            pivots.append(side + part)
    if not controls:
        raise ValueError('No FK/IK limb chains found inside the selected system group.')
    # The upchest control is created before the body controls so the neck
    # control group can be parented under its control.
    upchest_node = find(skeleton, 'M_upchest', False)
    if upchest_node:
        controls.append(dict(name='M_upchest_FK', node=upchest_node, area='UPCHEST', parent=None,
                             style='body', shape_scale=3.377 * 0.8,
                             driver_constraints=[('parentConstraint', upchest_node)]))
    # Body and fingers follow the skeleton hierarchy. Skip limb joints already
    # represented by FK/IK controls and leaf tips, which do not need controls.
    spine_set = set(spine_nodes)
    body = []
    for key, matches in skeleton.items():
        if len(matches) != 1:
            raise ValueError('Ambiguous skeleton joint: ' + key)
        node = matches[0]
        if node in spine_set or leaf(node)[:-len(suffix)].lower() in (
                'root', 'm_head', 'm_upchest'):
            continue
        if re.search(r'(?:^|_)finger_(?!thumb(?:_|$)).*_0$', key, re.I):
            continue
        if key in limb_keys or key.endswith('scapula'):
            continue
        if any(token in key for token in ('eyes', 'mouth', 'teeth', 'theeth', 'chin')):
            continue
        has_joint_children = cmds.listRelatives(node, children=True, type='joint') or []
        if not has_joint_children and leaf(node)[:-len(suffix)].lower() != 'm_head':
            continue
        body.append(node)
    body.sort(key=lambda n: (n.count('|'), n))
    body_names = {node: leaf(node)[:-len(suffix)] for node in body}
    for node in body:
        parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
        name = body_names[node]
        area = name[:2].upper() + 'FINGERS' if 'finger_' in name.lower() else 'BODY'
        parent_name = body_names.get(parent)
        while parent and not parent_name:
            parent = (cmds.listRelatives(parent, parent=True, fullPath=True) or [None])[0]
            parent_name = body_names.get(parent)
        if parent_name and (('finger_' in parent_name.lower()) != area.endswith('FINGERS')):
            parent_name = None
        entry = dict(name=name, node=node, area=area, parent=parent_name,
                     style='finger' if area.endswith('FINGERS') else 'body')
        if parent_name is None and upchest_node and re.match(r'^m_neck\d*$', name.lower()):
            # The neck control group hangs under the upchest control instead of
            # all_body_ctl_grp, and the first neck placement is named M_neck_placement.
            entry['parent'] = 'M_upchest_FK'
            entry['placement_name'] = 'M_neck_placement'
        if area.endswith('FINGERS'):
            children = cmds.listRelatives(node, children=True, fullPath=True, type='joint') or []
            if children:
                entry['finger_size'] = max((world_position(children[0]) - world_position(node)).length() * 0.5, 0.001)
        controls.append(entry)
    intermediate = spine_nodes[1:-1]
    pelvis_node, chest_node = spine_nodes[0], spine_nodes[-1]
    low_node = next((n for n in intermediate if 'spine1' in leaf(n).lower()),
                    intermediate[0] if intermediate else pelvis_node)
    middle_node = next((n for n in intermediate if 'spine2' in leaf(n).lower()),
                       intermediate[-1] if intermediate else chest_node)
    controls.extend([
        dict(name='M_pelvis_ctl', node=pelvis_node, area='BODY', parent=None, style='pelvis',
             ctrl_name='M_pelvis_ctl', shape_scale=2.5, creates_child_group='M_spine_ctl_grp',
             spine_curve_joints=spine_nodes),
        dict(name='M_pelvis_FK', node=pelvis_node, area='BODY', parent=None,
             parent_group='M_spine_ctl_grp', style='pelvis', shape_scale=2.5),
        dict(name='M_spine_low_FK', node=low_node, area='BODY', parent=None,
             parent_group='M_spine_ctl_grp', style='body', shape_scale=3.377 * 0.8,
             constraints=[('pointConstraint', ['M_pelvis_FK', '@offset:M_pelvis_FK'],
                           {'translate': []}),
                          ('orientConstraint', ['M_pelvis_FK', '@offset:M_pelvis_FK'],
                           {'rotate': []})]),
        dict(name='M_spine_middle_FK', node=middle_node, area='BODY', parent='M_spine_low_FK',
             style='body', shape_scale=3.377 * 0.8),
        dict(name='M_chest_FK', node=chest_node, area='BODY', parent='M_spine_middle_FK',
             style='body', shape_scale=3.377 * 0.8,
             driver_constraints=[('orientConstraint', chest_node)]),
    ])
    neck_node = find(skeleton, 'M_neck', False)
    if neck_node:
        neck_entry = dict(name='M_neck_FK', node=neck_node, area='BODY',
                          parent='M_upchest_FK' if upchest_node else 'M_chest_FK',
                          style='body', shape_scale=3.377 * 0.8)
        neck_fk_joint = find(fk, 'M_neck', False)
        if neck_fk_joint:
            neck_entry['system_fk_joint'] = neck_fk_joint
        controls.append(neck_entry)
    root_joint = find(skeleton, 'root', False)
    pelvis = pelvis_node
    if root_joint and pelvis:
        controls.extend([
            dict(name='M_root', node=root_joint, area='GLOBAL', parent=None, style='global',
                 shape_scale=13.298,
                 driver_constraints=[('pointConstraint', root_joint)]),
            dict(name='M_motion', node=root_joint, area='GLOBAL', parent='M_root', style='body',
                 shape_scale=6.015, constrains_system_group=True),
            dict(name='M_cog', node=pelvis, area='GLOBAL', parent='M_motion', style='cog',
                 shape_scale=3.1)])
    names = [item['name'].lower() for item in controls]
    if len(names) != len(set(names)):
        raise ValueError('Control names are duplicated in the plan.')
    return top, controls, pivots


def make_curve(style, size):
    """Create shape CVs locally; positions/rotations stay on skeleton placements."""
    s = float(size)
    root = cmds.createNode('transform', name='controlBuildTemp#')

    def add(points):
        curve = cmds.curve(degree=1, point=points, name='controlOutlineTemp#')
        for shape in cmds.listRelatives(curve, shapes=True, fullPath=True, type='nurbsCurve') or []:
            cmds.parent(shape, root, shape=True, relative=True)
        cmds.delete(curve)

    def ring(radius, plane, count=48):
        points=[]
        for i in range(count + 1):
            angle=2*math.pi*i/count
            u,v=radius*math.cos(angle),radius*math.sin(angle)
            points.append((u,v,0) if plane=='xy' else (u,0,v) if plane=='xz' else (0,u,v))
        add(points)

    if style == 'fk':
        # CONTROLS_GRP FK profile: three 0-degree orthogonal rings, radius about 0.953.
        radius=s*.953
        ring(radius,'xy'); ring(radius,'xz'); ring(radius,'yz')
    elif style == 'ik':
        # Wrist IK profile: one XZ ring, radius about 1.1.
        ring(s*1.108,'xz')
    elif style == 'switch':
        # Front-facing XY ring surrounds both centered FK/IK labels.
        ring(s, 'xy', 64)
    elif style == 'foot':
        # Ankle IK profile: three concentric rings on XZ.
        ring(s*1.108,'xz'); ring(s*.554,'xz'); ring(s*.222,'xz')
    elif style in ('toe', 'roll'):
        # Ball and roll controls share the same round YZ profile and counterclockwise arrow.
        radius=s*(2.34 if style == 'roll' else .78)
        ring(radius,'yz',64)
        arc_radius=radius*.92
        start,end=math.radians(35),math.radians(300)
        arc=[(0,arc_radius*math.cos(start+(end-start)*i/48),
              arc_radius*math.sin(start+(end-start)*i/48)) for i in range(49)]
        add(arc)
        tangent_y,tangent_z=-math.sin(end),math.cos(end)
        tip_y,tip_z=arc_radius*math.cos(end),arc_radius*math.sin(end)
        head_len,head_width=radius*.42,radius*.30
        base_y=tip_y-tangent_y*head_len
        base_z=tip_z-tangent_z*head_len
        perp_y,perp_z=-tangent_z,tangent_y
        add([(0,base_y+perp_y*head_width,base_z+perp_z*head_width),
             (0,tip_y,tip_z),
             (0,base_y-perp_y*head_width,base_z-perp_z*head_width)])
    elif style in ('body','pelvis'):
        # Spine and pelvis controls are single XZ rings; their measured radii differ by joint.
        ring(s,'xz',64)
    elif style == 'hip':
        # Hip IK uses the same 3-plane rotation profile as FK.
        radius=s*.953
        ring(radius,'xy'); ring(radius,'xz'); ring(radius,'yz')
    elif style == 'global':
        # Root source: one XZ ring, four cardinal arms, and four arrow ticks.
        ring(s*.62,'xz',64)
        add([(0,0,s*.60),(0,0,s)]); add([(0,0,-s*.60),(0,0,-s)])
        add([(s*.60,0,0),(s,0,0)]); add([(-s*.60,0,0),(-s,0,0)])
        add([(-s*.16,0,s*.76),(0,0,s*.94),(s*.16,0,s*.76)])
        add([(-s*.16,0,-s*.76),(0,0,-s*.94),(s*.16,0,-s*.76)])
        add([(s*.76,0,-s*.16),(s*.94,0,0),(s*.76,0,s*.16)])
        add([(-s*.76,0,-s*.16),(-s*.94,0,0),(-s*.76,0,s*.16)])
    elif style == 'cog':
        # COG source: outer XZ ring, four satellite rings, and directional marks.
        ring(s,'xz',64)
        small=s*.323
        for cx,cz in ((0,s*1.29),(0,-s*1.29),(s*1.29,0),(-s*1.29,0)):
            add([(cx+small*math.cos(2*math.pi*i/32),0,
                  cz+small*math.sin(2*math.pi*i/32)) for i in range(33)])
        add([(-small*.8,0,s*1.17),(0,0,s*1.55),(small*.8,0,s*1.17)])
        add([(-small*.8,0,-s*1.17),(0,0,-s*1.55),(small*.8,0,-s*1.17)])
        for direction in (-1, 1):
            add([(direction*s*.78,0,0),(direction*s*1.58,0,0),
                 (direction*s*1.31,0,small*.24),(direction*s*1.58,0,0),
                 (direction*s*1.31,0,-small*.24)])
    elif style == 'box':
        add([(-s,-s,-s),(s,-s,-s),(s,s,-s),(-s,s,-s),(-s,-s,-s),
             (-s,-s,s),(s,-s,s),(s,s,s),(-s,s,s),(-s,-s,s),
             (s,-s,s),(s,-s,-s),(s,s,-s),(s,s,s),(-s,s,s),(-s,s,-s)])
    else:
        ring(s,'xz',48)
    return root


def make_lollipop(target, size):
    # create_joint_controls.py default: size .5, XY curve, X rotation 270.
    def rotated(x, y):
        return (x * 0.5, 0.0, -y * 0.5)
    stem = cmds.curve(degree=1, point=[rotated(0, 0), rotated(0, 0.46)], name='fingerShapeTemp#')
    points = [rotated(0.25 * math.cos(2 * math.pi * i / 40),
                      0.70 + 0.25 * math.sin(2 * math.pi * i / 40)) for i in range(41)]
    head = cmds.curve(degree=1, point=points, name='fingerShapeTemp#')
    for curve in (stem, head):
        for shape in cmds.listRelatives(curve, shapes=True, fullPath=True) or []:
            cmds.parent(shape, target, shape=True, relative=True)
        cmds.delete(curve)
    color_limb_curves(target)










def _ik_solver_type(solver):
    """Resolve a Maya solver node name to its actual node type."""
    if not solver:
        return ''
    solver_node = solver.rsplit('|', 1)[-1].rsplit(':', 1)[-1]
    if cmds.objExists(solver):
        try:
            return cmds.nodeType(solver)
        except (RuntimeError, TypeError):
            pass
    # Some Maya queries return the solver instance name, which can have a
    # namespace or numeric collision suffix instead of the node type string.
    return re.sub(r'\d+$', '', solver_node)


def _target_rp_handle(system_group, side, limb):
    root = root_path(system_group)
    # listRelatives(type='ikHandle') can omit IK handle DAG nodes in Maya even
    # though cmds.ls(type='ikHandle') reports them. Enumerate the node type,
    # then constrain candidates to the selected SYSTEM_GRP hierarchy.
    handles = [node for node in (cmds.ls(type='ikHandle', long=True) or [])
               if node.startswith(root + '|')]
    matches = []
    scanned = []
    for handle in handles:
        try:
            solver = cmds.ikHandle(handle, query=True, solver=True)
        except (RuntimeError, TypeError):
            scanned.append('{}=<solver query failed>'.format(leaf(handle)))
            continue
        name = leaf(handle).lower()
        solver_type = _ik_solver_type(solver)
        scanned.append('{}={}'.format(leaf(handle), solver_type or solver or '<none>'))
        if solver_type.lower() != 'ikrpsolver':
            continue
        if not name.startswith(side.lower()) or limb.lower() not in name or 'rp' not in name:
            continue
        matches.append(handle)
    if len(matches) != 1:
        raise ValueError('Expected one {} {} ikRPsolver handle under {}; found {} among {} IK handles: {}'.format(
            side, limb, root, len(matches), len(handles), ', '.join(scanned) or '<none>'))
    return matches[0]


def _ensure_arm_rp_handle(system_group, side):
    """Find or create the arm handle on the selected system's IK chain."""
    root = root_path(system_group)
    index = joint_index(root, '_IK_jnt')
    shoulder = find(index, side + 'sholder')
    wrist = find(index, side + 'wrist')
    if not wrist.startswith(shoulder + '|'):
        raise ValueError('{} wrist IK joint must descend from its shoulder IK joint.'.format(side))
    # Match the joint chain, not merely a handle name. Never reuse a backup
    # or a handle attached to a different set of joints.
    matching = []
    for handle in cmds.ls(type='ikHandle', long=True) or []:
        start = cmds.ikHandle(handle, query=True, startJoint=True)
        starts = cmds.ls(start, long=True, type='joint') or [] if start else []
        if shoulder not in starts:
            continue
        if not handle.startswith(root + '|'):
            raise ValueError('IK handle for {} is outside {}: {}'.format(shoulder, root, handle))
        solver = cmds.ikHandle(handle, query=True, solver=True) or ''
        solver_type = _ik_solver_type(solver)
        if solver_type.lower() != 'ikrpsolver':
            raise ValueError('Existing IK handle for {} uses {}, expected ikRPsolver: {}'.format(
                shoulder, solver_type or '<unknown solver>', handle))
        effector = cmds.ikHandle(handle, query=True, endEffector=True)
        end_joints = cmds.listRelatives(effector, parent=True, fullPath=True) or []
        # Maya parents the effector beneath the joint preceding the end joint.
        wrist_parent = cmds.listRelatives(wrist, parent=True, fullPath=True) or []
        if end_joints != wrist_parent:
            raise ValueError('Existing IK handle does not end at {}: {}'.format(wrist, handle))
        matching.append(handle)
    if len(matching) > 1:
        raise ValueError('Multiple arm IK handles start at {}: {}'.format(shoulder, matching))
    if matching:
        return matching[0]
    group = _resolve_descendant(root, side + 'Arm_IK_Handler_grp')
    if not group:
        raise ValueError('Missing or ambiguous {}Arm_IK_Handler_grp under {}'.format(side, root))
    handle = cmds.ikHandle(startJoint=shoulder, endEffector=wrist, solver='ikRPsolver',
                           name=side + 'Arm_RP_IKH')[0]
    return cmds.parent(handle, group, absolute=True)[0]










def named_fk_ik_mode(name, mode):
    """Use the final FK/IK token so switch names containing both do not cross-match."""
    matches = list(re.finditer(r'(?:^|_)(FK|IK)(?=_|$)', name, re.I))
    return bool(matches and matches[-1].group(1).lower() == mode.lower())








def set_switch_relationships(controls):
    by_name = {item['name'].lower(): item for item in controls}

    def add_constraint(target, kind, driver, required=False):
        item = by_name.get(target.lower())
        driver_item = by_name.get(driver.lower())
        if item is None or driver_item is None:
            if required:
                raise ValueError('Missing required control relation: {} <- {}'.format(
                    target, driver))
            return
        item.setdefault('constraints', []).append(
            (kind, driver, {'translate': [], 'rotate': []}))
        driver_key = tuple(driver) if isinstance(driver, (list, tuple)) else driver
        if target.lower() == 'm_pelvis_ctl':
            item.setdefault('constraint_names', {})[(kind, driver_key)] = (
                'M_pelvis_ctl_placement_parentConstraint1')
        elif target.lower() == 'm_spine_low_fk':
            suffix = 'pointConstraint1' if kind == 'pointConstraint' else 'orientConstraint1'
            item.setdefault('constraint_names', {})[(kind, driver_key)] = (
                'M_spine_low_FK_placement_' + suffix)

    for item in controls:
        if item.get('switch_driver'):
            item['parent'] = None
            item['constraints'] = [('pointConstraint', item['switch_driver'], {'translate': []})]

    add_constraint('M_pelvis_ctl', 'parentConstraint', 'M_cog', required=True)
    add_constraint('M_upchest_FK', 'parentConstraint', 'M_chest_FK', required=True)
    if 'm_upchest_fk' in by_name:
        by_name['m_upchest_fk']['parent'] = None
    for side in ('L_', 'R_'):
        # Follow the wrist control, not the IK-solved elbow joint: the latter
        # depends on the pole vector and would create an evaluation cycle.
        add_constraint(side + 'elbow_IK', 'pointConstraint', side + 'wrist_IK')
        for suffix in ('FK', 'IK'):
            target = side + 'hip_' + suffix
            add_constraint(target, 'parentConstraint', 'M_pelvis_FK', required=True)
        add_constraint(side + 'foot_roll_IK', 'pointConstraint', side + 'ankle_IK')
        add_constraint(side + 'foot_roll_IK', 'orientConstraint', side + 'ankle_IK')
        roll = by_name.get((side + 'foot_roll_IK').lower())
        if roll:
            for index, (kind, driver, skipped) in enumerate(roll.get('constraints', [])):
                if kind == 'orientConstraint' and driver == side + 'ankle_IK':
                    roll['constraints'][index] = (kind, driver, {'rotate': ['y', 'z']})
        pv = by_name.get((side + 'Leg_PV').lower())
        if pv and (side + 'ankle_IK').lower() in by_name:
            pv.setdefault('constraints', []).append(
                ('orientConstraint', side + 'ankle_IK', {'rotate': []}))
            if 'm_pelvis_fk' in by_name:
                pv['pv_reference_targets'] = ['M_pelvis_FK', side + 'ankle_IK']
        leg_fk = by_name.get((side + 'hip_FK').lower())
        if leg_fk:
            leg_fk.setdefault('system_group_constraints', []).append(
                (side + 'Leg_FK_grp', side + 'Leg_FK_grp'))
        shoulder = by_name.get((side + 'sholder_FK').lower())
        if shoulder or 'm_upchest_fk' in by_name:
            if not shoulder or 'm_upchest_fk' not in by_name:
                raise ValueError('Incomplete {} shoulder/upchest control relation'.format(side))
            shoulder.setdefault('controller_group_constraints', []).append(
                ('arm', side, 'M_upchest_FK'))
        finger = next((entry for entry in controls
                       if entry['area'].endswith('FINGERS')
                       and entry['name'].lower().startswith(side.lower())), None)
        if finger and (side + 'wrist_FK').lower() in by_name:
            finger.setdefault('controller_group_constraints', []).append(
                ('finger', side, side + 'wrist_FK'))
    return controls






def _ensure_control_group(parent, name):
    matches = [node for node in (cmds.listRelatives(parent, children=True, fullPath=True,
                                                   type='transform') or [])
               if leaf(node).lower() == name.lower()]
    if len(matches) > 1:
        raise ValueError('Duplicate controller group under {}: {}'.format(parent, name))
    if matches:
        return full_transform_path(matches[0])
    return full_transform_path(cmds.createNode('transform', name=name, parent=parent))


def _control_area_group(base, area):
    side = area[:2]
    lower = area.lower()
    if area == 'GLOBAL':
        return base
    if area == 'UPCHEST':
        return base
    if 'arm' in lower:
        arm = _ensure_control_group(base, side + 'arm_ctl_grp')
        if 'fingers' in lower:
            return _ensure_control_group(arm, side + 'finger_ctl_grp')
        if lower.endswith('_fk'):
            return _ensure_control_group(arm, side + 'arm_FK_grp')
        if lower.endswith('_ik'):
            return _ensure_control_group(arm, side + 'arm_IK_grp')
        return arm
    if 'leg' in lower:
        body = _ensure_control_group(base, 'all_body_ctl_grp')
        leg = _ensure_control_group(body, side + 'Leg_ctl_grp')
        if lower.endswith('_fk'):
            return _ensure_control_group(leg, side + 'Leg_FK_grp')
        if lower.endswith('_ik'):
            ctl = _ensure_control_group(leg, side + 'Leg_IK_ctl_grp')
            return _ensure_control_group(ctl, side + 'Leg_IK_grp')
        return leg
    if 'fingers' in lower:
        arm = _ensure_control_group(base, side + 'arm_ctl_grp')
        return _ensure_control_group(arm, side + 'finger_ctl_grp')
    return _ensure_control_group(base, 'all_body_ctl_grp')


def right_placement_matrix(matrix, axis):
    """Rotate a Maya row-vector world matrix 180 degrees about its local axis."""
    axis = axis.upper()
    if axis not in ('X', 'Y', 'Z'):
        raise ValueError('Choose X, Y or Z for the right placement flip axis.')
    result = list(matrix)
    for row, label in enumerate('XYZ'):
        if label != axis:
            for column in range(3):
                result[row * 4 + column] *= -1.0
    return result


def build(top, controls, size, system_root=None, skeleton_root=None, right_flip_axis=None):
    # Snapshot first so newly created controls cannot influence source values.
    if any(item['name'].startswith('R_') and
           (item.get('system_fk_joint') or item.get('system_ik_joint'))
           for item in controls) and right_flip_axis not in ('X', 'Y', 'Z'):
        raise ValueError('Select a right placement flip axis before building.')
    transforms = {item['node']: cmds.xform(item['node'], q=True, ws=True, matrix=True) for item in controls}
    spine_nodes = next((item.get('spine_curve_joints') for item in controls
                        if item.get('spine_curve_joints')), None)
    existing_spine = _spine_spline_handle(spine_nodes) if spine_nodes else None
    curve_spine_nodes = (spine_nodes[existing_spine[1]:existing_spine[2] + 1]
                         if existing_spine else spine_nodes)
    spine_before = ({node: cmds.xform(node, query=True, worldSpace=True, matrix=True)
                     for node in spine_nodes} if existing_spine else {})
    cmds.undoInfo(openChunk=True, chunkName='Build Unconnected Controls')
    succeeded = False
    try:
        parent = controls_parent(skeleton_root, system_root)
        root = full_transform_path(cmds.createNode('transform', name=top, parent=parent))
        cmds.createNode('transform', name='BASE_CONTROL_GRP', parent=root)
        base = root + '|BASE_CONTROL_GRP'
        if spine_nodes:
            spine_group = full_transform_path(cmds.createNode(
                'transform', name='Spine_Spline_IK_grp', parent=base))
            spine_curve = full_transform_path(cmds.createNode(
                'transform', name='Spine_Spline_CRV', parent=spine_group))
            fit_spine_curve(spine_curve, curve_spine_nodes)
        groups, created, placements, offsets = {}, {}, {}, {}
        right_placement_checks = []
        spine_constraint_nodes = {}
        custom_parent_groups = {}
        for item in controls:
            area = item['area']
            if area != 'GLOBAL' and area not in groups:
                groups[area] = _control_area_group(base, area)
            area_parent = root if area == 'GLOBAL' else groups[area]
            if area.endswith('Leg_IK') and item.get('pv_role') != 'Leg':
                area_parent = _ensure_control_group(area_parent, area[:2] + 'Leg_IK_ctl_grp')
            parent = created.get(item['parent'], area_parent)
            if item.get('parent_group'):
                parent = custom_parent_groups[item['parent_group']]
            name = item['name']
            placement_name = item.get('placement_name',
                                      name + ('_PLACEMENT_GRP' if area == 'GLOBAL' else '_placement'))
            offset_name = item.get('offset_name',
                                   name + ('_OFFSET_GRP' if area == 'GLOBAL' else '_offset'))
            ctrl_name = item.get('ctrl_name', name + ('_CTL' if area == 'GLOBAL' else '_ctl'))
            cmds.createNode('transform', name=placement_name, parent=parent)
            placement = parent + '|' + placement_name
            joint_ref = item.get('system_fk_joint') or item.get('system_ik_joint')
            if name.startswith('R_') and joint_ref and 'pv_matrix' not in item:
                right_placement_checks.append((_seamless_uuid(placement), joint_ref))
            if 'pv_matrix' in item:
                locator = cmds.spaceLocator(name='pvBuildTemp#')[0]
                cmds.xform(locator, worldSpace=True, matrix=item['pv_matrix'])
                cmds.matchTransform(placement, locator, position=True, rotation=True, scale=True)
                cmds.delete(locator)
            elif item['style'] == 'switch':
                # Switch placement follows the skeleton position only. Its orientation
                # stays world aligned so the XY switch face and labels remain readable.
                cmds.xform(placement, worldSpace=True, rotation=(0, 0, 0))
                cmds.xform(placement, worldSpace=True, translation=item['position'])
            elif item.get('orientation_node'):
                control_matrix = list(transforms[item['node']])
                orientation_matrix = transforms[item['orientation_node']]
                control_matrix[:12] = orientation_matrix[:12]
                cmds.xform(placement, ws=True, matrix=control_matrix)
            else:
                matrix = transforms[item['node']]
                if (name.startswith('R_') and
                        (item.get('system_fk_joint') or item.get('system_ik_joint'))):
                    matrix = right_placement_matrix(matrix, right_flip_axis)
                cmds.xform(placement, ws=True, matrix=matrix)
            if 'position' in item and 'pv_matrix' not in item:
                cmds.xform(placement, ws=True, translation=item['position'])
            cmds.createNode('transform', name=offset_name, parent=placement)
            offset_parent = placement
            helper_name = None
            if item.get('pv_role') == 'Leg':
                helper_name = ('L_PV_Ankle_Ref' if name.startswith('L_') else 'R_ankle_PV_Ref')
                offset_parent = _ensure_control_group(placement, helper_name)
            offset = offset_parent + '|' + offset_name if helper_name else placement + '|' + offset_name
            offsets[name] = offset
            if helper_name:
                cmds.parent(placement + '|' + offset_name, offset_parent, absolute=True)
            cmds.createNode('transform', name=ctrl_name, parent=offset)
            ctrl = offset + '|' + ctrl_name
            if 'pv_matrix' in item:
                make_pv_aim_shape(ctrl, item.get('pv_size', size))
            elif area.endswith('FINGERS'):
                make_lollipop(ctrl, item.get('finger_size', size))
            else:
                curve_size = size * item.get('shape_scale', 1.0)
                if item['style'] == 'switch':
                    curve_size = max(float(item.get('label_size', size)), 0.5) * 1.65
                curve = make_curve(item['style'], item.get('finger_size', curve_size))
                shapes = cmds.listRelatives(curve, shapes=True, fullPath=True) or []
                for shape in shapes:
                    cmds.parent(shape, ctrl, shape=True, relative=True)
                cmds.delete(curve)
                color_limb_curves(ctrl)
            if item['style'] == 'switch':
                # Keep the skeleton-driven placement, but counter the joint's local
                # rotation on the shape transform so the switch face stays world YZ.
                cmds.xform(ctrl, worldSpace=True, rotation=(0, 0, 0))
                cmds.addAttr(ctrl, longName='IK_FK_Switch', attributeType='double', minValue=0, maxValue=1,
                             defaultValue=1, keyable=True)
                # Embed both label meshes here so this script builds the complete switch itself.
                side = name[:2]
                is_arm = 'Arm_' in name
                limb_name = 'arm' if is_arm else 'Leg'
                mesh_group_name = (side + 'arm_FK_IK_mesh' if is_arm
                                   else side + '_Leg_FK_IK_Mesh')
                mesh_group = full_transform_path(cmds.createNode(
                    'transform', name=mesh_group_name, parent=placement))
                # The switch placement is point-constrained to its hip FK control.
                # Keep the label meshes in that same hierarchy so they travel with
                # the switch instead of remaining behind under the limb area group.
                label_scale = max(float(item.get('label_size', size)), 0.5)
                stroke = label_scale * 0.14
                letter_height = label_scale * 0.90
                spacing = label_scale * 0.48
                side_color = 9 if side == 'L_' else 21
                for mode, word, center_x in (
                        ('FK', 'FK', -label_scale * 0.48),
                        ('IK', 'IK', label_scale * 0.48),
                        ('RESTORE', 'R', 0)):
                    mesh_name = (side + 'arm_' + mode + '_Mesh' if is_arm else
                                 side + '_' + mode + '_LEG_Mesh')
                    label_mesh = full_transform_path(cmds.createNode(
                        'transform', name=mesh_name, parent=mesh_group))
                    for char_i, char in enumerate(word):
                        letter_x = center_x + (char_i - (len(word) - 1) * 0.5) * spacing
                        if char == 'F':
                            strokes = [((letter_x, 0, 0), letter_height, 90),
                                       ((letter_x + stroke * 0.15, letter_height * 0.42, 0),
                                        spacing * 0.68, 0),
                                       ((letter_x + stroke * 0.08, 0, 0), spacing * 0.52, 0)]
                        elif char == 'I':
                            strokes = [((letter_x, 0, 0), letter_height, 90),
                                       ((letter_x, letter_height * 0.46, 0), spacing * 0.58, 0),
                                       ((letter_x, -letter_height * 0.46, 0), spacing * 0.58, 0)]
                        elif char in ('R', 'B'):
                            strokes = [((letter_x - spacing * 0.22, 0, 0), letter_height, 90),
                                       ((letter_x, letter_height * 0.45, 0), spacing * 0.46, 0),
                                       ((letter_x, 0, 0), spacing * 0.46, 0),
                                       ((letter_x + spacing * 0.22, letter_height * 0.23, 0),
                                        letter_height * 0.44, 90)]
                            if char == 'B':
                                strokes.extend([((letter_x, -letter_height * 0.45, 0), spacing * 0.46, 0),
                                                ((letter_x + spacing * 0.22, -letter_height * 0.23, 0),
                                                 letter_height * 0.44, 90)])
                            else:
                                strokes.append(((letter_x + spacing * 0.10, -letter_height * 0.23, 0),
                                                letter_height * 0.55, -55))
                        else:
                            strokes = [((letter_x - stroke * 0.15, 0, 0), letter_height, 90),
                                       ((letter_x + stroke * 0.08, letter_height * 0.18, 0),
                                        letter_height * 0.58, 48),
                                       ((letter_x + stroke * 0.08, -letter_height * 0.18, 0),
                                        letter_height * 0.58, -48)]
                        for stroke_i, (position, length, angle) in enumerate(strokes):
                            bar = cmds.polyCube(
                                name='{}_{}_stroke_{}_{}'.format(
                                    mesh_name, mode, char_i + 1, stroke_i + 1),
                                width=length, height=stroke, depth=stroke,
                                constructionHistory=False)[0]
                            bar = full_transform_path(cmds.parent(bar, mesh_group, relative=True)[0])
                            if mode in ('RESTORE', 'BOOKMARK'):
                                position = (position[0], position[1] - label_scale * 1.2, position[2])
                            cmds.setAttr(bar + '.translate', *position, type='double3')
                            cmds.setAttr(bar + '.rotateZ', angle)
                            cmds.makeIdentity(bar, apply=True, translate=True, rotate=True,
                                              scale=True, normal=True)
                            for mesh_shape in cmds.listRelatives(bar, shapes=True, fullPath=True,
                                                                 type='mesh') or []:
                                mesh_shape = cmds.parent(mesh_shape, label_mesh,
                                                         shape=True, relative=True)[0]
                                mesh_shape = cmds.rename(
                                    mesh_shape, '{}Shape{}'.format(mesh_name, char_i * 3 + stroke_i + 1))
                                cmds.setAttr(mesh_shape + '.overrideEnabled', 1)
                                cmds.setAttr(mesh_shape + '.overrideColor', side_color)
                            cmds.delete(bar)
            created[name] = ctrl
            placements[name] = placement
            if item.get('creates_child_group'):
                custom_parent_groups[item['creates_child_group']] = _ensure_control_group(
                    offset, item['creates_child_group'])
        # Recreate only the four spine FK joints present in CONTROLS_GRP.
        # Each one receives the full world matrix of its matching skeleton joint.
        source_nodes = {item['name']: item['node'] for item in controls}
        spine_joint_specs = (
            ('M_pelvis_FK_jnt', created.get('M_pelvis_FK'), 'M_pelvis_FK'),
            ('M_spine_low_FK_jnt', custom_parent_groups.get('M_spine_ctl_grp'),
             'M_spine_low_FK'),
            ('M_spine_mid_FK_jnt', None, 'M_spine_middle_FK'),
            ('M_chest_FK_jnt', created.get('M_chest_FK'), 'M_chest_FK'),
        )
        spine_joint_paths = {}
        for joint_name, parent_node, source_name in spine_joint_specs:
            source_node = source_nodes.get(source_name)
            if source_node is None:
                continue
            if joint_name == 'M_spine_mid_FK_jnt':
                parent_node = spine_joint_paths.get('M_spine_low_FK_jnt')
            if not parent_node:
                raise ValueError('Missing CONTROLS_GRP parent for ' + joint_name)
            created_joint = cmds.createNode('joint', name=joint_name, parent=parent_node)
            joint_path = (created_joint if '|' in created_joint
                          else parent_node + '|' + created_joint)
            matches = cmds.ls(joint_path, long=True, type='joint') or []
            if len(matches) != 1:
                raise ValueError('Could not resolve generated joint: ' + joint_name)
            joint_path = matches[0]
            source_matrix = transforms[source_node]
            cmds.xform(joint_path, worldSpace=True, matrix=source_matrix)
            matched_matrix = cmds.xform(joint_path, query=True, worldSpace=True, matrix=True)
            if any(abs(a - b) > 1e-6 for a, b in zip(matched_matrix, source_matrix)):
                raise ValueError('Full transform match failed for {} from {}'.format(
                    joint_name, leaf(source_node)))
            spine_joint_paths[joint_name] = joint_path
        if spine_nodes:
            pelvis_fk = spine_joint_paths.get('M_pelvis_FK_jnt')
            chest_fk = spine_joint_paths.get('M_chest_FK_jnt')
            if not pelvis_fk or not chest_fk:
                raise ValueError('Spine spline requires both pelvis and chest FK joints.')
            if existing_spine:
                spline_handle = existing_spine[0]
            else:
                spline_handle = cmds.ikHandle(
                    name='Spine_Spline_IK_handle', solver='ikSplineSolver',
                    startJoint=spine_nodes[0], endEffector=spine_nodes[-1],
                    curve=spine_curve, createCurve=False, parentCurve=False,
                    simplifyCurve=False, rootOnCurve=True, snapCurve=False,
                    createRootAxis=False, rootTwistMode=False)[0]
            _connect_spine_curve(spline_handle, spine_curve)
            cmds.skinCluster(pelvis_fk, chest_fk, spine_curve,
                             toSelectedBones=True, name='Spine_Spline_CRV_skinCluster')
            for joint, expected in spine_before.items():
                actual = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
                if not seamless_world_matrices_match(expected, actual):
                    raise ValueError('Reusing the existing spine spline changed the pose at {}; '
                                     'the build was undone.'.format(joint))
        for item in controls:
            for kind, driver, skipped in item.get('constraints', []):
                driver_names = driver if isinstance(driver, (list, tuple)) else [driver]
                driver_nodes = [offsets[name.split(':', 1)[1]] if name.startswith('@offset:')
                                else created[name] for name in driver_names]
                args = driver_nodes + [placements[item['name']]]
                driver_key = tuple(driver) if isinstance(driver, (list, tuple)) else driver
                constraint_key = (kind, driver_key)
                constraint_name = (item.get('constraint_names', {}).get(constraint_key)
                                   if constraint_key else None)
                kwargs = {'maintainOffset': True}
                if constraint_name:
                    kwargs['name'] = constraint_name
                if kind == 'pointConstraint':
                    kwargs['skip'] = skipped['translate']
                    made_constraint = cmds.pointConstraint(*args, **kwargs)[0]
                elif kind == 'orientConstraint':
                    kwargs['skip'] = skipped.get('rotate', [])
                    made_constraint = cmds.orientConstraint(*args, **kwargs)[0]
                else:
                    kwargs['skipTranslate'] = skipped['translate']
                    kwargs['skipRotate'] = skipped['rotate']
                    made_constraint = cmds.parentConstraint(*args, **kwargs)[0]
                if item['name'] == 'M_pelvis_ctl':
                    target_list = cmds.parentConstraint(made_constraint, query=True,
                                                        targetList=True) or []
                    if len(target_list) != 1 or leaf(target_list[0]) != 'M_cog_CTL':
                        raise ValueError('M_pelvis_ctl_placement must follow only M_cog_CTL.')
                if item['name'] == 'M_spine_low_FK' and kind == 'pointConstraint':
                    cmds.parent(made_constraint, placements['M_spine_middle_FK'], absolute=True)
                if item['name'] == 'M_pelvis_ctl' and kind == 'parentConstraint':
                    spine_constraint_nodes['M_pelvis_ctl_placement_parentConstraint1'] = made_constraint
                if item['name'] == 'M_upchest_FK' and kind == 'parentConstraint':
                    spine_constraint_nodes['M_upchest_FK_placement_parentConstraint1'] = made_constraint
                if item['name'].endswith('_hip_FK') and kind == 'parentConstraint':
                    spine_constraint_nodes[item['name'] + '_placement_parentConstraint1'] = made_constraint
                if item['name'].endswith('_hip_IK') and kind == 'parentConstraint':
                    spine_constraint_nodes[item['name'] + '_placement_parentConstraint1'] = made_constraint
                if item['name'] == 'M_spine_low_FK':
                    suffix = 'pointConstraint1' if kind == 'pointConstraint' else 'orientConstraint1'
                    spine_constraint_nodes['M_spine_low_FK_placement_' + suffix] = made_constraint
        empty_spine_constraints = (
            ('orientConstraint', 'M_spine_middle_FK_placement_orientConstraint1',
             placements['M_spine_middle_FK']),
            ('pointConstraint', 'M_spine_low_FK_jnt_pointConstraint1',
             spine_joint_paths['M_spine_low_FK_jnt']),
            ('orientConstraint', 'M_spine_low_FK_jnt_orientConstraint1',
             spine_joint_paths['M_spine_low_FK_jnt']),
            ('pointConstraint', 'M_spine_mid_FK_jnt_pointConstraint1',
             spine_joint_paths['M_spine_mid_FK_jnt']),
            ('orientConstraint', 'M_spine_mid_FK_jnt_orientConstraint1',
             spine_joint_paths['M_spine_mid_FK_jnt']),
        )
        for constraint_type, constraint_name, parent in empty_spine_constraints:
            spine_constraint_nodes[constraint_name] = cmds.createNode(
                constraint_type, name=constraint_name, parent=parent)
        # The reference keeps the PV reference helpers driven by their own
        # ankle/PV target pair. This must be per control; do not accidentally
        # use the final loop variable from empty_spine_constraints.
        for item in controls:
            if not item.get('pv_reference_targets'):
                continue
            side = item['name'][:2]
            helper_name = 'L_PV_Ankle_Ref' if side == 'L_' else 'R_ankle_PV_Ref'
            helper = placements[item['name']] + '|' + helper_name
            targets = [created[name] for name in item['pv_reference_targets']]
            cmds.pointConstraint(*targets, helper, maintainOffset=True)

        # Fail the build if the spine graph differs from CONTROLS_GRP. These
        # checks verify target order/count, the driven channels, and the DAG
        # parent of the deliberately reparented low placement point constraint.
        root_descendants = cmds.listRelatives(
            root, allDescendents=True, fullPath=True) or []

        def resolve_built_node(name, node_type=None):
            logical = re.sub(r'\d+$', '', name)
            candidates = [node for node in root_descendants + [root]
                          if re.sub(r'\d+$', '', leaf(node)) == logical and
                          (node_type is None or cmds.nodeType(node) == node_type)]
            if len(candidates) != 1:
                raise ValueError('Expected one {} under {}: {}'.format(
                    node_type or 'node', root, name))
            return candidates[0]

        def verify_constraint(name, kind, expected_targets, destination, channels,
                              expected_parent=None):
            node = spine_constraint_nodes.get(name)
            if not node or cmds.nodeType(node) != kind:
                raise ValueError('Missing generated {}: {}; found {}'.format(
                    kind, name, sorted(spine_constraint_nodes)))
            query_command = getattr(cmds, kind)
            actual_targets = query_command(node, query=True, targetList=True) or []
            actual_targets = [re.sub(r'\d+$', '', leaf(target)) for target in actual_targets]
            expected_targets = [re.sub(r'\d+$', '', target) for target in expected_targets]
            if actual_targets != expected_targets:
                raise ValueError('{} targets differ: expected {}, got {}'.format(
                    name, expected_targets, actual_targets))
            for channel in channels:
                source_plug = node + '.' + channel
                destination_node = resolve_built_node(leaf(destination))
                destination_channel = channel.replace('constraintTranslate', 'translate').replace(
                    'constraintRotate', 'rotate')
                destination_plug = destination_node + '.' + destination_channel
                if not cmds.isConnected(source_plug, destination_plug):
                    raise ValueError('{} is not connected to {}'.format(
                        source_plug, destination_plug))
            if expected_parent:
                parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
                expected_parent_node = resolve_built_node(expected_parent)
                if parent != expected_parent_node:
                    raise ValueError('{} must be parented under {}'.format(
                        name, expected_parent))

        verify_constraint(
            'M_pelvis_ctl_placement_parentConstraint1', 'parentConstraint',
            ['M_cog_CTL'], placements['M_pelvis_ctl'],
            ['constraintTranslateX', 'constraintTranslateY', 'constraintTranslateZ',
             'constraintRotateX', 'constraintRotateY', 'constraintRotateZ'])
        if 'M_upchest_FK' in placements:
            verify_constraint(
                'M_upchest_FK_placement_parentConstraint1', 'parentConstraint',
                ['M_chest_FK_ctl'], placements['M_upchest_FK'],
                ['constraintTranslateX', 'constraintTranslateY', 'constraintTranslateZ',
                 'constraintRotateX', 'constraintRotateY', 'constraintRotateZ'])
        for side in ('L_', 'R_'):
            for mode in ('FK', 'IK'):
                name = side + 'hip_' + mode
                if name in placements:
                    verify_constraint(
                        name + '_placement_parentConstraint1', 'parentConstraint',
                        ['M_pelvis_FK_ctl'], placements[name],
                        ['constraintTranslateX', 'constraintTranslateY', 'constraintTranslateZ',
                         'constraintRotateX', 'constraintRotateY', 'constraintRotateZ'])
        verify_constraint(
            'M_spine_low_FK_placement_pointConstraint1', 'pointConstraint',
            ['M_pelvis_FK_ctl', 'M_pelvis_FK_offset'], placements['M_spine_low_FK'],
            ['constraintTranslateX', 'constraintTranslateY', 'constraintTranslateZ'],
            expected_parent='M_spine_middle_FK_placement')
        verify_constraint(
            'M_spine_low_FK_placement_orientConstraint1', 'orientConstraint',
            ['M_pelvis_FK_ctl', 'M_pelvis_FK_offset'], placements['M_spine_low_FK'],
            ['constraintRotateX', 'constraintRotateY', 'constraintRotateZ'])
        for empty_name, kind, parent_name in (
                ('M_spine_middle_FK_placement_orientConstraint1',
                 'orientConstraint', 'M_spine_middle_FK_placement'),
                ('M_spine_low_FK_jnt_pointConstraint1', 'pointConstraint',
                 'M_spine_low_FK_jnt'),
                ('M_spine_low_FK_jnt_orientConstraint1', 'orientConstraint',
                 'M_spine_low_FK_jnt'),
                ('M_spine_mid_FK_jnt_pointConstraint1', 'pointConstraint',
                 'M_spine_mid_FK_jnt'),
                ('M_spine_mid_FK_jnt_orientConstraint1', 'orientConstraint',
                 'M_spine_mid_FK_jnt')):
            empty_node = spine_constraint_nodes.get(empty_name)
            if not empty_node or cmds.nodeType(empty_node) != kind:
                raise ValueError('Missing generated {}: {}'.format(kind, empty_name))
            parent_node = resolve_built_node(parent_name)
            actual_parent = (cmds.listRelatives(
                empty_node, parent=True, fullPath=True) or [None])[0]
            if actual_parent != parent_node:
                raise ValueError('{} must be parented under {}'.format(
                    empty_name, parent_name))
            if cmds.listConnections(empty_node + '.target', source=True,
                                    destination=False) or []:
                raise ValueError('{} must remain targetless like CONTROLS_GRP'.format(
                    empty_name))
            if cmds.listConnections(empty_node, source=False,
                                    destination=True) or []:
                raise ValueError('{} must remain without driven outputs like CONTROLS_GRP'.format(
                    empty_name))
        if system_root:
            for item in controls:
                if not item.get('pv_role'):
                    continue
                side = item['name'][:2]
                limb = item['pv_role']
                if limb == 'Arm':
                    # group2 stores the arm IK handle beneath wrist_IK_ctl;
                    # its pole vector is wired after the handle is moved there.
                    continue
                handle = _target_rp_handle(system_root, side, limb)
                desired = created[item['name']]
                _ensure_pole_vector_constraint(
                    desired, handle, side + limb + '_PV_poleVectorConstraint')
        applied_groups = set()
        arm_group_follow_parents = []
        for item in controls:
            for kind, driver, skipped in item.get('group_constraints', []):
                key = (item['area'], kind, driver)
                if key in applied_groups:
                    continue
                if kind == 'pointConstraint':
                    cmds.pointConstraint(created[driver], groups[item['area']], maintainOffset=True, skip=skipped['translate'])
                else:
                    cmds.parentConstraint(created[driver], groups[item['area']], maintainOffset=True,
                                          skipTranslate=skipped['translate'], skipRotate=skipped['rotate'])
                applied_groups.add(key)
        for item in controls:
            for group_kind, side, driver in item.get('controller_group_constraints', []):
                arm_group = base + '|' + side + 'arm_ctl_grp'
                target = (arm_group if group_kind == 'arm' else
                          arm_group + '|' + side + 'finger_ctl_grp')
                if group_kind == 'arm':
                    # Make the whole arm controller hierarchy inherit upper-body
                    # motion directly through DAG parenting. A constraint here
                    # can leave the nested controls visually behind when COG moves.
                    arm_group_follow_parents.append((target, created[driver], side))
                    for side_control in (side + 'sholder_FK',):
                        shoulder_placement = placements.get(side_control)
                        if not shoulder_placement or not shoulder_placement.startswith(target + '|'):
                            raise ValueError(
                                'Shoulder FK placement must inherit the upchest-following arm group: '
                                + side_control)
                    # Reference arm joints live under the upchest-following
                    # controller group. Here they live under SYSTEM_GRP, so
                    # give both system chains the same parent-space motion.
                    for mode in ('FK', 'IK'):
                        system_group = _resolve_descendant(
                            system_root, side + 'Arm_' + mode + '_grp')
                        if not system_group:
                            raise ValueError('Missing arm system group: ' + side + 'Arm_' + mode + '_grp')
                        for channel in ('translate', 'rotate'):
                            for axis in 'XYZ':
                                plug = system_group + '.' + channel + axis
                                if cmds.getAttr(plug, lock=True) or cmds.connectionInfo(
                                        plug, sourceFromDestination=True):
                                    raise ValueError('Arm system follow target is locked or already driven: ' + plug)
                        follow = cmds.parentConstraint(created[driver], system_group,
                                                       maintainOffset=True)[0]
                        _verify_constraint_binding(
                            follow, 'parentConstraint', system_group, [created[driver]],
                            {'translate': list('xyz'), 'rotate': list('xyz')})
                else:
                    constraint = cmds.parentConstraint(created[driver], target,
                                                       maintainOffset=True)[0]
                    _verify_constraint_binding(
                        constraint, 'parentConstraint', target, [created[driver]],
                        {'translate': list('xyz'), 'rotate': list('xyz')})
            for target_name, driver_name in item.get('system_group_constraints', []):
                candidates = ([node for node in
                               (cmds.listRelatives(system_root, allDescendents=True,
                                                   fullPath=True, type='transform') or [])
                               if leaf(node).lower() == driver_name.lower()]
                              if system_root else [])
                if len(candidates) != 1:
                    reason = 'missing' if not candidates else 'ambiguous'
                    raise ValueError('{} SYSTEM_GRP source for {}'.format(
                        reason.title(), driver_name))
                target = (base + '|all_body_ctl_grp|' + target_name[:2] +
                          'Leg_ctl_grp|' + target_name)
                if not cmds.objExists(target):
                    raise ValueError('Missing control target for system group constraint: ' + target)
                made = cmds.parentConstraint(candidates[0], target,
                                             maintainOffset=True)[0]
                _verify_constraint_binding(
                    made, 'parentConstraint', target, [candidates[0]],
                    {'translate': list('xyz'), 'rotate': list('xyz')})
        if system_root:
            for item in controls:
                for kind, source_name in item.get('system_node_constraints', []):
                    source = _resolve_descendant(system_root, source_name)
                    if not source:
                        raise ValueError('Missing SYSTEM_GRP source for {}: {}'.format(
                            item['name'], source_name))
                    target = placements[item['name']]
                    if kind == 'parentConstraint':
                        cmds.parentConstraint(source, target, maintainOffset=True)
                    elif kind == 'pointConstraint':
                        cmds.pointConstraint(source, target, maintainOffset=True)
                    elif kind == 'orientConstraint':
                        cmds.orientConstraint(source, target, maintainOffset=True)
                    else:
                        raise ValueError('Unsupported system node constraint: ' + kind)
                if item.get('constrains_system_group'):
                    _parent_constraint_unlocking_target(
                        created[item['name']], system_root, maintain_offset=True)
            _connect_control_joint_constraints(controls, created, system_root, skeleton_root)
            _connect_reference_ik_handlers(controls, created, system_root, skeleton_root)
            switch_controls = {item['name']: created[item['name']] for item in controls
                               if item['style'] == 'switch' and item['name'] in created}
            if switch_controls:
                connect_fk_ik_visibility(controls, switch_controls, placements, created,
                                         system_root, root, skeleton_root)
        for arm_group, upper_body_control, side in arm_group_follow_parents:
            arm_group = cmds.parent(arm_group, upper_body_control, absolute=True)[0]
            actual_parent = (cmds.listRelatives(
                arm_group, parent=True, fullPath=True) or [None])[0]
            if actual_parent != upper_body_control:
                raise ValueError('{} arm controller group must inherit from {}'.format(
                    side, leaf(upper_body_control)))
        if 'M_neck_FK' in placements:
            neck_parent_name = 'M_upchest_FK' if 'M_upchest_FK' in created else 'M_chest_FK'
            neck_parent_control = created.get(neck_parent_name)
            actual_parent = (cmds.listRelatives(
                placements['M_neck_FK'], parent=True, fullPath=True) or [None])[0]
            if not neck_parent_control or actual_parent != neck_parent_control:
                raise ValueError('M_neck_FK placement must inherit from {}.'.format(
                    neck_parent_name))
        for item in controls:
            if item.get('placement_name') != 'M_neck_placement':
                continue
            neck_parent_control = created.get(item['parent'])
            neck_placement = placements[item['name']]
            actual_parent = (cmds.listRelatives(
                neck_placement, parent=True, fullPath=True) or [None])[0]
            if not neck_parent_control or actual_parent != neck_parent_control:
                raise ValueError('M_neck_placement must inherit from {}.'.format(item['parent']))
            if leaf(neck_placement) != 'M_neck_placement':
                raise ValueError('Neck placement group was renamed by Maya: ' + neck_placement)
        if system_root and skeleton_root:
            seamless_initialize_rig(root, controls, system_root, size=size)
        for identifier, joint_ref in right_placement_checks:
            placement = _seamless_node(identifier)
            joint = _resolve_descendant(system_root, joint_ref)
            if not joint:
                raise ValueError('Cannot verify right placement: missing joint ' + str(joint_ref))
            joint_matrix = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
            actual_matrix = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
            expected_matrix = right_placement_matrix(joint_matrix, right_flip_axis)
            expected_rotation = om.MTransformationMatrix(om.MMatrix(expected_matrix)).rotation(asQuaternion=True)
            actual_rotation = om.MTransformationMatrix(om.MMatrix(actual_matrix)).rotation(asQuaternion=True)
            delta = expected_rotation.inverse() * actual_rotation
            angle = math.degrees(2.0 * math.acos(max(-1.0, min(1.0, abs(delta.w)))))
            distance = math.sqrt(sum((expected_matrix[i] - actual_matrix[i]) ** 2 for i in range(12, 15)))
            if distance > 0.001 or angle > 0.01:
                raise ValueError('Right placement alignment failed: {} <- {} '
                                 '(position {:.6f}, rotation {:.6f} degrees; local {} axis).'.format(
                                     placement, joint, distance, angle, right_flip_axis))
        succeeded = True
    except Exception:
        cmds.undoInfo(closeChunk=True)
        cmds.undo()
        raise
    finally:
        if succeeded:
            cmds.undoInfo(closeChunk=True)
    return root


def _resolve_descendant(root, reference):
    if not root:
        return None
    root = root_path(root)
    candidates = [root] + (cmds.listRelatives(root, allDescendents=True,
                                              fullPath=True) or [])
    exact = [node for node in candidates if node == reference]
    if len(exact) == 1:
        return exact[0]
    matches = [node for node in candidates if leaf(node).lower() == leaf(reference).lower()]
    if len(matches) > 1:
        # Prefer a matching DAG path suffix when the captured root changed.
        suffix = reference.lstrip('|')
        matches = [node for node in matches if node.endswith('|' + suffix)]
    if len(matches) != 1:
        return None
    return matches[0]


def _verify_constraint_binding(constraint, kind, destination, expected_targets, axes):
    command = getattr(cmds, kind)
    actual_targets = command(constraint, query=True, targetList=True) or []
    canonical = lambda node: (cmds.ls(node, long=True) or [node])[0]
    if [canonical(node) for node in actual_targets] != [
            canonical(node) for node in expected_targets]:
        raise ValueError('{} target mismatch: expected {}, got {}'.format(
            constraint, expected_targets, actual_targets))
    supported = {'parentConstraint': ('translate', 'rotate'),
                 'pointConstraint': ('translate',),
                 'orientConstraint': ('rotate',)}[kind]
    for channel in supported:
        output = 'constraintTranslate' if channel == 'translate' else 'constraintRotate'
        enabled = set(axes.get(channel, ()))
        for axis in 'xyz':
            plug = destination + '.' + channel + axis.upper()
            source = cmds.connectionInfo(plug, sourceFromDestination=True)
            source_node = source.split('.', 1)[0] if source else ''
            from_constraint = bool(source_node) and canonical(source_node) == canonical(constraint)
            if (axis in enabled) != from_constraint:
                raise ValueError('{} {}{} binding mismatch on {}'.format(
                    constraint, channel, axis.upper(), destination))
            if from_constraint and not cmds.isConnected(
                    constraint + '.' + output + axis.upper(), plug):
                raise ValueError('{} output plug is not connected to {}'.format(
                    constraint, plug))


def _connect_control_joint_constraints(controls, created, system_root, skeleton_root):
    """Connect animator controls to their matching system and driver joints."""
    for item in controls:
        control = created.get(item['name'])
        if not control:
            continue
        system_fk_joint = item.get('system_fk_joint')
        if system_fk_joint:
            joint = _resolve_descendant(system_root, system_fk_joint)
            if not joint:
                raise ValueError('Missing SYSTEM_GRP FK joint for {}: {}'.format(
                    item['name'], leaf(system_fk_joint)))
            made = cmds.parentConstraint(control, joint, maintainOffset=True)[0]
            _verify_constraint_binding(
                made, 'parentConstraint', joint, [control],
                {'translate': list('xyz'), 'rotate': list('xyz')})
        system_ik_joint = item.get('system_ik_joint')
        if system_ik_joint and item['name'].lower().endswith('hip_ik'):
            joint = _resolve_descendant(system_root, system_ik_joint)
            if not joint:
                raise ValueError('Missing SYSTEM_GRP IK hip joint for {}: {}'.format(
                    item['name'], leaf(system_ik_joint)))
            # In IK mode the hip root follows COG translation, while COG
            # rotation must not rotate the IK leg chain.
            made = cmds.pointConstraint(control, joint, maintainOffset=True)[0]
            _verify_constraint_binding(made, 'pointConstraint', joint, [control],
                                       {'translate': list('xyz')})
        for kind, driver_joint_ref in item.get('driver_constraints', []):
            driver_joint = _resolve_descendant(skeleton_root, driver_joint_ref)
            if not driver_joint:
                raise ValueError('Missing SKELETON_GRP joint for {}: {}'.format(
                    item['name'], leaf(driver_joint_ref)))
            if kind == 'pointConstraint':
                made = cmds.pointConstraint(control, driver_joint, maintainOffset=True)[0]
                _verify_constraint_binding(made, kind, driver_joint, [control],
                                           {'translate': list('xyz')})
            elif kind == 'orientConstraint':
                made = cmds.orientConstraint(control, driver_joint, maintainOffset=True)[0]
                _verify_constraint_binding(made, kind, driver_joint, [control],
                                           {'rotate': list('xyz')})
            elif kind == 'parentConstraint':
                made = cmds.parentConstraint(control, driver_joint, maintainOffset=True)[0]
                _verify_constraint_binding(
                    made, kind, driver_joint, [control],
                    {'translate': list('xyz'), 'rotate': list('xyz')})
            else:
                raise ValueError('Unsupported driver constraint {} for {}'.format(
                    kind, item['name']))


def _connect_driver_blends(controls, switch_controls, created, system_root, skeleton_root):
    reverse_nodes = {}
    for item in controls:
        switch = switch_controls.get(item['name'])
        if not switch:
            continue
        if not cmds.attributeQuery('IK_FK_Switch', node=switch, exists=True):
            cmds.addAttr(switch, longName='IK_FK_Switch', attributeType='double',
                         minValue=0, maxValue=1, defaultValue=1, keyable=True)
        for link in item.get('joint_blend_links', []):
            driver = _resolve_descendant(skeleton_root, link['driver'])
            fk = _resolve_descendant(system_root, link['fk']) if link.get('fk') else None
            ik = _resolve_descendant(system_root, link['ik']) if link.get('ik') else None
            if not driver or not (fk or ik):
                raise ValueError('Could not resolve driver blend nodes: {}'.format(link))
            targets = {'FK': fk, 'IK': ik}
            target_modes = [mode for mode in link['order'] if targets.get(mode)]
            ordered = [targets[mode] for mode in target_modes]
            if not ordered:
                continue
            axes = link.get('axes', {'translate': list('xyz'), 'rotate': list('xyz')})
            skipped_rotate = [axis for axis in 'xyz' if axis not in axes.get('rotate', list('xyz'))]
            constraint_options = {'maintainOffset': True}
            if skipped_rotate:
                constraint_options['skipRotate'] = skipped_rotate
            constraint = cmds.parentConstraint(
                *ordered, driver, **constraint_options)[0]
            aliases = cmds.parentConstraint(constraint, query=True, weightAliasList=True) or []
            target_list = cmds.parentConstraint(constraint, query=True, targetList=True) or []
            if [leaf(node) for node in target_list] != [leaf(node) for node in ordered]:
                raise ValueError('FK/IK blend target order differs for {}'.format(leaf(driver)))
            for mode, target in zip(target_modes, ordered):
                if mode == 'IK':
                    source = switch + '.IK_FK_Switch'
                else:
                    key = item['name']
                    reverse = reverse_nodes.get(key)
                    if not reverse:
                        reverse = cmds.createNode('reverse', name=leaf(switch) + '_FK_weight_REV')
                        cmds.connectAttr(switch + '.IK_FK_Switch', reverse + '.inputX')
                        reverse_nodes[key] = reverse
                    source = reverse + '.outputX'
                target_index = next((i for i, node in enumerate(target_list)
                                     if leaf(node).lower() == leaf(target).lower()), None)
                if target_index is None or target_index >= len(aliases):
                    raise ValueError('Constraint target order could not be verified for {}: {}'.format(
                        constraint, target))
                cmds.connectAttr(source, constraint + '.' + aliases[target_index], force=True)
                actual_weight_source = cmds.connectionInfo(
                    constraint + '.' + aliases[target_index], sourceFromDestination=True)
                actual_parts = actual_weight_source.rsplit('.', 1) if actual_weight_source else []
                expected_parts = source.rsplit('.', 1)
                actual_node = ((cmds.ls(actual_parts[0], long=True) or [actual_parts[0]])[0]
                               if actual_parts else '')
                expected_node = (cmds.ls(expected_parts[0], long=True) or
                                 [expected_parts[0]])[0]
                if (not actual_parts or actual_node != expected_node or
                        actual_parts[1] != expected_parts[1]):
                    raise ValueError('FK/IK weight link failed for {} target {}'.format(
                        leaf(driver), leaf(target)))
            _verify_constraint_binding(constraint, 'parentConstraint', driver,
                                       ordered, axes)


def _connect_reference_ik_handlers(controls, created, system_root, skeleton_root):
    """Restore the IK handler and reverse-foot links represented in group2."""
    planned = {item['name']: item for item in controls}
    for side in ('L_', 'R_'):
        # A complete foot control set must not be reported as built if any
        # part of its reference reverse-foot graph is absent or ambiguous.
        if all(created.get(side + name) for name in ('ankle_IK', 'foot_roll_IK', 'ball_IK')):
            required = (side + 'root_rev_jnt', side + 'heel_rev_jnt',
                        side + 'ball_rev_jnt', side + 'toe_target_jnt',
                        side + 'Leg_Ball_SC_IKH', side + 'Leg_Toe_SC_IKH')
            missing = [name for name in required if not _resolve_descendant(system_root, name)]
            if missing:
                raise ValueError('Missing or ambiguous {} foot rig nodes under {}: {}'.format(
                    side, system_root, ', '.join(missing)))
        arm_wrist = created.get(side + 'wrist_IK')
        arm_pv = created.get(side + 'elbow_IK')
        if arm_wrist and arm_pv:
            arm_handle = _ensure_arm_rp_handle(system_root, side)
            arm_handle = cmds.parent(arm_handle, arm_wrist, absolute=True)[0]
            arm_handle = cmds.rename(arm_handle, side + 'Arm_RP_IK_handler')
            _ensure_pole_vector_constraint(
                arm_pv, arm_handle,
                side + 'Arm_RP_IK_handler_poleVectorConstraint1')

        for limb, control_name in (('Leg', side + 'foot_roll_IK'),):
            if control_name not in created:
                continue
            handle = _target_rp_handle(system_root, side, limb)
            existing = _constraints_on_target(handle, 'parentConstraint')
            for node in existing:
                cmds.delete(node)
            cmds.parentConstraint(created[control_name], handle, maintainOffset=True)

        ankle_control = created.get(side + 'ankle_IK')
        reverse_root = _resolve_descendant(system_root, side + 'root_rev_jnt')
        if ankle_control and reverse_root:
            for kind in ('pointConstraint', 'orientConstraint'):
                existing = _constraints_on_target(reverse_root, kind)
                for node in existing:
                    cmds.delete(node)
                if kind == 'pointConstraint':
                    cmds.pointConstraint(ankle_control, reverse_root, maintainOffset=True)
                else:
                    cmds.orientConstraint(ankle_control, reverse_root, maintainOffset=True,
                                          skip='x')

        heel = _resolve_descendant(system_root, side + 'heel_rev_jnt')
        if ankle_control and heel:
            _connect_reference_heel_roll(ankle_control, heel)

        ball_handler = _resolve_descendant(system_root, side + 'Leg_Ball_SC_IKH')
        ball_reverse = _resolve_descendant(system_root, side + 'ball_rev_jnt')
        if ball_handler and ball_reverse:
            for node in _constraints_on_target(ball_handler, 'parentConstraint'):
                cmds.delete(node)
            cmds.parentConstraint(ball_reverse, ball_handler, maintainOffset=True)

        toe_handler = _resolve_descendant(system_root, side + 'Leg_Toe_SC_IKH')
        toe_target = _resolve_descendant(system_root, side + 'toe_target_jnt')
        ball_group_item = planned.get(side + 'ball_IK')
        ball_group = (created.get(side + 'ball_IK') if ball_group_item else None)
        if toe_handler and toe_target and ball_group:
            for node in _constraints_on_target(toe_handler, 'parentConstraint'):
                cmds.delete(node)
            constraint = cmds.parentConstraint(toe_target, ball_group, toe_handler,
                                              maintainOffset=True)[0]
            aliases = cmds.parentConstraint(constraint, query=True,
                                            weightAliasList=True) or []
            if len(aliases) != 2:
                raise ValueError('Expected two targets on {} toe handler'.format(side))
            cmds.setAttr(constraint + '.' + aliases[0], 3.0)
            cmds.setAttr(constraint + '.' + aliases[1], 1.0)


def _connect_reference_heel_roll(ankle_control, heel):
    """Restore group2's ankle-to-heel driven key without replacing inputs."""
    driver, destination = ankle_control + '.rotateX', heel + '.rotateX'
    incoming = cmds.listConnections(destination, source=True, destination=False,
                                    plugs=True) or []
    if incoming:
        raise ValueError('Heel rotation already has an input: {} <- {}'.format(destination, incoming))
    for driver_value, value in ((-45.0, -45.0), (0.0, 0.0), (45.0, 0.0)):
        cmds.setDrivenKeyframe(destination, currentDriver=driver, driverValue=driver_value,
                               value=value, inTangentType='auto', outTangentType='auto',
                               insertBlend=False)
    curves = cmds.listConnections(destination, source=True, destination=False,
                                  type='animCurve', skipConversionNodes=True) or []
    if len(curves) != 1:
        raise ValueError('Expected one heel driven-key curve for {}'.format(destination))
    cmds.keyTangent(curves[0], edit=True, weightedTangents=False)


def _constraints_on_target(target, constraint_type):
    children = cmds.listRelatives(target, children=True, fullPath=True) or []
    connections = cmds.listConnections(target) or []
    candidates = list(dict.fromkeys(children + connections))
    found, seen = [], set()
    for node in candidates:
        if cmds.nodeType(node) != constraint_type or leaf(node).lower() in seen:
            continue
        seen.add(leaf(node).lower())
        found.append(node)
    return found


def _ensure_pole_vector_constraint(target, handle, name):
    """Keep the intended PV target on a handle and return Maya's actual node name."""
    existing = _constraints_on_target(handle, 'poleVectorConstraint')
    for constraint in existing:
        targets = cmds.poleVectorConstraint(constraint, query=True, targetList=True) or []
        if len(targets) == 1 and leaf(targets[0]).lower() == leaf(target).lower():
            return constraint
        cmds.delete(constraint)
    made = cmds.poleVectorConstraint(target, handle, name=name) or []
    if not made:
        raise RuntimeError('Maya did not return a poleVectorConstraint for ' + name)
    return made[0]


def _parent_constraint_unlocking_target(source, target, maintain_offset=True):
    """Constrain a reference group that has locked transform channels."""
    existing_by_type = {kind: _constraints_on_target(target, kind)
                        for kind in ('parentConstraint', 'pointConstraint',
                                     'orientConstraint')}
    existing = list(dict.fromkeys(node for nodes in existing_by_type.values()
                                  for node in nodes))
    matching_parent = None
    for constraint in existing_by_type['parentConstraint']:
        targets = cmds.parentConstraint(constraint, query=True, targetList=True) or []
        if len(targets) == 1 and leaf(targets[0]).lower() == leaf(source).lower():
            matching_parent = constraint
            break
    if matching_parent and len(existing) == 1:
        return matching_parent
    for constraint in existing:
        cmds.delete(constraint)

    plugs = [target + '.' + channel + axis
             for channel in ('translate', 'rotate') for axis in 'XYZ']
    locked = {plug: bool(cmds.getAttr(plug, lock=True)) for plug in plugs}
    for plug, was_locked in locked.items():
        if was_locked:
            incoming = cmds.connectionInfo(plug, sourceFromDestination=True)
            if incoming:
                source_node = incoming.split('.', 1)[0]
                if cmds.nodeType(source_node) not in (
                        'parentConstraint', 'pointConstraint', 'orientConstraint'):
                    raise ValueError('Cannot replace non-constraint input on locked group channel: ' + plug)
            cmds.setAttr(plug, lock=False)
    try:
        return cmds.parentConstraint(source, target, maintainOffset=maintain_offset)[0]
    finally:
        for plug, was_locked in locked.items():
            if was_locked:
                cmds.setAttr(plug, lock=True)


def connect_fk_ik_visibility(controls, switch_controls, placement_by_name, created,
                             system_root, controls_root, skeleton_root=None):
    """Connect matching controls, joints, and FK/IK meshes to each switch."""
    system_root = root_path(system_root)
    system_nodes = [system_root] + (cmds.listRelatives(system_root, allDescendents=True,
                                                        fullPath=True, type='transform') or [])
    controls_root = root_path(controls_root)
    control_nodes = [controls_root] + (cmds.listRelatives(controls_root, allDescendents=True,
                                                          fullPath=True, type='transform') or [])
    for item in controls:
        match = re.match(r'^([LR]_) (Arm|Leg)_IK_FK_switch$', item['name'], re.I | re.X)
        if not match:
            continue
        side, limb = match.groups()
        switch = switch_controls.get(item['name'])
        if not switch:
            raise ValueError('FK/IK switch controller was not built: ' + item['name'])
        if not cmds.attributeQuery('IK_FK_Switch', node=switch, exists=True):
            cmds.addAttr(switch, longName='IK_FK_Switch', attributeType='double', minValue=0,
                         maxValue=1, defaultValue=1, keyable=True)
        groups = {}
        for mode in ('FK', 'IK'):
            expected = (side + limb + '_' + mode + '_grp').lower()
            matches = [node for node in system_nodes if leaf(node).lower() == expected]
            if len(matches) > 1:
                raise ValueError('Multiple matching joint groups: ' + expected)
            if matches:
                groups[mode] = matches[0]
        if set(groups) != {'FK', 'IK'}:
            missing = sorted({'FK', 'IK'} - set(groups))
            raise ValueError('Missing matching {} joint group(s) for {}'.format(', '.join(missing), item['name']))
        control_groups = {}
        for mode in ('FK', 'IK'):
            expected = (side + limb + '_' + mode + '_controls_grp').lower()
            matches = [node for node in control_nodes if leaf(node).lower() == expected]
            if len(matches) > 1:
                raise ValueError('Multiple matching control groups: ' + expected)
            if matches:
                control_groups[mode] = matches
            else:
                # If no named mode group exists, drive the generated placements directly.
                placements = [placement_by_name[candidate['name']] for candidate in controls
                              if candidate['area'].lower() == (side + limb + '_' + mode).lower()
                              and candidate['name'] in placement_by_name]
                if not placements:
                    raise ValueError('No matching control group or placements for ' + expected)
                control_groups[mode] = placements
        mesh_groups = {'FK': [], 'IK': []}
        for mode in ('FK', 'IK'):
            # The standalone builder creates these polygon meshes from embedded bars.
            for node in control_nodes:
                name = leaf(node)
                if (name.lower().startswith(side.lower()) and limb.lower() in name.lower()
                        and named_fk_ik_mode(name, mode)
                        and (cmds.listRelatives(node, shapes=True, fullPath=True,
                                                noIntermediate=True, type='mesh') or [])):
                    mesh_groups[mode].append(node)
            mesh_groups[mode] = list(dict.fromkeys(mesh_groups[mode]))
        # Both mesh labels must remain visible and selectable in either mode.
        destinations = {
            mode: list(dict.fromkeys([groups[mode]] + control_groups[mode]))
            for mode in ('FK', 'IK')}
        for mode in ('FK', 'IK'):
            for node in destinations[mode]:
                driven = node + '.visibility'
                if cmds.connectionInfo(driven, sourceFromDestination=True):
                    raise ValueError('Visibility is already connected for ' + driven)
        reverse = cmds.createNode('reverse', name=leaf(switch) + '_FK_visibility_REV')
        cmds.connectAttr(switch + '.IK_FK_Switch', reverse + '.inputX')
        for node in destinations['FK']:
            cmds.connectAttr(reverse + '.outputX', node + '.visibility')
        for node in destinations['IK']:
            cmds.connectAttr(switch + '.IK_FK_Switch', node + '.visibility')
    if skeleton_root:
        _connect_driver_blends(controls, switch_controls, created, system_root, skeleton_root)








def seamless_pose_library_update(serialized, name, snapshot):
    """Return a JSON pose library with one named snapshot replaced."""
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


def seamless_pose_library_get(serialized, name):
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


def seamless_filter_pose(snapshot, control_ids):
    """Filter a pose by control UUID and reject empty or unrelated selections."""
    wanted = set(control_ids)
    if not wanted:
        raise ValueError('Select at least one control.')
    result = [entry for entry in snapshot if entry.get('uuid') in wanted]
    if not result:
        raise ValueError('The selected controls are not present in this pose.')
    return result


def seamless_limb_control_names(controls, side, limb):
    areas = {(side + limb + suffix).lower() for suffix in ('', '_FK', '_IK')}
    return [item['name'] for item in controls if item['area'].lower() in areas]


def seamless_placement_control_names(controls):
    return [item['name'] for item in controls
            if item['area'] == 'GLOBAL' and item['name'].lower() in ('m_root', 'm_motion')]


def seamless_capture_pose(nodes):
    """Capture keyable scalar values on explicitly supplied controls.

    This read-only primitive intentionally does not choose the set of controls,
    persist data, or create keys; those policies belong to its caller.
    UUIDs make the recorded controls identifiable after ordinary DAG renames.
    """
    result = []
    seen = set()
    for node in nodes:
        matches = cmds.ls(node, long=True, type='transform') or []
        if len(matches) != 1:
            raise ValueError('Expected one pose control for {!r}; found {}.'.format(node, len(matches)))
        path = matches[0]
        identifiers = cmds.ls(path, uuid=True) or []
        if len(identifiers) != 1:
            raise ValueError('Cannot identify pose control: ' + path)
        identifier = identifiers[0]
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


def seamless_prepare_pose_restore(snapshot):
    """Resolve and validate every saved channel before modifying any of them.

    Return (plug, value) pairs; the caller chooses transaction and key policy.
    Missing controls or unavailable channels are errors, not partial restores.
    """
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
            if not isinstance(attr, str) or not attr or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('Invalid saved pose channel or value.')
            plug = matches[0] + '.' + attr
            if plug in seen:
                raise ValueError('Duplicate saved pose channel: ' + plug)
            seen.add(plug)
            if not cmds.objExists(plug) or not cmds.getAttr(plug, settable=True):
                raise ValueError('Saved pose channel is missing or cannot be set: ' + plug)
            writes.append((plug, value))
    return writes


def seamless_apply_pose(snapshot, key=False):
    """Restore a preflighted snapshot as a single undoable operation."""
    writes = seamless_prepare_pose_restore(snapshot)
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


def seamless_control_target_matrix(control, driven, target):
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


def seamless_world_matrices_match(before, after, tolerance=1e-5):
    """Conservatively detect any world-matrix change after a pose operation."""
    if len(before) != 16 or len(after) != 16 or tolerance <= 0:
        raise ValueError('Expected two 4x4 matrices and a positive tolerance.')
    if not all(math.isfinite(float(v)) for v in list(before) + list(after)):
        raise ValueError('Matrix values must be finite.')
    return all(abs(a - b) <= tolerance for a, b in zip(before, after))


def seamless_switch_fk(switch_plug, bindings, observed_joints, key=False):
    """Match FK controls in parent-first order, then verify the driven pose.

    Each binding is (control, FK joint, driven joint). If any observed world
    matrix changes, the entire operation is undone and an error is raised.
    """
    if not bindings or not observed_joints:
        raise ValueError('FK matching requires controls and observed joints.')
    if abs(cmds.getAttr(switch_plug)) < 1e-8:
        return
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya undo before switching modes.')
    target = {joint: cmds.xform(joint, query=True, worldSpace=True, matrix=True)
              for joint in observed_joints}
    for _, _, driver in bindings:
        if driver not in target:
            target[driver] = cmds.xform(driver, query=True, worldSpace=True, matrix=True)
    cmds.undoInfo(openChunk=True, chunkName='Seamless FK Switch')
    changed = False
    try:
        for control, fk_joint, driver in bindings:
            control_world = cmds.xform(control, query=True, worldSpace=True, matrix=True)
            fk_world = cmds.xform(fk_joint, query=True, worldSpace=True, matrix=True)
            desired = seamless_control_target_matrix(control_world, fk_world, target[driver])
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
            actual = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
            if not seamless_world_matrices_match(target[joint], actual):
                raise ValueError('FK switch could not preserve pose at ' + joint)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if changed:
            cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)


def seamless_pole_vector_position(start, middle, end, current, distance=None):
    """Return a stable pole-vector position for a three-joint limb.

    Straight limbs have no unique bend direction: retain the current pole
    vector's direction instead of introducing an arbitrary bend or a flip.
    Raise before changing the rig if that direction is also undefined.
    """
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
        raise ValueError('Cannot match pole vector: limb joints are coincident.')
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


def seamless_switch_ik(switch_plug, bindings, observed_joints, pole=None, key=False, passes=3):
    """Fit IK control bindings to cached driven matrices and validate the pose.

    ``pole`` is (control, start, middle, end), with joint positions taken
    from the pre-switch pose. Multiple passes support interdependent controls;
    any remaining mismatch aborts and undoes the operation.
    """
    if not bindings or not observed_joints or not 1 <= passes <= 20:
        raise ValueError('IK matching requires controls, joints and valid pass count.')
    if abs(cmds.getAttr(switch_plug) - 1.0) < 1e-8:
        return
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya undo before switching modes.')
    target = {joint: cmds.xform(joint, query=True, worldSpace=True, matrix=True)
              for joint in observed_joints}
    for _, _, driver in bindings:
        if driver not in target:
            target[driver] = cmds.xform(driver, query=True, worldSpace=True, matrix=True)
    pole_position = None
    if pole:
        if len(pole) != 4:
            raise ValueError('Pole matching needs a control and three joints.')
        pv, start, middle, end = pole
        positions = [cmds.xform(node, query=True, worldSpace=True, translation=True)
                     for node in (start, middle, end, pv)]
        pole_position = seamless_pole_vector_position(*positions)
    cmds.undoInfo(openChunk=True, chunkName='Seamless IK Switch')
    changed = False
    try:
        if pole_position is not None:
            cmds.xform(pv, worldSpace=True, translation=pole_position)
            changed = True
        for _ in range(passes):
            for control, ik_joint, driver in bindings:
                control_world = cmds.xform(control, query=True, worldSpace=True, matrix=True)
                ik_world = cmds.xform(ik_joint, query=True, worldSpace=True, matrix=True)
                desired = seamless_control_target_matrix(control_world, ik_world, target[driver])
                cmds.xform(control, worldSpace=True, matrix=desired)
                changed = True
            # The leg PV placement can follow the ankle control. Reapply the
            # cached world position after each pass so it does not drift.
            if pole_position is not None:
                cmds.xform(pv, worldSpace=True, translation=pole_position)
        cmds.setAttr(switch_plug, 1.0)
        changed = True
        for joint in observed_joints:
            actual = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
            if not seamless_world_matrices_match(target[joint], actual):
                raise ValueError('IK switch could not preserve pose at ' + joint)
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


class SeamlessMeshClickDispatcher:
    """Dispatch registered mesh-transform selections during this Maya session.

    Registration and lifetime are controlled by the caller; no scene script
    nodes or automatic startup hooks are installed. The handler receives the
    registered action payload. UUID lookup avoids dependence on DAG names.
    """
    def __init__(self, handler):
        self.handler = handler
        self.actions = {}
        self.job = None
        self.busy = False
        self.previous_selection = []

    def register(self, mesh_transform, action):
        paths = cmds.ls(mesh_transform, long=True, type='transform') or []
        if len(paths) != 1:
            raise ValueError('Expected one mesh button transform: ' + mesh_transform)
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
            self.job = cmds.scriptJob(event=['SelectionChanged', self._selection_changed],
                                      killWithScene=True)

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
            # Deselect so a second click on the same button produces an event.
            cmds.select(node, deselect=True)
            self.handler(self.actions[identifiers[0]], list(self.previous_selection))
        finally:
            self.busy = False


def _seamless_uuid(node):
    matches = cmds.ls(node, uuid=True) or []
    if len(matches) != 1:
        raise ValueError('Cannot identify rig node: ' + str(node))
    return matches[0]


def _seamless_node(identifier):
    matches = cmds.ls(identifier, long=True) or []
    if len(matches) != 1:
        raise ValueError('Saved rig node is missing or ambiguous: ' + identifier)
    return matches[0]


def seamless_create_global_buttons(parent, size, position=(0.0, 0.0, 0.0)):
    """Create one global reset and bookmark label at a world-space position."""
    size = max(float(size), 0.001)
    result = {}
    for action, sign in (('RESET_ALL', -1), ('BOOKMARK', 1)):
        button = cmds.createNode('transform', name='M_Global_' + action + '_Mesh')
        button = full_transform_path(button)
        button_position = (position[0] + sign * size * 0.9, position[1], position[2])
        cmds.xform(button, worldSpace=True, translation=position)
        if parent:
            button = cmds.parent(button, parent, absolute=True)[0]
            button = full_transform_path(button)
        cmds.xform(button, worldSpace=True, translation=button_position)
        strokes = [(-0.22, 0, 1.0, 90), (0, 0.45, 0.44, 0),
                   (0, 0, 0.44, 0), (0.22, 0.23, 0.44, 90)]
        if action == 'BOOKMARK':
            strokes += [(0, -0.45, 0.44, 0), (0.22, -0.23, 0.44, 90)]
        else:
            strokes += [(0.10, -0.23, 0.55, -55)]
        for x, y, length, angle in strokes:
            bar = cmds.polyCube(width=length * size, height=size * 0.14, depth=size * 0.14,
                                constructionHistory=False, name='seamlessGlobalStroke#')[0]
            bar = cmds.parent(bar, button, relative=True)[0]
            cmds.setAttr(bar + '.translate', x * size, y * size, 0, type='double3')
            cmds.setAttr(bar + '.rotateZ', angle)
            cmds.makeIdentity(bar, apply=True, translate=True, rotate=True, scale=True, normal=True)
            for shape in cmds.listRelatives(bar, shapes=True, fullPath=True, type='mesh') or []:
                shape = cmds.parent(shape, button, shape=True, relative=True)[0]
                cmds.setAttr(shape + '.overrideEnabled', 1)
                cmds.setAttr(shape + '.overrideColor', 17)
            cmds.delete(bar)
        result[action] = button
    return result


def _seamless_read_attribute(node, name, legacy):
    """Return (plug, value) for a saved attribute, preferring the current name."""
    failure = None
    for attr in (name, legacy):
        plug = node + '.' + attr
        try:
            return plug, cmds.getAttr(plug)
        except Exception as exc:
            failure = exc
    raise ValueError('Missing saved attribute on {}: {} ({})'.format(node, name, failure))


def _seamless_rig_roots():
    """Return every node that stores rig metadata, current name first."""
    roots = []
    for pattern in ('*.seamlessRig', '*.mcaSeamlessRig'):
        for plug in cmds.ls(pattern, long=True, recursive=True) or []:
            root = plug.rsplit('.', 1)[0]
            if root not in roots:
                roots.append(root)
    return roots


def _seamless_migrate_rig_attributes(root):
    """Move saved metadata to the current attribute names; best effort."""
    try:
        for name, legacy in (('seamlessRig', 'mcaSeamlessRig'),
                             ('seamlessPoses', 'mcaSeamlessPoses')):
            plug, value = _seamless_read_attribute(root, name, legacy)
            if plug.endswith('.' + name):
                continue
            if not cmds.attributeQuery(name, node=root, exists=True):
                cmds.addAttr(root, longName=name, dataType='string')
            cmds.setAttr(root + '.' + name, value, type='string')
            cmds.deleteAttr(plug)
    except Exception:
        # Reading the legacy names still works, so a failed move is not fatal.
        pass


def seamless_initialize_rig(root, controls, system_root, size=1.0):
    """Store rig bindings and the initial pose in the controls hierarchy."""
    planned = {item['name']: item for item in controls}

    def control(name):
        item = planned[name]
        default = name + ('_CTL' if item['area'] == 'GLOBAL' else '_ctl')
        result = _resolve_descendant(root, item.get('ctrl_name', default))
        if not result:
            raise ValueError('Missing generated control: ' + name)
        return result

    def system(ref):
        result = _resolve_descendant(system_root, ref)
        if not result:
            raise ValueError('Missing generated limb joint: ' + str(ref))
        return result

    control_nodes = {name: control(name) for name in planned}
    limbs = []
    for item in controls:
        if item['style'] != 'switch':
            continue
        match = re.match(r'^([LR]_)(Arm|Leg)_IK_FK_switch$', item['name'])
        if not match:
            raise ValueError('Unknown switch: ' + item['name'])
        side, limb = match.groups()
        roles = ('sholder', 'elbow', 'wrist') if limb == 'Arm' else ('hip', 'knee', 'ankle')
        fk = []
        drivers = []
        for role in roles:
            name = side + role + '_FK'
            entry = planned[name]
            driver = entry['node']
            drivers.append(driver)
            fk.append([_seamless_uuid(control_nodes[name]),
                       _seamless_uuid(system(entry['system_fk_joint'])), _seamless_uuid(driver)])
        end_role = 'wrist' if limb == 'Arm' else 'ankle'
        end_name = side + end_role + '_IK'
        end_joint = system(planned[end_name]['system_ik_joint'])
        ik = [[_seamless_uuid(control_nodes[end_name]), _seamless_uuid(end_joint),
               _seamless_uuid(drivers[-1])]]
        if limb == 'Leg':
            roll_name = side + 'foot_roll_IK'
            ball_name = side + 'ball_IK'
            if roll_name in control_nodes:
                ik.append([_seamless_uuid(control_nodes[roll_name]), _seamless_uuid(end_joint),
                           _seamless_uuid(drivers[-1])])
            if ball_name in control_nodes:
                ball_item = planned[ball_name]
                ik.append([_seamless_uuid(control_nodes[ball_name]),
                           _seamless_uuid(system(ball_item['system_ik_joint'])),
                           _seamless_uuid(ball_item['node'])])
        pv_name = side + ('elbow_IK' if limb == 'Arm' else 'Leg_PV')
        observed = list(dict.fromkeys(link['driver'] for link in item['joint_blend_links']))
        buttons = {}
        for mode in ('FK', 'IK', 'RESTORE'):
            mesh_name = (side + 'arm_' + mode + '_Mesh' if limb == 'Arm' else
                         side + '_' + mode + '_LEG_Mesh')
            node = _resolve_descendant(root, mesh_name)
            if not node:
                raise ValueError('Missing mesh button: ' + mesh_name)
            buttons[mode] = _seamless_uuid(node)
        limbs.append({'name': item['name'], 'switch': _seamless_uuid(control_nodes[item['name']]),
                      'fk': fk, 'ik': ik, 'observe': [_seamless_uuid(j) for j in observed],
                      'controls': [_seamless_uuid(control_nodes[name])
                                   for name in seamless_limb_control_names(controls, side, limb)],
                      'pole': [_seamless_uuid(control_nodes[pv_name])] +
                              [_seamless_uuid(j) for j in drivers], 'buttons': buttons})
    head_items = [item for item in controls if item['name'].lower() == 'm_neck_fk']
    if head_items:
        head = control_nodes[head_items[0]['name']]
        bounds = cmds.exactWorldBoundingBox(head)
        button_position = ((bounds[0] + bounds[3]) * 0.5, bounds[4] + max(size, (bounds[4] - bounds[1]) * 0.12),
                          (bounds[2] + bounds[5]) * 0.5)
    else:
        button_position = cmds.xform(control_nodes.get('M_cog', root), query=True,
                                     worldSpace=True, translation=True)
    global_buttons = seamless_create_global_buttons(root, size, button_position)
    metadata = {'version': 2, 'controls': [_seamless_uuid(n) for n in control_nodes.values()],
                'global_controls': [_seamless_uuid(control_nodes[name])
                                    for name in seamless_placement_control_names(controls)],
                'global_buttons': {action: _seamless_uuid(node) for action, node in global_buttons.items()},
                'limbs': limbs}
    for attr in ('seamlessRig', 'seamlessPoses', 'mcaSeamlessRig', 'mcaSeamlessPoses'):
        if cmds.attributeQuery(attr, node=root, exists=True):
            raise ValueError('Unexpected pre-existing attribute on controls root: ' + attr)
    for attr in ('seamlessRig', 'seamlessPoses'):
        cmds.addAttr(root, longName=attr, dataType='string')
    cmds.setAttr(root + '.seamlessRig', json.dumps(metadata), type='string')
    snapshot = seamless_capture_pose(list(control_nodes.values()))
    cmds.setAttr(root + '.seamlessPoses',
                 seamless_pose_library_update('', 'original', snapshot), type='string')
    root_control = control_nodes.get('M_root')
    if root_control:
        # Embedding must never stop a build; the dialog button reports errors.
        try:
            seamless_embed_runtime([root_control])
        except Exception as exc:
            cmds.warning('Seamless FK/IK buttons were not embedded: {}'.format(exc))


def seamless_upgrade_v1(root, old_metadata):
    """Upgrade an old rig's buttons without changing its saved pose library."""
    metadata = json.loads(json.dumps(old_metadata))
    if metadata.get('version') != 1:
        raise ValueError('Expected version 1 rig metadata.')
    controls = metadata['controls']
    paths = {identifier: _seamless_node(identifier) for identifier in controls}
    names = {leaf(node).lower(): identifier for identifier, node in paths.items()}
    global_names = ('m_root_ctl', 'm_motion_ctl', 'm_cog_ctl')
    global_ids = [names[name] for name in global_names if name in names]
    if len(global_ids) != len(global_names):
        raise ValueError('Cannot identify all global controls on this older rig; rebuild it.')
    new_head = next((identifier for identifier in controls
                     if leaf(paths[identifier]).lower() == 'm_neck_fk_ctl'), None)
    old_buttons = []
    for limb in metadata['limbs']:
        match = re.match(r'^([LR]_)(Arm|Leg)_IK_FK_switch$', limb['name'])
        if not match:
            raise ValueError('Cannot identify limb on older rig: ' + limb['name'])
        side, part = match.groups()
        ids = [binding[0] for binding in limb['fk'] + limb['ik']]
        ids.extend((limb['pole'][0], limb['switch']))
        if part == 'Leg':
            hip_id = names.get((side + 'hip_IK_ctl').lower())
            if hip_id:
                ids.append(hip_id)
        if any(identifier not in paths for identifier in ids):
            raise ValueError('An older rig is missing a limb control; rebuild it.')
        limb['controls'] = list(dict.fromkeys(ids))
        old_button_id = limb['buttons'].pop('BOOKMARK', None)
        if old_button_id:
            old_button = _seamless_node(old_button_id)
            plug = old_button + '.visibility'
            if not cmds.getAttr(plug, settable=True):
                raise ValueError('Cannot hide old bookmark button: ' + old_button)
            old_buttons.append(plug)
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya undo before upgrading old buttons.')
    cmds.undoInfo(openChunk=True, chunkName='Upgrade Seamless FKIK Buttons')
    changed = False
    try:
        button_parent = cmds.createNode('transform', name='seamlessGlobalButtons#', parent=root)
        changed = True
        head_position = cmds.exactWorldBoundingBox(paths[new_head]) if new_head else None
        if head_position:
            bounds = head_position
            button_position = ((bounds[0] + bounds[3]) * 0.5,
                               bounds[4] + max(1.0, (bounds[4] - bounds[1]) * 0.12),
                               (bounds[2] + bounds[5]) * 0.5)
        else:
            button_position = cmds.xform(root, query=True, worldSpace=True, translation=True)
        new_buttons = seamless_create_global_buttons(button_parent, 1.0, button_position)
        for plug in old_buttons:
            cmds.setAttr(plug, 0)
        metadata.update(version=2, global_controls=global_ids[:2],
                        global_buttons={action: _seamless_uuid(node)
                                        for action, node in new_buttons.items()})
        plug, _ = _seamless_read_attribute(root, 'seamlessRig', 'mcaSeamlessRig')
        cmds.setAttr(plug, json.dumps(metadata), type='string')
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if changed:
            cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)
    return metadata


def seamless_activate():
    """Rebind scene mesh buttons for this Maya session; safe to call again."""
    previous = (getattr(cmds, '_seamless_dispatcher', None) or
                getattr(cmds, '_mca_seamless_dispatcher', None))
    if previous:
        previous.stop()
    dispatcher = SeamlessMeshClickDispatcher(seamless_execute_action)
    for root in _seamless_rig_roots():
        _, raw = _seamless_read_attribute(root, 'seamlessRig', 'mcaSeamlessRig')
        metadata = json.loads(raw)
        if metadata.get('version') == 1:
            metadata = seamless_upgrade_v1(root, metadata)
        if metadata.get('version') != 2:
            raise ValueError('Unsupported seamless rig version: ' + root)
        _seamless_migrate_rig_attributes(root)
        _seamless_reposition_global_buttons(root, metadata)
        root_id = _seamless_uuid(root)
        for index, limb in enumerate(metadata['limbs']):
            for action, button_id in limb['buttons'].items():
                dispatcher.register(_seamless_node(button_id), (root_id, index, action))
        for action, button_id in metadata['global_buttons'].items():
            dispatcher.register(_seamless_node(button_id), (root_id, None, action))
    dispatcher.start()
    cmds._seamless_dispatcher = dispatcher
    return dispatcher


def _seamless_reposition_global_buttons(root, metadata):
    """Move saved global R/B meshes above the head each time buttons activate."""
    identifiers = metadata.get('global_buttons', {})
    buttons = {action: _seamless_node(identifier)
               for action, identifier in identifiers.items()
               if action in ('RESET_ALL', 'BOOKMARK')}
    if set(buttons) != {'RESET_ALL', 'BOOKMARK'}:
        raise ValueError('Global reset/bookmark mesh buttons are missing under ' + root)
    head = None
    for identifier in metadata.get('controls', []):
        try:
            candidate = _seamless_node(identifier)
        except ValueError:
            continue
        if leaf(candidate).lower() == 'm_neck_fk_ctl':
            head = candidate
            break
    if head:
        bounds = cmds.exactWorldBoundingBox(head)
        position = ((bounds[0] + bounds[3]) * 0.5,
                    bounds[4] + max(1.0, (bounds[4] - bounds[1]) * 0.12),
                    (bounds[2] + bounds[5]) * 0.5)
    else:
        root_bounds = cmds.exactWorldBoundingBox(root)
        position = ((root_bounds[0] + root_bounds[3]) * 0.5,
                    root_bounds[4] + max(1.0, (root_bounds[4] - root_bounds[1]) * 0.08),
                    (root_bounds[2] + root_bounds[5]) * 0.5)
    spacing = max(1.8, 2.5 * (bounds[3] - bounds[0])) if head else max(1.8, 0.2 * (root_bounds[3] - root_bounds[0]))
    destinations = {'RESET_ALL': (position[0] - spacing * 0.5, position[1], position[2]),
                    'BOOKMARK': (position[0] + spacing * 0.5, position[1], position[2])}
    for action, button in buttons.items():
        cmds.xform(button, worldSpace=True, translation=destinations[action])


def seamless_execute_action(payload, selected_before_click=None):
    """Execute an action selected from a viewport mesh."""
    try:
        root_id, limb_index, action = payload
        root = _seamless_node(root_id)
        _, raw = _seamless_read_attribute(root, 'seamlessRig', 'mcaSeamlessRig')
        metadata = json.loads(raw)
        key = bool(getattr(cmds, '_seamless_key', getattr(cmds, '_mca_seamless_key', False)))
        if action in ('FK', 'IK', 'RESTORE'):
            if limb_index is None:
                raise ValueError('A limb button must identify its limb.')
            limb = metadata['limbs'][limb_index]
        if action in ('FK', 'IK'):
            switch = _seamless_node(limb['switch']) + '.IK_FK_Switch'
            bindings = [tuple(_seamless_node(identifier) for identifier in entry)
                        for entry in limb[action.lower()]]
            observed = [_seamless_node(identifier) for identifier in limb['observe']]
            if action == 'FK':
                seamless_switch_fk(switch, bindings, observed, key=key)
            else:
                pole = tuple(_seamless_node(identifier) for identifier in limb['pole'])
                seamless_switch_ik(switch, bindings, observed, pole=pole, key=key)
            return
        plug, library = _seamless_read_attribute(root, 'seamlessPoses', 'mcaSeamlessPoses')
        library = library or '{}'
        if action == 'RESTORE':
            pose = seamless_pose_library_get(library, 'original')
            seamless_apply_pose(seamless_filter_pose(pose, limb['controls']), key=key)
            return
        if action == 'RESET_ALL':
            choice, accepted = QtWidgets.QInputDialog.getItem(
                None, 'Reset character', 'Scope',
                ['Body only (keep global placement)', 'All controls (including global placement)'], 0, False)
            if not accepted:
                return
            pose = seamless_pose_library_get(library, 'original')
            if choice == 'Body only (keep global placement)':
                keep = set(metadata['global_controls'])
                pose = seamless_filter_pose(pose, [node for node in metadata['controls'] if node not in keep])
            seamless_apply_pose(pose, key=key)
            return
        if action != 'BOOKMARK':
            raise ValueError('Unknown mesh button action: ' + action)
        choice, accepted = QtWidgets.QInputDialog.getItem(
            None, 'Pose bookmark', 'Action',
            ['Save all controls', 'Save selected controls', 'Load bookmark',
             'Save current pose as original'], 0, False)
        if not accepted:
            return
        if choice == 'Save current pose as original':
            name = 'original'
        elif choice in ('Save all controls', 'Save selected controls'):
            name, accepted = QtWidgets.QInputDialog.getText(None, 'Save bookmark', 'Pose name')
            if not accepted:
                return
            name = name.strip()
            if name == 'original':
                raise ValueError('Use the original pose command for that name.')
        else:
            names = sorted(name for name in json.loads(library) if name != 'original')
            if not names:
                raise ValueError('No pose bookmarks have been saved.')
            name, accepted = QtWidgets.QInputDialog.getItem(
                None, 'Load bookmark', 'Pose name', names, 0, False)
            if accepted:
                pose = seamless_pose_library_get(library, name)
                scope, accepted = QtWidgets.QInputDialog.getItem(
                    None, 'Load bookmark', 'Apply to',
                    ['Saved controls', 'Selected controls only'], 0, False)
                if not accepted:
                    return
                if scope == 'Selected controls only':
                    selected_ids = [_seamless_uuid(node) for node in (selected_before_click or [])]
                    pose = seamless_filter_pose(pose, selected_ids)
                seamless_apply_pose(pose, key=key)
            return
        ids = metadata['controls']
        if choice == 'Save selected controls':
            selection = {_seamless_uuid(node) for node in (selected_before_click or [])}
            ids = [identifier for identifier in ids if identifier in selection]
            if not ids:
                raise ValueError('Select one or more controls on this character before clicking B.')
        nodes = [_seamless_node(identifier) for identifier in ids]
        snapshot = seamless_capture_pose(nodes)
        cmds.setAttr(plug, seamless_pose_library_update(library, name, snapshot), type='string')
    except Exception as exc:
        QtWidgets.QMessageBox.warning(None, 'Seamless FK/IK', str(exc))


SEAMLESS_RUNTIME_ATTRIBUTE = 'seamlessRuntime'
SEAMLESS_RUNTIME_FLAG = 'seamlessAutoRun'
SEAMLESS_RUNTIME_SCRIPT_NODE = 'seamlessRuntimeScript'
SEAMLESS_LEGACY_ATTRIBUTE = 'mcaSeamlessRuntime'
SEAMLESS_LEGACY_FLAG = 'mcaSeamlessAutoRun'
SEAMLESS_LEGACY_SCRIPT_NODE = 'mcaSeamlessRuntimeScript'
SEAMLESS_RUNTIME_NAMES = (
    'leaf', '_seamless_uuid', '_seamless_node',
    'seamless_pose_library_update', 'seamless_pose_library_get', 'seamless_filter_pose',
    'seamless_capture_pose', 'seamless_prepare_pose_restore', 'seamless_apply_pose',
    'seamless_control_target_matrix', 'seamless_world_matrices_match',
    'seamless_switch_fk', 'seamless_pole_vector_position', 'seamless_switch_ik',
    'SeamlessMeshClickDispatcher', 'seamless_execute_action', 'seamless_scene_activate',
    '_seamless_read_attribute', '_seamless_rig_roots',
)
SEAMLESS_RUNTIME_HEADER = '''"""Stored seamless FK/IK button runtime. Generated; do not edit by hand."""
import json
import math
import maya.cmds as cmds
from PySide6 import QtWidgets
'''
SEAMLESS_RUNTIME_BOOTSTRAP = '''import maya.cmds as cmds
try:
    for plug in cmds.ls('*.seamlessRuntime', long=True, recursive=True) or []:
        node = plug.rsplit('.', 1)[0]
        if (cmds.attributeQuery('seamlessAutoRun', node=node, exists=True) and
                not cmds.getAttr(node + '.seamlessAutoRun')):
            continue
        code = cmds.getAttr(plug) or ''
        if not code.strip():
            continue
        namespace = {'__name__': 'seamlessRuntime'}
        exec(compile(code, node + '.seamlessRuntime', 'exec'), namespace)
        namespace['seamless_scene_activate']()
        break
except Exception as exc:
    cmds.warning('Seamless FK/IK buttons were not activated: {}'.format(exc))
'''


def _seamless_root_controls():
    """Return every M_root_CTL that belongs to a saved seamless rig."""
    result = []
    for root in _seamless_rig_roots():
        try:
            _, raw = _seamless_read_attribute(root, 'seamlessRig', 'mcaSeamlessRig')
            metadata = json.loads(raw or '{}')
        except (TypeError, ValueError):
            continue
        for identifier in metadata.get('controls', []):
            try:
                node = _seamless_node(identifier)
            except ValueError:
                continue
            if leaf(node).lower() == 'm_root_ctl' and node not in result:
                result.append(node)
    return result


def seamless_scene_activate():
    """Rebind saved mesh buttons using only code stored inside the scene."""
    previous = (getattr(cmds, '_seamless_dispatcher', None) or
                getattr(cmds, '_mca_seamless_dispatcher', None))
    if previous:
        try:
            previous.stop()
        except Exception:
            pass
    dispatcher = SeamlessMeshClickDispatcher(seamless_execute_action)
    for root in _seamless_rig_roots():
        _, raw = _seamless_read_attribute(root, 'seamlessRig', 'mcaSeamlessRig')
        metadata = json.loads(raw)
        if metadata.get('version') != 2:
            # Version 1 rigs are upgraded by the tool, never at file load.
            continue
        root_id = _seamless_uuid(root)
        for index, limb in enumerate(metadata['limbs']):
            for action, button_id in limb['buttons'].items():
                dispatcher.register(_seamless_node(button_id), (root_id, index, action))
        for action, button_id in metadata['global_buttons'].items():
            dispatcher.register(_seamless_node(button_id), (root_id, None, action))
    dispatcher.start()
    cmds._seamless_dispatcher = dispatcher
    return dispatcher


def _seamless_source_path(path=None):
    """Return a readable path of this script, even when run without __file__.

    The host editor execs the file contents under a placeholder filename, so
    neither ``__file__`` nor the compiled filename is a real path. The script folders on
    ``sys.path`` are searched for this file as well, and a copy that defines the
    whole runtime is preferred over any other readable copy.
    """
    candidates = [path, globals().get('__file__')]
    try:
        candidates.append(seamless_runtime_source.__code__.co_filename)
    except AttributeError:
        pass
    module = sys.modules.get(__name__)
    if module is not None:
        candidates.append(getattr(module, '__file__', None))
    for entry in sys.path:
        if not entry:
            continue
        candidates.append(os.path.join(entry, 'seamless_fkik_builder.py'))
        candidates.append(os.path.join(entry, 'controller', 'seamless_fkik_builder.py'))
    readable = []
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and candidate not in readable:
            readable.append(candidate)
    for candidate in readable:
        try:
            with open(candidate, 'r', encoding='utf-8-sig') as handle:
                names = {node.name for node in ast.parse(handle.read()).body
                         if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
        except (OSError, SyntaxError):
            continue
        if set(SEAMLESS_RUNTIME_NAMES) <= names:
            return candidate
    if readable:
        return readable[0]
    raise ValueError(
        'Cannot read this script file to build the stored runtime. Tried: {}'.format(
            ', '.join(str(item) for item in candidates if item) or 'no path'))


def seamless_runtime_source(path=None):
    """Return self-contained button runtime code cut from this script file."""
    with open(_seamless_source_path(path), 'r', encoding='utf-8-sig') as handle:
        text = handle.read()
    lines = text.splitlines()
    tree = ast.parse(text)
    segments, found = [], set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in SEAMLESS_RUNTIME_NAMES:
            segments.append('\n'.join(lines[node.lineno - 1:node.end_lineno]))
            found.add(node.name)
    missing = [name for name in SEAMLESS_RUNTIME_NAMES if name not in found]
    if missing:
        raise ValueError('Runtime source is missing: ' + ', '.join(missing))
    return SEAMLESS_RUNTIME_HEADER + '\n\n' + '\n\n\n'.join(segments) + '\n'


def seamless_embed_runtime(root_controls=None):
    """Store the button runtime on M_root_CTL and run it when the file opens.

    The code lives in a string attribute, which the Channel Box cannot show, so
    a companion boolean ``seamlessAutoRun`` is added to the Channel Box and
    switches the automatic activation on or off. Attributes and script nodes
    written under the earlier prefixed names are removed.
    """
    targets = list(root_controls) if root_controls else _seamless_root_controls()
    if not targets:
        raise ValueError('No M_root_CTL with saved seamless rig data was found in this scene.')
    source = seamless_runtime_source()
    for node in targets:
        if not cmds.attributeQuery(SEAMLESS_RUNTIME_ATTRIBUTE, node=node, exists=True):
            cmds.addAttr(node, longName=SEAMLESS_RUNTIME_ATTRIBUTE, dataType='string')
        cmds.setAttr(node + '.' + SEAMLESS_RUNTIME_ATTRIBUTE, source, type='string')
        if not cmds.attributeQuery(SEAMLESS_RUNTIME_FLAG, node=node, exists=True):
            cmds.addAttr(node, longName=SEAMLESS_RUNTIME_FLAG, attributeType='bool', keyable=False)
        cmds.setAttr(node + '.' + SEAMLESS_RUNTIME_FLAG, 1)
        # addAttr has no channelBox flag; setAttr shows the attribute in the Channel Box.
        cmds.setAttr(node + '.' + SEAMLESS_RUNTIME_FLAG, channelBox=True)
        for legacy in (SEAMLESS_LEGACY_ATTRIBUTE, SEAMLESS_LEGACY_FLAG):
            if cmds.attributeQuery(legacy, node=node, exists=True):
                cmds.deleteAttr(node + '.' + legacy)
    legacy_nodes = cmds.ls(SEAMLESS_LEGACY_SCRIPT_NODE, type='script') or []
    if legacy_nodes:
        cmds.delete(legacy_nodes)
    nodes = cmds.ls(SEAMLESS_RUNTIME_SCRIPT_NODE, type='script') or []
    if len(nodes) > 1:
        raise ValueError('Multiple runtime script nodes exist: ' + ', '.join(nodes))
    script_node = nodes[0] if nodes else cmds.createNode('script', name=SEAMLESS_RUNTIME_SCRIPT_NODE)
    cmds.setAttr(script_node + '.sourceType', 1)
    cmds.setAttr(script_node + '.scriptType', 2)
    cmds.setAttr(script_node + '.before', SEAMLESS_RUNTIME_BOOTSTRAP, type='string')
    cmds.setAttr(script_node + '.after', '', type='string')
    return targets, script_node


def seamless_activate_from_scene():
    """Execute the runtime stored on M_root_CTL and activate the buttons."""
    for plug in cmds.ls('*.' + SEAMLESS_RUNTIME_ATTRIBUTE, long=True, recursive=True) or []:
        node = plug.rsplit('.', 1)[0]
        code = cmds.getAttr(plug) or ''
        if not code.strip():
            continue
        namespace = {'__name__': 'seamlessRuntime'}
        exec(compile(code, node + '.' + SEAMLESS_RUNTIME_ATTRIBUTE, 'exec'), namespace)
        return namespace['seamless_scene_activate']()
    raise ValueError('No stored seamless runtime was found on M_root_CTL.')


class Dialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('mcaStandaloneControlsBuilderDialog')
        self.setWindowTitle('Standalone Controls Builder - Embedded Shapes and PV Hierarchy')
        self.resize(820, 550)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.fields = {}
        for key, title in (('skeleton', 'Skeleton group'), ('system', 'Target system group')):
            row = QtWidgets.QHBoxLayout()
            field = QtWidgets.QLineEdit()
            field.setReadOnly(True)
            self.fields[key] = field
            button = QtWidgets.QPushButton('Load selected')
            button.clicked.connect(lambda checked=False, k=key: self.load(k))
            row.addWidget(field)
            row.addWidget(button)
            form.addRow(title, row)
        self.prefix = QtWidgets.QLineEdit()
        self.prefix.setPlaceholderText('Optional; blank creates CONTROLS_GRP')
        self.suffix = QtWidgets.QLineEdit('_drv_jnt')
        self.size = QtWidgets.QDoubleSpinBox()
        self.size.setRange(0.001, 100000)
        self.size.setValue(1.0)
        self.switch_distance = QtWidgets.QDoubleSpinBox()
        self.switch_distance.setRange(0.01, 10)
        self.switch_distance.setSingleStep(0.05)
        self.switch_distance.setValue(0.35)
        self.right_flip_axis = QtWidgets.QComboBox()
        self.right_flip_axis.addItems(['Select axis', 'X', 'Y', 'Z'])
        form.addRow('Top group prefix', self.prefix)
        form.addRow('Skeleton suffix', self.suffix)
        form.addRow('Control curve size', self.size)
        form.addRow('Switch distance / limb length', self.switch_distance)
        form.addRow('Right placement local 180° axis', self.right_flip_axis)
        self.key_changes = QtWidgets.QCheckBox('Key changed controls and switch')
        self.key_changes.setChecked(bool(getattr(cmds, '_seamless_key',
                                                   getattr(cmds, '_mca_seamless_key', False))))
        self.key_changes.toggled.connect(lambda enabled: setattr(cmds, '_seamless_key', enabled))
        form.addRow('Animation', self.key_changes)
        layout.addWidget(QtWidgets.QLabel(
            'Standalone builder: controller hierarchy and procedural curve shapes are defined in this script. '
            'The controls group is created beside the selected skeleton and system groups. '
            'Twist and roll joint systems are excluded. Limb R restores that limb. '
            'The R and B beside COG reset the character and manage bookmarks. '
            'Activate buttons rebinds this session. Embed auto-activation stores the '
            'button runtime on M_root_CTL and adds seamlessAutoRun to its Channel Box.'))
        self.output = QtWidgets.QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        for title, callback in (('Preview', self.preview), ('Build controls', self.create),
                                ('Activate buttons', self.activate_buttons),
                                ('Embed auto-activation', self.embed_runtime),
                                ('Close', self.close)):
            button = QtWidgets.QPushButton(title)
            button.clicked.connect(callback)
            row.addWidget(button)
        for role, path in default_group_paths().items():
            self.fields[role].setText(path)
        self.load_pair()
    def activate_buttons(self):
        try:
            seamless_activate()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Activate buttons', str(exc))

    def embed_runtime(self):
        try:
            targets, script_node = seamless_embed_runtime()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Embed auto-activation', str(exc))
            return
        QtWidgets.QMessageBox.information(
            self, 'Embed auto-activation',
            'Stored the button runtime on {} and updated {}.'.format(', '.join(targets), script_node))

    def load_pair(self):
        selection = cmds.ls(selection=True, long=True, type='transform') or []
        if len(selection) == 2:
            skeleton = [n for n in selection if 'skeleton' in leaf(n).lower()]
            system = [n for n in selection if 'system' in leaf(n).lower()]
            if len(skeleton) == len(system) == 1 and skeleton[0] != system[0]:
                self.fields['skeleton'].setText(skeleton[0])
                self.fields['system'].setText(system[0])

    def load(self, key):
        selection = cmds.ls(selection=True, long=True, type='transform') or []
        if len(selection) != 1:
            QtWidgets.QMessageBox.warning(self, 'Selection', 'Select exactly one transform group.')
            return
        self.fields[key].setText(selection[0])
    def get_plan(self):
        top, controls, pivots = plan(self.fields['skeleton'].text(), self.fields['system'].text(),
                                    self.suffix.text().strip(), self.prefix.text().strip(), 0.5,
                                    self.switch_distance.value())
        set_switch_relationships(controls)
        return top, controls, pivots

    def preview(self):
        try:
            top, controls, pivots = self.get_plan()
            rows = [top, '{} controls'.format(len(controls)),
                    'Controls parent: ' + controls_parent(self.fields['skeleton'].text(), self.fields['system'].text()),
                    'PV controllers: ' + ', '.join(item['name'] for item in controls if 'pv_matrix' in item),
                    'Embedded hierarchy templates: arm FK/IK, leg FK/IK, body, fingers and global controls',
                    'No reference controller group will be read.']
            rows.extend('{} / {} -> {}{}'.format(
                item['area'], item['name'], item['parent'] or 'area root',
                ' [embedded PV curve]' if 'pv_matrix' in item else ' [embedded {} curve]'.format(item['style']))
                for item in controls)
            self.output.setPlainText('\n'.join(rows))
        except Exception as exc:
            self.output.clear()
            QtWidgets.QMessageBox.warning(self, 'Preview', str(exc))

    def create(self):
        try:
            top, controls, _ = self.get_plan()
            result = build(top, controls, self.size.value(), self.fields['system'].text(),
                           self.fields['skeleton'].text(), self.right_flip_axis.currentText())
            seamless_activate()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Build stopped', str(exc))
            return
        pv_names = [item['name'] for item in controls if 'pv_matrix' in item]
        message = 'Created {} standalone controls under {}.\n'.format(len(controls), result)
        message += 'Arm PV control names are elbow_IK_ctl: ' + ', '.join(
            name + '_ctl' for name in pv_names if 'Arm' not in name and 'Leg' not in name)
        message += '\nLeg PV hierarchy includes placement > ankle reference > offset > ctl.\nUndo: Ctrl+Z.'
        QtWidgets.QMessageBox.information(self, 'Complete', message)


_dialog = None


def show():
    global _dialog
    if _dialog is not None:
        _dialog.close()
        _dialog.deleteLater()
    ptr = OpenMayaUI.MQtUtil.mainWindow()
    parent = wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None
    if parent:
        for old in parent.findChildren(QtWidgets.QDialog):
            if (old.objectName() in ('mcaBuildControlsSceneReferenceDialog', 'mcaStandaloneControlsBuilderDialog') or
                    old.windowTitle().startswith(('Build Controls from Scene Reference', 'Standalone Controls Builder'))):
                old.close()
                old.deleteLater()
    _dialog = Dialog(parent)
    _dialog.show()
    return _dialog


if __name__ == '__main__':
    show()
