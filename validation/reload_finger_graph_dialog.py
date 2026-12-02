"""Reload the graph dialog with the supplied settings, without changing the scene.

Usage: python reload_finger_graph_dialog.py FOLLOW SWITCH WRIST SOURCE_AXIS DEST_AXIS VALUE MATCH
"""
import json
from pathlib import Path
import sys
from mca_maya_mcp.editor_client import run_capture_script

if len(sys.argv) != 8:
    raise SystemExit(__doc__)
follow, switch, wrist, source, dest, value, match = sys.argv[1:]
if source not in 'XYZ' or dest not in 'XYZ' or match not in ('0', '1'):
    raise SystemExit(__doc__)
builder = Path(__file__).resolve().parents[1] / 'controller/build_finger_follow_graph_dialog.py'
code = '''import json, runpy
import maya.cmds as cmds
graph = runpy.run_path({builder!r})
dialog = graph['Dialog']()
cmds.textFieldButtonGrp(dialog.follow_field, edit=True, text={follow!r})
cmds.textFieldButtonGrp(dialog.switch_field, edit=True, text={switch!r})
cmds.textFieldButtonGrp(dialog.wrist_field, edit=True, text={wrist!r})
cmds.optionMenu(dialog.source_axis_menu, edit=True, value={source!r})
cmds.optionMenu(dialog.destination_axis_menu, edit=True, value={dest!r})
cmds.floatFieldGrp(dialog.multiplier, edit=True, value1={value!r})
cmds.checkBox(dialog.match_position, edit=True, value={match!r})
dialog.refresh()
_mcp_maya_results = json.dumps({{'rows': len(dialog.rows),
    'matched': sum(bool(row['control'] and row['joint']) for row in dialog.rows)}})
'''.format(builder=str(builder), follow=follow, switch=switch, wrist=wrist,
           source=source, dest=dest, value=float(value), match=bool(int(match)))
print(run_capture_script(code))
