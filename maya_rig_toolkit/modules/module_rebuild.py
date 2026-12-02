"""Dry-run-first, ownership-scoped rebuild for toolkit modules.

Rebuild is deliberately conservative. It refuses animated owned nodes, external
downstream consumers, unowned DAG descendants, stale metadata, or protected skin
data. A Maya undo chunk groups the operation for user convenience; explicit
renaming backups provide the actual rollback path if a builder fails.
"""
from __future__ import annotations

import json
import uuid

from maya_rig_toolkit.core.metadata import inspect_module_record
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.transactions import undo_chunk

PROTECTED_TYPES = {"skinCluster", "geometryFilter"}
SUPPORTED_MODULES = {"L_arm", "L_leg", "L_hand", "M_spine", "M_upChest", "M_face"}


def _leaf(node):
    return node.rsplit("|", 1)[-1]


def _uuid(cmds, node):
    values = cmds.ls(node, uuid=True) or []
    return values[0] if values else None


def _resolve_uuid(cmds, value):
    # Maya `ls` accepts a UUID as its object argument, avoiding a full-scene scan.
    matches = cmds.ls(value, long=True) or []
    matches = [node for node in matches if _uuid(cmds, node) == value]
    if len(matches) != 1:
        raise RuntimeError("소유 노드 UUID를 유일한 DAG/DG 노드로 확인할 수 없습니다: " + value)
    return matches[0]


def _json_attr(record, name, default):
    try:
        return json.loads(record.get(name, "") or "")
    except (TypeError, ValueError) as exc:
        raise ValueError("모듈 metadata JSON이 손상되었습니다: %s (%s)" % (name, exc))


def _record(cmds, metadata_node):
    record = inspect_module_record(cmds, metadata_node)
    record["moduleName"] = record.get("moduleName", "")
    record["ownedNodes"] = list(dict.fromkeys(record.get("ownedNodes") or []))
    record["inputAttachments"] = _json_attr(record, "inputAttachmentsJson", {})
    record["outputAttachments"] = _json_attr(record, "outputAttachmentsJson", {})
    record["sourceGuides"] = _json_attr(record, "sourceGuidesJson", [])
    return record


def _animated_plugs(cmds, node):
    found = []
    for plug in cmds.listAttr(node, keyable=True) or []:
        full = node + "." + plug
        if cmds.objExists(full) and (cmds.keyframe(full, query=True, keyframeCount=True) or 0):
            found.append(full)
    return found


def _external_connections(cmds, node, owned_ids):
    """Return external incoming/outgoing DG plugs, excluding parent DAG links."""
    incoming, outgoing = [], []
    pairs = cmds.listConnections(node, source=True, destination=True,
                                 plugs=True, connections=True) or []
    for index in range(0, len(pairs) - 1, 2):
        first, second = pairs[index:index + 2]
        # With connections=True, first is the plug on the queried node.
        local, other = first, second
        local_node, other_node = local.split(".", 1)[0], other.split(".", 1)[0]
        local_id, other_id = _uuid(cmds, local_node), _uuid(cmds, other_node)
        if not local_id or local_id not in owned_ids or (other_id and other_id in owned_ids):
            # Parent/child DAG connections are part of the owned hierarchy.
            continue
        local_is_destination = bool(cmds.connectionInfo(local, isDestination=True))
        item = {"ownedPlug": local, "externalPlug": other}
        (incoming if local_is_destination else outgoing).append(item)
    return incoming, outgoing


def _input_node_names(value, result):
    if isinstance(value, str):
        if value:
            result.add(value)
    elif isinstance(value, dict):
        for child in value.values():
            _input_node_names(child, result)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _input_node_names(child, result)


def _declared_input_nodes(module, data):
    nodes = set()
    for key in ("controlsParent", "skeletonParent", "systemsParent"):
        if data.get(key):
            nodes.add(data[key])
    if module in ("L_arm", "L_leg"):
        nodes.update(data.get("guideChain", []))
        nodes.update((data.get("spaceTargets") or {}).values())
        if module == "L_arm" and data.get("startAttachment"):
            nodes.add(data["startAttachment"])
    elif module == "M_spine":
        nodes.update(data.get("guides", []))
        nodes.update(data.get("controls", {}).values())
    elif module == "M_upChest":
        nodes.update((data.get("chestResult"), data.get("upChestGuide"),
                      data.get("upChestGuideParent")))
    elif module == "L_hand":
        nodes.add(data.get("wristResult"))
        for chain in data.get("fingerGuides", {}).values():
            nodes.update(chain)
    elif module == "M_face":
        nodes.update((data.get("headAttachment"), data.get("neckAttachment")))
        guides = data.get("guides", {})
        for key in ("neckGuides", "tongueGuides"):
            nodes.update(guides.get(key, []))
        nodes.update((guides.get("headGuide"), guides.get("jawGuide")))
        for key in ("eyes", "teethGuides"):
            nodes.update(guides.get(key, {}).values())
        for chains in guides.get("faceGuides", {}).values():
            nodes.update(chains)
    elif module.endswith("_ENV_BRIDGE"):
        nodes.update(data.get("driverChain", []))
        nodes.update(data.get("envelopeChain", []))
    return {node for node in nodes if node}


def _declared_output_nodes(module, data):
    if module.endswith("_ENV_BRIDGE"):
        return set(data.get("envelopeJoints", []))
    return set()


def _delete_owned_backups(cmds, renamed):
    """Delete only old owned DAG roots and owned DG nodes, once each."""
    owned_ids = {uid for uid, _old, _backup in renamed}
    dag_roots, dg_nodes = [], []
    for uid, _old, _backup in renamed:
        node = _resolve_uuid(cmds, uid)
        if cmds.objectType(node, isAType="dagNode"):
            parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
            if not parent or _uuid(cmds, parent) not in owned_ids:
                dag_roots.append(node)
        else:
            dg_nodes.append(node)
    if dag_roots:
        cmds.delete(*dag_roots)
    if dg_nodes:
        live_dg = [node for node in dg_nodes if cmds.objExists(node)]
        if live_dg:
            cmds.delete(*live_dg)


def _remaining_backup_nodes(cmds, renamed):
    """Return old owned nodes that still exist after the cleanup commit point."""
    remaining = []
    for uid, _old_name, _backup_name in renamed:
        try:
            node = _resolve_uuid(cmds, uid)
        except RuntimeError:
            continue
        if _leaf(node).startswith("MRT_BACKUP_"):
            remaining.append(node)
    return sorted(remaining)


def preview_rebuild(cmds, metadata_node):
    """Read-only safety report. `canRebuild` is false on any unresolved risk."""
    record = _record(cmds, metadata_node)
    module_name = record["moduleName"]
    issues, owned = [], []
    if module_name not in SUPPORTED_MODULES and not module_name.endswith("_ENV_BRIDGE"):
        issues.append({"severity": "ERROR", "message": "지원하지 않는 모듈 유형: " + module_name})
    if not record["ownedNodes"]:
        issues.append({"severity": "ERROR", "message": "metadata에 소유 노드가 없습니다."})

    owned_ids = set()
    for node in record["ownedNodes"]:
        if not cmds.objExists(node):
            issues.append({"severity": "ERROR", "node": node, "message": "소유 노드가 사라졌습니다."})
            continue
        uid = _uuid(cmds, node)
        if not uid:
            issues.append({"severity": "ERROR", "node": node, "message": "Maya UUID를 확인할 수 없습니다."})
            continue
        owned_ids.add(uid)
        owned.append({"name": node, "uuid": uid, "type": cmds.nodeType(node)})
        if cmds.nodeType(node) in PROTECTED_TYPES or _leaf(node).casefold().endswith("_env"):
            issues.append({"severity": "ERROR", "node": node, "message": "ENV/skin 관련 노드는 재빌드 대상이 될 수 없습니다."})
        keys = _animated_plugs(cmds, node)
        if keys:
            issues.append({"severity": "ERROR", "node": node, "message": "키가 있는 소유 노드가 있습니다. 키 보존 절차가 필요합니다.", "plugs": keys})

    # A toolkit-owned transform may contain shapes created by Maya commands;
    # every other child must itself be an explicitly owned node.
    for item in list(owned):
        if cmds.nodeType(item["name"]) not in ("transform", "joint"):
            continue
        descendants = cmds.listRelatives(item["name"], allDescendents=True,
                                         fullPath=True) or []
        for child in descendants:
            child_type = cmds.nodeType(child)
            if child_type in ("nurbsCurve", "mesh", "locator"):
                continue
            child_id = _uuid(cmds, child)
            if child_id not in owned_ids:
                issues.append({"severity": "ERROR", "node": child,
                               "message": "소유 목록에 없는 DAG 자식이 있어 안전하게 교체할 수 없습니다."})

    meta_id = _uuid(cmds, metadata_node)
    owned_ids.add(meta_id)
    allowed_inputs = set()
    _input_node_names(record["inputAttachments"], allowed_inputs)
    declared_nodes = _declared_input_nodes(module_name, record["inputAttachments"])
    output_nodes = _declared_output_nodes(module_name, record["outputAttachments"])
    output_ids = {_uuid(cmds, node) for node in output_nodes if cmds.objExists(node)}
    for node in declared_nodes:
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1:
            issues.append({"severity": "ERROR", "node": node,
                           "message": "필수 module input이 누락되었거나 이름이 모호합니다."})
        elif (_uuid(cmds, matches[0]) not in output_ids and
              cmds.nodeType(matches[0]) == "joint"):
            skins = skin_clusters_for_joint(cmds, matches[0])
            if skins:
                issues.append({"severity": "ERROR", "node": matches[0],
                               "message": "skinCluster에 연결된 입력 joint가 있어 안전 재빌드를 중단합니다.",
                               "skinClusters": skins})
    allowed_inputs.update(declared_nodes)
    allowed_input_ids = {_uuid(cmds, node) for node in allowed_inputs if cmds.objExists(node)}
    for node in output_nodes:
        if not cmds.objExists(node):
            issues.append({"severity": "ERROR", "node": node,
                           "message": "필수 module output 대상이 사라졌습니다."})
    external_incoming, external_outgoing = [], []
    for item in owned:
        incoming, outgoing = _external_connections(cmds, item["name"], owned_ids)
        external_incoming.extend(incoming)
        external_outgoing.extend(outgoing)
    for connection in external_incoming:
        outside_name = connection["externalPlug"].split(".", 1)[0]
        # Maya's solver node is an implicit IK handle dependency, not user data.
        implicit_solver = (cmds.objExists(outside_name) and cmds.nodeType(outside_name) in
                           {"ikRPsolver", "ikSCsolver", "ikSplineSolver"})
        if _uuid(cmds, outside_name) not in allowed_input_ids and not implicit_solver:
            issues.append({"severity": "ERROR", "node": connection["ownedPlug"],
                           "message": "metadata에 선언되지 않은 외부 입력 연결입니다.",
                           "externalPlug": connection["externalPlug"]})
    for connection in external_outgoing:
        target_name = connection["externalPlug"].split(".", 1)[0]
        target_attr = connection["externalPlug"].split(".", 1)[1].split("[", 1)[0]
        source_name = connection["ownedPlug"].split(".", 1)[0]
        safe_env_rotation = (module_name.endswith("_ENV_BRIDGE") and
                             _uuid(cmds, target_name) in output_ids and
                             cmds.nodeType(source_name) == "orientConstraint" and
                             target_attr in {"constraintRotate", "rotate", "rotateX", "rotateY", "rotateZ"})
        if not safe_env_rotation:
            issues.append({"severity": "ERROR", "node": connection["ownedPlug"],
                           "message": "외부 노드가 모듈 출력에 연결되어 있습니다. 다운스트림 의존성을 먼저 분리해야 합니다.",
                           "externalPlug": connection["externalPlug"]})

    # Rebuilders currently create canonical names in root namespace.
    if cmds.namespaceInfo(currentNamespace=True) != ":":
        issues.append({"severity": "ERROR", "message": "현재 namespace가 root가 아니므로 이름 충돌을 안전하게 보장할 수 없습니다."})
    return {"module": module_name, "metadata": metadata_node, "ownedNodes": owned,
            "externalIncoming": external_incoming, "externalOutgoing": external_outgoing,
            "issues": issues, "canRebuild": not issues, "dryRun": True,
            "sceneChanged": False,
            "summary": "재빌드 가능" if not issues else "차단 항목 %d개" % len(issues)}


def _builder_call(cmds, record):
    module = record["moduleName"]
    data = record["inputAttachments"]
    if module.endswith("_ENV_BRIDGE"):
        from maya_rig_toolkit.modules.env_bridge import build_env_bridge
        return build_env_bridge(cmds, data["driverChain"], data["envelopeChain"],
                                module=module,
                                require_skin_influences=data["requireSkinInfluences"],
                                length_tolerance=data["lengthTolerance"])
    if module == "L_arm":
        from maya_rig_toolkit.modules.arm_builder import build_arm
        return build_arm(cmds, data["guideChain"], controls_parent=data["controlsParent"],
                         skeleton_parent=data["skeletonParent"], systems_parent=data["systemsParent"],
                         module=module, control_size=data["controlSize"],
                         pv_distance_multiplier=data["pvDistanceMultiplier"],
                         start_attachment=data.get("startAttachment"),
                         space_targets=data.get("spaceTargets"))
    if module == "L_leg":
        from maya_rig_toolkit.modules.leg_builder import build_leg
        return build_leg(cmds, data["guideChain"], controls_parent=data["controlsParent"],
                         skeleton_parent=data["skeletonParent"], systems_parent=data["systemsParent"],
                         module=module, control_size=data["controlSize"],
                         pivot_positions=data["pivotPositions"], bank_signs=data["bankSigns"],
                         pivot_axes=data["pivotAxes"], pv_distance_multiplier=data["pvDistanceMultiplier"],
                         roll_break_angle=data.get("rollBreakAngle", 45.0),
                         space_targets=data.get("spaceTargets"))
    if module == "M_spine":
        from maya_rig_toolkit.modules.spine_builder import build_spine
        owned_ids = {_uuid(cmds, node) for node in record["ownedNodes"]}
        inputs = {key: value for key, value in data["controls"].items()
                  if _uuid(cmds, value) not in owned_ids}
        if not inputs:
            inputs = None
        return build_spine(cmds, data["guides"], module=module,
                           controls_parent=data["controlsParent"], skeleton_parent=data["skeletonParent"],
                           systems_parent=data["systemsParent"], control_size=data["controlSize"],
                           controls=inputs)
    if module == "M_upChest":
        from maya_rig_toolkit.modules.upchest_builder import build_upchest_fk
        return build_upchest_fk(cmds, data["chestResult"], data["upChestGuide"],
                                controls_parent=data["controlsParent"], skeleton_parent=data["skeletonParent"],
                                systems_parent=data["systemsParent"], module=module,
                                control_size=data["controlSize"])
    if module == "L_hand":
        from maya_rig_toolkit.modules.hand_builder import build_hand
        return build_hand(cmds, data["wristResult"], data["fingerGuides"],
                          controls_parent=data["controlsParent"], skeleton_parent=data["skeletonParent"],
                          systems_parent=data["systemsParent"], module=module,
                          control_size=data["controlSize"], finger_axes=data["axes"],
                          spread_signs=data["spreadSigns"])
    if module == "M_face":
        from maya_rig_toolkit.modules.face_builder import build_face
        inputs = data["guides"]
        return build_face(cmds, inputs["neckGuides"], inputs["headGuide"], inputs["jawGuide"],
                          inputs["tongueGuides"], data["headAttachment"], data["neckAttachment"],
                          controls_parent=data["controlsParent"], skeleton_parent=data["skeletonParent"],
                          systems_parent=data["systemsParent"], module=module,
                          control_size=data["controlSize"], eyes=inputs["eyes"],
                          face_guides=inputs["faceGuides"], teeth_guides=inputs["teethGuides"],
                          eye_aim_vector=data["eyeAimVector"], eye_up_vector=data["eyeUpVector"],
                          eye_aim_distance=data["eyeAimDistance"], allow_right=data["allowRight"])
    raise ValueError("지원되지 않는 모듈: " + module)


def rebuild_module(cmds, metadata_node, dry_run=True):
    """Rebuild an unanimated module, preserving the verified replacement at cleanup failure."""
    report = preview_rebuild(cmds, metadata_node)
    if dry_run:
        return report
    if not report["canRebuild"]:
        raise RuntimeError("안전 재빌드가 차단되었습니다: " + json.dumps(report["issues"], ensure_ascii=False))
    record = _record(cmds, metadata_node)
    uid_names = [(item["uuid"], item["name"]) for item in report["ownedNodes"]]
    uid_names.append((_uuid(cmds, metadata_node), metadata_node))
    token = uuid.uuid4().hex[:10]
    renamed = []
    disconnected_outputs = []
    result = None
    outgoing_specs = []
    for connection in report["externalOutgoing"]:
        local_node, local_attr = connection["ownedPlug"].split(".", 1)
        outgoing_specs.append((_uuid(cmds, local_node), local_attr, connection["externalPlug"]))
    old_selection = cmds.ls(selection=True, long=True) or []
    try:
        with undo_chunk(cmds, "Rebuild %s Module" % record["moduleName"]):
            for index, (uid, old_name) in enumerate(uid_names):
                live_name = _resolve_uuid(cmds, uid)
                backup_name = "MRT_BACKUP_%s_%03d" % (token, index)
                renamed_name = cmds.rename(live_name, backup_name)
                renamed.append((uid, old_name, renamed_name))
            for uid, local_attr, external_plug in outgoing_specs:
                renamed_source = _resolve_uuid(cmds, uid) + "." + local_attr
                cmds.disconnectAttr(renamed_source, external_plug)
                disconnected_outputs.append((uid, local_attr, external_plug))
            result = _builder_call(cmds, record)
            if not result or not result.get("metadata") or not cmds.objExists(result["metadata"]):
                raise RuntimeError("Builder returned without a verified module metadata node.")
            new_report = preview_rebuild(cmds, result["metadata"])
            if not new_report["canRebuild"]:
                raise RuntimeError("새 모듈 검증에 실패했습니다: " + json.dumps(new_report["issues"], ensure_ascii=False))
            # This is the irreversible cleanup commit point. If Maya partially
            # deletes the old module, keep the already verified replacement and
            # report any surviving backups instead of deleting the replacement
            # and pretending the original module can be fully restored.
            cleanup_warnings = []
            try:
                _delete_owned_backups(cmds, renamed)
            except Exception as cleanup_error:
                cleanup_warnings.append({
                    "reason": str(cleanup_error),
                    "remainingBackupNodes": _remaining_backup_nodes(cmds, renamed),
                })
            return {"module": record["moduleName"], "metadata": result["metadata"],
                    "createdNodes": result.get("createdNodes", []), "rebuilt": True,
                    "dryRun": False, "sceneChanged": True, "verified": True,
                    "cleanupComplete": not cleanup_warnings,
                    "cleanupWarnings": cleanup_warnings}
    except Exception:
        if result:
            new_nodes = list(result.get("createdNodes", []))
            new_nodes.append(result.get("metadata"))
            for node in reversed(new_nodes):
                if node and cmds.objExists(node):
                    try:
                        cmds.delete(node)
                    except Exception:
                        import traceback
                        traceback.print_exc()
        # Names are restored by UUID; the old module content and all its inputs survive.
        for uid, old_name, _backup in reversed(renamed):
            try:
                if cmds.ls(uid, long=True):
                    cmds.rename(_resolve_uuid(cmds, uid), _leaf(old_name))
            except Exception:
                # Keep rollback errors visible to Maya's Script Editor and caller.
                import traceback
                traceback.print_exc()
        for uid, local_attr, external_plug in disconnected_outputs:
            try:
                source = _resolve_uuid(cmds, uid) + "." + local_attr
                if cmds.objExists(source) and cmds.objExists(external_plug):
                    current = cmds.connectionInfo(external_plug, sourceFromDestination=True)
                    if not current:
                        cmds.connectAttr(source, external_plug, force=False)
            except Exception:
                import traceback
                traceback.print_exc()
        raise
    finally:
        valid = [node for node in old_selection if cmds.objExists(node)]
        cmds.select(valid, replace=True) if valid else cmds.select(clear=True)
