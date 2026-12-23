"""Read-only Maya 2027 cycle audit, launched by the validation runner."""
import json
import os
from pathlib import Path
import maya.cmds as cmds

assert cmds.about(version=True).startswith("2027")
def snapshot():
    return [cmds.ls(selection=True,long=True), cmds.currentTime(query=True), cmds.file(query=True,modified=True)]

data = dict(pid=os.getpid(), before=snapshot(), evaluation=cmds.cycleCheck(query=True,evaluation=True))
for dag in (False, True):
    groups = [[]]
    for p in cmds.cycleCheck(all=True, dag=dag, list=True, listSeparator="__boundary__") or []:
        if p == "__boundary__":
            groups.append([])
        else:
            groups[-1].append(p)
    data[str(dag)] = [g for g in groups if g]
from maya.api import OpenMaya as om
it=om.MItDag()
data["instances"]=[]
while not it.isDone():
    if it.isInstanced(True) and it.currentItem().hasFn(om.MFn.kJoint):
        data["instances"].append(it.fullPathName())
    it.next()
data["first"]=cmds.cycleCheck(all=True,dag=True,list=True,firstCycleOnly=True)
data["samples"]={}
probes=[g[0] for g in sorted(data["True"],key=len,reverse=True)[:8]]
probes.extend(g[0] for g in data["True"][:5])
for plug in probes:
    try:
        data["samples"][plug]=cmds.cycleCheck(plug,dag=True,list=True,firstCycleOnly=True,secondary=False,timeLimit=1)
    except RuntimeError as exc:
        data["samples"][plug]=str(exc)
data["constraints"]=[]
for typ in ("pointConstraint","orientConstraint","parentConstraint","poleVectorConstraint","aimConstraint"):
    for node in cmds.ls(type=typ,long=True) or []:
        parent=node.rsplit("|",1)[0]
        targets=cmds.listConnections(node+".target",source=True,destination=False,type="transform") or []
        targets=sorted(set(cmds.ls(targets,long=True) or [])) if targets else []
        outs=sorted(set(cmds.listConnections(node,destination=True,source=False,type="transform") or []))
        direct=[a for a in ("translate","rotate","worldMatrix","matrix") if cmds.listConnections(parent+"."+a,source=False,destination=True) and node in (cmds.ls(cmds.listConnections(parent+"."+a,source=False,destination=True),long=True) or [])]
        data["constraints"].append([node,targets,outs,direct])
data["after"] = snapshot()
Path(_VALIDATION_RESULT).write_text(json.dumps(data),encoding="utf-8")
