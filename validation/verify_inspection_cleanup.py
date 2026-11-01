"""Compare installed and staged read-only query results in the same live scene."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
stage = root / 'mcp_connect/node_editor_update'
repo = Path('C:/Users/tkd14/Documents/mca-maya-mcp')
sys.path.insert(0, str(stage))
from mca_maya_mcp import editor_client

sources = [(p / 'mca_maya_mcp/node_inspect_runtime.py').read_text(encoding='utf-8')
           for p in (repo, stage)]

def query(source, action, args):
    return editor_client.run_capture_script(source + '\n_mcp_maya_results = inspect(' +
                                            repr(action) + ', ' + repr(args) + ')\n')

scene = query(sources[0], 'graph', {'scope': 'scene', 'limit': 200})
checks = []
for kind in ('transform', 'joint', 'skinCluster', 'aiStandardSurface'):
    node = next((n for n in scene['items'] if n['node_type'] == kind), None)
    if node is None:
        continue
    offset = 0
    while True:
        args = {'node': node['name'], 'include_values': True, 'offset': offset, 'limit': 200}
        old, new = [query(s, 'node', args) for s in sources]
        assert old == new, (kind, offset, 'Query output changed')
        checks.append({'type': kind, 'offset': offset, 'attributes': len(new['items'])})
        offset = new['next_offset']
        if offset is None:
            break
    args = {'node_type': kind, 'search': 'translate', 'limit': 2}
    assert query(sources[0], 'type', args) == query(sources[1], 'type', args)
report = {'passed': True, 'identical_pages': checks}
(root / 'validation/results/inspection_cleanup.json').write_text(
    json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
