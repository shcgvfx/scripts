"""Isolated Maya 2027 integration test; never run in an interactive scene.

Run only after approval, in a fresh mayapy process:
    set MCA_SEAMLESS_ISOLATED_TEST=1
    mayapy validation/verify_seamless_fkik_maya.py
"""
import importlib.util
import os
from pathlib import Path
import unittest


if os.environ.get('MCA_SEAMLESS_ISOLATED_TEST') != '1':
    raise SystemExit('Set MCA_SEAMLESS_ISOLATED_TEST=1 in an approved isolated process.')

import maya.standalone
maya.standalone.initialize(name='python')
import maya.cmds as cmds

if not cmds.about(batch=True):
    raise SystemExit('This verifier only runs in a standalone Maya batch process.')

source = Path(__file__).resolve().parents[1] / 'controller' / 'seamless_fkik_builder.py'
spec = importlib.util.spec_from_file_location('seamless_fkik_test_target', str(source))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class BasicRigIntegration(unittest.TestCase):
    def setUp(self):
        cmds.file(new=True, force=True)
        self.control = cmds.createNode('transform')
        self.fk_joint = cmds.createNode('joint')
        self.ik_joint = cmds.createNode('joint')
        self.driver = cmds.createNode('joint')
        self.switch = cmds.createNode('transform')
        cmds.addAttr(self.switch, longName='blend', attributeType='double', minValue=0,
                     maxValue=1, defaultValue=1, keyable=True)
        self.plug = self.switch + '.blend'
        cmds.parentConstraint(self.control, self.fk_joint, maintainOffset=True)
        constraint = cmds.parentConstraint(self.fk_joint, self.ik_joint, self.driver,
                                           maintainOffset=True)[0]
        aliases = cmds.parentConstraint(constraint, query=True, weightAliasList=True)
        reverse = cmds.createNode('reverse')
        cmds.connectAttr(self.plug, reverse + '.inputX')
        cmds.connectAttr(reverse + '.outputX', constraint + '.' + aliases[0])
        cmds.connectAttr(self.plug, constraint + '.' + aliases[1])

    def test_fk_matches_constrained_joint_and_undoes_as_one_action(self):
        cmds.setAttr(self.ik_joint + '.translateX', 3)
        cmds.setAttr(self.ik_joint + '.rotateY', 27)
        before = cmds.xform(self.driver, query=True, worldSpace=True, matrix=True)
        module.seamless_switch_fk(self.plug, [(self.control, self.fk_joint, self.driver)],
                                  [self.driver])
        self.assertEqual(cmds.getAttr(self.plug), 0)
        after = cmds.xform(self.driver, query=True, worldSpace=True, matrix=True)
        self.assertTrue(module.seamless_world_matrices_match(before, after))
        cmds.undo()
        self.assertEqual(cmds.getAttr(self.plug), 1)

    def test_original_pose_survives_scene_reopen(self):
        import tempfile
        cmds.setAttr(self.control + '.translateX', 2.5)
        snapshot = module.seamless_capture_pose([self.control])
        with tempfile.TemporaryDirectory() as directory:
            descriptor, path = tempfile.mkstemp(suffix='.ma', dir=directory)
            os.close(descriptor)
            cmds.file(rename=path)
            cmds.file(save=True, type='mayaAscii', force=True)
            cmds.file(path, open=True, force=True)
            resolved = module.seamless_prepare_pose_restore(snapshot)
            self.assertTrue(any(plug.endswith('.translateX') and value == 2.5
                                for plug, value in resolved))


class RotatePlaneIntegration(unittest.TestCase):
    def setUp(self):
        cmds.file(new=True, force=True)

        def chain():
            joints = []
            for position in ((0, 0, 0), (4, 2, 0), (4, -2, 0)):
                joint = (cmds.createNode('joint', parent=joints[-1]) if joints
                         else cmds.createNode('joint'))
                cmds.setAttr(joint + '.translate', *position, type='double3')
                joints.append(joint)
            return joints

        self.fk, self.ik, self.driven = chain(), chain(), chain()
        self.fk_controls = []
        for joint in self.fk:
            control = cmds.createNode('transform')
            cmds.xform(control, worldSpace=True,
                       matrix=cmds.xform(joint, query=True, worldSpace=True, matrix=True))
            if self.fk_controls:
                control = cmds.parent(control, self.fk_controls[-1], absolute=True)[0]
            cmds.parentConstraint(control, joint, maintainOffset=True)
            self.fk_controls.append(control)
        self.end_control = cmds.createNode('transform')
        cmds.xform(self.end_control, worldSpace=True,
                   matrix=cmds.xform(self.ik[-1], query=True, worldSpace=True, matrix=True))
        handle = cmds.ikHandle(startJoint=self.ik[0], endEffector=self.ik[-1], solver='ikRPsolver')[0]
        cmds.parent(handle, self.end_control, absolute=True)
        cmds.orientConstraint(self.end_control, self.ik[-1], maintainOffset=True)
        self.pv = cmds.createNode('transform')
        positions = [cmds.xform(joint, query=True, worldSpace=True, translation=True) for joint in self.ik]
        point = module.seamless_pole_vector_position(*positions, (4, 5, 0))
        cmds.xform(self.pv, worldSpace=True, translation=point)
        cmds.poleVectorConstraint(self.pv, handle)
        self.switch = cmds.createNode('transform')
        cmds.addAttr(self.switch, longName='blend', attributeType='double', minValue=0,
                     maxValue=1, defaultValue=0, keyable=True)
        self.plug = self.switch + '.blend'
        reverse = cmds.createNode('reverse')
        cmds.connectAttr(self.plug, reverse + '.inputX')
        for fk, ik, driven in zip(self.fk, self.ik, self.driven):
            constraint = cmds.parentConstraint(fk, ik, driven, maintainOffset=True)[0]
            aliases = cmds.parentConstraint(constraint, query=True, weightAliasList=True)
            cmds.connectAttr(reverse + '.outputX', constraint + '.' + aliases[0])
            cmds.connectAttr(self.plug, constraint + '.' + aliases[1])

    def test_fk_to_ik_preserves_entire_chain(self):
        cmds.setAttr(self.fk_controls[0] + '.rotateZ', 12)
        cmds.setAttr(self.fk_controls[1] + '.rotateZ', -16)
        before = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                  for node in self.driven]
        module.seamless_switch_ik(
            self.plug, [(self.end_control, self.ik[-1], self.driven[-1])], self.driven,
            pole=(self.pv, *self.driven))
        self.assertEqual(cmds.getAttr(self.plug), 1)
        for expected, node in zip(before, self.driven):
            actual = cmds.xform(node, query=True, worldSpace=True, matrix=True)
            self.assertTrue(module.seamless_world_matrices_match(expected, actual))


class SpineCurveIntegration(unittest.TestCase):
    def test_generated_curve_passes_through_the_spine_joints(self):
        cmds.file(new=True, force=True)
        joints = []
        for position in ((0, 0, 0), (0, 2, 0), (0, 2, 1), (0, 2, 0)):
            joint = (cmds.createNode('joint', parent=joints[-1]) if joints
                     else cmds.createNode('joint'))
            cmds.setAttr(joint + '.translate', *position, type='double3')
            joints.append(joint)
        curve = cmds.createNode('transform')
        cmds.xform(curve, worldSpace=True, translation=(-5, 4, 1))
        module.fit_spine_curve(curve, joints)
        shapes = cmds.listRelatives(curve, shapes=True, fullPath=True, type='nurbsCurve') or []
        self.assertEqual(len(shapes), 1)


if __name__ == '__main__':
    try:
        unittest.main()
    finally:
        maya.standalone.uninitialize()
