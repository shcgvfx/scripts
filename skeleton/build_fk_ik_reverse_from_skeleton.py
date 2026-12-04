"""Build FK, IK and reverse-foot joint hierarchies from one skeleton root.

Run in Maya 2027. Select a skeleton root containing ankle, ball and toe
joints, then run this file. The Build button is the only scene mutation.
"""
import re
import math
import maya.cmds as cmds
from maya import OpenMayaUI
from PySide6 import QtWidgets
from shiboken6 import wrapInstance

CHARACTER_ROOT = '|CHARACTER_RIG_GRP'
DEFAULT_SKELETON_GROUP = CHARACTER_ROOT + '|SKELETON_GRP'


def default_skeleton_root():
    """Find the working skeleton root without selecting a reference rig."""
    preferred = DEFAULT_SKELETON_GROUP + '|root_drv_jnt'
    matches = cmds.ls(preferred, long=True, type='joint') or []
    if len(matches) == 1:
        return matches[0]
    if not cmds.objExists(DEFAULT_SKELETON_GROUP):
        return ''
    children = cmds.listRelatives(DEFAULT_SKELETON_GROUP, children=True,
                                  fullPath=True, type='joint') or []
    return children[0] if len(children) == 1 else ''


def joint_hierarchy(root):
    roots = cmds.ls(root, long=True, type='joint') or []
    if len(roots) != 1:
        raise ValueError('Select exactly one skeleton root joint.')
    root = roots[0]
    descendants = cmds.listRelatives(root, allDescendents=True, fullPath=True) or []
    nodes = [root] + [node for node in descendants if cmds.nodeType(node) in ('joint', 'transform')]
    return sorted(nodes, key=lambda n: (n.count('|'), n))


def short(node):
    return node.rsplit('|', 1)[-1].rsplit(':', 1)[-1]


def base_name(node, suffix):
    name = short(node)
    return name[:-len(suffix)] if suffix and name.lower().endswith(suffix.lower()) else name


def locate_feet(nodes, suffix):
    joints = [n for n in nodes if cmds.nodeType(n) == 'joint']
    ankles = [n for n in joints if re.search(r'(?:^|_)ankle$', base_name(n, suffix), re.I)]
    if not ankles:
        raise ValueError('No ankle joint found. Check the selected skeleton and suffix.')
    feet = []
    for ankle in ankles:
        side = re.sub(r'ankle$', '', base_name(ankle, suffix), flags=re.I)
        foot = {'ankle': ankle}
        for role in ('ball', 'toe'):
            expected = (side + role).lower()
            found = [n for n in joints if base_name(n, suffix).lower() == expected and n.startswith(ankle + '|')]
            if len(found) != 1:
                raise ValueError('{}: expected one {} joint below ankle; found {}.'.format(ankle, role, len(found)))
            foot[role] = found[0]
        if not foot['toe'].startswith(foot['ball'] + '|'):
            raise ValueError('Expected ankle > ball > toe hierarchy: ' + ankle)
        feet.append((side, foot))
    return feet


def copy_name(node, kind, suffix, prefix):
    ending = '_jnt' if cmds.nodeType(node) == 'joint' else '_grp'
    return prefix + base_name(node, suffix) + '_' + kind + ending


def limb_chains(nodes, suffix):
    joints = [n for n in nodes if cmds.nodeType(n) == 'joint']
    by_name = {}
    for node in joints:
        by_name.setdefault(base_name(node, suffix).lower(), []).append(node)
    chains = []
    for side in ('L_', 'R_'):
        for limb, roles in (('Leg', ('hip', 'knee', 'ankle', 'ball', 'toe')),
                            ('Arm', ('scapula', 'shoulder', 'elbow', 'wrist'))):
            selected = []
            for role in roles:
                matches = by_name.get((side + role).lower(), [])
                if len(matches) > 1:
                    raise ValueError('Ambiguous skeleton joint: ' + side + role)
                if not matches:
                    break
                selected.append(matches[0])
            if not selected:
                continue
            if len(selected) != len(roles):
                raise ValueError('Incomplete {} {} chain; missing {}.'.format(side, limb, roles[len(selected)]))
            for parent, child in zip(selected, selected[1:]):
                if not child.startswith(parent + '|'):
                    raise ValueError('Unexpected {} hierarchy at {}'.format(limb, child))
            for kind in ('FK', 'IK'):
                chain = selected[:3] if limb == 'Leg' and kind == 'FK' else selected
                chains.append((side, limb, kind, chain))
    if not chains:
        raise ValueError('No recognized arm or leg chains under the selected skeleton root.')
    return chains


def foot_layout(ankle, ball, toe, right_side=False):
    # Ground is world Y. A straight line from ankle through toe establishes
    # heel and bank centres; bank pivots are on opposite sides of that line.
    forward = (toe[0] - ankle[0], 0.0, toe[2] - ankle[2])
    length = math.hypot(forward[0], forward[2])
    if length < 1e-6:
        raise ValueError('Ankle and toe are coincident in the XZ plane; foot direction cannot be determined.')
    dx, dz = forward[0] / length, forward[2] / length
    px, pz = dz, -dx
    ground = toe[1]
    centre = (ankle[0] + dx * length * 0.45, ground, ankle[2] + dz * length * 0.45)
    heel = (ankle[0] - dx * length * 0.3, ground, ankle[2] - dz * length * 0.3)
    bank_a = (centre[0] + px * length * 0.2, ground, centre[2] + pz * length * 0.2)
    bank_b = (centre[0] - px * length * 0.2, ground, centre[2] - pz * length * 0.2)
    if right_side:
        bank_a, bank_b = bank_b, bank_a
    return {'root': ankle, 'ankle_bend': ankle, 'EBank': bank_a, 'CBank': bank_b,
            'heel': heel, 'ball': ball, 'ankle': ankle, 'ball_toe_band': ball, 'toe_target': toe}


REVERSE = [('root', None), ('ankle_bend', 'root'), ('EBank', 'ankle_bend'),
           ('CBank', 'EBank'), ('heel', 'CBank'), ('ball', 'heel'),
           ('ankle', 'ball'), ('ball_toe_band', 'heel'), ('toe_target', 'ball_toe_band')]


def make_plan(root, suffix, prefix):
    if prefix and (re.search(r'[^A-Za-z0-9_]', prefix) or not re.match(r'^[A-Za-z_]', prefix)):
        raise ValueError('Prefix must use letters, numbers or underscores and start with a letter or underscore.')
    nodes = joint_hierarchy(root)
    chains = limb_chains(nodes, suffix)
    has_leg = any(limb == 'Leg' for _, limb, _, _ in chains)
    feet = locate_feet(nodes, suffix) if has_leg else []
    layouts = []
    for side, foot in feet:
        positions = {role: cmds.xform(node, query=True, worldSpace=True, translation=True) for role, node in foot.items()}
        layout = foot_layout(positions['ankle'], positions['ball'], positions['toe'],
                             right_side=side.lower().startswith('r_'))
        layouts.append((side, foot, layout))
    groups = {'system': prefix + 'SYSTEM_GRP'}
    for _, limb, _, _ in chains:
        groups[limb] = limb.upper() + '_GRP'
    groups.update({side + limb + kind: side + limb + '_' + kind + '_grp'
                   for side, limb, kind, _ in chains})
    for side, _, _ in layouts:
        groups['reverse_' + side] = side + 'reverse_grp'
    names = [groups[k] for k in groups]
    for side, limb, kind, _ in chains:
        if limb == 'Leg' and kind == 'IK':
            names.extend([side + 'Leg_IK_Handler_grp', side + 'Leg_RP_Leg_IKH',
                          side + 'Leg_Ball_SC_IKH', side + 'Leg_Toe_SC_IKH'])
        elif limb == 'Arm' and kind == 'IK':
            names.extend([side + 'Arm_IK_Handler_grp', side + 'Arm_RP_IKH'])
    for _, _, kind, chain in chains:
        names.extend(copy_name(n, kind, suffix, '') for n in chain)
    for side, _, _ in layouts:
        for role, _ in REVERSE:
            names.append(side + role + ('_jnt' if role == 'toe_target' else '_rev_jnt'))
    if len(names) != len(set(names)):
        raise ValueError('Generated names are duplicated; check the source names and suffix.')
    if cmds.objExists(CHARACTER_ROOT) and cmds.nodeType(CHARACTER_ROOT) != 'transform':
        raise ValueError('Character root exists but is not a transform: ' + CHARACTER_ROOT)
    if cmds.objExists(CHARACTER_ROOT + '|' + groups['system']):
        raise ValueError('System group already exists: ' + CHARACTER_ROOT + '|' + groups['system'])
    return chains, layouts, groups


def create(plan, suffix, prefix):
    chains, layouts, groups = plan
    matrices = {node: cmds.xform(node, query=True, worldSpace=True, matrix=True)
                for _, _, _, chain in chains for node in chain}
    built_joint_frames = {}
    reverse_matrices = {}
    for side, foot, layout in layouts:
        # Reverse-foot joints share the matching skeleton joint's neutral world
        # orientation. Intermediate pivots use the nearest anatomical frame;
        # their individual translate values still define their pivot positions.
        source_for_role = {
            'root': foot['ankle'], 'ankle_bend': foot['ankle'],
            'EBank': foot['ankle'], 'CBank': foot['ankle'],
            'heel': foot['ankle'], 'ankle': foot['ankle'],
            'ball': foot['ball'], 'ball_toe_band': foot['ball'],
            'toe_target': foot['toe'],
        }
        for role, source in source_for_role.items():
            matrix = list(cmds.xform(source, query=True, worldSpace=True, matrix=True))
            matrix[12:15] = layout[role]
            reverse_matrices[(side, role)] = matrix
    cmds.undoInfo(openChunk=True, chunkName='Build FK IK Reverse Joint Hierarchies')
    try:
        if not cmds.objExists(CHARACTER_ROOT):
            cmds.createNode('transform', name='CHARACTER_RIG_GRP')
        if cmds.nodeType(CHARACTER_ROOT) != 'transform':
            raise ValueError('Character root is not a transform: ' + CHARACTER_ROOT)
        system = CHARACTER_ROOT + '|' + groups['system']
        if cmds.objExists(system):
            raise ValueError('System group already exists: ' + system)
        cmds.createNode('transform', name=groups['system'], parent=CHARACTER_ROOT)
        limb_groups = {}
        for limb in ('Leg', 'Arm'):
            if limb in groups:
                cmds.createNode('transform', name=groups[limb], parent=system)
                limb_groups[limb] = system + '|' + groups[limb]
        for side, limb, kind, chain in chains:
            group_name = groups[side + limb + kind]
            cmds.createNode('transform', name=group_name, parent=limb_groups[limb])
            group = limb_groups[limb] + '|' + group_name
            copies = {}
            previous = None
            for node in chain:
                name = copy_name(node, kind, suffix, '')
                copy = cmds.duplicate(node, parentOnly=True, inputConnections=False, name='rigBuildTemp#')[0]
                copy = cmds.parent(copy, previous or group, absolute=True)[0]
                copy = cmds.rename(copy, name)
                copy = (previous or group) + '|' + name
                cmds.xform(copy, worldSpace=True, matrix=matrices[node])
                actual_matrix = cmds.xform(copy, query=True, worldSpace=True, matrix=True)
                if any(abs(a - b) > 1e-5 * max(1.0, abs(a), abs(b))
                       for a, b in zip(matrices[node], actual_matrix)):
                    raise ValueError('FK/IK joint frame alignment failed: {} <- {}'.format(
                        copy, node))
                built_joint_frames[copy] = (node, list(matrices[node]))
                copies[node] = copy
                previous = copy
            if kind == 'IK':
                handler_name = side + limb + '_IK_Handler_grp'
                cmds.createNode('transform', name=handler_name, parent=group)
                handler_group = group + '|' + handler_name
                if limb == 'Leg':
                    specs = ((0, 2, 'ikRPsolver', side + 'Leg_RP_Leg_IKH'),
                             (2, 3, 'ikSCsolver', side + 'Leg_Ball_SC_IKH'),
                             (3, 4, 'ikSCsolver', side + 'Leg_Toe_SC_IKH'))
                else:
                    specs = ((1, 3, 'ikRPsolver', side + 'Arm_RP_IKH'),)
                for start, end, solver, handle_name in specs:
                    handle = cmds.ikHandle(startJoint=copies[chain[start]], endEffector=copies[chain[end]],
                                           solver=solver, name='rigBuildIKHandle#')[0]
                    handle = cmds.parent(handle, handler_group, absolute=True)[0]
                    cmds.rename(handle, handle_name)
        for side, _, layout in layouts:
            group_name = groups['reverse_' + side]
            cmds.createNode('transform', name=group_name, parent=limb_groups['Leg'])
            group = limb_groups['Leg'] + '|' + group_name
            created = {}
            for role, parent in REVERSE:
                name = side + role + ('_jnt' if role == 'toe_target' else '_rev_jnt')
                parent_path = created.get(parent, group)
                cmds.createNode('joint', name=name, parent=parent_path)
                node = parent_path + '|' + name
                desired_matrix = reverse_matrices[(side, role)]
                cmds.xform(node, worldSpace=True, matrix=desired_matrix)
                # Keep the reverse joints' animator-facing rotate channels at
                # zero while storing the matching frame in jointOrient.
                local_rotate = cmds.getAttr(node + '.rotate')[0]
                cmds.setAttr(node + '.jointOrient', *local_rotate, type='double3')
                cmds.setAttr(node + '.rotate', 0.0, 0.0, 0.0, type='double3')
                actual_matrix = cmds.xform(node, query=True, worldSpace=True, matrix=True)
                if any(abs(a - b) > 1e-5 * max(1.0, abs(a), abs(b))
                       for a, b in zip(desired_matrix, actual_matrix)):
                    raise ValueError('Reverse joint frame alignment failed: ' + node)
                created[role] = node
        # IK handle creation and later hierarchy operations can affect joint
        # frames. Recheck every FK/IK copy after the complete build, not only
        # immediately after each duplicate was parented.
        for copy, (source, expected_matrix) in built_joint_frames.items():
            if not cmds.objExists(copy):
                raise ValueError('Built system joint disappeared: ' + copy)
            actual_matrix = cmds.xform(copy, query=True, worldSpace=True, matrix=True)
            if any(abs(a - b) > 1e-5 * max(1.0, abs(a), abs(b))
                   for a, b in zip(expected_matrix, actual_matrix)):
                raise ValueError('Final FK/IK joint frame alignment failed: {} <- {}'.format(
                    copy, source))
    finally:
        cmds.undoInfo(closeChunk=True)
    return groups


class Dialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Build FK IK and Reverse Foot')
        self.resize(820, 500)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        self.root = QtWidgets.QLineEdit()
        self.root.setReadOnly(True)
        button = QtWidgets.QPushButton('Load selected skeleton root')
        button.clicked.connect(self.load)
        row.addWidget(self.root)
        row.addWidget(button)
        form.addRow('Skeleton root', row)
        self.prefix = QtWidgets.QLineEdit()
        self.prefix.setPlaceholderText('Optional; blank creates SYSTEM_GRP')
        self.suffix = QtWidgets.QLineEdit('_drv_jnt')
        form.addRow('System group prefix', self.prefix)
        form.addRow('Skeleton suffix', self.suffix)
        layout.addWidget(QtWidgets.QLabel('Builds arm and leg chains only. Y is up; bank and heel positions are estimates.'))
        self.preview = QtWidgets.QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        for label, callback in (('Preview', self.show_preview), ('Build', self.build), ('Close', self.close)):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.load(silent=True)
        if not self.root.text():
            self.root.setText(default_skeleton_root())

    def load(self, silent=False):
        selection = cmds.ls(selection=True, long=True, type='joint') or []
        if len(selection) != 1:
            if not silent:
                QtWidgets.QMessageBox.warning(self, 'Selection', 'Select one skeleton root joint.')
            return
        self.root.setText(selection[0])

    def parameters(self):
        prefix = self.prefix.text().strip().rstrip('_')
        return self.root.text(), self.suffix.text().strip(), prefix + '_' if prefix else ''

    def show_preview(self):
        try:
            root, suffix, prefix = self.parameters()
            chains, layouts, groups = make_plan(root, suffix, prefix)
            lines = ['System path: ' + CHARACTER_ROOT + '|' + groups['system'],
                     'Groups: ' + ', '.join(groups.values()), 'Joint chains:']
            for side, limb, kind, chain in chains:
                lines.append('  {} {} {}: {}'.format(side, limb, kind, ' -> '.join(short(n) for n in chain)))
                if limb == 'Leg' and kind == 'IK':
                    lines.append('    IK handles: hip -> ankle (RP), ankle -> ball (SC), ball -> toe (SC)')
                elif limb == 'Arm' and kind == 'IK':
                    lines.append('    IK handle: shoulder -> wrist (RP)')
            for side, foot, layout in layouts:
                lines.append('Foot {} references:'.format(side))
                lines.extend('  {}: {}'.format(role, node) for role, node in foot.items())
                lines.append('Reverse joints and initial world positions:')
                for role, parent in REVERSE:
                    lines.append('  {}{} {}: ({:.3f}, {:.3f}, {:.3f})'.format(
                        '  ' if parent else '', role, '<- ' + parent if parent else '(root)', *layout[role]))
            self.preview.setPlainText('\n'.join(lines))
        except Exception as exc:
            self.preview.clear()
            QtWidgets.QMessageBox.warning(self, 'Preview', str(exc))

    def build(self):
        try:
            root, suffix, prefix = self.parameters()
            result = create(make_plan(root, suffix, prefix), suffix, prefix)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Build stopped',
                '{}\nIf nodes were created, use Undo to remove them.'.format(exc))
            return
        QtWidgets.QMessageBox.information(self, 'Build complete', '\n'.join(result.values()))


_dialog = None


def show():
    global _dialog
    if _dialog is not None:
        _dialog.close()
        _dialog.deleteLater()
    ptr = OpenMayaUI.MQtUtil.mainWindow()
    _dialog = Dialog(wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None)
    _dialog.show()
    return _dialog


if __name__ == '__main__':
    show()
