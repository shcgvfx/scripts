"""Maya dashboard for skeleton/system/control transform alignment.

Scanning is read-only. Optional viewport lights are temporary polygon meshes;
they are removed on close and immediately before a scene save. Run in Maya 2027.
"""
import math
import re

from maya import cmds
from maya import OpenMayaUI
import maya.api.OpenMaya as om
from PySide6 import QtCore, QtGui, QtWidgets
from shiboken6 import wrapInstance


WINDOW_OBJECT = 'mcaRigTransformAlignmentDashboard'
TRANSLATE_TOLERANCE = 0.001
ROTATE_TOLERANCE_DEGREES = 0.01
MARKER_GROUP = 'MCA_RigTransformAlignmentMarkers_GRP'
MARKER_OWNER = 'RigTransformAlignmentDashboard'
_MARKER_TO_ROW = {}

STATUS_STYLE = {
    'OK': ('●', '#238b57'),
    'DIFF': ('■', '#d64545'),
    'MISSING': ('▲', '#d99316'),
    'INFO': ('▲', '#d99316'),
}


def _leaf(node):
    return node.rsplit('|', 1)[-1].rsplit(':', 1)[-1]


def _canonical(value):
    value = _leaf(value).lower()
    value = value.replace('sholder', 'shoulder')
    value = value.replace('spine_mid_', 'spine_middle_')
    return value


def _resolve_group(value):
    matches = cmds.ls(value, long=True, type='transform') or []
    if len(matches) == 1:
        return matches[0]
    short = _leaf(value).lower()
    matches = [node for node in (cmds.ls(type='transform', long=True) or [])
               if _leaf(node).lower() == short]
    if len(matches) != 1:
        raise RuntimeError('Expected one {} transform; found {}.'.format(value, len(matches)))
    return matches[0]


def _descendants(root, node_type=None):
    nodes = cmds.listRelatives(root, allDescendents=True, fullPath=True,
                               type=node_type) or []
    return [root] + nodes


def _joint_key(node, group_kind):
    name = _leaf(node)
    suffixes = (('_drv_jnt',) if group_kind == 'skeleton' else
                ('_FK_jnt', '_IK_jnt', '_rev_jnt'))
    for suffix in suffixes:
        if name.lower().endswith(suffix.lower()):
            return _canonical(name[:-len(suffix)])
    return None


def _system_mode_key(node):
    """Keep FK/IK in the key when pairing a joint with its control placement."""
    name = _leaf(node)
    for suffix in ('_FK_jnt', '_IK_jnt', '_rev_jnt'):
        if name.lower().endswith(suffix.lower()):
            return _canonical(name[:-len('_jnt')])
    return None


def _key_aliases(key):
    """Names used by exceptional placement/offset nodes in this rig."""
    original = _leaf(key)
    aliases = [original]
    if original.lower().endswith('_ankle_ik'):
        aliases.append(original[:-3])
    if original.lower().endswith('_ball_ik'):
        aliases.append(original + '_ctl')
    if original.lower().endswith('_spine_middle_fk'):
        aliases.append(original.replace('_spine_middle_', '_spine_mid_'))
    return list(dict.fromkeys(_canonical(item) for item in aliases))


def _placement_index(controls_root):
    transforms = _descendants(controls_root, 'transform')
    placements = {}
    for node in transforms:
        name = _canonical(node)
        if name.endswith('_placement') or name.endswith('_placement_grp'):
            placements.setdefault(name.rsplit('_placement', 1)[0], []).append(node)
    return placements, transforms


def _find_placement(placements, key):
    for alias in _key_aliases(key):
        matches = placements.get(alias, [])
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            return None
    return None


def _find_offset(placement, transforms):
    prefix = placement + '|'
    candidates = [node for node in transforms if node.startswith(prefix)
                  and _leaf(node).lower().endswith('_offset')]
    if not candidates:
        return None
    candidates.sort(key=lambda node: node.count('|'))
    depth = candidates[0].count('|')
    nearest = [node for node in candidates if node.count('|') == depth]
    return nearest[0] if len(nearest) == 1 else None


def _triple(node, attribute):
    value = cmds.getAttr(node + '.' + attribute)
    if isinstance(value, (tuple, list)) and len(value) == 1 and isinstance(value[0], (tuple, list)):
        value = value[0]
    return tuple(float(component) for component in value[:3])


def _world_position(node):
    return tuple(float(value) for value in
                 cmds.xform(node, query=True, worldSpace=True, translation=True))


def _world_quaternion(node):
    matrix = om.MMatrix(cmds.xform(node, query=True, worldSpace=True, matrix=True))
    return om.MTransformationMatrix(matrix).rotation(asQuaternion=True)


def _orientation_delta_degrees(first, second):
    delta = first.inverse() * second
    w = max(-1.0, min(1.0, abs(float(delta.w))))
    return math.degrees(2.0 * math.acos(w))


def _distance(first, second):
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(first, second)))


def _fmt(values, digits=5):
    return '[' + ', '.join('{:.{}f}'.format(value, digits) for value in values) + ']'


def _alignment_result(source, target, expected_rotation, translate_tolerance,
                      rotate_tolerance):
    source_position = _world_position(source)
    target_position = _world_position(target)
    translation_delta = _distance(source_position, target_position)
    rotation_delta = _orientation_delta_degrees(
        _world_quaternion(source), _world_quaternion(target))
    rotation_error = abs(rotation_delta - expected_rotation)
    status = ('OK' if translation_delta <= translate_tolerance and
              rotation_error <= rotate_tolerance else 'DIFF')
    return {
        'status': status,
        'translation_delta': translation_delta,
        'rotation_delta': rotation_delta,
        'rotation_error': rotation_error,
        'source_position': source_position,
        'target_position': target_position,
        'source_translate': _triple(source, 'translate'),
        'source_rotate': _triple(source, 'rotate'),
        'target_translate': _triple(target, 'translate'),
        'target_rotate': _triple(target, 'rotate'),
    }


def _zero_transform_result(node, translate_tolerance, rotate_tolerance):
    translate = _triple(node, 'translate')
    rotate = _triple(node, 'rotate')
    translate_error = max(abs(value) for value in translate)
    rotate_error = max(abs(value) for value in rotate)
    status = ('OK' if translate_error <= translate_tolerance and
              rotate_error <= rotate_tolerance else 'DIFF')
    return {
        'status': status,
        'translate': translate,
        'rotate': rotate,
        'translate_error': translate_error,
        'rotate_error': rotate_error,
    }


class RigTransformAlignmentDashboard(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(WINDOW_OBJECT)
        self.setWindowTitle('Rig Transform Alignment Dashboard')
        self.resize(1120, 720)
        self._rows = []
        self._before_save_callback = None
        self._marker_shaders = {}
        self._marker_material_nodes = []
        self._build_ui()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.groups = {}
        defaults = (
            ('Skeleton', '|CHARACTER_RIG_GRP|SKELETON_GRP'),
            ('System', '|CHARACTER_RIG_GRP|SYSTEM_GRP'),
            ('Controls', '|CHARACTER_RIG_GRP|CONTROLS_GRP'),
        )
        for label, default in defaults:
            edit = QtWidgets.QLineEdit(default)
            self.groups[label] = edit
            form.addRow(label + ' group', edit)

        options = QtWidgets.QHBoxLayout()
        self.translate_tolerance = QtWidgets.QDoubleSpinBox()
        self.translate_tolerance.setDecimals(6)
        self.translate_tolerance.setRange(0.000001, 100.0)
        self.translate_tolerance.setValue(TRANSLATE_TOLERANCE)
        self.rotate_tolerance = QtWidgets.QDoubleSpinBox()
        self.rotate_tolerance.setDecimals(4)
        self.rotate_tolerance.setRange(0.0001, 180.0)
        self.rotate_tolerance.setValue(ROTATE_TOLERANCE_DEGREES)
        options.addWidget(QtWidgets.QLabel('Position tolerance'))
        options.addWidget(self.translate_tolerance)
        options.addWidget(QtWidgets.QLabel('Rotation tolerance (deg)'))
        options.addWidget(self.rotate_tolerance)
        self.refresh_button = QtWidgets.QPushButton('Scan scene')
        self.refresh_button.clicked.connect(self.scan_scene)
        options.addWidget(self.refresh_button)
        self.show_pass_markers = QtWidgets.QCheckBox('Show passing lights')
        options.addWidget(self.show_pass_markers)
        self.show_markers_button = QtWidgets.QPushButton('Show viewport lights')
        self.show_markers_button.clicked.connect(self.show_viewport_markers)
        options.addWidget(self.show_markers_button)
        self.clear_markers_button = QtWidgets.QPushButton('Remove lights')
        self.clear_markers_button.clicked.connect(self.remove_viewport_markers)
        options.addWidget(self.clear_markers_button)
        options.addStretch(1)
        layout.addLayout(options)

        self.summary = QtWidgets.QLabel('Scan to compare the three rig groups.')
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ['Lamp', 'Check', 'Skeleton / System / Control node', 'Result', 'Δ Position', 'Δ Rotation'])
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._show_selected_detail)
        self.table.cellClicked.connect(self._show_row_detail)
        layout.addWidget(self.table, 1)

        self.details = QtWidgets.QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText('Click a warning light or row to inspect transform details.')
        self.details.setMinimumHeight(160)
        layout.addWidget(self.details)

        preview_header = QtWidgets.QHBoxLayout()
        preview_header.addWidget(QtWidgets.QLabel('Mismatch / warning prompt preview'))
        preview_header.addStretch(1)
        self.copy_preview_button = QtWidgets.QPushButton('Copy prompt text')
        self.copy_preview_button.clicked.connect(self.copy_mismatch_preview)
        preview_header.addWidget(self.copy_preview_button)
        layout.addLayout(preview_header)
        self.preview = QtWidgets.QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText('Scan the scene to list every mismatch and warning here.')
        self.preview.setMaximumHeight(210)
        layout.addWidget(self.preview)

        self.legend = QtWidgets.QLabel(
            '<span style="color:#238b57">● PASS</span> &nbsp; '
            '<span style="color:#d99316">▲ WARNING</span> &nbsp; '
            '<span style="color:#d64545">■ BAD / MISMATCH</span> &nbsp; '
            'Joint-to-joint: 0° expected; right joint-to-control placement: 180° expected; '
            'offset local translate/rotate: 0 expected.')
        self.legend.setWordWrap(True)
        layout.addWidget(self.legend)
        self.marker_note = QtWidgets.QLabel(
            'Viewport lights use temporary meshes and display materials. They are removed when '
            'this dialog closes or before a scene save.')
        self.marker_note.setStyleSheet('color:#a87818')
        self.marker_note.setWordWrap(True)
        layout.addWidget(self.marker_note)

    def _append(self, check, label, status, result=None, detail='', anchor=None):
        result = result or {}
        row = self.table.rowCount()
        self.table.insertRow(row)
        glyph, color = STATUS_STYLE.get(status, STATUS_STYLE['INFO'])
        lamp = QtWidgets.QTableWidgetItem(glyph)
        lamp.setForeground(QtGui.QBrush(QtGui.QColor(color)))
        lamp.setFont(QtGui.QFont('Segoe UI Symbol', 15, QtGui.QFont.Bold))
        lamp.setTextAlignment(QtCore.Qt.AlignCenter)
        self.table.setItem(row, 0, lamp)
        self.table.setItem(row, 1, QtWidgets.QTableWidgetItem(check))
        self.table.setItem(row, 2, QtWidgets.QTableWidgetItem(label))
        self.table.setItem(row, 3, QtWidgets.QTableWidgetItem(status))
        delta_t = result.get('translation_delta')
        delta_r = result.get('rotation_delta')
        self.table.setItem(row, 4, QtWidgets.QTableWidgetItem(
            '{:.6f}'.format(delta_t) if delta_t is not None else '—'))
        self.table.setItem(row, 5, QtWidgets.QTableWidgetItem(
            '{:.4f}°'.format(delta_r) if delta_r is not None else '—'))
        self.table.item(row, 3).setForeground(QtGui.QBrush(QtGui.QColor(color)))
        self._rows.append({'status': status, 'check': check, 'label': label,
                           'detail': detail, 'result': result, 'anchor': anchor})

    def _pair_detail(self, title, source, target, expected_rotation, result):
        return '\n'.join((
            title,
            'Expected world orientation difference: {:.1f} degrees'.format(expected_rotation),
            'Actual world position difference: {:.8f}'.format(result['translation_delta']),
            'Actual world orientation difference: {:.6f} degrees'.format(result['rotation_delta']),
            'Rotation error from expected: {:.6f} degrees'.format(result['rotation_error']),
            '',
            'Source: ' + source,
            '  local translate: ' + _fmt(result['source_translate']),
            '  local rotate:    ' + _fmt(result['source_rotate']),
            '  world position:  ' + _fmt(result['source_position']),
            'Target: ' + target,
            '  local translate: ' + _fmt(result['target_translate']),
            '  local rotate:    ' + _fmt(result['target_rotate']),
            '  world position:  ' + _fmt(result['target_position']),
        ))

    def _show_selected_detail(self):
        row = self.table.currentRow()
        self._show_row_detail(row, 0) if row >= 0 else None

    def _show_row_detail(self, row, _column):
        if 0 <= row < len(self._rows):
            self.details.setPlainText(self._rows[row]['detail'])

    def scan_scene(self):
        had_markers = self._has_marker_group()
        if had_markers:
            self.remove_viewport_markers(silent=True)
        self.table.setRowCount(0)
        self._rows = []
        try:
            skeleton_root = _resolve_group(self.groups['Skeleton'].text().strip())
            system_root = _resolve_group(self.groups['System'].text().strip())
            controls_root = _resolve_group(self.groups['Controls'].text().strip())
            self._scan(skeleton_root, system_root, controls_root)
        except Exception as exc:
            self.summary.setText('Scan could not complete: ' + str(exc))
            self.details.setPlainText(str(exc))
            self._update_mismatch_preview(scan_error=str(exc))
            return

        counts = {key: sum(1 for row in self._rows if row['status'] == key)
                  for key in STATUS_STYLE}
        warning_count = counts['MISSING'] + counts['INFO']
        self.summary.setText(
            'Checks: {}   PASS: {}   WARNING: {}   BAD: {}'.format(
                len(self._rows), counts['OK'], warning_count, counts['DIFF']))
        self.copy_preview_button.setText('Copy prompt text')
        self._update_mismatch_preview()
        if self.table.rowCount():
            self.table.selectRow(0)
        if had_markers:
            self.show_viewport_markers()

    def _update_mismatch_preview(self, scan_error=None):
        lines = [
            'RIG TRANSFORM ALIGNMENT — MISMATCH / WARNING REPORT',
            'Skeleton: ' + self.groups['Skeleton'].text().strip(),
            'System:   ' + self.groups['System'].text().strip(),
            'Controls: ' + self.groups['Controls'].text().strip(),
            'Tolerance: position {:.6f}, rotation {:.4f} degrees'.format(
                self.translate_tolerance.value(), self.rotate_tolerance.value()),
        ]
        if scan_error:
            lines.extend(('', 'SCAN ERROR: ' + scan_error))
        selected = [row for row in self._rows if row['status'] != 'OK']
        lines.append('Issue count: {}'.format(len(selected)))
        if not selected and not scan_error:
            lines.extend(('', 'No mismatches or warnings were found.'))
        for number, row in enumerate(selected, 1):
            lines.extend((
                '',
                '{:03d}. [{}] {} — {}'.format(
                    number, row['status'], row['check'], row['label']),
                row['detail'] or '(No additional details.)',
            ))
        self.preview.setPlainText('\n'.join(lines))

    def copy_mismatch_preview(self):
        QtWidgets.QApplication.clipboard().setText(self.preview.toPlainText())
        self.copy_preview_button.setText('Copied to clipboard')

    def _scan(self, skeleton_root, system_root, controls_root):
        translate_tolerance = self.translate_tolerance.value()
        rotate_tolerance = self.rotate_tolerance.value()
        skeleton_nodes = _descendants(skeleton_root, 'joint')
        system_nodes = _descendants(system_root, 'joint')
        system_by_key = {}
        skeleton_by_key = {}
        for node in skeleton_nodes:
            key = _joint_key(node, 'skeleton')
            if key:
                skeleton_by_key.setdefault(key, []).append(node)
        for node in system_nodes:
            key = _joint_key(node, 'system')
            if key:
                system_by_key.setdefault(key, []).append(node)

        for key, joints in sorted(skeleton_by_key.items()):
            for skeleton_joint in joints:
                matches = system_by_key.get(key, [])
                # This builder creates limb FK/IK chains only. Face, fingers,
                # spine and root are not expected to have system counterparts.
                for system_joint in matches:
                    result = _alignment_result(skeleton_joint, system_joint, 0.0,
                                               translate_tolerance, rotate_tolerance)
                    detail = self._pair_detail('Skeleton joint vs system joint',
                                               skeleton_joint, system_joint, 0.0, result)
                    self._append('JOINT ? JOINT', '{} ? {}'.format(
                        _leaf(skeleton_joint), _leaf(system_joint)), result['status'], result,
                        detail, anchor=system_joint)

        placements, control_transforms = _placement_index(controls_root)
        checked_offsets = set()
        for joints in system_by_key.values():
            for system_joint in joints:
                mode_key = _system_mode_key(system_joint)
                if not mode_key or mode_key.endswith('_rev'):
                    continue
                placement = _find_placement(placements, mode_key)
                if not placement:
                    continue
                # Arm elbow IK controls are pole vectors, intentionally offset
                # from the elbow and oriented along the pole-vector frame.
                # Their names happen to match the elbow IK joint, but they are
                # not joint-aligned controls.
                is_arm_pole_vector = bool(re.match(r'^[lr]_elbow_ik$',
                                                   _canonical(mode_key)))
                expected_rotation = 180.0 if _canonical(mode_key).startswith('r_') else 0.0
                if not is_arm_pole_vector:
                    result = _alignment_result(system_joint, placement, expected_rotation,
                                               translate_tolerance, rotate_tolerance)
                    detail = self._pair_detail('System joint vs matching control placement',
                                               system_joint, placement, expected_rotation, result)
                    self._append('JOINT ? PLACEMENT', '{} ? {}'.format(
                        _leaf(system_joint), _leaf(placement)), result['status'], result,
                        detail, anchor=placement)
                offset = _find_offset(placement, control_transforms)
                if offset and offset not in checked_offsets:
                    checked_offsets.add(offset)
                    zero_result = _zero_transform_result(offset, translate_tolerance,
                                                         rotate_tolerance)
                    offset_detail = '\n'.join((
                        'Control offset local transform',
                        'Expected local translate: [0, 0, 0]',
                        'Expected local rotate:    [0, 0, 0]',
                        'Actual local translate:   ' + _fmt(zero_result['translate']),
                        'Actual local rotate:      ' + _fmt(zero_result['rotate']),
                        'Offset node: ' + offset,
                    ))
                    self._append('OFFSET LOCAL', _leaf(offset), zero_result['status'],
                                 zero_result, offset_detail, anchor=offset)

        for key, joints in sorted(skeleton_by_key.items()):
            if not re.match(r'^[lr]_(ankle|ball|toe)(?:_|$)', key):
                continue
            for joint in joints:
                rotate = _triple(joint, 'rotate')
                error = max(abs(value) for value in rotate)
                status = 'OK' if error <= rotate_tolerance else 'DIFF'
                detail = '\n'.join((
                    'Driver ankle / ball / toe rotation check',
                    'Expected local rotate: [0, 0, 0]',
                    'Actual local rotate:   ' + _fmt(rotate),
                    'Joint: ' + joint,
                ))
                self._append('DRV ROTATE', _leaf(joint), status,
                             {'rotate': rotate}, detail, anchor=joint)

    def _has_marker_group(self):
        return bool(cmds.ls(MARKER_GROUP, long=True, type='transform') or [])

    def _marker_parent(self):
        matches = cmds.ls(MARKER_GROUP, long=True, type='transform') or []
        if matches:
            if len(matches) != 1:
                raise RuntimeError('Multiple viewport marker groups named ' + MARKER_GROUP)
            group = matches[0]
            if not cmds.attributeQuery('mcaDiagnosticOwner', node=group, exists=True):
                raise RuntimeError('A node named {} already exists and is not owned by this tool.'.format(
                    MARKER_GROUP))
            owner = cmds.getAttr(group + '.mcaDiagnosticOwner')
            if owner != MARKER_OWNER:
                raise RuntimeError('Existing marker group has an unexpected owner tag.')
            return group
        group = cmds.createNode('transform', name=MARKER_GROUP)
        cmds.addAttr(group, longName='mcaDiagnosticOwner', dataType='string')
        cmds.setAttr(group + '.mcaDiagnosticOwner', MARKER_OWNER, type='string')
        return cmds.ls(group, long=True, type='transform')[0]

    def show_viewport_markers(self):
        global _MARKER_TO_ROW
        try:
            self.remove_viewport_markers(silent=True)
            group = self._marker_parent()
            _MARKER_TO_ROW = {}
            cmds.undoInfo(openChunk=True, chunkName='Create Rig Alignment Viewport Lights')
            try:
                for index, row in enumerate(self._rows):
                    status = row['status']
                    if status == 'OK' and not self.show_pass_markers.isChecked():
                        continue
                    anchor = row.get('anchor')
                    if not anchor or not cmds.objExists(anchor):
                        continue
                    marker = self._create_marker(group, index, status, anchor)
                    _MARKER_TO_ROW[marker] = index
            finally:
                cmds.undoInfo(closeChunk=True)
            if not getattr(self, '_selection_job', None):
                self._selection_job = cmds.scriptJob(
                    event=['SelectionChanged', self._on_marker_selection],
                    protected=True, killWithScene=True)
            if self._before_save_callback is None:
                self._before_save_callback = om.MSceneMessage.addCallback(
                    om.MSceneMessage.kBeforeSave, self._remove_before_save)
            count = len(_MARKER_TO_ROW)
            if count:
                self.summary.setText(self._summary_base() +
                                      '   Viewport lights: {}'.format(count))
            else:
                self.remove_viewport_markers(silent=True)
                self.summary.setText(self._summary_base() + '   Viewport lights: 0')
        except Exception as exc:
            self.remove_viewport_markers(silent=True)
            self.details.setPlainText('Could not create viewport lights: ' + str(exc))

    def _create_marker(self, group, index, status, anchor):
        if status == 'OK':
            node = cmds.polySphere(name='RigAlign_PASS_{:04d}'.format(index),
                                   radius=1.0, subdivisionsX=8, subdivisionsY=6,
                                   constructionHistory=False)[0]
            color = (0.12, 0.82, 0.36)
        elif status == 'DIFF':
            node = cmds.polyCube(name='RigAlign_MISMATCH_{:04d}'.format(index),
                                 width=1.5, height=1.5, depth=1.5,
                                 constructionHistory=False)[0]
            color = (0.95, 0.16, 0.13)
        else:
            node = cmds.polyCone(name='RigAlign_MISSING_{:04d}'.format(index),
                                 radius=0.9, height=1.8, subdivisionsX=8,
                                 subdivisionsY=1, constructionHistory=False)[0]
            color = (1.0, 0.65, 0.08)
        node = cmds.parent(node, group, absolute=True)[0]
        # Use both a viewport material and vertex colors so the lights retain
        # their status color in shaded and vertex-color display modes.
        cmds.polyColorPerVertex(node + '.vtx[*]', colorRGB=color,
                                colorDisplayOption=True)
        shading_group = self._marker_shading_group(status, color)
        cmds.sets(node, edit=True, forceElement=shading_group)
        try:
            bounds = cmds.exactWorldBoundingBox(anchor)
            extent = max(bounds[3] - bounds[0], bounds[4] - bounds[1],
                         bounds[5] - bounds[2])
        except Exception:
            extent = 0.0
        size = max(0.035, min(0.30, extent * 0.07 if extent > 1e-5 else 0.05))
        cmds.setAttr(node + '.scale', size, size, size, type='double3')
        anchor_position = _world_position(anchor)
        # Fan indicators out sideways so several checks on one joint stay clickable.
        spacing = max(0.05, min(0.6, extent * 0.10 if extent > 1e-5 else 0.09))
        stack = (index % 5) - 2
        position = (anchor_position[0] + spacing,
                    anchor_position[1] + spacing * 0.75,
                    anchor_position[2] + stack * spacing * 0.6)
        cmds.xform(node, worldSpace=True, translation=position)
        cmds.addAttr(node, longName='alignmentRowIndex', attributeType='long',
                     defaultValue=index)
        shape_nodes = cmds.listRelatives(node, shapes=True, fullPath=True) or []
        for shape in shape_nodes:
            if cmds.attributeQuery('displayColors', node=shape, exists=True):
                cmds.setAttr(shape + '.displayColors', 1)
            for attribute, value in (('overrideEnabled', 1), ('overrideRGBColors', 1)):
                if cmds.attributeQuery(attribute, node=shape, exists=True):
                    cmds.setAttr(shape + '.' + attribute, value)
            if cmds.attributeQuery('overrideColorRGB', node=shape, exists=True):
                cmds.setAttr(shape + '.overrideColorRGB', *color, type='double3')
        return cmds.ls(node, long=True, type='transform')[0]

    def _marker_shading_group(self, status, color):
        key = 'PASS' if status == 'OK' else 'BAD' if status == 'DIFF' else 'WARNING'
        if key in self._marker_shaders:
            return self._marker_shaders[key]
        material = cmds.shadingNode(
            'lambert', asShader=True, name='MCA_RigAlignment_{}_MAT'.format(key))
        shading_group = cmds.sets(
            renderable=True, noSurfaceShader=True, empty=True,
            name='MCA_RigAlignment_{}_SG'.format(key))
        cmds.setAttr(material + '.color', *color, type='double3')
        cmds.setAttr(material + '.incandescence', *color, type='double3')
        cmds.connectAttr(material + '.outColor', shading_group + '.surfaceShader', force=True)
        self._marker_shaders[key] = shading_group
        self._marker_material_nodes.extend((shading_group, material))
        return shading_group

    def _on_marker_selection(self):
        selected = cmds.ls(selection=True, long=True, type='transform') or []
        for node in selected:
            index = _MARKER_TO_ROW.get(node)
            if index is None:
                continue
            if 0 <= index < self.table.rowCount():
                self.table.selectRow(index)
                self._show_row_detail(index, 0)
            return

    def _remove_before_save(self, *_args):
        self.remove_viewport_markers(silent=True)
        self.details.setPlainText(
            'Temporary viewport lights were removed before saving the Maya scene.')
        self.summary.setText(self._summary_base())

    def _summary_base(self):
        return re.sub(r'\s+Viewport lights: \d+$', '', self.summary.text())

    def remove_viewport_markers(self, silent=False):
        global _MARKER_TO_ROW
        if self._before_save_callback is not None:
            try:
                om.MMessage.removeCallback(self._before_save_callback)
            except RuntimeError:
                pass
            self._before_save_callback = None
        job = getattr(self, '_selection_job', None)
        if job and cmds.scriptJob(exists=job):
            cmds.scriptJob(kill=job, force=True)
        self._selection_job = None
        _MARKER_TO_ROW = {}
        matches = cmds.ls(MARKER_GROUP, long=True, type='transform') or []
        if not matches:
            self._delete_marker_materials()
            return
        if len(matches) != 1 or not cmds.attributeQuery(
                'mcaDiagnosticOwner', node=matches[0], exists=True):
            if not silent:
                self.details.setPlainText(
                    'Refusing to remove a marker group that is not uniquely owned by this tool.')
            return
        owner = cmds.getAttr(matches[0] + '.mcaDiagnosticOwner')
        if owner != MARKER_OWNER:
            if not silent:
                self.details.setPlainText('Refusing to remove a marker group with an unexpected owner tag.')
            return
        cmds.delete(matches[0])
        self._delete_marker_materials()
        self.summary.setText(self._summary_base())

    def _delete_marker_materials(self):
        material_nodes = [node for node in self._marker_material_nodes if cmds.objExists(node)]
        if material_nodes:
            cmds.delete(material_nodes)
        self._marker_material_nodes = []
        self._marker_shaders = {}

    def closeEvent(self, event):
        self.remove_viewport_markers(silent=True)
        super().closeEvent(event)


_DASHBOARD = None


def show():
    """Show a single alignment dashboard with a read-only scan."""
    global _DASHBOARD
    if _DASHBOARD is not None:
        try:
            _DASHBOARD.close()
            _DASHBOARD.deleteLater()
        except RuntimeError:
            pass
    pointer = OpenMayaUI.MQtUtil.mainWindow()
    parent = wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None
    _DASHBOARD = RigTransformAlignmentDashboard(parent)
    _DASHBOARD.show()
    _DASHBOARD.raise_()
    _DASHBOARD.activateWindow()
    return _DASHBOARD


if __name__ == '__main__':
    show()
