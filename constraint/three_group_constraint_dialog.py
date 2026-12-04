"""Three-group constraint restore dialog for Maya 2027."""
import os, json, copy, importlib.util, uuid, math
import maya.cmds as cmds
from maya import OpenMayaUI
from PySide6 import QtWidgets
from shiboken6 import wrapInstance

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else r'C:\Users\tkd14\Documents\mca_preferences\MCAEditor\scripts\constraint'
DEFAULT_JSON = os.path.join(HERE, 'group2_three_group_import_partial.json')
spec = importlib.util.spec_from_file_location('three_group_constraint_core', os.path.join(HERE, 'constraint_json.py'))
core = importlib.util.module_from_spec(spec); spec.loader.exec_module(core)


def default_group_paths():
    """Prefer exact character children and allow the known detached controls root."""
    candidates = {'skeleton': ('|CHARACTER_RIG_GRP|SKELETON_GRP',),
                  'system': ('|CHARACTER_RIG_GRP|SYSTEM_GRP',),
                  'control': ('|CHARACTER_RIG_GRP|CONTROLS_GRP', '|CONTROLS_GRP')}
    result = {}
    for role, paths in candidates.items():
        for path in paths:
            matches = cmds.ls(path, long=True, type='transform') or []
            if len(matches) == 1:
                result[role] = matches[0]
                break
    return result


def map_node(path, old_groups, new_groups):
    for role, root in old_groups.items():
        if path == root or path.startswith(root + '|'):
            current = new_groups[role]
            candidate = current + path[len(root):]
            found = cmds.ls(candidate, long=True) or []
            if len(found) == 1: return found[0]
            name = path.rsplit('|', 1)[-1]
            nodes = [current] + (cmds.listRelatives(current, allDescendents=True, fullPath=True) or [])
            found = [n for n in nodes if n.rsplit('|', 1)[-1] == name]
            if not found and ('sholder' in name.lower() or 'shoulder' in name.lower()):
                # Support the two spellings used by the compared rigs; never
                # choose a match outside this selected group or an ambiguous one.
                alternate = (name.replace('sholder', 'shoulder') if 'sholder' in name
                             else name.replace('shoulder', 'sholder'))
                found = [n for n in nodes if n.rsplit('|', 1)[-1] == alternate]
            if len(found) != 1: raise ValueError('{}: {} matches in {} group'.format(name, len(found), role))
            return found[0]
    return core._unique(path)


def export_groups(path, roots):
    """Export direct, supported constraints and disclose every skipped item."""
    records, skipped, seen = [], [], set()
    for root in roots.values():
        nodes = [root] + (cmds.listRelatives(root, allDescendents=True, fullPath=True) or [])
        for node in nodes:
            if cmds.nodeType(node) not in ('transform', 'joint', 'ikHandle'):
                continue
            constraints = set(cmds.listRelatives(node, children=True, fullPath=True, type='constraint') or [])
            for channel in ('translate', 'rotate', 'scale'):
                for suffix in ('', 'X', 'Y', 'Z'):
                    constraints.update(cmds.listConnections(node + '.' + channel + suffix,
                                       source=True, destination=False, type='constraint') or [])
            for con in sorted({core._unique(c) for c in constraints}):
                if (con, node) in seen:
                    continue
                seen.add((con, node))
                try:
                    rec = core._capture(con, node)
                    for target in rec['targets']:
                        weight = target['weight']
                        if isinstance(weight, dict):
                            plug = weight['source']
                            source_node, attr = plug.rsplit('.', 1)
                            if cmds.nodeType(source_node) == 'reverse' and attr == 'outputX':
                                upstream = cmds.connectionInfo(source_node + '.inputX', sourceFromDestination=True)
                                if not upstream:
                                    raise ValueError('Reverse weight has no input: ' + source_node)
                                source_node, attr = upstream.rsplit('.', 1)
                                target['weight'] = {'reverse': core._unique(source_node) + '.' + attr}
                            elif cmds.nodeType(source_node) not in ('transform', 'joint'):
                                raise ValueError('Unsupported weight utility: ' + plug)
                    records.append(rec)
                except (ValueError, RuntimeError, TypeError) as exc:
                    skipped.append('{} -> {}: {}'.format(con, node, exc))
    data = {'format': 'maya_three_group_constraints', 'version': 1,
            'groups': roots, 'constraints': records, 'skipped': skipped,
            'complete': not skipped,
            'requires_source_reexport_after_alignment': False,
            'transform_alignment_contract': {
                'comparison_space': 'world-space quaternion orientation and pivot position',
                'skeleton_to_system_joint_orientation_degrees': 0.0,
                'left_joint_to_control_orientation_degrees': 0.0,
                'right_joint_to_control_orientation_degrees': 180.0,
                'right_control_flip_axis': 'local Y',
                'import_pose_guard': 'world matrices plus local translate/rotate/scale and jointOrient/rotateAxis',
                'note': 'Constraint offsets are freshly captured from the exported source scene.'},
            'notes': ['Creation-time maintainOffset is not recoverable; stored constraint offsets are exported.',
                      'Indirect output graphs and unsupported types are reported in skipped.']}
    with open(path, 'w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
    return len(records), skipped


def prepare(record, data, roots):
    rec = copy.deepcopy(record)
    remap = lambda p: map_node(p, data['groups'], roots)
    rec['joint'] = remap(rec['joint'])
    for target in rec['targets']:
        target['node'] = remap(target['node'])
        if isinstance(target['weight'], dict):
            key = 'reverse' if 'reverse' in target['weight'] else 'source'
            node, attr = target['weight'][key].split('.', 1)
            plug = remap(node) + '.' + attr
            if not cmds.objExists(plug): raise ValueError('Missing weight source: ' + plug)
            target['weight'][key] = plug
    if rec.get('worldUpObject'): rec['worldUpObject'] = remap(rec['worldUpObject'])
    if rec.get('offsetPolicy') == 'compute_on_import':
        if rec['type'] != 'parentConstraint' and len(rec.get('targets', [])) != 1:
            raise ValueError('Only parentConstraint supports multiple compute_on_import targets')
    existing_nodes = set()
    for channel in core.KINDS[rec['type']]:
        for axis in 'xyz':
            source = cmds.connectionInfo(
                rec['joint'] + '.' + channel + axis.upper(), sourceFromDestination=True)
            if source:
                existing_nodes.add(core._unique(source.split('.', 1)[0]))
    if existing_nodes:
        if not rec.get('replaceExisting'):
            raise ValueError('CONNECTED: destination already has constraint inputs')
        if len(existing_nodes) != 1:
            raise ValueError('Cannot replace mixed constraint inputs')
        existing = next(iter(existing_nodes))
        if cmds.nodeType(existing) != rec['type']:
            raise ValueError('Cannot replace a different constraint type: ' + existing)
        core._capture(existing, rec['joint'])
        rec['_replaceConstraint'] = existing
    for channel, axes in rec['axes'].items():
        for axis in axes:
            plug = rec['joint'] + '.' + channel + axis.upper()
            locked = cmds.getAttr(plug, lock=True)
            source = cmds.connectionInfo(plug, sourceFromDestination=True)
            if locked or ((source or cmds.connectionInfo(plug, isDestination=True))
                          and not rec.get('_replaceConstraint')):
                detail = 'LOCKED' if locked else 'CONNECTED'
                if source: detail += ' <- ' + source
                raise ValueError('{}: {}{}'.format(detail, plug, ' (locked)' if locked and source else ''))
    return rec


def existing_targets_match(record, data, roots, details=False):
    """Compare existing data; optionally return precise mismatch descriptions."""
    def result(differences):
        return differences if details else not differences
    remap = lambda path: map_node(path, data['groups'], roots)
    dest = remap(record['joint'])
    constraints = set()
    for channel, axes in record['axes'].items():
        for axis in axes:
            source = cmds.connectionInfo(dest + '.' + channel + axis.upper(), sourceFromDestination=True)
            if not source:
                return result(['{}{} has no incoming connection'.format(channel, axis.upper())])
            node = core._unique(source.split('.', 1)[0])
            if cmds.nodeType(node) != record['type']:
                return result(['{}{} has different input type: {}'.format(channel, axis.upper(), cmds.nodeType(node))])
            constraints.add(node)
    if len(constraints) != 1:
        return result(['driven axes come from multiple constraint nodes'])
    existing = next(iter(constraints))
    actual = core._capture(existing, dest)
    differences = []
    if actual['axes'] != record['axes']:
        differences.append('axes: scene={} JSON={}'.format(actual['axes'], record['axes']))
    if len(actual['targets']) != len(record['targets']):
        differences.append('target count: scene={} JSON={}'.format(len(actual['targets']), len(record['targets'])))
    def same(a, b):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return math.isclose(a, b, rel_tol=1e-7, abs_tol=1e-6)
        if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
            return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
        if isinstance(a, dict) and isinstance(b, dict):
            return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
        return a == b
    def actual_weight(value):
        if not isinstance(value, dict):
            return value
        source = value['source']
        node, attr = source.rsplit('.', 1)
        if cmds.nodeType(node) == 'reverse' and attr == 'outputX':
            source = cmds.connectionInfo(node + '.inputX', sourceFromDestination=True)
            if not source:
                raise ValueError('Existing reverse weight has no input')
            node, attr = source.rsplit('.', 1)
            return {'reverse': core._unique(node) + '.' + attr}
        return {'source': core._unique(node) + '.' + attr}
    def expected_weight(value):
        if not isinstance(value, dict):
            return value
        key = 'reverse' if 'reverse' in value else 'source'
        return {key: _plug(value[key], data, roots)}
    for index, (got, expected) in enumerate(zip(actual['targets'], record['targets'])):
        if got['node'] != remap(expected['node']):
            differences.append('target[{}]: scene={} JSON={}'.format(index, got['node'], remap(expected['node'])))
        runtime_offsets = record.get('offsetPolicy') == 'compute_on_import'
        if not runtime_offsets and not same(got['offsets'], expected['offsets']):
            differences.append('target[{}] offsets: scene={} JSON={}'.format(index, got['offsets'], expected['offsets']))
        actual_w, expected_w = actual_weight(got['weight']), expected_weight(expected['weight'])
        if not same(actual_w, expected_w):
            differences.append('target[{}] weight: scene={} JSON={}'.format(index, actual_w, expected_w))
    runtime_offsets = record.get('offsetPolicy') == 'compute_on_import'
    runtime_rest = {'offset', 'restTranslate', 'restRotate', 'restScale',
                    'enableRestPosition'}
    setting_names = (set(record['settings']) - runtime_rest if runtime_offsets else
                     set(actual['settings']) | set(record['settings']))
    for name in sorted(setting_names):
        scene_value = actual['settings'].get(name, '<missing>')
        json_value = record['settings'].get(name, '<missing>')
        if not same(scene_value, json_value):
            differences.append('{}: scene={} JSON={}'.format(name, scene_value, json_value))
    actual_up = actual.get('worldUpObject')
    expected_up = record.get('worldUpObject')
    expected_up = remap(expected_up) if expected_up else None
    if actual_up != expected_up:
        differences.append('worldUpObject: scene={} JSON={}'.format(actual_up, expected_up))
    return result(differences)


def offsets_only(differences):
    """Separate numeric offset/rest differences from graph differences."""
    prefixes = ('offset:', 'restTranslate:', 'restRotate:', 'restScale:')
    return bool(differences) and all(
        item.startswith(prefixes) or (item.startswith('target[') and '] offsets:' in item)
        for item in differences)


def pose_snapshot(nodes):
    snapshot = {}
    for node in nodes:
        channels = {}
        attrs = ['translateX', 'translateY', 'translateZ',
                 'rotateX', 'rotateY', 'rotateZ',
                 'scaleX', 'scaleY', 'scaleZ']
        if cmds.nodeType(node) == 'joint':
            attrs.extend(('jointOrientX', 'jointOrientY', 'jointOrientZ',
                          'rotateAxisX', 'rotateAxisY', 'rotateAxisZ'))
        for attr in attrs:
            plug = node + '.' + attr
            if cmds.objExists(plug):
                channels[attr] = cmds.getAttr(plug)
        snapshot[node] = {
            'matrix': cmds.xform(node, query=True, worldSpace=True, matrix=True),
            'channels': channels,
        }
    return snapshot


def changed_pose(before, after):
    changed = []
    for node, state in before.items():
        current = after[node]
        matrix = state['matrix']
        current_matrix = current['matrix']
        if len(matrix) != 16 or len(current_matrix) != 16:
            raise ValueError('Could not read world matrix: ' + node)
        if any(abs(a-b) > 1e-5 * max(1.0, abs(a), abs(b))
               for a, b in zip(matrix, current_matrix)):
            changed.append(node + '[worldMatrix]')
            continue
        for attr, value in state['channels'].items():
            current_value = current['channels'].get(attr)
            if current_value is None or not math.isclose(
                    value, current_value, rel_tol=1e-7, abs_tol=1e-6):
                changed.append(node + '.' + attr)
    return changed


def _plug(path, data, roots):
    node, attr = path.rsplit('.', 1)
    return map_node(node, data['groups'], roots) + '.' + attr


def prepare_additional(row, data, roots):
    rec = copy.deepcopy(row)
    if rec['type'] == 'poleVectorConstraint':
        rec['joint'] = map_node(rec['joint'], data['groups'], roots)
        targets = rec.get('targets') or [{'node': rec['candidate_target'], 'weight': 1.0, 'offsets': {}}]
        for target in targets:
            target['node'] = map_node(target['node'], data['groups'], roots)
            target.setdefault('weight', 1.0)
            target.setdefault('offsets', {})
        rec['targets'] = targets
        rec['candidate_target'] = targets[0]['node'] if len(targets) == 1 else None
        if not cmds.objExists(rec['joint']) or any(not cmds.objExists(t['node']) for t in targets):
            raise ValueError('Missing pole-vector handle or controller')
        if cmds.nodeType(rec['joint']) != 'ikHandle':
            raise ValueError('Pole-vector destination is not an IK handle')
        solver = cmds.ikHandle(rec['joint'], query=True, solver=True)
        if not solver or solver.rsplit('|', 1)[-1] != 'ikRPsolver':
            raise ValueError('Pole-vector destination does not use ikRPsolver')
        return rec
    if rec['type'] == 'drivenKey':
        rec['source'] = _plug(rec['source'], data, roots)
        rec['destination'] = _plug(rec['destination'], data, roots)
        if not cmds.objExists(rec['source']) or not cmds.objExists(rec['destination']):
            raise ValueError('Missing driven-key source or destination')
        curves = cmds.listConnections(rec['destination'], source=True, destination=False,
                                      type='animCurve', skipConversionNodes=True) or []
        if not curves:
            if cmds.getAttr(rec['destination'], lock=True):
                raise ValueError('Driven-key destination is locked: ' + rec['destination'])
            source = cmds.connectionInfo(rec['destination'], sourceFromDestination=True)
            if source or cmds.connectionInfo(rec['destination'], isDestination=True):
                raise ValueError('Driven-key destination is already connected: {} <- {}'.format(rec['destination'], source))
        return rec
    raise ValueError('Unsupported additional connection type: ' + str(rec.get('type')))


def additional_present(row):
    if row['type'] == 'poleVectorConstraint':
        handle = row['joint']
        expected = row.get('targets') or [{'node': row['candidate_target'], 'weight': 1.0}]
        sources = [cmds.connectionInfo(handle + '.poleVector' + axis, sourceFromDestination=True)
                   for axis in 'XYZ']
        if not any(sources):
            return False
        nodes = {core._unique(src.split('.', 1)[0]) for src in sources if src}
        if len(nodes) != 1 or not all(sources):
            raise ValueError('Pole-vector axes are partially or inconsistently connected')
        node = next(iter(nodes))
        if cmds.nodeType(node) != 'poleVectorConstraint':
            raise ValueError('Pole-vector input is occupied by another node: ' + node)
        actual = cmds.poleVectorConstraint(node, query=True, targetList=True) or []
        replace_existing = bool(row.get('replaceExisting'))
        if [core._unique(x) for x in actual] != [target['node'] for target in expected]:
            if replace_existing:
                return False
            raise ValueError('Existing pole-vector target differs')
        aliases = cmds.poleVectorConstraint(node, query=True, weightAliasList=True) or []
        weights = [cmds.getAttr(node + '.' + alias) for alias in aliases]
        if len(weights) != len(expected) or any(
                not math.isclose(weights[i], float(expected[i].get('weight', 1.0)), abs_tol=1e-6)
                for i in range(len(expected))):
            if replace_existing:
                return False
            raise ValueError('Existing pole-vector target weights differ')
        rest = row.get('reference_rest_position')
        if rest is not None:
            attr = 'restPosition' if cmds.attributeQuery('restPosition', node=node, exists=True) else 'rst'
            actual_rest = cmds.getAttr(node + '.' + attr)
            if isinstance(actual_rest, (tuple, list)) and len(actual_rest) == 1 and isinstance(actual_rest[0], (tuple, list)):
                actual_rest = list(actual_rest[0])
            if len(actual_rest) != len(rest) or any(
                    not math.isclose(float(actual_rest[i]), float(rest[i]), abs_tol=1e-5)
                    for i in range(len(rest))):
                if replace_existing:
                    return False
                raise ValueError('Existing pole-vector rest position differs: scene={} JSON={}'.format(actual_rest, rest))
        return True
    curves = cmds.listConnections(row['destination'], source=True, destination=False,
                                  type='animCurve', skipConversionNodes=True) or []
    if not curves:
        return False
    if len(curves) != 1:
        raise ValueError('Driven-key destination has multiple animation curves')
    curve = curves[0]
    drivers = cmds.listConnections(curve + '.input', source=True, destination=False,
                                   plugs=True, skipConversionNodes=True) or []
    keys = row['reference_keys_degrees']
    driver_match = False
    if len(drivers) == 1 and '.' in drivers[0]:
        actual_node, actual_attr = drivers[0].rsplit('.', 1)
        expected_node, expected_attr = row['source'].rsplit('.', 1)
        driver_match = (actual_attr == expected_attr and
                        core._unique(actual_node) == core._unique(expected_node))
    actual_driver = cmds.keyframe(curve, query=True, floatChange=True) or []
    actual_values = cmds.keyframe(curve, query=True, valueChange=True) or []
    if (not driver_match or len(keys) != len(actual_driver) or
            len(keys) != len(actual_values) or any(
                not math.isclose(actual_driver[i], key[0], abs_tol=1e-5) or
                not math.isclose(actual_values[i], key[1], abs_tol=1e-5)
                for i, key in enumerate(keys))):
        raise ValueError('Existing driven-key source or values differ')
    return True


def create_additional(row):
    if row['type'] == 'poleVectorConstraint':
        targets = row.get('targets') or [{'node': row['candidate_target'], 'weight': 1.0}]
        handle = row['joint']
        sources = [cmds.connectionInfo(handle + '.poleVector' + axis,
                                       sourceFromDestination=True) for axis in 'XYZ']
        if any(sources):
            nodes = {core._unique(source.split('.', 1)[0]) for source in sources if source}
            if len(sources) != 3 or not all(sources) or len(nodes) != 1:
                raise ValueError('Cannot replace a partial or mixed pole-vector connection')
            existing = next(iter(nodes))
            if cmds.nodeType(existing) != 'poleVectorConstraint' or not row.get('replaceExisting'):
                raise ValueError('Pole-vector destination is occupied and replacement is not authorized')
            expected_outputs = {handle + '.poleVector' + axis for axis in 'XYZ'}
            actual_outputs = set()
            for axis in 'XYZ':
                actual_outputs.update(cmds.listConnections(
                    existing + '.constraintTranslate' + axis,
                    source=False, destination=True, plugs=True) or [])
            if actual_outputs != expected_outputs:
                raise ValueError('Existing pole-vector constraint has additional outputs; refusing replacement')
            cmds.delete(existing)
        args = [target['node'] for target in targets] + [row['joint']]
        made = cmds.poleVectorConstraint(*args, name=row['name'] + '_constraint')[0]
        aliases = cmds.poleVectorConstraint(made, query=True, weightAliasList=True) or []
        if len(aliases) != len(targets):
            raise ValueError('Created pole-vector target weight count differs')
        for alias, target in zip(aliases, targets):
            cmds.setAttr(made + '.' + alias, float(target.get('weight', 1.0)))
        rest = row.get('reference_rest_position')
        if rest is not None:
            attr = 'restPosition' if cmds.attributeQuery('restPosition', node=made, exists=True) else 'rst'
            cmds.setAttr(made + '.' + attr, *[float(value) for value in rest], type='double3')
        if not additional_present(row):
            raise ValueError('Created pole-vector connection failed verification')
        return made
    keys = row['reference_keys_degrees']
    if len(keys) != 3 or row.get('reference_curve_tangent_code') != 18:
        raise ValueError('Unsupported driven-key reference data')
    for driver, value in keys:
        cmds.setDrivenKeyframe(row['destination'], currentDriver=row['source'],
                               driverValue=driver, value=value,
                               inTangentType='auto', outTangentType='auto', insertBlend=False)
    curves = cmds.listConnections(row['destination'], source=True, destination=False,
                                  type='animCurve', skipConversionNodes=True) or []
    if len(curves) != 1:
        raise ValueError('Could not verify one driven-key animation curve')
    cmds.keyTangent(curves[0], edit=True, weightedTangents=False)
    if not additional_present(row):
        raise ValueError('Created driven-key connection failed verification')
    return curves[0]


def restore_additional_with_undo(row, pose_nodes):
    nodes = sorted(set(pose_nodes) | ({row['joint']} if row['type'] == 'poleVectorConstraint' else set()))
    before = pose_snapshot(nodes)
    token = 'ThreeGroupAdditional_' + uuid.uuid4().hex
    error = None
    cmds.undoInfo(openChunk=True, chunkName=token)
    try:
        marker = cmds.createNode('network', name='threeGroupAdditionalUndoMarker#')
        made = create_additional(row)
        cmds.delete(marker)
        changed = changed_pose(before, pose_snapshot(nodes))
        if changed:
            raise ValueError('Pose changed: ' + ', '.join(changed[:5]))
    except Exception as exc:
        error = exc
    finally:
        cmds.undoInfo(closeChunk=True)
    if error is None:
        return made
    if cmds.undoInfo(query=True, undoQueueEmpty=True) or cmds.undoInfo(query=True, undoName=True) != token:
        raise RuntimeError('Undo chunk could not be identified; import stopped: ' + str(error))
    cmds.undo()
    changed = changed_pose(before, pose_snapshot(nodes))
    if changed:
        raise RuntimeError('Undo did not restore monitored pose: ' + ', '.join(changed[:5]))
    raise ValueError(str(error) + ' (undone; not imported)')


def restore_one_with_undo(record, pose_nodes):
    """Keep one constraint only if all monitored world poses stay unchanged."""
    nodes = sorted(set(pose_nodes) | {record['joint']})
    before = pose_snapshot(nodes)
    token = 'ThreeGroupConstraint_' + uuid.uuid4().hex
    error = None
    cmds.undoInfo(openChunk=True, chunkName=token)
    try:
        # Guarantees a nonempty undo chunk, even if core validation fails.
        marker = cmds.createNode('network', name='threeGroupUndoMarker#')
        record = copy.deepcopy(record)
        old_constraint = record.pop('_replaceConstraint', None)
        record.pop('replaceExisting', None)
        if old_constraint:
            if not cmds.objExists(old_constraint):
                raise ValueError('Constraint selected for replacement no longer exists')
            cmds.delete(old_constraint)
        record['verifyPose'] = False  # The full joint/handle comparison below is authoritative.
        core._restore(record, rollback_on_error=False)
        cmds.delete(marker)
        changed = changed_pose(before, pose_snapshot(nodes))
        if changed:
            raise ValueError('Pose changed: ' + ', '.join(changed[:5]) +
                             (' (and {} more)'.format(len(changed)-5) if len(changed)>5 else ''))
    except Exception as exc:
        error = exc
    finally:
        cmds.undoInfo(closeChunk=True)
    if error is None:
        return
    # Never undo someone else's previous operation if the chunk was not recorded.
    if cmds.undoInfo(query=True, undoQueueEmpty=True) or cmds.undoInfo(query=True, undoName=True) != token:
        raise RuntimeError('Undo chunk could not be identified; import stopped. Original error: ' + str(error))
    cmds.undo()
    changed = changed_pose(before, pose_snapshot(nodes))
    if changed:
        raise RuntimeError('Undo did not restore the monitored pose; import stopped: ' + ', '.join(changed[:5]))
    raise ValueError(str(error) + ' (undone; not imported)')


class Dialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle('Three Group Constraint JSON'); self.resize(1100, 650)
        self.data = None; self.roots = {}; layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(
            'Select each group in Maya, then press its Set button. Preview before importing. '
            'Import is undone if any joint, IK handle, or transform local/world pose changes.'))
        for role in ('skeleton', 'system', 'control'):
            line=QtWidgets.QHBoxLayout(); line.addWidget(QtWidgets.QLabel(role.title()))
            field=QtWidgets.QLineEdit(); self.roots[role]=field; line.addWidget(field)
            b=QtWidgets.QPushButton('Set selected'); b.clicked.connect(lambda checked=False, r=role:self.set_root(r)); line.addWidget(b); layout.addLayout(line)
        for role, path in default_group_paths().items():
            self.roots[role].setText(path)
        json_line = QtWidgets.QHBoxLayout()
        json_line.addWidget(QtWidgets.QLabel('JSON'))
        self.json_path = QtWidgets.QLineEdit()
        self.json_path.setReadOnly(True)
        self.json_path.setText(DEFAULT_JSON)
        json_line.addWidget(self.json_path)
        layout.addLayout(json_line)
        line=QtWidgets.QHBoxLayout()
        for title,fn in [('Open JSON',self.load),('Export JSON',self.export),('Preview',self.preview),('Import valid rows',self.apply)]:
            button=QtWidgets.QPushButton(title);button.clicked.connect(fn);line.addWidget(button)
        layout.addLayout(line)
        self.output=QtWidgets.QPlainTextEdit();self.output.setReadOnly(True);layout.addWidget(self.output)
        if os.path.isfile(DEFAULT_JSON):
            self.load_path(DEFAULT_JSON)
    def set_root(self, role):
        selected=cmds.ls(selection=True,long=True) or []
        if len(selected)!=1 or cmds.nodeType(selected[0])!='transform': self.output.setPlainText('Select one transform group.');return
        self.roots[role].setText(selected[0])
    def export(self):
        try:
            roots={k:core._unique(v.text().strip()) for k,v in self.roots.items()}
            if len(set(roots.values())) != 3:
                raise ValueError('Choose three different groups.')
            path,_=QtWidgets.QFileDialog.getSaveFileName(self,'Export JSON',HERE,'JSON (*.json)')
            if not path:return
            count,skipped=export_groups(path,roots)
            self.output.setPlainText('Exported {} constraints. Skipped {} items; export {}.\n{}'.format(
                count,len(skipped),'INCOMPLETE' if skipped else 'completed for supported direct constraints', '\n'.join(skipped)))
        except (ValueError,RuntimeError,TypeError,OSError) as exc:self.output.setPlainText(str(exc))
    def load(self):
        path,_=QtWidgets.QFileDialog.getOpenFileName(self,'Open JSON',self.json_path.text().strip() or DEFAULT_JSON,'JSON (*.json)')
        if not path:return
        self.load_path(path)
    def load_path(self, path):
        try:
            with open(path,encoding='utf-8-sig') as f:data=json.load(f)
            if data.get('format')!='maya_three_group_constraints' or data.get('version')!=1:raise ValueError('Unsupported JSON format')
            available = {row.get('name') for row in data.get('constraints', [])}
            missing = [row.get('constraint') for row in data.get('required_relationships', [])
                       if row.get('constraint') not in available]
            if missing:
                raise ValueError('Required group2 relationships are missing: ' + ', '.join(missing))
            self.data=data
            self.json_path.setText(path)
            extra=data.get('additional_connections',[])
            pv=sum(1 for row in extra if row.get('type')=='poleVectorConstraint')
            driven=sum(1 for row in extra if row.get('type')=='drivenKey')
            partial = data.get('complete') is False
            policy = data.get('partial_policy') == 'mapped_rows_only'
            alignment = data.get('transform_alignment_contract') or {}
            notice = ('PARTIAL: only mapped rows can be imported; unresolved source items are not imported.\n'
                      if partial and policy else
                      'INCOMPLETE: this file has no partial-import policy; import is disabled.\n'
                      if partial else '')
            if alignment.get('right_joint_to_control_orientation_degrees') == 180.0:
                notice += ('ALIGNMENT POLICY: right-side control placements are expected 180 degrees '
                           'from their joints; this JSON contains constraint data only. Re-export '
                           'constraints after rebuilding the system or controls.\n')
            replace_pv = [row.get('name') for row in extra
                          if row.get('type') == 'poleVectorConstraint'
                          and row.get('replaceExisting')]
            if replace_pv:
                notice += ('POLE VECTOR REPLACEMENT: {} explicitly marked; each replacement is kept only '
                           'if the monitored rig pose remains unchanged.\n'.format(
                               ', '.join(replace_pv)))
            if data.get('requires_source_reexport_after_alignment'):
                notice += ('STALE SOURCE OFFSETS: marked group2 relationships compute maintainOffset '
                           'on import; other stored offsets remain subject to row-by-row preview and pose guard.\n')
            self.output.setPlainText('{}Loaded {}: {} constraints + {} additional connections ({} pole vector, {} driven key); {} source records skipped. Select all three groups and preview.'.format(notice,os.path.basename(path),len(data['constraints']),len(extra),pv,driven,len(data.get('skipped',[]))))
        except (ValueError,OSError,KeyError) as exc:self.output.setPlainText(str(exc))
    def collect(self):
        if not self.data:raise ValueError('Open the three-group JSON first.')
        roots={k:core._unique(v.text().strip()) for k,v in self.roots.items()}
        if len(set(roots.values()))!=3:raise ValueError('Choose three different groups.')
        rows=[]
        for rec in self.data['constraints']:
            try:rows.append((prepare(rec,self.data,roots),None,rec))
            except (ValueError,RuntimeError,KeyError,TypeError) as exc:
                message = str(exc)
                if message.startswith('CONNECTED'):
                    try:
                        differences = existing_targets_match(rec, self.data, roots, details=True)
                        if not differences:
                            message = ('PRESENT: targets, axes and weights match; scene-computed offset retained'
                                       if rec.get('offsetPolicy') == 'compute_on_import' else
                                       'PRESENT: type, ordered targets, axes, weights, offsets and settings match')
                        elif offsets_only(differences):
                            message = ('OFFSET_DIFFERENCE: existing type, ordered targets, axes and weight wiring match; '
                                       'offset/rest values differ and have not been replaced; ' + '; '.join(differences))
                        else:
                            message = 'CONNECTED: existing constraint differs; ' + '; '.join(differences)
                    except (ValueError,RuntimeError,KeyError,TypeError):
                        pass
                rows.append((None,message,rec))
        for rec in self.data.get('additional_connections', []):
            try:
                prepared = prepare_additional(rec, self.data, roots)
                if additional_present(prepared):
                    rows.append((None, 'PRESENT: matching pole-vector/driven-key graph and data', rec))
                else:
                    rows.append((prepared, None, rec))
            except (ValueError,RuntimeError,KeyError,TypeError) as exc:
                rows.append((None, str(exc), rec))
        return rows
    def preview(self):
        try:
            rows=self.collect(); lines=[]
            for rec,error,original in rows:
                status = ('PRESENT' if error and error.startswith('PRESENT:') else
                          'OFFSET_DIFFERENCE' if error and error.startswith('OFFSET_DIFFERENCE:') else
                          'BLOCKED' if error else 'READY')
                shown=rec or original
                if shown['type']=='drivenKey':
                    detail='{} <- {} | keys {}'.format(shown.get('destination'),shown.get('source'),shown.get('reference_keys_degrees'))
                elif shown['type']=='poleVectorConstraint':
                    targets=shown.get('targets') or [{'node':shown.get('candidate_target'),'weight':1.0}]
                    detail='{} <- {}'.format(shown.get('joint'),', '.join('{} (w={})'.format(t.get('node'),t.get('weight',1.0)) for t in targets))
                else:
                    detail='{} <- {} | axes {}'.format(shown.get('joint'),', '.join(t['node'] for t in shown['targets']),original['axes'])
                action = ('REPLACE {} with the requested group2 relation; pose guard will undo changes'
                          .format(rec['_replaceConstraint']) if rec and rec.get('_replaceConstraint')
                          else error or 'settings from JSON')
                lines.append('{} {} | {} | {}'.format(status,original['type'],detail,action))
            lines.append('\nSource extraction skipped: {}. Only explicitly marked same-type constraints can be replaced; pose guard checks every transform.'.format(len(self.data.get('skipped',[]))))
            lines.extend(self.data.get('skipped',[]));self.output.setPlainText('\n'.join(lines))
        except (ValueError,RuntimeError,KeyError,TypeError) as exc:self.output.setPlainText(str(exc))
    def apply(self):
        if (self.data and self.data.get('complete') is False and
                self.data.get('partial_policy') != 'mapped_rows_only'):
            self.output.setPlainText('Import stopped: this JSON is incomplete and does not explicitly support partial import. Open group2_three_group_import_partial.json for the mapped rows.')
            return
        try:rows=self.collect()
        except (ValueError,RuntimeError,KeyError,TypeError) as exc:self.output.setPlainText(str(exc));return
        if not cmds.undoInfo(query=True, state=True):
            self.output.setPlainText('Import stopped: Maya Undo must be enabled to protect the pose.');return
        try:
            roots=[core._unique(v.text().strip()) for v in self.roots.values()]
            nodes=set()
            for root in roots:
                descendants = cmds.listRelatives(root, allDescendents=True,
                                                 fullPath=True) or []
                for node in [root] + descendants:
                    if cmds.nodeType(node) in ('transform', 'joint', 'ikHandle'):
                        nodes.add(node)
            pose_nodes=sorted(nodes)
        except (ValueError,RuntimeError,TypeError) as exc:self.output.setPlainText('Pose monitoring failed: '+str(exc));return
        count=0;replaced=0;present=0;offset_differences=[];errors=[];stopped=False
        for rec,error,original in rows:
            if original['type'] in ('poleVectorConstraint','drivenKey'):
                continue
            if error:
                if error.startswith('PRESENT:'):present+=1
                elif error.startswith('OFFSET_DIFFERENCE:'):offset_differences.append(original['name']+': '+error)
                else:errors.append(original['name']+': '+error)
                continue
            try:
                restore_one_with_undo(rec,pose_nodes)
                count+=1
                if rec.get('_replaceConstraint'):
                    replaced+=1
            except ValueError as exc:errors.append(original['name']+': '+str(exc))
            except Exception as exc:
                errors.append(original['name']+': '+str(exc));stopped=True;break
        additional_count=0
        if not stopped:
            for rec,error,original in rows:
                if original['type'] not in ('poleVectorConstraint','drivenKey'):
                    continue
                if error:
                    if error.startswith('PRESENT:'):present+=1
                    elif error.startswith('OFFSET_DIFFERENCE:'):offset_differences.append(original['name']+': '+error)
                    else:errors.append(original['name']+': '+error)
                    continue
                try:restore_additional_with_undo(rec,pose_nodes);additional_count+=1
                except ValueError as exc:errors.append(original['name']+': '+str(exc))
                except Exception as exc:
                    errors.append(original['name']+': '+str(exc));stopped=True;break
        self.output.setPlainText('Imported {}; replaced existing {}; additional connections {}; already present {}; offset/rest differences {}; blocked/undone {}. Each item has its own Undo step; any transform change undoes that item.\n{}\n{}'.format(count,replaced,additional_count,present,len(offset_differences),len(errors),'IMPORT STOPPED. ' if stopped else '', '\n'.join(errors), '\n'.join(offset_differences)))

_dialog=None
def show():
    global _dialog
    if _dialog:_dialog.close();_dialog.deleteLater()
    ptr=OpenMayaUI.MQtUtil.mainWindow();_dialog=Dialog(wrapInstance(int(ptr),QtWidgets.QWidget) if ptr else None);_dialog.show();return _dialog
show()
