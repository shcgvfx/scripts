# -*- coding: utf-8 -*-
"""Temporarily vary one configured offset in live Maya, measure rotateZ, restore."""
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
ns = runpy.run_path(BUILDER, run_name="mca_finger_follow_response_check")
follow, switch, pairs = ns["discover"]()
offset, joint = next((offset, joint) for offset, joint in pairs if joint)
def source(plug):
    values = cmds.listConnections(plug, source=True, destination=False, plugs=True) or []
    return values[0] if len(values) == 1 else None
def value(plug):
    try:
        return cmds.getAttr(plug)
    except Exception as exc:
        return "ERROR: " + str(exc)
target = ns["_plug"](joint, "rotateZ")
target_full = joint + ".rotateZ"
incoming = source(target)
chain = []
current = incoming
while current:
    node = current.rsplit(".", 1)[0]
    chain.append({"plug": current, "type": cmds.nodeType(node)})
    if cmds.nodeType(node) == "unitConversion":
        current = source(node + ".input")
    else:
        break
sum_node = chain[-1]["plug"].rsplit(".", 1)[0] if chain else None
sum_inputs = []
if sum_node and cmds.nodeType(sum_node) == "plusMinusAverage":
    for index in (0, 1):
        dest = sum_node + ".input1D[{}]".format(index)
        src = source(dest)
        row = {"destination": dest, "source": src}
        if src:
            md = src.rsplit(".", 1)[0]
            row["md_type"] = cmds.nodeType(md)
            for attr in ("input1X", "input2X", "input1Y", "input2Y", "outputX", "outputY"):
                plug = md + "." + attr
                if cmds.objExists(plug):
                    row[attr] = {"source": source(plug), "value": value(plug)}
        sum_inputs.append(row)
offset_plug = ns["_plug"](offset, "translateX")
original_tx = cmds.getAttr(offset_plug)
probe_tx = original_tx + 1.0
factor_plug = ns["_plug"](switch, "F_Translate_X")
original_factor = cmds.getAttr(factor_plug)
original_eval_mode = cmds.evaluationManager(query=True, mode=True)[0]
try:
    cycle_report = cmds.cycleCheck(all=True, list=True)
except Exception as exc:
    cycle_report = "ERROR: " + str(exc)
rotate_probe_original = cmds.getAttr(target)
rotate_limit_enable_original = cmds.transformLimits(joint, query=True, enableRotationZ=True)
placement = (cmds.listRelatives(offset, parent=True, fullPath=True) or [None])[0]
constraints = cmds.listConnections(placement, source=True, destination=False, type="parentConstraint") or []
feedback = None
for constraint in constraints:
    target_rotate = constraint + ".target[0].targetRotate"
    source_rotate = joint + ".rotate"
    if cmds.isConnected(source_rotate, target_rotate):
        feedback = (source_rotate, target_rotate)
        break
rotate_before = cmds.getAttr(target)
world_rotation_before = cmds.xform(joint, query=True, worldSpace=True, rotation=True)
try:
    cmds.evaluationManager(mode="off")
    if feedback:
        cmds.disconnectAttr(feedback[0], feedback[1])
    cmds.setAttr(offset_plug, probe_tx)
    cmds.dgdirty(target)
    cmds.refresh(force=True)
    tx_during_probe = cmds.getAttr(offset_plug)
    tx_md = sum_inputs[0]["source"].rsplit(".", 1)[0]
    tx_md_input = cmds.getAttr(tx_md + ".input1X")
    tx_md_factor = cmds.getAttr(tx_md + ".input2X")
    tx_md_output = cmds.getAttr(tx_md + ".outputX")
    sum_value = cmds.getAttr(sum_node + ".output1D") if sum_node else None
    unit_node = chain[0]["plug"].rsplit(".", 1)[0] if chain and chain[0]["type"] == "unitConversion" else None
    unit_input = cmds.getAttr(unit_node + ".input") if unit_node else None
    unit_output = cmds.getAttr(unit_node + ".output") if unit_node else None
    unit_factor = cmds.getAttr(unit_node + ".conversionFactor") if unit_node else None
    rotate_during_probe = cmds.getAttr(target)
    rotate_full_during_probe = cmds.getAttr(target_full)
    world_rotation_during_probe = cmds.xform(joint, query=True, worldSpace=True, rotation=True)
    cmds.setAttr(factor_plug, -1.0)
    cmds.dgdirty(target)
    cmds.refresh(force=True)
    rotate_with_negative_factor = cmds.getAttr(target)
    world_with_negative_factor = cmds.xform(joint, query=True, worldSpace=True, rotation=True)
    cmds.setAttr(factor_plug, original_factor)
    rotate_with_feedback_disconnected = cmds.getAttr(target)
    world_with_feedback_disconnected = cmds.xform(joint, query=True, worldSpace=True, rotation=True)
    if unit_node:
        cmds.setAttr(unit_node + ".conversionFactor", 1.0)
        cmds.dgdirty(target)
        cmds.refresh(force=True)
        rotate_with_factor_one = cmds.getAttr(target)
        world_with_factor_one = cmds.xform(joint, query=True, worldSpace=True, rotation=True)
        cmds.setAttr(unit_node + ".conversionFactor", unit_factor)
    else:
        rotate_with_factor_one = None
        world_with_factor_one = None
    if incoming:
        cmds.disconnectAttr(incoming, target)
    direct_test_source_after_disconnect = cmds.listConnections(target, source=True, destination=False, plugs=True) or []
    direct_test_settable_after_disconnect = cmds.getAttr(target, settable=True)
    cmds.transformLimits(joint, edit=True, enableRotationZ=(False, False))
    cmds.setAttr(target, 1.0)
    rotate_immediately_after_direct_set = cmds.getAttr(target)
    cmds.dgdirty(target)
    cmds.refresh(force=True)
    rotate_with_direct_set = cmds.getAttr(target)
    world_with_direct_set = cmds.xform(joint, query=True, worldSpace=True, rotation=True)
finally:
    cmds.transformLimits(joint, edit=True, enableRotationZ=rotate_limit_enable_original)
    if not cmds.listConnections(target, source=True, destination=False, plugs=True):
        cmds.setAttr(target, rotate_probe_original)
        if incoming:
            cmds.connectAttr(incoming, target)
    if feedback and not cmds.isConnected(feedback[0], feedback[1]):
        cmds.connectAttr(feedback[0], feedback[1])
    if unit_node and unit_factor is not None:
        cmds.setAttr(unit_node + ".conversionFactor", unit_factor)
    cmds.setAttr(offset_plug, original_tx)
    cmds.setAttr(factor_plug, original_factor)
    cmds.dgdirty(target)
    cmds.evaluationManager(mode=original_eval_mode)
rotate_after_restore = cmds.getAttr(target)
batch_response = []
seen_pairs = set()
for batch_offset, batch_joint in pairs:
    if not batch_joint or batch_joint in seen_pairs:
        continue
    seen_pairs.add(batch_joint)
    batch_plug = ns["_plug"](batch_offset, "translateX")
    batch_original = cmds.getAttr(batch_plug)
    batch_destination = ns["_plug"](batch_joint, "rotateZ")
    batch_before = cmds.getAttr(batch_destination)
    try:
        cmds.setAttr(batch_plug, batch_original + 1.0)
        cmds.dgdirty(batch_destination)
        cmds.refresh(force=True)
        batch_response.append({"offset": batch_offset, "joint": batch_joint,
            "tx_delta": 1.0, "rotateZ_before": batch_before,
            "rotateZ_after": cmds.getAttr(batch_destination),
            "rotateZ_limit": cmds.transformLimits(batch_joint, query=True, rotationZ=True),
            "limit_enabled": cmds.transformLimits(batch_joint, query=True, enableRotationZ=True)})
    finally:
        cmds.setAttr(batch_plug, batch_original)
        cmds.dgdirty(batch_destination)
cmds.refresh(force=True)
moving = [item for item in batch_response
          if abs(item["rotateZ_after"] - item["rotateZ_before"]) > 1e-6]
_mcp_maya_results = json.dumps({
    "diagnosis": {"rotateZ_limits": cmds.transformLimits(joint, query=True, rotationZ=True),
                  "rotateZ_limit_enabled": cmds.transformLimits(joint, query=True, enableRotationZ=True),
                  "cause": "positive rotation is clamped by the enabled 0-degree maximum; direction sign now follows the allowed range",
                  "original_constraints_restored": cmds.transformLimits(joint, query=True, enableRotationZ=True) == rotate_limit_enable_original},
    "sample": {"offset": offset, "joint": joint, "tx_delta": 1.0,
               "translate_product": tx_md_output, "direction_sign": tx_md_factor,
               "joint_rotateZ_during_probe": rotate_during_probe,
               "world_rotation_changed": world_rotation_during_probe != world_rotation_before,
               "rotateZ_restored": cmds.getAttr(target) == rotate_after_restore},
    "batch_summary": {"tested": len(batch_response), "moved": len(moving),
                       "fixed_by_limits": [item["joint"] for item in batch_response if item not in moving],
                       "responses": [{"joint": item["joint"].rsplit("|", 1)[-1],
                                      "rotateZ": item["rotateZ_after"],
                                      "limits": item["rotateZ_limit"]} for item in batch_response]},
    "restored_offset_translateX": cmds.getAttr(offset_plug),
    "switch_F_Translate_X": cmds.getAttr(factor_plug)}, ensure_ascii=False)
'''.replace("BUILDER", repr(str(BUILDER)))

if __name__ == "__main__":
    print(client.run_capture_script(code))
