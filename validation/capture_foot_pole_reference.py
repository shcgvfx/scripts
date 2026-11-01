"""Measure the captured controller asset, then undo the temporary nodes."""
import json
import re
from pathlib import Path
import maya.cmds as c
import maya.mel as mel
asset=Path(__file__).resolve().parents[1]/'controller/foot_rig_template.ma'
text=asset.read_text(encoding='utf-8')
text=text[text.index('createNode '):]
namespace='mcaFootPoleReference'
while c.namespace(exists=':'+namespace):
    namespace+='X'
names=re.findall(r'^createNode .*? -n "([^"]+)"',text,re.M)
pattern=r'"('+'|'.join(re.escape(n) for n in sorted(names,key=len,reverse=True))+r')(?=[."])'
text=re.sub(pattern,lambda m:'"'+namespace+':'+m.group(1),text)
selection=c.ls(sl=True,long=True) or []
modified=c.file(q=True,modified=True)
current=c.namespaceInfo(currentNamespace=True)
c.undoInfo(openChunk=True,chunkName='Temporary foot pole reference measurement')
try:
    c.namespace(setNamespace=':')
    c.namespace(add=namespace)
    mel.eval(text)
    result={name:c.xform(namespace+':'+name,q=True,ws=True,t=True)
            for name in ('l_hip','l_knee','l_ankle','l_toe','l_leg_ctrl')}
    c.namespace(setNamespace=current)
finally:
    c.undoInfo(closeChunk=True)
    c.undo()
    c.select(selection,r=True) if selection else c.select(clear=True)
    c.file(modified=modified)
_mcp_maya_results=json.dumps(result)
