"""Open the dialog and inspect selection/preflight; never edit joint transforms.

Run with Windows Python while Maya's existing MEL command port is enabled.
"""
import json
from pathlib import Path
import socket

root = Path(__file__).resolve().parents[1]
destination = root / "validation/results/joint_axis_twist_live.json"
payload = '''import json, runpy, traceback
import maya.cmds as cmds
try:
    tool = runpy.run_path({script!r}, run_name='mca_twist_live_check')
    nodes = cmds.ls(selection=True, long=True, type='joint') or []
    chains = tool['capture_chains'](nodes)
    before = {{n: tool['_matrix'](n) for c in chains for n in c}}
    window = tool['show_dialog']()
    failures = []
    for chain in chains:
        for node in chain:
            try:
                tool['_check_transform'](node)
            except Exception as exc:
                failures.append(str(exc))
    unchanged = all(tool['_matrix'](n) == m for n,m in before.items())
    assert unchanged
    assert cmds.window(window, exists=True)
    result = {{'dialog_exists': True, 'selection_unchanged': nodes == cmds.ls(selection=True, long=True, type='joint'),
               'transforms_unchanged': unchanged, 'chains': [{{'root': c[0], 'count': len(c)}} for c in chains],
               'preflight_failures': failures}}
except Exception:
    result = {{'error': traceback.format_exc()}}
with open({destination!r}, 'w', encoding='utf-8') as stream:
    json.dump(result, stream, indent=2, ensure_ascii=False)
'''.format(script=str(root / "skeleton/joint_axis_twist_dialog.py"), destination=str(destination))
python_command = "import maya.utils; maya.utils.executeDeferred(" + ascii(payload) + ")"
command = "python(" + json.dumps(python_command) + ");\n"
with socket.create_connection(("127.0.0.1", 7001), timeout=5) as connection:
    connection.settimeout(5)
    connection.sendall(command.encode("ascii"))
    print(repr(connection.recv(4096)))
