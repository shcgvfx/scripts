"""Repair the roll graph in the caller's namespace; retain control values."""
import importlib.util
import json
from pathlib import Path
import maya.cmds as c
path=Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec=importlib.util.spec_from_file_location('foot_roll_repair',str(path))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
prefix=ARGUMENTS[0].rstrip(':')+':'
ctrl=next(n for n in c.ls(prefix+'*',type='transform') if n.endswith('_foot_rotate_ctrl'))
roles={r:next(n for n in c.ls(prefix+'*',type='joint') if n.endswith('_Rev_'+r)) for r in ('Heel','Toe','Ball')}
handle=next(n for n in c.ls(prefix+'*',type='ikHandle') if n.endswith('_Toe_ik'))
before=c.xform(handle,q=True,ws=True,t=True)
value=c.getAttr(ctrl+'.rotateX')
if not c.undoInfo(q=True,state=True):
    raise RuntimeError('Enable Undo first.')
c.undoInfo(openChunk=True,chunkName='Repair heel and toe roll branches')
try:
    module._repair_roll_graph(ctrl,roles)
    after=c.xform(handle,q=True,ws=True,t=True)
    assert after[1]>=-1e-5, after
    assert abs(c.getAttr(ctrl+'.rotateX')-value)<1e-7
except Exception:
    c.undoInfo(closeChunk=True)
    c.undo()
    raise
else:
    c.undoInfo(closeChunk=True)
_mcp_maya_results=json.dumps({'before':before,'after':after,'rotateX_preserved':value,
    'reverse_rotateX':{r:c.getAttr(n+'.rotateX') for r,n in roles.items()}})
