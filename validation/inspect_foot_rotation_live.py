"""Inspect caller-selected rig namespace and builder UI; no scene edits."""
import json
import maya.cmds as c
namespace = ARGUMENTS[0]
data = {'windows':[{'name':w,'title':c.window(w,q=True,title=True)} for w in c.lsUI(windows=True)
                   if 'foot' in c.window(w,q=True,title=True).lower()], 'controls':[]}
for n in c.ls(namespace+':*',type='transform',long=True) or []:
    if 'foot_ro' not in n.rsplit('|',1)[-1].lower():
        continue
    data['controls'].append({'node':n,'matrix':c.xform(n,q=True,ws=True,m=True),
        'shapes':c.listRelatives(n,shapes=True,fullPath=True) or [],
        'rotate':c.getAttr(n+'.rotate'),'outgoing':c.listConnections(n,s=False,d=True,p=True) or []})
data['joints']=[{'node':n,'matrix':c.xform(n,q=True,ws=True,m=True)}
                for n in c.ls(type='joint',long=True) if 'ball' in n.rsplit('|',1)[-1].lower()]
_mcp_maya_results=json.dumps(data)
