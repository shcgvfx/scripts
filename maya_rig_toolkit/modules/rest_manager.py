"""JSON rest snapshot capture and comparison; capture is explicit and never auto-restores."""
import json, os
from datetime import datetime, timezone
from maya_rig_toolkit.core.joint_utils import inspect_joint
from maya_rig_toolkit.core.matrix_utils import matrix_max_delta
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.transactions import undo_chunk

def capture_snapshot(cmds, joints=None, rig_id="scene", module_id="all", allow_pose=False):
    if joints is None:
        from maya_rig_toolkit.core.joint_chain import selected_joint_hierarchy
        joints = selected_joint_hierarchy(cmds)
    else:
        joints = list(joints)
    if not joints:
        raise ValueError("스냅샷 대상 조인트가 없습니다.")
    resolved = []
    for joint in joints:
        paths = cmds.ls(joint, long=True, type="joint") or []
        if len(paths) != 1:
            raise ValueError("스냅샷 joint 경로가 없거나 모호합니다: %s" % joint)
        resolved.append(paths[0])
    joints = resolved
    pose_indicators = []
    for joint in joints:
        rotation = cmds.getAttr(joint + ".rotate")[0]
        incoming = cmds.listConnections(joint + ".rotate", source=True, destination=False, plugs=True) or []
        keyed = []
        for attribute in ("translate", "rotate", "jointOrient"):
            for axis in "XYZ":
                plug = "%s.%s%s" % (joint, attribute, axis)
                if (cmds.objExists(plug) and
                        (cmds.keyframe(plug, query=True, keyframeCount=True) or 0)):
                    keyed.append(plug)
        if any(abs(float(value)) > 1e-5 for value in rotation) or incoming or keyed:
            pose_indicators.append({"joint": joint, "rotate": list(rotation),
                                    "incomingRotateConnections": incoming,
                                    "keyedTransformPlugs": keyed})
    if pose_indicators and not allow_pose:
        raise RuntimeError("Rest 상태가 아닐 가능성이 있는 조인트가 %d개 있습니다. 별도 포즈 스냅샷이 목적이면 allow_pose=True를 명시하세요." % len(pose_indicators))
    records = []
    for joint in joints:
        data = inspect_joint(cmds, joint)
        data["localMatrix"] = cmds.xform(joint, query=True, objectSpace=True, matrix=True)
        data["boneLength"] = None
        children = cmds.listRelatives(joint, children=True, type="joint", fullPath=True) or []
        if children:
            t = cmds.getAttr(children[0] + ".translate")[0]
            data["boneLength"] = sum(float(v) ** 2 for v in t) ** 0.5
        data["preferredAngle"] = cmds.getAttr(joint + ".preferredAngle")[0] if cmds.attributeQuery("preferredAngle", node=joint, exists=True) else None
        records.append(data)
    return {"schemaVersion": 1, "rigId": rig_id, "moduleId": module_id,
            "captureType": "pose" if pose_indicators else "rest_candidate",
            "poseIndicators": pose_indicators,
            "mayaVersion": cmds.about(version=True), "capturedAtUtc": datetime.now(timezone.utc).isoformat(), "joints": records}

def save_snapshot(snapshot, path):
    path = os.path.abspath(path)
    if os.path.exists(path):
        raise FileExistsError("기존 스냅샷 덮어쓰기는 금지되어 있습니다. 다른 경로를 선택하세요: " + path)
    descriptor = None
    created = False
    try:
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
        descriptor = os.open(path, flags, 0o666)
        created = True
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = None
            json.dump(snapshot, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception as exc:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if created:
            try:
                os.remove(path)
            except OSError as cleanup_error:
                raise RuntimeError("Rest snapshot 저장에 실패했고 불완전한 파일을 지우지 못했습니다: %s (%s)"
                                   % (path, cleanup_error)) from exc
        raise
    return path

def load_snapshot(path):
    with open(path, encoding="utf-8") as stream:
        data = json.load(stream)
    if data.get("schemaVersion") != 1 or not isinstance(data.get("joints"), list):
        raise ValueError("지원하지 않는 스냅샷 스키마입니다.")
    return data

def compare_snapshot(cmds, snapshot, tolerance=1e-5):
    issues = []
    by_path = {joint: joint for joint in (cmds.ls(type="joint", long=True) or [])}
    for saved in snapshot["joints"]:
        path = saved["name"]
        if path not in by_path:
            short = path.rsplit("|",1)[-1]
            matches = cmds.ls(short, long=True, type="joint") or []
            if len(matches) == 1: path = matches[0]
            else:
                issues.append({"kind":"missing_or_ambiguous", "node":saved["name"], "matches":matches}); continue
        current = by_path.get(path) or path
        parent = (cmds.listRelatives(current, parent=True, fullPath=True) or [None])[0]
        if parent != saved.get("parent"):
            issues.append({"kind":"parent_changed", "node":current, "saved":saved.get("parent"), "current":parent})
        leaf = current.rsplit("|", 1)[-1]
        namespace = leaf.rsplit(":", 1)[0] if ":" in leaf else ""
        if namespace != saved.get("namespace", ""):
            issues.append({"kind":"namespace_changed", "node":current, "saved":saved.get("namespace", ""), "current":namespace})
        local = cmds.xform(current, q=True, os=True, matrix=True)
        world = cmds.xform(current, q=True, ws=True, matrix=True)
        if matrix_max_delta(local, saved["localMatrix"]) > tolerance:
            issues.append({"kind":"local_matrix_difference", "node":current})
        if matrix_max_delta(world, saved["worldMatrix"]) > tolerance:
            issues.append({"kind":"world_matrix_difference", "node":current})
        orient = cmds.getAttr(current + ".jointOrient")[0]
        if max(abs(a-b) for a,b in zip(orient, saved["jointOrient"])) > tolerance:
            issues.append({"kind":"joint_orientation_changed", "node":current})
        rotate_order = cmds.getAttr(current + ".rotateOrder")
        if rotate_order != saved.get("rotateOrder"):
            issues.append({"kind":"rotate_order_changed", "node":current, "saved":saved.get("rotateOrder"), "current":rotate_order})
        preferred = (cmds.getAttr(current + ".preferredAngle")[0]
                     if cmds.attributeQuery("preferredAngle", node=current, exists=True) else None)
        saved_preferred = saved.get("preferredAngle")
        if preferred is not None and saved_preferred is not None and max(
                abs(float(a) - float(b)) for a, b in zip(preferred, saved_preferred)) > tolerance:
            issues.append({"kind": "preferred_angle_changed", "node": current,
                           "saved": saved_preferred, "current": preferred})
        rotate = cmds.getAttr(current + ".rotate")[0]
        if max(abs(a-b) for a,b in zip(rotate, saved.get("rotate", (0.0, 0.0, 0.0)))) > tolerance:
            issues.append({"kind":"current_pose_difference", "node":current, "saved":saved.get("rotate"), "current":rotate})
        translate = cmds.getAttr(current + ".translate")[0]
        if max(abs(a-b) for a,b in zip(translate, saved.get("translate", ()))) > tolerance:
            issues.append({"kind":"joint_translate_changed", "node":current, "saved":saved.get("translate"), "current":translate})
        if saved.get("boneLength") is not None:
            children = cmds.listRelatives(current, children=True, type="joint", fullPath=True) or []
            if children:
                t=cmds.getAttr(children[0]+".translate")[0]; length=sum(float(v)**2 for v in t)**0.5
                if abs(length-saved["boneLength"]) > tolerance: issues.append({"kind":"bone_length_changed", "node":current})
    return issues


def validate_rest(cmds, snapshot, tolerance=1e-5):
    """Validate current joints against an explicit saved rest snapshot."""
    issues = compare_snapshot(cmds, snapshot, tolerance=tolerance)
    return {"status": "PASS" if not issues else "FAIL", "valid": not issues,
            "issues": issues, "sceneChanged": False}


def preview_snapshot_apply(cmds, snapshot, joints, tolerance=1e-5):
    """Preview applying saved local translate/rotate to explicitly selected joints.

    This intentionally rejects ENV/skinned, referenced, keyed, locked, or
    connected joints. It never changes jointOrient, hierarchy, skin, or keys.
    """
    if not joints:
        raise ValueError("스냅샷 적용 대상 skeleton joint를 선택하세요.")
    saved_by_path = {record.get("name"): record for record in snapshot.get("joints", [])}
    changes, issues = [], []
    seen = set()
    ordered = sorted((cmds.ls(node, long=True) or [node] for node in joints),
                     key=lambda paths: paths[0].count("|"))
    all_joint_paths = set(cmds.ls(type="joint", long=True) or [])
    for paths in ordered:
        if len(paths) != 1 or paths[0] not in all_joint_paths:
            issues.append({"node": str(paths), "reason": "선택 대상이 없거나 joint가 아닙니다."})
            continue
        joint = paths[0]
        if joint in seen:
            continue
        seen.add(joint)
        record = saved_by_path.get(joint)
        if record is None:
            issues.append({"node": joint, "reason": "스냅샷에서 일치하는 full DAG 경로를 찾지 못했습니다."})
            continue
        leaf = joint.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
        if leaf.casefold().endswith("_env") or skin_clusters_for_joint(cmds, joint):
            issues.append({"node": joint, "reason": "ENV 또는 skinCluster 영향 joint는 복원 대상이 아닙니다."})
            continue
        parent = (cmds.listRelatives(joint, parent=True, fullPath=True) or [None])[0]
        if parent != record.get("parent"):
            issues.append({"node": joint, "reason": "부모 계층이 스냅샷과 다릅니다."})
            continue
        current_orient = cmds.getAttr(joint + ".jointOrient")[0]
        saved_orient = record.get("jointOrient", current_orient)
        if max(abs(float(a) - float(b)) for a, b in zip(current_orient, saved_orient)) > tolerance:
            issues.append({"node": joint, "reason": "jointOrient가 달라 안전하게 로컬 포즈를 복원할 수 없습니다."})
            continue
        if cmds.getAttr(joint + ".rotateOrder") != record.get("rotateOrder", cmds.getAttr(joint + ".rotateOrder")):
            issues.append({"node": joint, "reason": "rotateOrder가 스냅샷과 다릅니다."})
            continue
        try:
            if cmds.referenceQuery(joint, isNodeReferenced=True):
                issues.append({"node": joint, "reason": "reference 노드는 복원할 수 없습니다."})
                continue
        except RuntimeError:
            pass
        blockers = []
        for channel in ("translateX", "translateY", "translateZ",
                        "rotateX", "rotateY", "rotateZ"):
            plug = joint + "." + channel
            if cmds.getAttr(plug, lock=True):
                blockers.append(channel + " locked")
            if cmds.listConnections(plug, source=True, destination=False, plugs=True) or []:
                blockers.append(channel + " connected")
            if cmds.keyframe(plug, query=True, keyframeCount=True) or 0:
                blockers.append(channel + " keyed")
        if blockers:
            issues.append({"node": joint, "reason": ", ".join(blockers)})
            continue
        current_t = cmds.getAttr(joint + ".translate")[0]
        current_r = cmds.getAttr(joint + ".rotate")[0]
        target_t = tuple(float(value) for value in record.get("translate", current_t))
        target_r = tuple(float(value) for value in record.get("rotate", current_r))
        changes.append({"joint": joint, "currentTranslate": current_t,
                        "targetTranslate": target_t, "currentRotate": current_r,
                        "targetRotate": target_r,
                        "changed": max(*(abs(a-b) for a, b in zip(current_t, target_t)),
                                       *(abs(a-b) for a, b in zip(current_r, target_r))) > tolerance})
    return {"changes": changes, "issues": issues,
            "canApply": bool(changes) and not issues, "sceneChanged": False,
            "scope": "selected joints only", "attributes": ["translate", "rotate"]}


def apply_snapshot(cmds, snapshot, joints):
    """Apply a previously previewed snapshot to safe selected skeleton joints."""
    preview = preview_snapshot_apply(cmds, snapshot, joints)
    if not preview["canApply"]:
        raise RuntimeError("스냅샷 적용을 중단했습니다: " + json.dumps(preview["issues"], ensure_ascii=False))
    changed = []
    previous = {item["joint"]: {
        "translate": tuple(item["currentTranslate"]),
        "rotate": tuple(item["currentRotate"]),
    } for item in preview["changes"]}
    try:
        with undo_chunk(cmds, "Apply Skeleton Pose Snapshot"):
            try:
                for item in preview["changes"]:
                    joint = item["joint"]
                    for attr, values in (("translate", item["targetTranslate"]),
                                         ("rotate", item["targetRotate"])):
                        for axis, value in zip("XYZ", values):
                            cmds.setAttr("%s.%s%s" % (joint, attr, axis), value)
                    changed.append(joint)
            except Exception as exc:
                rollback_errors = []
                for joint, values in reversed(list(previous.items())):
                    for attr in ("translate", "rotate"):
                        for axis, value in zip("XYZ", values[attr]):
                            try:
                                cmds.setAttr("%s.%s%s" % (joint, attr, axis), value)
                            except Exception as rollback_error:
                                rollback_errors.append("%s.%s%s: %s" %
                                                       (joint, attr, axis, rollback_error))
                if rollback_errors:
                    raise RuntimeError("Rest snapshot 적용 실패: %s\n이전 pose 일부 복구 실패: %s"
                                       % (exc, "; ".join(rollback_errors))) from exc
                raise RuntimeError("Rest snapshot 적용 실패; 변경 전 pose로 되돌렸습니다: %s" % exc) from exc
    except Exception:
        raise
    verified = preview_snapshot_apply(cmds, snapshot, joints)
    if not verified["canApply"] or any(item["changed"] for item in verified["changes"]):
        raise RuntimeError("적용 후 스냅샷 값 검증에 실패했습니다: " + json.dumps(verified, ensure_ascii=False))
    return {"applied": changed, "verified": True, "sceneChanged": bool(changed),
            "jointOrientModified": False, "skinModified": False, "keysDeleted": False}
