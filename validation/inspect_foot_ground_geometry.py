"""Read selected mesh world-space extrema and caller's reverse-foot pivots."""
import json
import maya.cmds as c
import maya.api.OpenMaya as om
prefix=ARGUMENTS[0].rstrip(':')+':'
selected=c.ls(sl=True,long=True,objectsOnly=True) or []
shapes=set()
for n in selected:
    if c.nodeType(n)=='mesh':
        shapes.add(n)
    shapes.update(c.listRelatives(n,ad=True,fullPath=True,type='mesh') or [])
data={'meshes':[],'pivots':[],'controls':[]}
for shape in sorted(shapes):
    if c.getAttr(shape+'.intermediateObject'):
        continue
    selection=om.MSelectionList()
    selection.add(shape)
    points=om.MFnMesh(selection.getDagPath(0)).getPoints(om.MSpace.kWorld)
    bottom=sorted(enumerate(points),key=lambda item:item[1].y)[:5]
    data['meshes'].append({'shape':shape,'lowest_vertices':[{'index':i,'world':[p.x,p.y,p.z]} for i,p in bottom]})
for n in c.ls(prefix+'*',type='joint',long=True) or []:
    if any(n.endswith('_Rev_'+r) for r in ('Heel','Toe','Ball')):
        data['pivots'].append({'node':n,'world':c.xform(n,q=True,ws=True,t=True),'rotate':c.getAttr(n+'.rotate')})
for n in c.ls(prefix+'*',type='transform') or []:
    if n.endswith('_foot_rotate_ctrl'):
        data['controls'].append({'node':n,'rotate':c.getAttr(n+'.rotate'),'Weight':c.getAttr(n+'.Weight')})
_mcp_maya_results=json.dumps(data)
