"""Exercise staged node inspection against live Maya, without fixed scene names."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'mcp_connect/node_editor_update'))
from mca_maya_mcp.node_editor import query

checks = []
scene = query('graph', {'scope': 'scene', 'limit': 200})
nodes = scene['items']
for node in nodes:
    if node['node_type'] == 'transform':
        offset = 0
        while True:
            result = query('node', {'node': node['name'], 'include_values': True,
                                    'offset': offset, 'limit': 200})
            assert not any('connection_query_error' in a for a in result['items']), result
            checks.append({'node': node['name'], 'offset': offset,
                           'attributes': len(result['items']), 'passed': True})
            if result['next_offset'] is None:
                break
            offset = result['next_offset']
        break
else:
    raise AssertionError('No transform available for regression verification')

connection_checks = 0
for node in nodes:
    result = query('node', {'node': node['name'], 'limit': 200})
    assert not any('connection_query_error' in a for a in result['items']), result
    for attr in result['items']:
        outgoing = attr.get('connections', {}).get('outgoing', [])
        if outgoing:
            local, remote = outgoing[:2]
            remote_node, remote_attr = remote.split('.', 1)
            reverse = query('node', {'node': remote_node,
                                     'search': remote_attr.split('.')[-1].split('[')[0],
                                     'limit': 200})
            assert any(local in a.get('connections', {}).get('incoming', [])
                       for a in reverse['items']), (local, remote, reverse)
            connection_checks += 1
            break
    if connection_checks >= 3:
        break
assert connection_checks >= 1
report = {'passed': True, 'checks': checks, 'bidirectional_connection_checks': connection_checks}
output = root / 'validation/results/node_inspection_fix.json'
output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(report, ensure_ascii=False, indent=2))
