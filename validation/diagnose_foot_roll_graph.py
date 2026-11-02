"""Probe caller-specified foot roll, then restore all channels with Undo."""
import json
from pathlib import Path
import maya.cmds as c
prefix = ARGUMENTS[0].rstrip(':')+':'
ctrl = next(n for n in c.ls(prefix+'*',type='transform') if n.endswith('_foot_rotate_ctrl'))
roles = {role:next(n for n in c.ls(prefix+'*',type='joint') if n.endswith('_Rev_'+role))
         for role in ('Heel','Toe','Ball')}
handle = next(n for n in c.ls(prefix+'*',type='ikHandle') if n.endswith('_Toe_ik'))
nodes = [ctrl,handle]+list(roles.values())+[prefix+'condition2',prefix+'blendColors1']
data = {'connections':{n:c.listConnections(n,c=True,p=True) or [] for n in nodes},'samples':[]}
old = c.getAttr(ctrl+'.rotateX')
modified = c.file(q=True,modified=True)
if not c.undoInfo(q=True,state=True) or not c.getAttr(ctrl+'.rotateX',settable=True):
    raise RuntimeError('Enable Undo and use an editable rotateX channel.')
c.undoInfo(openChunk=True,chunkName='Temporary foot-roll graph diagnosis')
try:
    for value in (0,15,-15):
        c.setAttr(ctrl+'.rotateX',value)
        data['samples'].append({'rotateX':value,'Weight':c.getAttr(ctrl+'.Weight'),
            'reverse_rotations':{r:c.getAttr(n+'.rotate')[0] for r,n in roles.items()},
            'toe_handle_position':c.xform(handle,q=True,ws=True,t=True),
            'condition_output':c.getAttr(prefix+'condition2.outColor')[0],
            'blend_output':c.getAttr(prefix+'blendColors1.output')[0]})
finally:
    c.undoInfo(closeChunk=True)
    c.undo()
    c.file(modified=modified)
assert abs(c.getAttr(ctrl+'.rotateX')-old)<1e-7
data['restored']=True
(Path(__file__).resolve().parent/'results/foot_roll_graph_diagnosis.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
_mcp_maya_results=json.dumps(data['samples'])
