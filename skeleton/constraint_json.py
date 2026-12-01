"""Export/import selected joint hierarchies' static constraints in Maya 2027.

In Maya's Python Script Editor: exec(open(r'FULL_PATH/constraint_json.py',
encoding='utf-8').read()); show()
"""
import json
import os

import maya.cmds as cmds
import maya.api.OpenMaya as om
from maya import OpenMayaUI
from PySide6 import QtWidgets
from shiboken6 import wrapInstance


KINDS = {
    'parentConstraint': ('translate', 'rotate'),
    'pointConstraint': ('translate',),
    'orientConstraint': ('rotate',),
    'scaleConstraint': ('scale',),
    'aimConstraint': ('rotate',),
}
OUTPUTS = {'translate': 'constraintTranslate', 'rotate': 'constraintRotate',
           'scale': 'constraintScale'}
VERSION = 1


def _unique(name):
    found = cmds.ls(name, long=True) or []
    if not found and '|' in name:
        found = cmds.ls(name.rsplit('|', 1)[-1], long=True) or []
    if len(found) != 1:
        raise ValueError('Node missing or ambiguous: ' + name)
    return found[0]


def _value(plug):
    if cmds.listConnections(plug, source=True, destination=False):
        raise ValueError('Animated or connected setting: ' + plug)
    value = cmds.getAttr(plug)
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], tuple):
        return list(value[0])
    return value


def _set(plug, value):
    if isinstance(value, list):
        cmds.setAttr(plug, *value, type='double3')
    else:
        cmds.setAttr(plug, value)


def _joints():
    selected = cmds.ls(selection=True, long=True) or []
    if not selected:
        raise ValueError('Select at least one joint or hierarchy root.')
    result = set()
    for root in selected:
        if cmds.nodeType(root) == 'joint':
            result.add(root)
        result.update(cmds.listRelatives(root, allDescendents=True, fullPath=True, type='joint') or [])
    if not result:
        raise ValueError('No joints found under the selection.')
    return sorted(result)


def _controller_data(node):
    """Capture transform targets; joints and non-curve shapes are not rebuilt."""
    if cmds.nodeType(node) != 'transform':
        return None
    shapes = cmds.listRelatives(node, shapes=True, fullPath=True, noIntermediate=True) or []
    if not shapes or any(cmds.nodeType(s) != 'nurbsCurve' for s in shapes):
        return None
    curves = []
    for shape in shapes:
        sel = om.MSelectionList()
        sel.add(shape)
        curve = om.MFnNurbsCurve(sel.getDagPath(0))
        if curve.form == om.MFnNurbsCurve.kClosed:
            raise ValueError('Closed curve requires manual controller restoration: ' + shape)
        curves.append({'name': shape.rsplit('|', 1)[-1], 'degree': curve.degree,
                       'periodic': curve.form == om.MFnNurbsCurve.kPeriodic,
                       'knots': list(curve.knots()),
                       'points': [[p.x, p.y, p.z] for p in curve.cvPositions(om.MSpace.kObject)],
                       'display': {attr: cmds.getAttr(shape + '.' + attr) for attr in
                                   ('overrideEnabled', 'overrideRGBColors', 'overrideColor',
                                    'overrideColorR', 'overrideColorG', 'overrideColorB', 'lineWidth')}})
    attributes = []
    for attr in cmds.listAttr(node, userDefined=True) or []:
        plug = node + '.' + attr
        if cmds.attributeQuery(attr, node=node, listParent=True) or cmds.attributeQuery(attr, node=node, multi=True):
            raise ValueError('Compound or multi custom attribute: ' + plug)
        kind = cmds.getAttr(plug, type=True)
        if kind not in ('double', 'float', 'long', 'short', 'byte', 'bool', 'enum', 'string'):
            raise ValueError('Unsupported custom attribute type: ' + plug)
        if cmds.listConnections(plug, source=True, destination=False):
            raise ValueError('Connected controller attribute: ' + plug)
        item = {'name': attr, 'type': kind, 'value': cmds.getAttr(plug),
                'keyable': cmds.getAttr(plug, keyable=True), 'locked': cmds.getAttr(plug, lock=True)}
        if kind == 'enum':
            item['enum'] = (cmds.attributeQuery(attr, node=node, listEnum=True) or [''])[0]
        for flag, exists_flag in (('minimum', 'minExists'), ('maximum', 'maxExists')):
            exists = cmds.attributeQuery(attr, node=node, **{exists_flag: True})
            if exists:
                item[flag] = cmds.attributeQuery(attr, node=node, **{flag: True})[0]
        attributes.append(item)
    transforms = {attr: list(cmds.getAttr(node + '.' + attr)[0]) for attr in ('translate', 'rotate', 'scale')}
    transforms['rotateOrder'] = cmds.getAttr(node + '.rotateOrder')
    return {'path': node, 'curves': curves, 'transforms': transforms, 'attributes': attributes}


def _create_controller(data):
    path = data['path']
    if cmds.objExists(path):
        return
    candidates = cmds.ls(path.rsplit('|', 1)[-1], long=True, type='transform') or []
    if len(candidates) == 1:
        return
    if len(candidates) > 1:
        raise ValueError('Controller name is ambiguous: ' + path)
    parent, name = path.rsplit('|', 1)
    if parent and not cmds.objExists(parent):
        raise ValueError('Controller parent missing: ' + parent)
    if not data['curves']:
        raise ValueError('Controller has no curves: ' + path)
    node = None
    try:
        node = cmds.createNode('transform', name=name, **({'parent': parent} if parent else {}))
        for curve in data['curves']:
            temporary = cmds.curve(degree=curve['degree'], point=curve['points'], knot=curve['knots'],
                                   periodic=curve.get('periodic', False))
            try:
                shape = (cmds.listRelatives(temporary, shapes=True, fullPath=True) or [])[0]
                shape = cmds.parent(shape, node, shape=True, relative=True)[0]
                shape = cmds.rename(shape, curve['name'])
                for attr, value in curve.get('display', {}).items():
                    cmds.setAttr(shape + '.' + attr, value)
            finally:
                cmds.delete(temporary)
        for attr, value in data['transforms'].items():
            _set(node + '.' + attr, value)
        for attr in data['attributes']:
            options = {'longName': attr['name']}
            kind = attr['type']
            if kind == 'string':
                options['dataType'] = 'string'
            else:
                options['attributeType'] = kind
                if kind == 'enum':
                    options['enumName'] = attr['enum']
                for flag in ('minimum', 'maximum'):
                    if flag in attr:
                        options['minValue' if flag == 'minimum' else 'maxValue'] = attr[flag]
            cmds.addAttr(node, **options)
            plug = node + '.' + attr['name']
            if kind == 'string':
                cmds.setAttr(plug, attr['value'] or '', type='string')
            else:
                cmds.setAttr(plug, attr['value'])
            cmds.setAttr(plug, keyable=attr['keyable'], lock=attr['locked'])
    except Exception:
        if node and cmds.objExists(node):
            cmds.delete(node)
        raise


def _capture(con, joint):
    kind = cmds.nodeType(con)
    if kind not in KINDS:
        raise ValueError('Unsupported type: ' + kind)
    command = getattr(cmds, kind)
    targets = command(con, query=True, targetList=True) or []
    aliases = command(con, query=True, weightAliasList=True) or []
    indices = cmds.getAttr(con + '.target', multiIndices=True) or []
    if not targets or len(targets) != len(aliases) or len(targets) != len(indices):
        raise ValueError('Cannot match targets, weights and target indices.')
    axes = {}
    for channel in KINDS[kind]:
        axes[channel] = []
        for axis in 'XYZ':
            destinations = cmds.listConnections(con + '.' + OUTPUTS[channel] + axis,
                                                source=False, destination=True, plugs=True) or []
            for destination in destinations:
                node, attribute = destination.split('.', 1)
                if _unique(node) != joint or attribute != channel + axis:
                    raise ValueError('Indirect or additional output connection: ' + destination)
            source = cmds.connectionInfo(joint + '.' + channel + axis, sourceFromDestination=True)
            expected = con + '.' + OUTPUTS[channel] + axis
            if source and source.split('.', 1)[-1] == expected.split('.', 1)[-1] and _unique(source.split('.', 1)[0]) == _unique(con):
                axes[channel].append(axis.lower())
    if not any(axes.values()):
        raise ValueError('No direct joint output; indirect/blended connections are unsupported.')
    settings = {}
    for attr in ('offset', 'interpType', 'restTranslate', 'restRotate', 'restScale', 'enableRestPosition'):
        if cmds.objExists(con + '.' + attr):
            settings[attr] = _value(con + '.' + attr)
    records = []
    for target, alias, index in zip(targets, aliases, indices):
        weight_plug = con + '.' + alias
        source = cmds.connectionInfo(weight_plug, sourceFromDestination=True)
        if source:
            source_node, source_attr = source.split('.', 1)
            weight = {'source': _unique(source_node) + '.' + source_attr}
        else:
            weight = _value(weight_plug)
        item = {'node': _unique(target), 'weight': weight, 'offsets': {}}
        if kind == 'parentConstraint':
            for attr in ('targetOffsetTranslate', 'targetOffsetRotate'):
                item['offsets'][attr] = _value('{}.target[{}].{}'.format(con, index, attr))
        records.append(item)
    record = {'joint': joint, 'name': con.rsplit('|', 1)[-1], 'type': kind,
              'targets': records, 'axes': axes, 'settings': settings}
    if kind == 'aimConstraint':
        for attr in ('aimVector', 'upVector', 'worldUpVector', 'worldUpType'):
            settings[attr] = _value(con + '.' + attr)
        source = cmds.connectionInfo(con + '.worldUpMatrix', sourceFromDestination=True)
        if source:
            node, plug = source.split('.', 1)
            if not plug.startswith('worldMatrix'):
                raise ValueError('Unsupported world up matrix connection: ' + source)
            record['worldUpObject'] = _unique(node)
    return record


def export_file(path):
    records, skipped, controllers = [], [], {}
    inspected_controllers = set()
    for joint in _joints():
        constraints = set(cmds.listRelatives(joint, children=True, fullPath=True, type='constraint') or [])
        for channel in ('translate', 'rotate', 'scale'):
            for suffix in ('', 'X', 'Y', 'Z'):
                constraints.update(cmds.listConnections(joint + '.' + channel + suffix,
                                   source=True, destination=False, type='constraint') or [])
        constraints = {_unique(con) for con in constraints}
        for con in sorted(constraints):
            try:
                record = _capture(con, joint)
                records.append(record)
                nodes = [t['node'] for t in record['targets']]
                if record.get('worldUpObject'):
                    nodes.append(record['worldUpObject'])
                nodes.extend(t['weight']['source'].split('.', 1)[0] for t in record['targets']
                             if isinstance(t['weight'], dict))
                for node in nodes:
                    if node not in inspected_controllers:
                        inspected_controllers.add(node)
                        try:
                            data = _controller_data(node)
                            if data:
                                controllers[node] = data
                        except (ValueError, RuntimeError, TypeError) as exc:
                            skipped.append('Controller {}: {}'.format(node, exc))
            except (ValueError, RuntimeError) as exc:
                skipped.append('{}: {}'.format(con, exc))
    if not records:
        raise ValueError('No supported constraints could be exported.\n' + '\n'.join(skipped))
    data = {'format': 'maya_skeleton_constraints', 'version': VERSION,
            'constraints': records, 'controllers': list(controllers.values()), 'skipped': skipped}
    with open(path, 'w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
    return len(records), skipped


def _restore(record, joint_override=None):
    kind = record['type']
    if kind not in KINDS:
        raise ValueError('Unsupported constraint type: ' + str(kind))
    joint = _unique(joint_override if joint_override is not None else record['joint'])
    if cmds.nodeType(joint) != 'joint':
        raise ValueError('Destination is not a joint: ' + joint)
    targets = [_unique(t['node']) for t in record['targets']]
    if not targets:
        raise ValueError('No targets.')
    options = {'name': record['name'], 'maintainOffset': False}
    if kind == 'aimConstraint' and record.get('worldUpObject'):
        options['worldUpObject'] = _unique(record['worldUpObject'])
    for channel in KINDS[kind]:
        enabled = record['axes'][channel]
        if any(a not in 'xyz' for a in enabled):
            raise ValueError('Invalid axis.')
        skipped = [a for a in 'xyz' if a not in enabled]
        if skipped:
            options[{'parentConstraint': {'translate': 'skipTranslate', 'rotate': 'skipRotate'}}.get(kind, {}).get(channel, 'skip')] = skipped
        for axis in enabled:
            plug = joint + '.' + channel + axis.upper()
            if cmds.getAttr(plug, lock=True):
                raise ValueError('Destination locked: ' + plug)
            if cmds.connectionInfo(plug, isDestination=True):
                source = cmds.connectionInfo(plug, sourceFromDestination=True)
                raise ValueError('Destination already connected: {} <- {}'.format(plug, source or '<unknown>'))
    con = None
    try:
        con = getattr(cmds, kind)(*(targets + [joint]), **options)[0]
        aliases = getattr(cmds, kind)(con, query=True, weightAliasList=True) or []
        indices = cmds.getAttr(con + '.target', multiIndices=True) or []
        if len(aliases) != len(targets) or len(indices) != len(targets):
            raise ValueError('Created target count does not match.')
        for item, alias, index in zip(record['targets'], aliases, indices):
            if isinstance(item['weight'], dict):
                source = item['weight']['source']
                source_node, source_attr = source.split('.', 1)
                source = _unique(source_node) + '.' + source_attr
                if not cmds.objExists(source):
                    raise ValueError('Weight source missing: ' + source)
                cmds.connectAttr(source, con + '.' + alias)
            else:
                _set(con + '.' + alias, item['weight'])
            for attr, value in item['offsets'].items():
                if attr not in ('targetOffsetTranslate', 'targetOffsetRotate') or kind != 'parentConstraint':
                    raise ValueError('Invalid target offset: ' + attr)
                _set('{}.target[{}].{}'.format(con, index, attr), value)
        for attr, value in record['settings'].items():
            if attr not in ('offset', 'interpType', 'restTranslate', 'restRotate', 'restScale', 'enableRestPosition',
                            'aimVector', 'upVector', 'worldUpVector', 'worldUpType'):
                raise ValueError('Invalid setting: ' + attr)
            _set(con + '.' + attr, value)
    except Exception:
        if con and cmds.objExists(con):
            cmds.delete(con)
        raise


def _joint_mapping(records, selected_root):
    """Match saved joint names uniquely under the selected destination root."""
    paths = [r['joint'] for r in records]
    if not paths or any(not isinstance(p, str) or not p.startswith('|') for p in paths):
        raise ValueError('JSON has no valid joint paths.')
    joints = [selected_root] + (cmds.listRelatives(selected_root, allDescendents=True,
                                                    fullPath=True, type='joint') or [])
    by_name = {}
    for joint in joints:
        by_name.setdefault(joint.rsplit('|', 1)[-1], []).append(joint)
    saved_names = {}
    for path in paths:
        saved_names.setdefault(path.rsplit('|', 1)[-1], set()).add(path)
    result = {}
    for path in paths:
        name = path.rsplit('|', 1)[-1]
        candidates = by_name.get(name, [])
        if len(saved_names[name]) > 1 or len(candidates) > 1:
            result[path] = (None, 'Joint name is ambiguous: ' + name)
        elif not candidates:
            result[path] = (None, 'Joint name not found under selected root: ' + name)
        else:
            result[path] = (candidates[0], None)
    return result


def import_file(path):
    with open(path, encoding='utf-8') as stream:
        data = json.load(stream)
    if data.get('format') != 'maya_skeleton_constraints' or data.get('version') != VERSION or not isinstance(data.get('constraints'), list):
        raise ValueError('Unsupported or invalid constraint JSON.')
    selected = cmds.ls(selection=True, long=True, type='joint') or []
    if len(selected) != 1:
        raise ValueError('Select exactly one destination root joint before importing.')
    mapping = _joint_mapping(data['constraints'], selected[0])
    errors, count = [], 0
    cmds.undoInfo(openChunk=True, chunkName='Import skeleton constraints')
    try:
        for controller in data.get('controllers', []):
            try:
                _create_controller(controller)
            except (ValueError, RuntimeError, KeyError, TypeError, IndexError) as exc:
                errors.append('Controller {}: {}'.format(controller.get('path', '<invalid>'), exc))
        for record in data['constraints']:
            try:
                joint, error = mapping[record['joint']]
                if error:
                    raise ValueError(error)
                _restore(record, joint)
                count += 1
            except (ValueError, RuntimeError, KeyError, TypeError) as exc:
                errors.append('{}: {}'.format(record.get('name', '<unknown>') if isinstance(record, dict) else '<invalid>', exc))
    finally:
        cmds.undoInfo(closeChunk=True)
    return count, errors


class ConstraintJsonDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('skeletonConstraintJsonDialog')
        self.setWindowTitle('Skeleton Constraint JSON')
        self.resize(550, 340)
        layout = QtWidgets.QVBoxLayout(self)
        label = QtWidgets.QLabel('Export: select joint roots or parent groups.\n'
                                 'Import: select one destination root joint. Joints match by name.')
        label.setWordWrap(True)
        layout.addWidget(label)
        buttons = QtWidgets.QHBoxLayout()
        export_button = QtWidgets.QPushButton('Export JSON...')
        import_button = QtWidgets.QPushButton('Import JSON...')
        export_button.clicked.connect(lambda: self.run_file(True))
        import_button.clicked.connect(lambda: self.run_file(False))
        buttons.addWidget(export_button)
        buttons.addWidget(import_button)
        layout.addLayout(buttons)
        layout.addWidget(QtWidgets.QLabel('Results'))
        self.results = QtWidgets.QPlainTextEdit()
        self.results.setReadOnly(True)
        self.results.setPlaceholderText('Export or import results will appear here.')
        layout.addWidget(self.results)
        close_button = QtWidgets.QPushButton('Close')
        close_button.clicked.connect(self.close)
        layout.addWidget(close_button)

    def run_file(self, export):
        if export:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'Export Constraints', '', 'JSON (*.json)')
            if path and not path.lower().endswith('.json'):
                path += '.json'
        else:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Import Constraints', '', 'JSON (*.json)')
        if not path:
            return
        try:
            count, messages = export_file(path) if export else import_file(path)
            report = '{} constraints {}.\n{}'.format(count, 'exported' if export else 'imported', os.path.normpath(path))
            if messages:
                report += '\n\nSkipped ({}):\n{}'.format(len(messages), '\n'.join(messages))
            self.results.setPlainText(report)
            print(report)
        except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as exc:
            self.results.setPlainText('Error: ' + str(exc))
            QtWidgets.QMessageBox.warning(self, 'Constraint JSON', str(exc))


_dialog = None


def show():
    global _dialog
    if _dialog is not None:
        _dialog.close()
        _dialog.deleteLater()
    ptr = OpenMayaUI.MQtUtil.mainWindow()
    parent = wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None
    if parent:
        for previous in parent.findChildren(QtWidgets.QDialog, 'skeletonConstraintJsonDialog'):
            previous.close()
            previous.deleteLater()
    _dialog = ConstraintJsonDialog(parent)
    _dialog.show()
    return _dialog


if __name__ == '__main__':
    show()
