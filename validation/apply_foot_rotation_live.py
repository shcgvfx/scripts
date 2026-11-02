"""Apply the builder's rotation-control update to a caller-specified rig root."""
import importlib.util
import json
import math
from pathlib import Path
import maya.cmds as c
import maya.api.OpenMaya as om
path = Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec = importlib.util.spec_from_file_location('updated_foot_rotation',str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
root = module._alignment().unique(ARGUMENTS[0])
inputs = module._alignment().selection_inputs([root])
ball = inputs['ball']
controls = [n for n in c.listRelatives(root,ad=True,fullPath=True,type='transform') or []
            if n.rsplit('|',1)[-1].rsplit(':',1)[-1].endswith('_foot_rotate_ctrl')]
if len(controls)!=1:
    raise RuntimeError('Expected exactly one foot rotation control.')
ctrl = controls[0]
if any(abs(v)>1e-7 for v in c.getAttr(ctrl+'.rotate')[0]):
    raise RuntimeError('Set foot rotation channels to zero before changing its frame.')
if not c.undoInfo(q=True,state=True):
    raise RuntimeError('Enable Undo first.')
joint_matrices = {n:c.xform(n,q=True,ws=True,m=True) for n in c.ls(type='joint',long=True)}
outgoing = set(c.listConnections(ctrl,s=False,d=True,connections=True,plugs=True) or [])
selection = c.ls(sl=True,long=True) or []
c.undoInfo(openChunk=True,chunkName='Update foot RotationControl and Ball axes')
try:
    plan = module._alignment().make_plan(ball.rsplit('|',1)[0],ball,inputs['toe'],root)
    module._ball_reverse_axes(plan,joint_matrices[ball])
    module._ball_rotation_control(ctrl,joint_matrices[ball])
    for n,before in joint_matrices.items():
        after = c.xform(n,q=True,ws=True,m=True)
        if n in plan['roles'].values():
            assert math.dist(before[12:15],after[12:15])<1e-5,n
        else:
            assert max(abs(a-b) for a,b in zip(before,after))<1e-5, n
    assert outgoing == set(c.listConnections(ctrl,s=False,d=True,connections=True,plugs=True) or [])
    matrix=c.xform(ctrl,q=True,ws=True,m=True)
    expected_frame = module._rotation_frame(joint_matrices[ball])
    for i in (0,4,8):
        assert (om.MVector(matrix[i:i+3]).normal()-om.MVector(expected_frame[i:i+3]).normal()).length()<1e-6
    c.select(selection,r=True) if selection else c.select(clear=True)
except Exception:
    c.undoInfo(closeChunk=True)
    c.undo()
    raise
else:
    c.undoInfo(closeChunk=True)
_mcp_maya_results=json.dumps({'updated':ctrl,'ball':ball,'shape_count':len(c.listRelatives(ctrl,shapes=True)),
                             'mapping':['-Ball Z','+Ball Y','+Ball X'],'source_joint_matrices_unchanged':True,'connections_preserved':True})
