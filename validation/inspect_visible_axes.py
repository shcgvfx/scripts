"""Read local-axis display flags and selected objects; no scene edits."""
import json
import maya.cmds as c
axes=[]
for n in c.ls(dag=True,long=True) or []:
    if c.attributeQuery('displayLocalAxis',node=n,exists=True) and c.getAttr(n+'.displayLocalAxis'):
        axes.append({'node':n,'type':c.nodeType(n),'world':c.xform(n,q=True,ws=True,t=True)})
_mcp_maya_results=json.dumps({'selection':c.ls(sl=True,long=True),'local_axes_enabled':axes,
    'locators':c.ls(type='locator',long=True) or []})
