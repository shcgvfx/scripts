"""Repair caller-specified PVs transactionally; default verifies then undoes."""
import importlib.util
import json
from pathlib import Path
import maya.cmds as c
path=Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec=importlib.util.spec_from_file_location('foot_pole_repair_check',str(path))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
arguments=list(ARGUMENTS)
apply=bool(arguments and arguments[0]=='--apply')
if apply:
    arguments.pop(0)
if len(arguments)%5:
    raise RuntimeError('Supply Hip Toe PVControl PVGroup IKHandle for each foot.')
nodes=c.ls(type='joint',long=True)+c.ls(type='transform',long=True)+c.ls(type='ikHandle',long=True)
before={n:c.xform(n,q=True,ws=True,m=True) for n in set(nodes)}
links={n:sorted(c.listConnections(n,c=True,p=True) or []) for n in set(nodes)}
modified=c.file(q=True,modified=True)
results=[]
c.undoInfo(openChunk=True,chunkName='Correct generated foot pole controllers')
try:
    for i in range(0,len(arguments),5):
        results.append(module.reposition_foot_pole(*arguments[i:i+5],manage_undo=False))
    for n,old in links.items():
        assert sorted(c.listConnections(n,c=True,p=True) or [])==old,n
    for n,matrix in before.items():
        if c.nodeType(n)=='joint':
            after=c.xform(n,q=True,ws=True,m=True)
            assert max(abs(a-b) for a,b in zip(matrix,after))<1e-4,'Joint pose changed: '+n
except Exception:
    c.undoInfo(closeChunk=True)
    c.undo()
    c.file(modified=modified)
    raise
else:
    c.undoInfo(closeChunk=True)
if not apply:
    c.undo()
    for n,matrix in before.items():
        assert max(abs(a-b) for a,b in zip(matrix,c.xform(n,q=True,ws=True,m=True)))<1e-5,n
    c.file(modified=modified)
result={'passed':True,'applied':apply,'results':results,'connections_preserved':True,
        'joint_world_matrices_preserved':True,
        'undo_restored_scene':not apply}
destination=Path(__file__).resolve().parent/'results/foot_pole_repair_verification.json'
destination.write_text(json.dumps(result,indent=2),encoding='utf-8')
_mcp_maya_results=json.dumps(result)
