"""Isolated tests for the Maya-independent FK/IK support code."""
import ast
import json
import math
import re
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / 'controller' / 'seamless_fkik_builder.py'
REFERENCE = SOURCE.with_name('build_controls_from_scene_reference.py')


def load_functions(*names, **injected):
    tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
    nodes = [node for node in tree.body
             if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names]
    assert len(nodes) == len(names), 'Missing implementation: ' + ', '.join(names)
    namespace = {'math': math, **injected}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), namespace)
    return namespace


class FakeMaya:
    def __init__(self):
        self.values = {'|rig|control.translateX': 4.0, '|rig|control.rotateY': 20.0}
        self.backup = None
        self.keys = []
        self.fail_on = None
        self.undo_enabled = True

    def ls(self, name, **kwargs):
        return ['|rig|control'] if name == 'uuid-1' else []

    def objExists(self, plug):
        return plug in self.values

    def getAttr(self, plug, **kwargs):
        return True if kwargs.get('settable') else self.values[plug]

    def setAttr(self, plug, value):
        if plug == self.fail_on:
            raise RuntimeError('simulated set failure')
        self.values[plug] = value

    def setKeyframe(self, plug):
        self.keys.append(plug)

    def undoInfo(self, **kwargs):
        if kwargs.get('query') and kwargs.get('state'):
            return self.undo_enabled
        if kwargs.get('openChunk'):
            self.backup = self.values.copy()

    def undo(self):
        self.values = self.backup
        self.keys.clear()


class PoseRestoreTests(unittest.TestCase):
    def setUp(self):
        self.cmds = FakeMaya()
        namespace = load_functions('seamless_prepare_pose_restore', 'seamless_apply_pose',
                                   cmds=self.cmds)
        self.apply = namespace['seamless_apply_pose']
        self.snapshot = [{'uuid': 'uuid-1', 'values': {'translateX': 8.0, 'rotateY': 45.0}}]

    def test_restores_with_optional_keys(self):
        self.apply(self.snapshot, key=True)
        self.assertEqual(self.cmds.values['|rig|control.translateX'], 8)
        self.assertEqual(self.cmds.values['|rig|control.rotateY'], 45)
        self.assertEqual(len(self.cmds.keys), 2)

    def test_preflight_prevents_partial_restore(self):
        self.snapshot[0]['values']['missing'] = 1
        with self.assertRaises(ValueError):
            self.apply(self.snapshot, key=False)
        self.assertEqual(self.cmds.values['|rig|control.translateX'], 4)

    def test_failure_undoes_prior_changes(self):
        self.cmds.fail_on = '|rig|control.rotateY'
        with self.assertRaises(RuntimeError):
            self.apply(self.snapshot, key=False)
        self.assertEqual(self.cmds.values['|rig|control.translateX'], 4)

    def test_refuses_changes_when_undo_is_disabled(self):
        self.cmds.undo_enabled = False
        with self.assertRaises(ValueError):
            self.apply(self.snapshot, key=False)
        self.assertEqual(self.cmds.values['|rig|control.translateX'], 4)


class PoseLibraryTests(unittest.TestCase):
    def setUp(self):
        namespace = load_functions('seamless_pose_library_update', 'seamless_pose_library_get',
                                   json=json)
        self.update = namespace['seamless_pose_library_update']
        self.get = namespace['seamless_pose_library_get']
        self.pose = [{'uuid': 'uuid-1', 'values': {'translateX': 5.0}}]

    def test_multiple_named_poses_survive_json_roundtrip(self):
        data = self.update('', 'original', self.pose)
        data = self.update(data, 'jump', self.pose)
        self.assertEqual(self.get(data, 'original'), self.pose)
        self.assertEqual(self.get(data, 'jump'), self.pose)

    def test_invalid_library_and_missing_name_fail(self):
        with self.assertRaises(ValueError):
            self.get('{bad json', 'jump')
        with self.assertRaises(ValueError):
            self.update('', ' ', self.pose)
        with self.assertRaises(KeyError):
            self.get('{}', 'unknown')

    def test_filter_pose_to_selected_controls_without_touching_others(self):
        filter_pose = load_functions('seamless_filter_pose')['seamless_filter_pose']
        full = [{'uuid': 'arm', 'values': {'rotateX': 10}},
                {'uuid': 'leg', 'values': {'rotateX': 20}}]
        self.assertEqual(filter_pose(full, ['arm']), [full[0]])
        with self.assertRaises(ValueError):
            filter_pose(full, [])
        with self.assertRaises(ValueError):
            filter_pose(full, ['other'])

    def test_control_scope_includes_limb_switch_and_foot_controls_only(self):
        scope = load_functions('seamless_limb_control_names')['seamless_limb_control_names']
        items = [{'name': 'fk', 'area': 'L_Leg_FK'}, {'name': 'ankle', 'area': 'L_Leg_IK'},
                 {'name': 'roll', 'area': 'L_Leg_IK'}, {'name': 'ball', 'area': 'L_Leg_IK'},
                 {'name': 'switch', 'area': 'L_Leg'}, {'name': 'other', 'area': 'R_Leg_IK'},
                 {'name': 'global', 'area': 'GLOBAL'}]
        self.assertEqual(scope(items, 'L_', 'Leg'), ['fk', 'ankle', 'roll', 'ball', 'switch'])

    def test_keep_placement_only_excludes_root_and_motion_not_cog(self):
        scope = load_functions('seamless_placement_control_names')['seamless_placement_control_names']
        items = [{'name': 'M_root', 'area': 'GLOBAL'}, {'name': 'M_motion', 'area': 'GLOBAL'},
                 {'name': 'M_cog', 'area': 'GLOBAL'}, {'name': 'limb', 'area': 'L_Arm_FK'}]
        self.assertEqual(scope(items), ['M_root', 'M_motion'])


class MatrixComparisonTests(unittest.TestCase):
    def setUp(self):
        self.compare = load_functions('seamless_world_matrices_match')['seamless_world_matrices_match']
        self.identity = [1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.]

    def test_detects_translation_and_rotation_change(self):
        self.assertTrue(self.compare(self.identity, list(self.identity)))
        translated = list(self.identity)
        translated[12] = .01
        self.assertFalse(self.compare(self.identity, translated))
        rotated = list(self.identity)
        rotated[1] = .01
        self.assertFalse(self.compare(self.identity, rotated))

    def test_rejects_bad_matrix_and_nonfinite_values(self):
        with self.assertRaises(ValueError):
            self.compare([0], self.identity)
        bad = list(self.identity)
        bad[5] = float('nan')
        with self.assertRaises(ValueError):
            self.compare(bad, self.identity)


class MatchingMatrixTests(unittest.TestCase):
    def setUp(self):
        self.match = load_functions('seamless_control_target_matrix')['seamless_control_target_matrix']
        self.identity = [1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.]

    def test_preserves_control_to_driven_offset(self):
        control, driven, target = [list(self.identity) for _ in range(3)]
        control[12], driven[12], target[12] = 3, 2, 10
        result = self.match(control, driven, target)
        self.assertAlmostEqual(result[12], 11)

    def test_rejects_singular_driven_matrix(self):
        singular = list(self.identity)
        singular[0] = 0
        with self.assertRaises(ValueError):
            self.match(self.identity, singular, self.identity)

    def test_preserves_rotation_offset(self):
        driven = [0., 1., 0., 0., -1., 0., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.]
        target = list(self.identity)
        target[12] = 4.
        result = self.match(driven, driven, target)
        for actual, expected in zip(result, target):
            self.assertAlmostEqual(actual, expected)


class PoleVectorTests(unittest.TestCase):
    def setUp(self):
        self.position = load_functions('seamless_pole_vector_position')['seamless_pole_vector_position']

    def test_bent_limb_uses_bend_direction(self):
        self.assertEqual(self.position((0, 0, 0), (1, 1, 0), (2, 0, 0), (1, -3, 0), 2),
                         (1., 2., 0.))

    def test_straight_limb_retains_existing_side(self):
        self.assertEqual(self.position((0, 0, 0), (1, 0, 0), (2, 0, 0), (1, 0, -3), 2),
                         (1., 0., -2.))

    def test_undefined_direction_is_rejected(self):
        with self.assertRaises(ValueError):
            self.position((0, 0, 0), (1, 0, 0), (2, 0, 0), (1, 0, 0))


class FakeFkMaya:
    def __init__(self):
        identity = [1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1.]
        self.matrices = {name: list(identity) for name in ('ctrl', 'fk', 'driver')}
        self.matrices['driver'][12] = 10.
        self.switch = 1.
        self.backup = None
        self.keys = []

    def xform(self, node, **kwargs):
        if kwargs.get('query'):
            return list(self.matrices[node])
        self.matrices[node] = list(kwargs['matrix'])
        if node == 'ctrl':
            self.matrices['fk'] = list(kwargs['matrix'])

    def getAttr(self, plug, **kwargs):
        return True if kwargs.get('settable') else self.switch

    def setAttr(self, plug, value):
        self.switch = value
        if value == 0:
            self.matrices['driver'] = list(self.matrices['fk'])

    def setKeyframe(self, plug):
        self.keys.append(plug)

    def undoInfo(self, **kwargs):
        if kwargs.get('query') and kwargs.get('state'):
            return True
        if kwargs.get('openChunk'):
            self.backup = ({k: list(v) for k, v in self.matrices.items()}, self.switch)

    def undo(self):
        self.matrices, self.switch = self.backup
        self.keys.clear()


class FkSwitchTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeFkMaya()
        names = ('seamless_control_target_matrix', 'seamless_world_matrices_match', 'seamless_switch_fk')
        self.switch = load_functions(*names, cmds=self.fake)['seamless_switch_fk']

    def test_matches_pose_and_sets_switch(self):
        self.switch('switch.IK_FK_Switch', [('ctrl', 'fk', 'driver')], ['driver'], key=True)
        self.assertEqual(self.fake.switch, 0.)
        self.assertAlmostEqual(self.fake.matrices['driver'][12], 10.)
        self.assertIn('switch.IK_FK_Switch', self.fake.keys)

    def test_rolls_back_if_driven_pose_does_not_match(self):
        self.fake.matrices['fk'][12] = 1.
        with self.assertRaises(ValueError):
            self.switch('switch.IK_FK_Switch', [('ctrl', 'fk', 'driver')], ['driver'])
        self.assertEqual(self.fake.switch, 1.)
        self.assertEqual(self.fake.matrices['driver'][12], 10.)


class FakeIkMaya(FakeFkMaya):
    def __init__(self):
        super().__init__()
        self.switch = 0.

    def setAttr(self, plug, value):
        self.switch = value
        if value == 1:
            self.matrices['driver'] = list(self.matrices['fk'])


class IkSwitchTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeIkMaya()
        names = ('seamless_control_target_matrix', 'seamless_world_matrices_match',
                 'seamless_pole_vector_position', 'seamless_switch_ik')
        self.switch = load_functions(*names, cmds=self.fake)['seamless_switch_ik']

    def test_matches_end_control_before_switching(self):
        self.switch('switch.IK_FK_Switch', [('ctrl', 'fk', 'driver')], ['driver'])
        self.assertEqual(self.fake.switch, 1.)
        self.assertAlmostEqual(self.fake.matrices['driver'][12], 10.)

    def test_pole_vector_is_restored_after_end_control_moves(self):
        fake = self.fake
        fake.points = {'start': (0, 0, 0), 'middle': (1, 1, 0), 'driver': (2, 0, 0),
                       'pv': (1, 3, 0)}
        base_xform = fake.xform
        def xform(node, **kwargs):
            if kwargs.get('query') and kwargs.get('translation'):
                return fake.points[node]
            if node == 'pv' and 'translation' in kwargs:
                fake.points[node] = tuple(kwargs['translation'])
                return
            result = base_xform(node, **kwargs)
            if node == 'ctrl' and not kwargs.get('query'):
                fake.points['pv'] = (1, -100, 0)  # ankle-following placement moved
            return result
        fake.xform = xform
        self.switch('switch.IK_FK_Switch', [('ctrl', 'fk', 'driver')], ['driver'],
                    pole=('pv', 'start', 'middle', 'driver'))
        self.assertEqual(fake.points['pv'], (1., 3., 0.))

    def test_undoes_failed_verification(self):
        self.fake.matrices['fk'][12] = 1.
        with self.assertRaises(ValueError):
            self.switch('switch.IK_FK_Switch', [('ctrl', 'fk', 'driver')], ['driver'], passes=1)
        self.assertEqual(self.fake.switch, 0.)
        self.assertAlmostEqual(self.fake.matrices['driver'][12], 10.)


class ButtonActionTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        metadata = {'limbs': [{'switch': 'switch', 'fk': [['ctrl', 'fk', 'driver']],
                               'ik': [['ctrl', 'ik', 'driver']], 'observe': ['driver'],
                               'pole': ['pv', 'start', 'middle', 'driver'], 'controls': ['ctrl']}],
                    'controls': ['ctrl', 'global', 'other'], 'global_controls': ['global']}
        original = [{'uuid': 'ctrl', 'values': {'rotateX': 1}},
                    {'uuid': 'global', 'values': {'translateX': 3}},
                    {'uuid': 'other', 'values': {'rotateX': 8}}]
        class Cmds:
            _mca_seamless_key = True
            def getAttr(inner, plug):
                return (json.dumps(metadata) if plug.endswith('.mcaSeamlessRig') else
                        json.dumps({'original': original, 'preset': original}))
            def setAttr(inner, plug, value, **kwargs):
                inner.saved = (plug, value)
        self.choices = []
        self.cmds = Cmds()
        class MessageBox:
            @staticmethod
            def warning(*args):
                raise AssertionError('Unexpected UI error: ' + str(args))
        class Qt:
            QMessageBox = MessageBox
            class QInputDialog:
                @staticmethod
                def getItem(*args): return self.choices.pop(0), True
                @staticmethod
                def getText(*args): return self.choices.pop(0), True
        def switch_fk(*args, **kwargs):
            self.calls.append(('FK', args, kwargs))
        def switch_ik(*args, **kwargs):
            self.calls.append(('IK', args, kwargs))
        def apply_pose(*args, **kwargs):
            self.calls.append(('RESTORE', args, kwargs))
        ns = load_functions('seamless_execute_action', 'seamless_filter_pose', 'seamless_pose_library_update',
                            json=json, cmds=self.cmds, QtWidgets=Qt,
                            _seamless_node=lambda identifier: '|' + identifier,
                            _seamless_uuid=lambda node: node.lstrip('|'),
                            seamless_capture_pose=lambda nodes: [{'uuid': node.lstrip('|'), 'values': {}} for node in nodes],
                            seamless_switch_fk=switch_fk, seamless_switch_ik=switch_ik,
                            seamless_apply_pose=apply_pose,
                            seamless_pose_library_get=lambda library, name: json.loads(library)[name])
        self.execute = ns['seamless_execute_action']

    def test_fk_and_ik_buttons_dispatch_to_matching_limb(self):
        self.execute(('rig', 0, 'FK'), [])
        self.execute(('rig', 0, 'IK'), [])
        self.assertEqual([call[0] for call in self.calls], ['FK', 'IK'])
        self.assertEqual(self.calls[0][1][0], '|switch.IK_FK_Switch')
        self.assertEqual(self.calls[1][2]['pole'], ('|pv', '|start', '|middle', '|driver'))
        self.assertTrue(self.calls[0][2]['key'])

    def test_restore_button_dispatches_original(self):
        self.execute(('rig', 0, 'RESTORE'), [])
        self.assertEqual(self.calls[0][0], 'RESTORE')
        self.assertEqual([entry['uuid'] for entry in self.calls[0][1][0]], ['ctrl'])

    def test_global_reset_can_keep_character_placement(self):
        self.choices.append('Body only (keep global placement)')
        self.execute(('rig', None, 'RESET_ALL'), [])
        self.assertEqual([entry['uuid'] for entry in self.calls[0][1][0]], ['ctrl', 'other'])

    def test_global_reset_can_include_character_placement(self):
        self.choices.append('All controls (including global placement)')
        self.execute(('rig', None, 'RESET_ALL'), [])
        self.assertEqual([entry['uuid'] for entry in self.calls[0][1][0]], ['ctrl', 'global', 'other'])

    def test_selected_bookmark_saves_only_prior_selected_rig_controls(self):
        self.choices.extend(['Save selected controls', 'hand'])
        self.execute(('rig', None, 'BOOKMARK'), ['|ctrl', '|unrelated'])
        self.assertEqual(json.loads(self.cmds.saved[1])['hand'], [{'uuid': 'ctrl', 'values': {}}])

    def test_bookmark_applies_only_prior_selected_controls(self):
        self.choices.extend(['Load bookmark', 'preset', 'Selected controls only'])
        self.execute(('rig', None, 'BOOKMARK'), ['|other'])
        self.assertEqual([entry['uuid'] for entry in self.calls[0][1][0]], ['other'])


class RigMetadataTests(unittest.TestCase):
    def test_arm_bindings_and_original_pose_are_saved(self):
        class Cmds:
            def __init__(self): self.values = {}
            def attributeQuery(self, *args, **kwargs): return False
            def addAttr(self, *args, **kwargs): pass
            def setAttr(self, plug, value, **kwargs): self.values[plug] = value
            def xform(self, *args, **kwargs): return [0.0, 0.0, 0.0]
        cmds = Cmds()
        controls = []
        for role in ('sholder', 'elbow', 'wrist'):
            controls.append({'name': 'L_' + role + '_FK', 'node': 'drv_' + role,
                             'system_fk_joint': 'fk_' + role, 'area': 'L_Arm_FK', 'style': 'fk'})
        controls.extend([
            {'name': 'L_wrist_IK', 'node': 'drv_wrist', 'system_ik_joint': 'ik_wrist',
             'area': 'L_Arm_IK', 'style': 'ik'},
            {'name': 'L_elbow_IK', 'node': 'drv_elbow', 'area': 'L_Arm_IK', 'style': 'locator',
             'ctrl_name': 'L_elbow_IK_ctl'},
            {'name': 'L_Arm_IK_FK_switch', 'node': 'drv_sholder', 'area': 'L_Arm', 'style': 'switch',
             'ctrl_name': 'L_arm_IK_FK_switch',
             'joint_blend_links': [{'driver': 'drv_' + role} for role in ('sholder', 'elbow', 'wrist')]},
        ])
        namespace = load_functions('seamless_initialize_rig', 'seamless_pose_library_update',
                                   'seamless_limb_control_names', 'seamless_placement_control_names',
                                   cmds=cmds, json=json, re=re,
                                   _resolve_descendant=lambda root, name: name,
                                   _seamless_uuid=lambda node: node,
                                   seamless_create_global_buttons=lambda parent, size, position=None: {'RESET_ALL': 'globalR', 'BOOKMARK': 'globalB'},
                                   seamless_capture_pose=lambda nodes: [{'uuid': 'saved', 'values': {}}])
        namespace['seamless_initialize_rig']('root', controls, 'system')
        metadata = json.loads(cmds.values['root.mcaSeamlessRig'])
        self.assertEqual(len(metadata['limbs'][0]['fk']), 3)
        self.assertEqual(set(metadata['limbs'][0]['buttons']), {'FK', 'IK', 'RESTORE'})
        self.assertEqual(metadata['global_buttons'], {'RESET_ALL': 'globalR', 'BOOKMARK': 'globalB'})
        self.assertIn('L_wrist_IK_ctl', metadata['limbs'][0]['controls'])
        self.assertIn('original', json.loads(cmds.values['root.mcaSeamlessPoses']))

    def test_leg_records_roll_ball_and_all_driven_joints(self):
        class Cmds:
            def __init__(self): self.values = {}
            def attributeQuery(self, *args, **kwargs): return False
            def addAttr(self, *args, **kwargs): pass
            def setAttr(self, plug, value, **kwargs): self.values[plug] = value
            def xform(self, *args, **kwargs): return [0.0, 0.0, 0.0]
        cmds = Cmds()
        controls = [{'name': 'R_' + role + '_FK', 'node': 'drv_' + role,
                     'system_fk_joint': 'fk_' + role, 'area': 'R_Leg_FK', 'style': 'fk'}
                    for role in ('hip', 'knee', 'ankle')]
        controls.extend([
            {'name': 'R_ankle_IK', 'node': 'drv_ankle', 'system_ik_joint': 'ik_ankle',
             'area': 'R_Leg_IK', 'style': 'foot', 'ctrl_name': 'R_ankle_ctl'},
            {'name': 'R_ball_IK', 'node': 'drv_ball', 'system_ik_joint': 'ik_ball',
             'area': 'R_Leg_IK', 'style': 'toe', 'ctrl_name': 'R_ball_IK_ctl_grp'},
            {'name': 'R_foot_roll_IK', 'node': 'drv_ankle', 'area': 'R_Leg_IK',
             'style': 'roll', 'ctrl_name': 'R_IK_roll_ctl'},
            {'name': 'R_Leg_PV', 'node': 'drv_knee', 'area': 'R_Leg_IK',
             'style': 'locator', 'ctrl_name': 'R_Leg_PV_ctl'},
            {'name': 'R_Leg_IK_FK_switch', 'node': 'drv_hip', 'area': 'R_Leg', 'style': 'switch',
             'ctrl_name': 'R_Leg_IK_FK_switch_ctl',
             'joint_blend_links': [{'driver': 'drv_' + role}
                                   for role in ('hip', 'knee', 'ankle', 'ball', 'toe')]},
        ])
        ns = load_functions('seamless_initialize_rig', 'seamless_pose_library_update',
                            'seamless_limb_control_names', 'seamless_placement_control_names',
                            cmds=cmds, json=json, re=re,
                            _resolve_descendant=lambda root, name: name,
                            _seamless_uuid=lambda node: node,
                            seamless_create_global_buttons=lambda parent, size, position=None: {'RESET_ALL': 'globalR', 'BOOKMARK': 'globalB'},
                            seamless_capture_pose=lambda nodes: [])
        ns['seamless_initialize_rig']('root', controls, 'system')
        limb = json.loads(cmds.values['root.mcaSeamlessRig'])['limbs'][0]
        self.assertEqual([binding[0] for binding in limb['ik']],
                         ['R_ankle_ctl', 'R_IK_roll_ctl', 'R_ball_IK_ctl_grp'])
        self.assertIn('drv_toe', limb['observe'])
        self.assertTrue({'R_ankle_ctl', 'R_IK_roll_ctl', 'R_ball_IK_ctl_grp'} <= set(limb['controls']))

    def test_global_buttons_use_head_bounds_and_root_parent(self):
        class Cmds:
            def __init__(self): self.parents = []; self.attrs = {}
            def attributeQuery(self, *args, **kwargs): return False
            def addAttr(self, *args, **kwargs): pass
            def setAttr(self, plug, value, **kwargs): self.attrs[plug] = value
            def exactWorldBoundingBox(self, node):
                self.head = node
                return [-1, 0, -2, 1, 4, 2]
        cmds = Cmds()
        controls = [
            {'name': 'M_cog', 'node': 'pelvis', 'area': 'GLOBAL', 'style': 'cog', 'ctrl_name': 'M_cog_CTL'},
            {'name': 'M_neck_FK', 'node': 'neck_jnt', 'area': 'BODY', 'style': 'body',
             'ctrl_name': 'M_neck_FK_ctl'},
        ]
        ns = load_functions('seamless_initialize_rig', 'seamless_pose_library_update',
                            'seamless_limb_control_names', 'seamless_placement_control_names',
                            cmds=cmds, json=json, re=re,
                            _resolve_descendant=lambda root, name: name,
                            _seamless_uuid=lambda node: node,
                            seamless_create_global_buttons=lambda parent, size, position:
                                {'RESET_ALL': parent + '|reset', 'BOOKMARK': parent + '|bookmark',
                                 'position': position},
                            seamless_capture_pose=lambda nodes: [])
        ns['seamless_initialize_rig']('CONTROLS', controls, 'SYSTEM', size=2)
        metadata = json.loads(cmds.attrs['CONTROLS.mcaSeamlessRig'])
        self.assertEqual(cmds.head, 'M_neck_FK_ctl')
        self.assertEqual(metadata['global_buttons']['position'], [0.0, 6.0, 0.0])
        self.assertTrue(all(node.startswith('CONTROLS|') for node in metadata['global_buttons'].values()
                            if node != [0.0, 6.0, 0.0]))


class ActivationTests(unittest.TestCase):
    def test_activation_repositions_saved_buttons_above_neck_control(self):
        class Cmds:
            def __init__(self): self.moved = []
            def ls(self, pattern, **kwargs): return ['|rig.mcaSeamlessRig']
            def getAttr(self, plug):
                return json.dumps({'version': 2, 'controls': ['neck'], 'limbs': [],
                                   'global_buttons': {'RESET_ALL': 'reset', 'BOOKMARK': 'bookmark'}})
            def xform(self, node, **kwargs):
                if 'translation' in kwargs: self.moved.append((node, kwargs['translation']))
                return [0, 0, 0]
            def exactWorldBoundingBox(self, node):
                self.head = node
                return [-1, 0, -2, 1, 10, 2]
        class Dispatcher:
            def __init__(self, handler): pass
            def register(self, *args): pass
            def start(self): pass
        cmds = Cmds()
        ns = load_functions('seamless_activate', '_seamless_reposition_global_buttons',
                            cmds=cmds, json=json,
                            SeamlessMeshClickDispatcher=Dispatcher,
                            seamless_execute_action=lambda *args: None,
                            _seamless_uuid=lambda node: 'root-id',
                            _seamless_node=lambda identifier: {'neck': '|rig|M_neck_FK_ctl',
                                                               'reset': '|rig|reset',
                                                               'bookmark': '|rig|bookmark'}[identifier],
                            leaf=lambda node: node.rsplit('|', 1)[-1])
        ns['seamless_activate']()
        self.assertEqual(cmds.head, '|rig|M_neck_FK_ctl')
        self.assertEqual(cmds.moved, [('|rig|reset', (-2.5, 11.2, 0.0)),
                                      ('|rig|bookmark', (2.5, 11.2, 0.0))])

    def test_discovers_rigs_from_attribute_plugs(self):
        class Cmds:
            def ls(self, pattern, **kwargs):
                self.assert_pattern = pattern
                if not kwargs.get('recursive'):
                    return []
                return [] if kwargs.get('objectsOnly') else ['|rig.mcaSeamlessRig']
            def getAttr(self, plug):
                if plug != '|rig.mcaSeamlessRig':
                    raise AssertionError('Expected a node attribute: ' + plug)
                return json.dumps({'version': 2, 'limbs': [{'buttons': {'FK': 'button'}}],
                                   'global_buttons': {'RESET_ALL': 'reset', 'BOOKMARK': 'bookmark'}})
            def exactWorldBoundingBox(self, node): return [0, 0, 0, 2, 5, 2]
            def xform(self, node, **kwargs):
                if kwargs.get('translation') is not None:
                    self.moved.append((node, kwargs['translation']))
                return [0, 0, 0]
        class Dispatcher:
            def __init__(self, handler): self.actions = []
            def register(self, node, action): self.actions.append((node, action))
            def start(self): pass
        cmds = Cmds()
        cmds.moved = []
        namespace = load_functions('seamless_activate', '_seamless_reposition_global_buttons',
                                   cmds=cmds, json=json,
                                   SeamlessMeshClickDispatcher=Dispatcher,
                                   seamless_execute_action=lambda payload: None,
                                   _seamless_uuid=lambda node: 'root-id',
                                   _seamless_node=lambda identifier: '|' + identifier,
                                   leaf=lambda node: node.rsplit('|', 1)[-1])
        dispatcher = namespace['seamless_activate']()
        self.assertEqual(dispatcher.actions, [('|button', ('root-id', 0, 'FK')),
                                              ('|reset', ('root-id', None, 'RESET_ALL')),
                                              ('|bookmark', ('root-id', None, 'BOOKMARK'))])
        self.assertAlmostEqual(cmds.moved[0][1][0], 0.1)
        self.assertAlmostEqual(cmds.moved[1][1][0], 1.9)
        self.assertEqual(cmds.moved[0][1][1:], (6.0, 1.0))
        self.assertEqual(cmds.moved[1][1][1:], (6.0, 1.0))

    def test_upgrade_retains_bookmarks_and_hides_old_limb_bookmark_buttons(self):
        class Cmds:
            def __init__(self): self.values = {}; self.chunks = []
            def undoInfo(self, **kwargs):
                if kwargs.get('query'): return True
                self.chunks.append(kwargs)
            def getAttr(self, plug, **kwargs): return True
            def setAttr(self, plug, value, **kwargs): self.values[plug] = value
            def createNode(self, *args, **kwargs): return '|buttons'
            def xform(self, *args, **kwargs): return [0.0, 0.0, 0.0]
            def undo(self): raise AssertionError('Unexpected undo')
        cmds = Cmds()
        old = {'version': 1, 'controls': ['M_root_CTL', 'M_motion_CTL', 'M_cog_CTL',
                                         'L_hip_FK_ctl', 'L_hip_IK_ctl', 'L_ankle_ctl', 'switch', 'pv'],
               'limbs': [{'name': 'L_Leg_IK_FK_switch', 'switch': 'switch',
                          'fk': [['L_hip_FK_ctl', 'fk_jnt', 'driver']],
                          'ik': [['L_ankle_ctl', 'ik_jnt', 'driver']],
                          'pole': ['pv', 'driver', 'middle', 'end'], 'observe': ['driver'],
                          'buttons': {'FK': 'fkbutton', 'IK': 'ikbutton', 'RESTORE': 'reset', 'BOOKMARK': 'oldB'}}]}
        ns = load_functions('seamless_upgrade_v1', cmds=cmds, json=json, re=re,
                            _seamless_node=lambda identifier: '|' + identifier,
                            _seamless_uuid=lambda node: node.lstrip('|'),
                            leaf=lambda node: node.rsplit('|', 1)[-1],
                            seamless_create_global_buttons=lambda parent, size, position=None: {'RESET_ALL': '|newR', 'BOOKMARK': '|newB'})
        upgraded = ns['seamless_upgrade_v1']('|rig', old)
        self.assertEqual(upgraded['version'], 2)
        self.assertEqual(upgraded['global_controls'], ['M_root_CTL', 'M_motion_CTL'])
        self.assertIn('L_hip_IK_ctl', upgraded['limbs'][0]['controls'])
        self.assertNotIn('BOOKMARK', upgraded['limbs'][0]['buttons'])
        self.assertEqual(cmds.values['|oldB.visibility'], 0)
        self.assertIn('|rig.mcaSeamlessRig', cmds.values)

    def test_upgrade_undoes_if_new_button_creation_fails(self):
        class Cmds:
            def __init__(self): self.undone = False
            def undoInfo(self, **kwargs): return True
            def getAttr(self, *args, **kwargs): return True
            def createNode(self, *args, **kwargs): return '|temporary'
            def xform(self, *args, **kwargs): return [0.0, 0.0, 0.0]
            def undo(self): self.undone = True
        cmds = Cmds()
        def fail(parent, size, position=None): raise RuntimeError('creation failed')
        ns = load_functions('seamless_upgrade_v1', cmds=cmds, json=json, re=re,
                            _seamless_node=lambda identifier: '|' + identifier,
                            _seamless_uuid=lambda node: node.lstrip('|'),
                            leaf=lambda node: node.rsplit('|', 1)[-1],
                            seamless_create_global_buttons=fail)
        with self.assertRaises(RuntimeError):
            ns['seamless_upgrade_v1']('|rig', {'version': 1,
                                               'controls': ['M_root_CTL', 'M_motion_CTL', 'M_cog_CTL'],
                                               'limbs': []})
        self.assertTrue(cmds.undone)


class MeshDispatcherTests(unittest.TestCase):
    def test_selection_dispatch_can_repeat_and_ignores_other_objects(self):
        class Cmds:
            def __init__(self):
                self.selection = []
                self.live = False
            def ls(self, node=None, **kwargs):
                if kwargs.get('selection'): return list(self.selection)
                if kwargs.get('uuid'): return ['id-' + node]
                return [node]
            def listRelatives(self, node, **kwargs): return [node + '|shape']
            def nodeType(self, node): return 'transform'
            def select(self, node, **kwargs): self.selection = []
            def scriptJob(self, **kwargs):
                if 'exists' in kwargs: return self.live
                if 'kill' in kwargs: self.live = False; return None
                self.live = True
                return 7
        cmds = Cmds()
        dispatcher_type = load_functions('SeamlessMeshClickDispatcher', cmds=cmds)['SeamlessMeshClickDispatcher']
        calls = []
        dispatcher = dispatcher_type(lambda action, selection: calls.append((action, selection)))
        dispatcher.register('|button', 'FK')
        dispatcher.start()
        cmds.selection = ['|unrelated', '|other']
        dispatcher._selection_changed()
        for _ in range(2):
            cmds.selection = ['|button']
            dispatcher._selection_changed()
            self.assertEqual(cmds.selection, [])
        self.assertEqual(calls, [('FK', ['|unrelated', '|other']), ('FK', ['|unrelated', '|other'])])
        dispatcher.stop()
        self.assertFalse(cmds.live)


class SpineHandleTests(unittest.TestCase):
    def setUp(self):
        class Cmds:
            def __init__(self): self.handles = {}
            def ls(self, name=None, **kwargs):
                if kwargs.get('type') == 'ikHandle': return list(self.handles)
                return [name]
            def ikHandle(self, handle, **kwargs):
                item = self.handles[handle]
                if kwargs.get('solver'): return 'ikSplineSolver'
                if kwargs.get('startJoint'): return item[0]
                if kwargs.get('endEffector'): return handle + '_effector'
                raise AssertionError(kwargs)
            def listRelatives(self, effector, **kwargs):
                return [self.handles[effector.removesuffix('_effector')][1]]
        self.cmds = Cmds()
        self.find = load_functions('_spine_spline_handle', cmds=self.cmds,
                                   _ik_solver_type=lambda solver: solver)['_spine_spline_handle']
        self.chain = ['joint-{}'.format(index) for index in range(5)]

    def test_reuses_single_partial_handle_with_its_span(self):
        self.cmds.handles['existing'] = (self.chain[0], self.chain[3])
        self.assertEqual(self.find(self.chain), ('existing', 0, 3))

    def test_reuses_single_full_span(self):
        self.cmds.handles['existing'] = (self.chain[0], self.chain[-1])
        self.assertEqual(self.find(self.chain), ('existing', 0, 4))

    def test_rejects_multiple_overlapping_handles(self):
        self.cmds.handles = {'one': (self.chain[0], self.chain[2]),
                             'two': (self.chain[2], self.chain[4])}
        with self.assertRaises(ValueError):
            self.find(self.chain)

    def test_no_handle(self):
        self.assertIsNone(self.find(self.chain))


class SpineReferenceParityTests(unittest.TestCase):
    def test_spine_functions_and_build_blocks_match_reference(self):
        def parse(path):
            return ast.parse(path.read_text(encoding='utf-8'))
        original, target = parse(REFERENCE), parse(SOURCE)
        def function(tree, name):
            return next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
        for name in ('spine_chain', 'fit_spine_curve', '_connect_spine_curve'):
            self.assertEqual(ast.dump(function(original, name)), ast.dump(function(target, name)), name)
        self.assertFalse(any(isinstance(node, ast.FunctionDef) and node.name == '_copy_spine_input_curve'
                             for node in target.body))


if __name__ == '__main__':
    unittest.main()
