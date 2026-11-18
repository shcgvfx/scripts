# -*- coding: utf-8 -*-
"""Apply the current finger-follow dialog settings to the open Maya scene."""
import importlib.util
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
CLIENT = BASE / "mcp_connect/node_editor_update/mca_maya_mcp/editor_client.py"
BUILDER = BASE / "controller/build_finger_follow_graph_dialog.py"
spec = importlib.util.spec_from_file_location("mca_editor_client", str(CLIENT))
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)

code = '''
import json
import runpy
import maya.cmds as cmds
ns = runpy.run_path(BUILDER, run_name="mca_finger_follow_apply")
dialog = ns["Dialog"]()
dialog.build()
follow, switch, pairs = ns["discover"]()
unique = []
seen = set()
for offset, joint in pairs:
    if joint and joint not in seen:
        seen.add(joint)
        unique.append((offset, joint))
verified = [{"offset": offset, "joint": joint,
             "configured": ns["_is_configured"](offset, switch, joint, "Z")}
            for offset, joint in unique]
result = {"build_message": cmds.scrollField(dialog.output, query=True, text=True),
          "configured_count": sum(1 for row in verified if row["configured"]),
          "target_count": len(verified),
          "F_Translate_X": cmds.getAttr(ns["_plug"](switch, "F_Translate_X")),
          "FRotateZ": cmds.getAttr(ns["_plug"](switch, "FRotateZ")),
          "rotateX_lock_preserved": cmds.getAttr(ns["_plug"](unique[0][1], "rotateX"), lock=True),
          "sample_rotateZ": cmds.getAttr(ns["_plug"](unique[0][1], "rotateZ"))}
_mcp_maya_results = json.dumps(result, ensure_ascii=False)
'''.replace("BUILDER", repr(str(BUILDER)))

if __name__ == "__main__":
    print(client.run_capture_script(code))
