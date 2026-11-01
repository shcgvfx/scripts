"""Verify the release recovery payload via the already-working MCA API.

No raw command-port request or UI automation; no intentional disconnect.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time
import uuid

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo', type=Path, required=True)
args = parser.parse_args()
sys.path.insert(0, str(args.repo))
from mca_maya_mcp import editor_client

snapshot = '''import maya.cmds as cmds
from mca_core import editor_api_server as server
_mcp_maya_results = {'selection': cmds.ls(selection=True, long=True),
    'modified': cmds.file(query=True, modified=True),
    'scene': cmds.file(query=True, sceneName=True),
    'port': server.get_port(),
    'timer_id': id(getattr(server, '_mca_restore_timer', None))}
'''
before = editor_client.run_capture_script(snapshot)
receipts = []
for _ in range(2):
    token = uuid.uuid4().hex
    result = Path(tempfile.gettempdir()) / 'mca_mcp_recovery' / (token + '.json')
    code = 'import runpy; runpy.run_path(' + repr(str(args.repo / 'mca_maya_mcp/recovery_maya.py')) + ', run_name="__main__", init_globals=' + repr({
        '_MCA_RECOVERY_RESULT': str(result), '_MCA_RECOVERY_TOKEN': token}) + ')'
    outcome = editor_client.call('execute_locally', {'code': code})
    if not outcome.get('success'):
        raise RuntimeError(outcome)
    deadline = time.monotonic() + 7
    while not result.exists() and time.monotonic() < deadline:
        time.sleep(.1)
    receipt = json.loads(result.read_text())
    if not receipt.get('success') or receipt.get('token') != token or not receipt.get('dispatcher_active'):
        raise RuntimeError(receipt)
    receipts.append(receipt)
after = editor_client.run_capture_script(snapshot)
if before != after:
    raise RuntimeError({'before': before, 'after': after})
report = {'success': True, 'recovery_runs': len(receipts), 'port': after['port'],
          'scene_selection_modified_flag_unchanged': True, 'dispatcher_timer_reused': True}
target = Path(__file__).resolve().parent / 'results/mca_doctor_release_verification.json'
target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
