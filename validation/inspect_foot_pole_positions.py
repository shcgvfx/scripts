"""Read caller-specified joints/controllers, including visible curve bounds."""
import json
import maya.cmds as c
items=[]
for name in ARGUMENTS:
    matches=c.ls(name,long=True) or []
    for n in matches:
        items.append({'node':n,'position':c.xform(n,q=True,ws=True,t=True),
                      'pivot':c.xform(n,q=True,ws=True,rp=True),
                      'bbox':c.exactWorldBoundingBox(n),
                      'rotate':c.getAttr(n+'.rotate'),'translate':c.getAttr(n+'.translate')})
_mcp_maya_results=json.dumps(items)
