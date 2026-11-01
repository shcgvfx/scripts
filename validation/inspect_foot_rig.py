"""Read a live rig through the existing MCA API; no scene edits."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.home() / 'Documents/mca-maya-mcp'))
from mca_maya_mcp.editor_client import run_capture_script

parser = argparse.ArgumentParser()
parser.add_argument('root')
parser.add_argument('hip')
parser.add_argument('--output', required=True)
args = parser.parse_args()
code = '''
import maya.cmds as c
import json
roots = %r
nodes = []
for root in roots:
    nodes += c.ls(root, long=True) or []
    nodes += c.listRelatives(root, allDescendents=True, fullPath=True) or []
data = []
for n in nodes:
    entry = {'name': n, 'type': c.nodeType(n)}
    if c.objectType(n, isAType='transform'):
        entry.update(position=c.xform(n,q=True,ws=True,t=True),
                     pivot=c.xform(n,q=True,ws=True,rp=True),
                     connections=c.listConnections(n,c=True,p=True) or [])
    if c.nodeType(n) == 'ikHandle':
        entry.update(start=c.ikHandle(n,q=True,startJoint=True),
                     end=c.ikHandle(n,q=True,endEffector=True))
    data.append(entry)
_mcp_maya_results = json.dumps(data)
''' % [args.root, args.hip]
result = run_capture_script(code)
Path(args.output).write_text(result, encoding='utf-8')
for item in json.loads(result):
    if 'position' in item:
        print(item['name'].split('|')[-1], item['position'])
