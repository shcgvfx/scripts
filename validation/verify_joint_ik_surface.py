"""Run with Maya 2024 or 2027 mayapy; uses disposable standalone scenes only."""
import json
import runpy
from pathlib import Path
import maya.standalone
maya.standalone.initialize(name='python')
from maya import cmds
from maya.api import OpenMaya as om

root = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(root/'controller/joint_ik_surface_dialog.py'))
report = {}


def chain(points):
    cmds.select(clear=True)
    return [cmds.joint(position=p) for p in points]


try:
    cmds.file(new=True, force=True)
    cmds.undoInfo(state=True)
    joints = chain([(0, 10, 0), (0, 5, 3), (0, 0, 0)])
    before = set(cmds.ls())
    positions = [cmds.xform(j, q=True, ws=True, t=True) for j in joints]
    result = module['build'](joints[0], joints[-1], distance=7, size=4)
    assert cmds.polyEvaluate(result['surface'], vertex=True) == 3
    assert cmds.polyEvaluate(result['surface'], face=True) == 1
    pos = cmds.xform(result['offset'], q=True, ws=True, t=True)
    assert (om.MVector(*pos)-om.MVector(0, 5, 10)).length() < 1e-6
    shapes = cmds.listRelatives(result['controller'], shapes=True, fullPath=True)
    points = [cmds.pointPosition(cv, local=True) for s in shapes
              for cv in cmds.ls(s+'.cv[*]', flatten=True)]
    width = max(max(p[a] for p in points)-min(p[a] for p in points) for a in range(3))
    assert abs(width-4) < 1e-6
    assert max(abs(p[1]) for p in points) < 1e-6, 'Preset must lie in local XZ'
    assert cmds.getAttr(result['controller']+'.rotate')[0] == (90.0, 0.0, 0.0)
    report['controller_local_x_90'] = True
    report['creation_distance_size'] = True
    try:
        module['build'](joints[0], joints[-1])
        raise AssertionError('Overlapping IK was accepted')
    except ValueError:
        pass
    cmds.undo()
    # Maya lazily initializes persistent global IK solvers on the first IK call.
    added = set(cmds.ls())-before
    assert all(cmds.objectType(n, isAType='ikSolver') for n in added), added
    assert not before-set(cmds.ls())
    before = set(cmds.ls())
    assert all((om.MVector(*cmds.xform(j,q=True,ws=True,t=True))-om.MVector(*p)).length() < 1e-6
               for j,p in zip(joints,positions))
    report['undo_and_overlap_rejection'] = True
    # Fail after rig mutation, to exercise complete transaction rollback.
    preset = module['build'].__globals__['find_preset']
    module['build'].__globals__['find_preset'] = lambda: root/'validation/nonexistent_preset.py'
    try:
        module['build'](joints[0], joints[-1])
        raise AssertionError('Missing preset unexpectedly succeeded')
    except FileNotFoundError:
        pass
    assert set(cmds.ls()) == before
    module['build'].__globals__['find_preset'] = preset
    report['failure_rollback'] = True
    result = module['build'](joints[0], joints[-1], distance=-2, pole_vector=True)
    assert cmds.objExists(result['pole_vector'])
    shapes = cmds.listRelatives(result['controller'], shapes=True, fullPath=True)
    coords = [cmds.pointPosition(cv, local=True) for s in shapes
              for cv in cmds.ls(s+'.cv[*]', flatten=True)]
    default_width = max(max(p[a] for p in coords)-min(p[a] for p in coords) for a in range(3))
    assert abs(default_width-15) < 1e-6
    report['default_size_15'] = True
    report['negative_distance_pole_vector'] = True
    for points in ([(0,0,0),(0,1,0),(0,2,0)],
                   [(0,0,0),(1,1,0),(0,1,0),(1,0,0)],
                   [(0,0,0),(1,1,0),(2,1,1),(3,0,0)]):
        try:
            module['surface_geometry'](points)
            raise AssertionError('Invalid surface accepted')
        except ValueError:
            pass
    report['invalid_geometry_rejection'] = True
    report['success'] = True
finally:
    output = root/'validation/results/joint_ik_surface_verification.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    maya.standalone.uninitialize()
