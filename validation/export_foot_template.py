"""Export selected rig roots to a Maya ASCII template; preserve selection."""
import json
import re
from pathlib import Path
import maya.cmds as c

destination, *roots = ARGUMENTS
selection = c.ls(sl=True, long=True) or []
modified = c.file(q=True, modified=True)
try:
    nodes = list(roots)
    queue = list(roots)
    allowed = {'condition', 'blendColors', 'unitConversion', 'multiplyDivide',
               'plusMinusAverage', 'clamp', 'remapValue', 'setRange', 'reverse',
               'addDoubleLinear', 'multDoubleLinear'}
    for root in roots:
        queue += c.listRelatives(root, ad=True, fullPath=True) or []
    visited = set()
    while queue:
        node = queue.pop()
        if node in visited:
            continue
        visited.add(node)
        for other in c.listConnections(node) or []:
            if c.nodeType(other) in allowed and other not in nodes:
                nodes.append(other)
                queue.append(other)
    c.select(nodes, r=True)
    c.file(destination, force=True, options='v=0;', type='mayaAscii',
           exportSelected=True, constructionHistory=False, channels=False,
           constraints=True, expressions=False, shader=False)
    # ExportSelected also writes scene-global preferences. Remove those blocks
    # so importing this controller asset cannot change time/render/color setup.
    source = Path(destination).read_text(encoding='utf-8')
    source = re.sub(r'^select -ne :.*?(?=^(?:select |connectAttr |createNode |// End)|\Z)',
                    '', source, flags=re.M | re.S)
    source = re.sub(r'^requires (?!maya ).*\n', '', source, flags=re.M)
    source = re.sub(r'^currentUnit .*\n', '', source, flags=re.M)
    source = re.sub(r'^\s*rename -uid .*\n', '', source, flags=re.M)
    # Display-layer membership belongs to the source skeleton, which is only
    # temporary in the builder. Do not import the user's display-layer state.
    source = re.sub(r'^createNode displayLayer .*?(?=^(?:createNode |connectAttr |// End)|\Z)',
                    '', source, flags=re.M | re.S)
    source = re.sub(r'^connectAttr "layer2\.[^\n]*\n', '', source, flags=re.M)
    Path(destination).write_text(source, encoding='utf-8')
finally:
    c.select(selection, r=True) if selection else c.select(clear=True)
    c.file(modified=modified)
_mcp_maya_results = json.dumps({'template': destination,
                               'bytes': Path(destination).stat().st_size})
