# -*- coding: utf-8 -*-
"""Read-only live Maya diagnosis for finger-follow matching and dialog state."""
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
ns = runpy.run_path(BUILDER, run_name="mca_finger_follow_diagnostic")
follow, switch, pairs = ns["discover"]()
joints = cmds.ls(type="joint", long=True) or []
report = {"follow": follow, "switch": switch, "pair_count": len(pairs),
          "matched_count": sum(1 for _, joint in pairs if joint),
          "unmatched": [], "ambiguous": [], "duplicate_targets": [],
          "dialog_exists": cmds.window(ns["WINDOW"], exists=True)}
for offset, joint in pairs:
    key = ns["_key"](offset)
    candidates = [item for item in joints if ns["_key"](item) == key]
    row = {"offset": offset, "match": joint, "candidate_count": len(candidates), "candidates": candidates}
    if not joint:
        report["unmatched"].append(offset)
    if len(candidates) > 1:
        report["ambiguous"].append({"offset": offset, "candidates": candidates})
targets = [joint for _, joint in pairs if joint]
report["duplicate_targets"] = [
    {"joint": joint, "offsets": [offset for offset, target in pairs if target == joint]}
    for joint in sorted(set(j for j in targets if targets.count(j) > 1))]
unique_targets = list(dict.fromkeys(targets))
report["rotateZ_targets"] = [{
    "joint": joint,
    "locked": cmds.getAttr(ns["_plug"](joint, "rotateZ"), lock=True),
    "incoming": cmds.listConnections(ns["_plug"](joint, "rotateZ"),
                                      source=True, destination=False, plugs=True) or [],
    "limits": cmds.transformLimits(joint, query=True, rotationZ=True),
    "limit_enabled": cmds.transformLimits(joint, query=True, enableRotationZ=True),
    "graph_configured": ns["_is_configured"](
        next(offset for offset, target in pairs if target == joint), switch, joint, "Z"),
} for joint in unique_targets]
report["switch_attributes"] = {
    name: ({"exists": True, "value": cmds.getAttr(ns["_plug"](switch, name))}
           if cmds.attributeQuery(name, node=switch, exists=True) else {"exists": False})
    for name in ("F_Translate_X", "FRotateZ")}
if report["dialog_exists"]:
    report["dialog_title"] = cmds.window(ns["WINDOW"], query=True, title=True)
    labels = []
    for control in cmds.lsUI(type="text") or []:
        try:
            label = cmds.text(control, query=True, label=True)
            if any(token in label.lower() for token in ("→", "rotation axis", "rotatez", "preview error", "multipliers", "default is")):
                labels.append(label)
        except Exception:
            pass
    report["visible_preview_labels"] = labels
    fields = []
    for control in cmds.lsUI(type="floatFieldGrp") or []:
        try:
            label = cmds.floatFieldGrp(control, query=True, label=True)
            if label in ("F_Translate_X multiplier", "FRotateZ multiplier"):
                fields.append({"label": label,
                               "value": cmds.floatFieldGrp(control, query=True, value1=True)})
        except Exception:
            pass
    report["multiplier_fields"] = fields
    report["controller_limit_option_visible"] = any(
        "offset.translatex limit" in (cmds.checkBox(control, query=True, label=True) or "").lower()
        for control in (cmds.lsUI(type="checkBox") or []))
sample_offset, sample_joint = next((offset, joint) for offset, joint in pairs if joint)
driven = ns["_upstream_source"](ns["_plug"](sample_joint, "rotateZ"))
summation = driven.rsplit(".", 1)[0] if driven else None
tx_output = ns["_source"](summation + ".input1D[0]") if summation else None
rz_output = ns["_source"](summation + ".input1D[1]") if summation else None
direction = tx_output.rsplit(".", 1)[0] if tx_output else None
base_output = ns["_source"](direction + ".input1X") if direction else None
base = base_output.rsplit(".", 1)[0] if base_output else None
rz_node = rz_output.rsplit(".", 1)[0] if rz_output else None
report["sample_graph_detail"] = {
    "offset": sample_offset, "joint": sample_joint, "driven": driven,
    "summation": summation, "sum_type": cmds.nodeType(summation) if summation else None,
    "tx_output": tx_output, "direction_node": direction, "base_output": base_output,
    "base_node": base, "rz_output": rz_output,
    "types": [cmds.nodeType(n) for n in (direction, base, rz_node) if n],
    "same_sum_output": ns["_same_plug"](driven, summation + ".output1D") if summation else False,
    "same_tx_output": ns["_same_plug"](tx_output, direction + ".outputX") if direction else False,
    "same_base_output": ns["_same_plug"](base_output, base + ".outputX") if base else False,
    "sign_value": cmds.getAttr(direction + ".input2X") if direction else None,
    "sign_source": ns["_source"](direction + ".input2X") if direction else None,
    "sign_expected": ns["_translate_direction"](sample_joint, "Z"),
    "base_offset_source": ns["_source"](base + ".input1X") if base else None,
    "base_factor_source": ns["_source"](base + ".input2X") if base else None,
    "rz_offset_source": ns["_source"](rz_node + ".input1Y") if rz_node else None,
    "rz_factor_source": ns["_source"](rz_node + ".input2Y") if rz_node else None,
    "operation_values": [cmds.getAttr(n + ".operation") for n in (summation, base, direction, rz_node) if n],
    "controller_translateX_limits_for_multiplier_1": ns["_mapped_translate_limits"](
        sample_joint, "Z", 1.0),
}
_mcp_maya_results = json.dumps({"sample_graph_detail": report["sample_graph_detail"],
    "configured_count": sum(1 for row in report["rotateZ_targets"] if row["graph_configured"]),
    "target_count": len(report["rotateZ_targets"]),
    "controller_limit_option_visible": report.get("controller_limit_option_visible", False)}, ensure_ascii=False)
'''.replace("BUILDER", repr(str(BUILDER)))

if __name__ == "__main__":
    print(client.run_capture_script(code))
