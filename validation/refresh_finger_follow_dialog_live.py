# -*- coding: utf-8 -*-
"""Reload the saved finger-follow builder in Maya and report preview status."""
import importlib.util
import json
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
ns = runpy.run_path(SOURCE, run_name="__main__")
window = ns["WINDOW"]
labels = []
for control in cmds.lsUI(type="text") or []:
    try:
        labels.append(cmds.text(control, query=True, label=True))
    except Exception:
        pass
visible = [label for label in labels if any(token in label.lower()
           for token in ("→", "preview error", "rotation axis", "multiplier", "zero multiplier"))]
switch_nodes = cmds.ls(ns["SWITCH"], long=True) or []
checkbox_labels = []
controller_limit_option = None
controller_limit_control = None
for control in cmds.lsUI(type="checkBox") or []:
    try:
        label = cmds.checkBox(control, query=True, label=True)
        if "offset" in (label or "").lower() or "rotation limit" in (label or "").lower():
            checkbox_labels.append(label)
        if "offset.translatex limit" in (label or "").lower():
            controller_limit_control = control
            controller_limit_option = {"label": label,
                "checked": cmds.checkBox(control, query=True, value=True),
                "visible": cmds.control(control, query=True, visible=True),
                "managed": cmds.control(control, query=True, manage=True),
                "parent": cmds.control(control, query=True, parent=True)}
    except Exception:
        pass
switch_checks = []
for node in switch_nodes:
    short = cmds.ls(node, long=False) or []
    check = {"long": node, "short": short, "exists": cmds.objExists(node),
             "attr_exists": cmds.attributeQuery("F_Translate_X", node=node, exists=True)}
    for plug in (node + ".F_Translate_X", (short[0] + ".F_Translate_X") if short else ""):
        if plug:
            try:
                check[plug] = cmds.getAttr(plug)
            except Exception as exc:
                check[plug] = "ERROR: " + str(exc)
    switch_checks.append(check)
_mcp_maya_results = json.dumps({"status": "reloaded", "window": window,
    "title": cmds.window(window, query=True, title=True), "preview_rows": sum("→" in label for label in visible),
    "window_visible": cmds.window(window, query=True, visible=True),
    "window_size": cmds.window(window, query=True, widthHeight=True),
    "window_top_left": cmds.window(window, query=True, topLeftCorner=True),
    "ui_labels": visible, "checkbox_labels": checkbox_labels,
    "controller_limit_option": controller_limit_option,
    "switch_checks": switch_checks}, ensure_ascii=False)
'''.replace("SOURCE", repr(str(BUILDER)))

if __name__ == "__main__":
    print(client.run_capture_script(code))
