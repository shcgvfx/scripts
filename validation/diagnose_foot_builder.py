"""Read source chain and IK settings for a caller-specified foot."""
import json
from pathlib import Path
import maya.cmds as c
hip,toe = ARGUMENTS
hip = c.ls(hip,long=True)[0]
chain = [c.ls(toe,long=True)[0]]
while chain[-1]!=hip:
    chain.append(c.listRelatives(chain[-1],p=True,fullPath=True)[0])
chain.reverse()
data = {'joints':[], 'ik':[]}
for n in chain:
    data['joints'].append({'node':n,'position':c.xform(n,q=True,ws=True,t=True),
        'attrs':{a:c.getAttr(n+'.'+a) for a in ('translate','rotate','scale','jointOrient','rotateAxis','preferredAngle','segmentScaleCompensate','rotatePivot','scalePivot','offsetParentMatrix')}})
for handle in c.ls(type='ikHandle',long=True) or []:
    data['ik'].append({'handle':handle,'joints':c.ikHandle(handle,q=True,jointList=True)})
destination = Path(__file__).resolve().parent/'results/foot_builder_diagnosis.json'
destination.write_text(json.dumps(data,indent=2),encoding='utf-8')
_mcp_maya_results = json.dumps(data)
