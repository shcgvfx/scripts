"""Synthetic-chain live verification; restores the original scene with Undo."""
import importlib.util
import json
import math
from pathlib import Path
import maya.cmds as c

path = Path(__file__).resolve().parents[1] / 'controller/build_foot_rig.py'
spec = importlib.util.spec_from_file_location('foot_builder_check', str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
selection = c.ls(sl=True, long=True) or []
modified = c.file(q=True, modified=True)
before_nodes = set(c.ls(long=True))
before_global = (c.currentTime(q=True), c.currentUnit(q=True, linear=True),
                 c.getAttr('defaultColorMgtGlobals.configFilePath'))
created = built = exercised = cycle_deleted = cycle_rebuilt = False
namespace = 'mcaFootVerification'
while c.namespace(exists=namespace):
    namespace += 'X'
try:
    c.undoInfo(openChunk=True, chunkName='Temporary foot verification fixture')
    try:
        c.select(clear=True)
        joints = [c.joint(name='mcaFootFixture#', position=p) for p in
                  ((30,100,0), (32,55,8), (34,12,0), (35,4,12), (36,2,22))]
        c.joint(joints[0], e=True, orientJoint='xyz', secondaryAxisOrient='yup',
                children=True, zeroScaleOrient=True)
        c.joint(joints[-1], e=True, orientJoint='none')
        reuse_mode = ARGUMENTS[1] if len(ARGUMENTS)>1 else 'new'
        if reuse_mode in ('empty','leftovers'):
            c.namespace(add=':'+namespace)
            if reuse_mode == 'leftovers':
                c.createNode('blendColors',name=namespace+':blendColors1')
                c.ikSolver(name=namespace+':footRPsolver',solverType='ikRPsolver')
    finally:
        c.undoInfo(closeChunk=True)
        created = True
    joints = c.ls(joints, long=True)
    points = {n: c.xform(n,q=True,ws=True,t=True) for n in joints}
    bank_mode = ARGUMENTS[0] if ARGUMENTS else 'keep'
    result = module.build_foot_rig(joints[0], joints[-1], namespace, bank_mode)
    built = True
    try:
        module._namespace_reuse_nodes(namespace)
    except RuntimeError as error:
        assert 'still contains rig' in str(error)
    else:
        raise AssertionError('Live rig namespace was accepted for cleanup')
    assert len(result['handles']) == 3
    align = module._alignment()
    plan = align.make_plan(joints[2], joints[3], joints[4], result['root'], bank_mode)
    for n, p in plan['targets'].items():
        assert math.dist(c.xform(n,q=True,ws=True,t=True), p) < 1e-4, n
    for n, p in points.items():
        assert math.dist(c.xform(n,q=True,ws=True,t=True), p) < 1e-3, n
    assert len(c.ls(namespace+':*',type='nurbsCurve')) == 21
    assert c.isConnected(namespace+':l_foot_rotate_ctrl.rotateY', namespace+':L_Rev_Pivot.rotateY')
    assert c.listConnections(namespace+':L_Rev_Ball.rotateX',s=True,d=False)
    assert c.listConnections(result['handles'][0]+'.poleVectorX',s=True,d=False,type='poleVectorConstraint')
    assert not c.listConnections(namespace+':L_AnkleCtrlGrp_orientConstraint1.constraintRotate',s=False,d=True)
    assert before_global == (c.currentTime(q=True), c.currentUnit(q=True,linear=True),
                             c.getAttr('defaultColorMgtGlobals.configFilePath'))
    # Roll controls must evaluate through the recreated graph, not just exist.
    rotate_ctrl = namespace+':l_foot_rotate_ctrl'
    baseline = c.getAttr(namespace+':L_Rev_Pivot.rotateY')
    c.undoInfo(openChunk=True, chunkName='Temporary roll-control evaluation')
    try:
        c.setAttr(rotate_ctrl+'.rotateY', c.getAttr(rotate_ctrl+'.rotateY') + 7.0)
    finally:
        c.undoInfo(closeChunk=True)
        exercised = True
    assert abs(c.getAttr(namespace+':L_Rev_Pivot.rotateY') - baseline - 7.0) < 1e-5
    # A second build on an already-driven target must fail before edits.
    count = len(c.ls())
    try:
        module.build_foot_rig(joints[0], joints[-1], namespace+'Other', 'keep')
    except RuntimeError as error:
        assert 'already has IK' in str(error)
    else:
        raise AssertionError('Existing IK was not rejected')
    assert len(c.ls()) == count
    summary = {'passed': True, 'namespace_case':reuse_mode, 'live_namespace_protected':True,
               'bank_mode': bank_mode, 'three_ik_handles': True, 'curves': 21,
               'roll_graph_preserved': True, 'pole_constraint': True,
               'original_disconnected_orient_constraint_preserved': True,
               'target_positions_preserved': True, 'scene_globals_preserved': True,
               'existing_ik_rejected': True, 'rotate_control_evaluates': True}
    if reuse_mode == 'cycle':
        c.undo()  # Revert the roll-control probe before the delete/build cycle.
        exercised = False
        c.undoInfo(openChunk=True,chunkName='Temporary user-style foot group deletion')
        try:
            c.delete([result['root'],result['pole_group']])
        finally:
            c.undoInfo(closeChunk=True)
            cycle_deleted = True
        remnants = module._namespace_reuse_nodes(namespace)
        result = module.build_foot_rig(joints[0],joints[-1],namespace,'keep')
        cycle_rebuilt = True
        assert c.objExists(result['root']) and len(result['handles'])==3
        summary['delete_groups_then_rebuild_same_namespace'] = True
        summary['isolated_leftovers_cleaned'] = len(remnants)
finally:
    undo_trace = []
    if cycle_rebuilt:
        c.undo()
    if cycle_deleted:
        c.undo()
    if exercised:
        c.undo()
    if built:
        undo_trace.append(c.undoInfo(q=True,undoName=True))
        c.undo()
        # Force a failure after asset creation to exercise atomic rollback.
        expected_nodes = set(c.ls(long=True))
        original_frame = module._frame
        def fail_frame(*_):
            raise RuntimeError('Injected verification failure after template creation')
        module._frame = fail_frame
        try:
            try:
                module.build_foot_rig(joints[0], joints[-1], namespace+'Rollback', 'keep')
            except RuntimeError as error:
                assert 'Injected verification failure' in str(error)
            else:
                raise AssertionError('Injected failure did not occur')
            assert set(c.ls(long=True)) == expected_nodes, 'Failed build left temporary nodes'
        finally:
            module._frame = original_frame
    if created:
        undo_trace.append(c.undoInfo(q=True,undoName=True))
        c.undo()
    c.select(selection,r=True) if selection else c.select(clear=True)
    c.file(modified=modified)
after_nodes = set(c.ls(long=True))
assert after_nodes == before_nodes, 'Temporary build did not fully undo: undos=%s added=%s removed=%s' % (undo_trace, sorted(after_nodes-before_nodes), sorted(before_nodes-after_nodes))
summary['undo_restored_scene'] = True
summary['mid_build_error_rolled_back'] = True
destination = Path(__file__).resolve().parent / ('results/foot_builder_verification_%s.json'%reuse_mode)
destination.write_text(json.dumps(summary,indent=2),encoding='utf-8')
_mcp_maya_results = json.dumps(summary)
