"""Read-only RIG hierarchy audit and approval-scoped structure edits."""
from __future__ import annotations

import re

from maya_rig_toolkit.core.naming import suggest_canonical_name, validate_name


ROLE_NAMES = {
    "CONTROLS_GRP": {"controls", "control", "ctrls", "controller", "controllers", "base_ctl", "base_ctl_grp"},
    "SKELETON_GRP": {"skeleton", "skeletons", "joint", "joints", "computation", "rigjoints"},
    "ENVELOPE_GRP": {"envelope", "env", "environment", "skin", "skinjoints"},
    "SYSTEMS_GRP": {"systems", "system", "rigsystems", "iksystems"},
    "GEOMETRY_GRP": {"geometry", "geo", "mesh", "meshes", "model", "models"},
    "SETUP_GRP": {"setup", "guides", "guide", "rigsetup"},
}
ROLE_ORDER = tuple(ROLE_NAMES)
RIG_LIKE_SUFFIXES = ("_ctl", "_placement", "_offset", "_space_grp", "_jnt", "_env",
                     "_fk_jnt", "_ik_jnt", "_drv_jnt", "_spl_jnt")
BACKUP_ROOT_NAMES = {"bkup", "backup", "back_up", "rig_backup"}
BACKUP_BRANCH_PATTERN = re.compile(r"(?:^|_)(?:bkup|backup|bak|old|copy)(?:_\d+)?$", re.IGNORECASE)
GENERIC_GROUP_PATTERN = re.compile(r"^(?:group|transform|joint)\d*$", re.IGNORECASE)
CONTROL_ANCHOR_SUFFIXES = ("_placement_grp", "_placement", "_ctl", "_ctrl")


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def _role(node):
    name = _leaf(node).casefold()
    if name.startswith("pasted__"):
        name = name[len("pasted__"):]
    for suffix in ("_grp", "_group"):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    for target, aliases in ROLE_NAMES.items():
        if name == target[:-4].casefold() or name in aliases:
            return target
    return None


def _resolve_root(cmds, root=None):
    if root:
        matches = cmds.ls(root, long=True) or []
    else:
        selected = cmds.ls(selection=True, long=True) or []
        if selected:
            matches = selected
        else:
            matches = cmds.ls("CHARACTER_RIG_GRP", long=True, type="transform") or []
    if len(matches) != 1 or not cmds.objExists(matches[0]):
        raise ValueError("CHARACTER_RIG_GRP 또는 분석할 transform 그룹 하나를 선택하세요.")
    node = matches[0]
    if cmds.nodeType(node) != "transform":
        raise ValueError("RIG 분석 대상은 joint가 아닌 transform 그룹이어야 합니다: " + node)
    return node


def _is_referenced(cmds, node):
    try:
        return bool(cmds.referenceQuery(node, isNodeReferenced=True))
    except RuntimeError:
        return False


def _is_animated_or_connected(cmds, node):
    for attr in ("translate", "rotate", "scale"):
        for axis in "XYZ":
            plug = "%s.%s%s" % (node, attr, axis)
            if cmds.keyframe(plug, query=True, keyframeCount=True) or 0:
                return True
            if cmds.listConnections(plug, source=True, destination=True) or []:
                return True
    return False


def _role_inventory(cmds, group):
    descendants = cmds.listRelatives(group, allDescendents=True, fullPath=True) or []
    types = [(node, cmds.nodeType(node)) for node in descendants]
    joints = [node for node, node_type in types if node_type == "joint"]
    mesh_shapes = [node for node, node_type in types if node_type == "mesh"]
    curve_shapes = [node for node, node_type in types if node_type == "nurbsCurve"]
    locator_shapes = [node for node, node_type in types if node_type == "locator"]
    ik_handles = [node for node, node_type in types if node_type == "ikHandle"]
    constraint_nodes = [node for node, node_type in types
                        if node_type.endswith("Constraint")]
    system_dag_nodes = [node for node, node_type in types
                        if node_type in ("transform", "joint", "ikHandle", "nurbsCurve",
                                         "locator", "mesh")]
    skinned = set()
    for skin in cmds.ls(type="skinCluster") or []:
        for influence in cmds.skinCluster(skin, query=True, influence=True) or []:
            skinned.update(cmds.ls(influence, long=True) or [influence])
    return {
        "dagNodeCount": len(descendants), "jointCount": len(joints),
        "skinInfluenceCount": sum(node in skinned for node in joints),
        "meshShapeCount": len(mesh_shapes), "curveShapeCount": len(curve_shapes),
        "locatorCount": len(locator_shapes), "ikHandleCount": len(ik_handles),
        "constraintCount": len(constraint_nodes),
        "systemDagNodeCount": len(system_dag_nodes),
        "joints": joints,
    }


def _has_rig_evidence(cmds, root, transform_children):
    """Avoid proposing rig scaffolding under arbitrary modeling groups."""
    root_name = _leaf(root)
    folded_name = root_name.casefold()
    explicit_rig_token = bool(re.search(r"(?:^|_)rig(?:_|$)", folded_name))
    if folded_name == "character_rig_grp" or explicit_rig_token or folded_name.endswith("rig"):
        return True
    direct_roles = {_role(node) for node in transform_children}
    core_roles = {"CONTROLS_GRP", "SKELETON_GRP", "ENVELOPE_GRP", "SYSTEMS_GRP"}
    if direct_roles.intersection(core_roles):
        return True
    descendants = cmds.listRelatives(root, allDescendents=True, fullPath=True) or []
    for node in descendants:
        node_type = cmds.nodeType(node)
        leaf = _leaf(node).casefold()
        if node_type in {"joint", "ikHandle"}:
            return True
        if node_type in {"transform", "joint"} and any(leaf.endswith(suffix) for suffix in RIG_LIKE_SUFFIXES):
            return True
    return False


def _external_rig_branch_issues(cmds, root):
    """Report rig-like DAG content outside a world-level rig root, without moving it."""
    if cmds.listRelatives(root, parent=True, fullPath=True):
        return []
    issues = []
    for assembly in cmds.ls(assemblies=True, long=True) or []:
        if assembly == root:
            continue
        descendants = cmds.listRelatives(assembly, allDescendents=True, fullPath=True) or []
        candidates = []
        for node in [assembly] + descendants:
            if cmds.nodeType(node) not in ("transform", "joint"):
                continue
            name = _leaf(node).casefold()
            if any(name.endswith(suffix) for suffix in RIG_LIKE_SUFFIXES):
                candidates.append(node)
        if not candidates:
            continue
        is_backup = _leaf(assembly).casefold() in BACKUP_ROOT_NAMES
        issues.append({
            "severity": "INFO" if is_backup else "WARNING",
            "node": assembly,
            "category": "external_rig_branch",
            "message": ("백업 후보 DAG에 rig 이름을 가진 노드가 있습니다. 복구본인지 확인하세요. 자동 이동하지 않습니다."
                        if is_backup else
                        "선택한 RIG root 바깥에 rig 이름을 가진 DAG branch가 있습니다. 별도 module/백업인지 확인하세요. 자동 이동하지 않습니다."),
            "candidateCount": len(candidates),
            "candidates": candidates[:24],
        })
    return issues


def audit_rig_structure(cmds, root=None):
    """Inspect a selected rig root and return read-only naming/structure suggestions.

    Suggestions never authorize scene edits. Use the separate scaffold builder
    to create a new, empty rig hierarchy; existing nodes are not renamed,
    reparented, or supplemented by this audit.
    """
    root = _resolve_root(cmds, root)
    root_name = _leaf(root)
    direct_children = cmds.listRelatives(root, children=True, fullPath=True) or []
    transform_children = [node for node in direct_children if cmds.nodeType(node) == "transform"]
    issues, proposals = [], []
    classified = {}

    generic_wrapper = bool(GENERIC_GROUP_PATTERN.fullmatch(root_name))
    if root_name != "CHARACTER_RIG_GRP":
        root_issue = {"severity": "WARNING", "node": root, "category": "root_naming",
                      "message": "선택한 최상위 그룹 이름이 CHARACTER_RIG_GRP가 아닙니다. 제안은 검토용이며 툴킷이 기존 이름을 바꾸지 않습니다."}
        if generic_wrapper:
            root_issue["suggestedLeafName"] = "CHARACTER_RIG_GRP"
        issues.append(root_issue)
    root_is_referenced = _is_referenced(cmds, root)
    proposal_eligible = _has_rig_evidence(cmds, root, transform_children)
    if not proposal_eligible:
        issues.append({"severity": "WARNING", "node": root, "category": "non_rig_root",
                       "message": "선택한 그룹에서 리그 구조를 확인하지 못했습니다. 분석만 허용하며 구조 변경 제안은 만들지 않습니다."})
    if root_is_referenced:
        issues.append({"severity": "WARNING", "node": root, "category": "referenced_root",
                       "message": "선택한 root는 reference 소속입니다. 이 root 아래에는 구조 변경 제안을 만들지 않습니다."})
    if generic_wrapper and proposal_eligible:
        issues.append({"severity": "INFO", "node": root, "category": "scaffold_deferred",
                       "message": "generic wrapper 아래 기존 구조는 읽기 전용으로 유지합니다. 새 rig가 필요하면 별도의 신규 RIG GRP 계층을 생성하세요."})
    if generic_wrapper and proposal_eligible and not root_is_referenced:
        if (not cmds.objExists("CHARACTER_RIG_GRP")
                and not _is_animated_or_connected(cmds, root)
                and not (cmds.listConnections(root, source=True, destination=True) or [])):
            proposals.append({"id": "renameRoot:%s:CHARACTER_RIG_GRP" % root,
                              "action": "rename_root", "node": root,
                              "target": "CHARACTER_RIG_GRP",
                              "label": "%s wrapper 이름을 CHARACTER_RIG_GRP로 변경" % root_name,
                              "risk": "manual_review_only", "executable": False})
        else:
            issues.append({"severity": "WARNING", "node": root, "category": "root_rename_blocked",
                           "message": "CHARACTER_RIG_GRP 이름 충돌, 참조, 애니메이션 또는 연결 때문에 이름 제안을 만들지 않았습니다."})
    for issue in validate_name(root):
        issues.append({"severity": "WARNING", "node": root, "category": "naming",
                       "message": issue.message})

    # Naming review covers the selected RIG subtree, not just its top groups.
    descendants = cmds.listRelatives(root, allDescendents=True, fullPath=True) or []
    for node in descendants:
        if cmds.nodeType(node) not in ("transform", "joint"):
            continue
        leaf = _leaf(node)
        folded_leaf = leaf.casefold()
        if (cmds.nodeType(node) == "transform" and
                (folded_leaf.endswith(CONTROL_ANCHOR_SUFFIXES) or "_ctl_placement" in folded_leaf)):
            parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
            joint_ancestor = None
            while parent:
                if cmds.nodeType(parent) == "joint":
                    joint_ancestor = parent
                    break
                parent = (cmds.listRelatives(parent, parent=True, fullPath=True) or [None])[0]
            if joint_ancestor:
                issues.append({"severity": "WARNING", "node": node,
                               "category": "control_space_under_joint",
                               "jointAncestor": joint_ancestor,
                               "message": "컨트롤/placement 계층이 joint 아래에 있습니다. 의도된 attachment인지, IK 평가 순환 또는 이중 변환이 생기는지 확인하세요. 자동 reparent하지 않습니다."})
        if BACKUP_BRANCH_PATTERN.search(leaf):
            issues.append({"severity": "WARNING", "node": node, "category": "nested_backup_branch",
                           "message": "이름에 backup/copy 표기가 있는 하위 branch입니다. 중복 영향과 snapshot 범위를 확인하세요. 자동 이동·삭제하지 않습니다."})
        if cmds.nodeType(node) == "transform" and GENERIC_GROUP_PATTERN.fullmatch(leaf):
            parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
            parent_type = cmds.nodeType(parent) if parent and cmds.objExists(parent) else "world"
            issues.append({"severity": "WARNING", "node": node, "category": "generic_dag_name",
                           "message": "Maya 기본 생성명 그룹입니다 (parent type: %s). 목적과 포함 shape를 확인한 뒤 수동으로 이름을 정하세요. 자동 rename/reparent하지 않습니다." % parent_type})
        for issue in validate_name(node):
            suggestion = suggest_canonical_name(node, cmds.nodeType(node))
            record = {"severity": "WARNING", "node": node, "category": "naming",
                      "message": issue.message}
            if suggestion:
                record["suggestedLeafName"] = suggestion
                record["suggestionStatus"] = (
                    "collision" if cmds.objExists(suggestion) else "review_required")
                record["message"] += '제안 이름: %s (읽기 전용 제안이며 기존 노드를 변경하지 않습니다).' % suggestion
            issues.append(record)

    # A valid-looking module can be stranded at world root or in a separate
    # backup hierarchy. Report those paths but never propose automatic reparent.
    issues.extend(_external_rig_branch_issues(cmds, root))

    for child in transform_children:
        role = _role(child)
        if role:
            classified.setdefault(role, []).append(child)

    for role in ROLE_ORDER:
        exact = [node for node in transform_children if _leaf(node).casefold() == role.casefold()]
        aliases = classified.get(role, [])
        if len(exact) > 1:
            issues.append({"severity": "ERROR", "node": root, "category": "duplicate_role",
                           "message": "%s 이름의 하위 그룹이 여러 개입니다. namespace와 전체 DAG 경로를 확인하세요." % role,
                           "candidates": exact})
            continue
        if exact:
            group = exact[0]
            inventory = _role_inventory(cmds, group)
            if role == "CONTROLS_GRP":
                if inventory["skinInfluenceCount"]:
                    issues.append({"severity": "WARNING", "node": group, "category": "contents",
                                   "message": "컨트롤 그룹 아래 skinCluster influence joint가 있습니다. ENV 배치인지 확인하세요. 자동 이동하거나 수정하지 않습니다.",
                                   "inventory": inventory})
                elif inventory["jointCount"]:
                    issues.append({"severity": "INFO", "node": group, "category": "contents",
                                   "message": "컨트롤 그룹 아래 비스킨 joint가 있습니다. FK/IK 계산 체인을 컨트롤 module과 함께 두는 구성일 수 있으며 자동 이동하지 않습니다.",
                                   "inventory": inventory})
                if inventory["meshShapeCount"]:
                    issues.append({"severity": "WARNING", "node": group, "category": "contents",
                                   "message": "컨트롤 그룹 아래 mesh가 있습니다. 표시용 shape인지 캐릭터 geometry인지 확인하세요.",
                                   "inventory": inventory})
            if role == "CONTROLS_GRP" and inventory["ikHandleCount"]:
                issues.append({"severity": "INFO", "node": group, "category": "contents",
                               "message": "컨트롤 module 아래 IK Handle이 있습니다. 기존 모듈의 정리 방식일 수 있으므로 handle 연결과 visibility를 확인하고 자동 이동하지 않습니다.",
                               "inventory": inventory})
            if role == "SKELETON_GRP" and inventory["meshShapeCount"]:
                issues.append({"severity": "WARNING", "node": group, "category": "contents",
                               "message": "계산 체인 그룹 아래 mesh가 있습니다.", "inventory": inventory})
            if role == "ENVELOPE_GRP" and not inventory["skinInfluenceCount"]:
                issues.append({"severity": "INFO", "node": group, "category": "contents",
                               "message": "skinCluster influence를 찾지 못했습니다. ENV 배치가 의도한 것인지 확인하세요.",
                               "inventory": inventory})
            if role == "SYSTEMS_GRP":
                if inventory["meshShapeCount"]:
                    issues.append({"severity": "WARNING", "node": group, "category": "contents",
                                   "message": "시스템 그룹 아래 mesh가 있습니다.", "inventory": inventory})
                if not inventory["systemDagNodeCount"]:
                    issues.append({"severity": "INFO", "node": group, "category": "contents",
                                   "message": "시스템 그룹 아래 IK handle, locator, pivot, curve 등 transform 기반 시스템 노드가 없습니다. 기존 module에 시스템 노드를 함께 둔 구성인지 확인하세요. 자동 이동하지 않습니다.",
                                   "inventory": inventory})
            continue

        if len(aliases) > 1:
            issues.append({"severity": "WARNING", "node": root, "category": "ambiguous_role",
                           "message": "%s 역할 후보가 여러 개여서 자동 이름 변경을 제안하지 않습니다." % role,
                           "candidates": aliases})
            continue
        if len(aliases) == 1:
            candidate = aliases[0]
            target_exists = cmds.objExists(role)
            direct_parent = (cmds.listRelatives(candidate, parent=True, fullPath=True) or [None])[0]
            if (not generic_wrapper and not target_exists and direct_parent == root and not _is_referenced(cmds, candidate)
                    and not _is_animated_or_connected(cmds, candidate)):
                proposals.append({"id": "rename:%s:%s" % (candidate, role), "action": "rename",
                                  "node": candidate, "target": role,
                                  "label": "%s 이름을 %s로 변경" % (_leaf(candidate), role),
                                  "risk": "manual_review_only", "executable": False})
            else:
                issues.append({"severity": "INFO" if generic_wrapper else "WARNING",
                               "node": candidate,
                               "category": "rename_deferred" if generic_wrapper else "rename_blocked",
                                "message": ("generic wrapper 구조는 변경하지 않습니다. 별도 신규 scaffold가 필요하면 새 RIG GRP 계층을 만드세요."
                                           if generic_wrapper else
                                            "%s 역할 후보가 있으나 기존 그룹을 rename하지 않습니다. 이름 제안은 위 진단 내용을 참고하세요." % role)})
            continue

        # Search for an unambiguous legacy group elsewhere in the scene.
        outside = [node for node in (cmds.ls(type="transform", long=True) or [])
                   if _role(node) == role and not (node == root or node.startswith(root + "|"))]
        outside = [node for node in outside if (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0] != root]
        if generic_wrapper:
            continue
        elif len(outside) == 1:
            candidate = outside[0]
            descendants = cmds.listRelatives(candidate, allDescendents=True, fullPath=True) or []
            connected = cmds.listConnections(candidate, source=True, destination=True) or []
            referenced_subtree = any(_is_referenced(cmds, node) for node in descendants)
            if (not descendants and not connected and not _is_referenced(cmds, candidate) and not referenced_subtree
                    and not _is_animated_or_connected(cmds, candidate)):
                proposals.append({"id": "parent:%s:%s" % (candidate, root), "action": "parent",
                                  "node": candidate, "target": root,
                                  "label": "%s 빈 그룹을 RIG root 아래로 이동 (월드 행렬 유지)" % _leaf(candidate),
                                  "risk": "manual_review_only", "executable": False})
            else:
                issues.append({"severity": "WARNING", "node": candidate, "category": "misplaced_group",
                               "message": "%s 역할 후보가 root 밖에 있으며 참조/애니메이션/연결 때문에 자동 이동 제안을 만들지 않았습니다." % role})
        elif len(outside) > 1:
            issues.append({"severity": "WARNING", "node": root, "category": "ambiguous_role",
                           "message": "%s 역할 그룹이 root 밖에 여러 개 있습니다. 직접 선택해 정리하세요." % role,
                           "candidates": outside})
        elif not generic_wrapper:
            proposals.append({"id": "create:%s:%s" % (root, role), "action": "create",
                              "node": root, "target": role,
                              "label": "%s를 root 아래에 새로 생성" % role,
                              "risk": "manual_review_only", "executable": False})

    if root_is_referenced or not proposal_eligible:
        proposals.clear()

    recognized = set(node for nodes in classified.values() for node in nodes)
    for child in transform_children:
        if child not in recognized:
            issues.append({"severity": "INFO", "node": child, "category": "unclassified_group",
                           "message": "표준 RIG 그룹 역할로 분류되지 않았습니다. 이름과 용도를 수동 검토하세요."})

    expected_direct = set(transform_children)
    for role in ROLE_ORDER:
        if not any(_leaf(node).casefold() == role.casefold() for node in expected_direct):
            issues.append({"severity": "WARNING", "node": root, "category": "missing_group",
                           "message": "표준 하위 그룹이 없거나 이름이 다릅니다: %s" % role})

    counts = {level: sum(item["severity"] == level for item in issues)
              for level in ("ERROR", "WARNING", "INFO")}
    return {"root": root, "rootType": cmds.nodeType(root),
            "structureProposalEligible": proposal_eligible,
            "directChildren": [{"node": node, "type": cmds.nodeType(node), "role": _role(node),
                                "inventory": _role_inventory(cmds, node)}
                               for node in transform_children],
            "issues": issues, "proposals": proposals, "counts": counts,
            "sceneChanged": False, "summary": "%d개 그룹 분석 · ERROR %d / WARNING %d / INFO %d · 읽기 전용 제안 %d개" %
            (len(transform_children), counts["ERROR"], counts["WARNING"], counts["INFO"], len(proposals))}


def apply_rig_structure_proposals(cmds, root, approved_ids):
    """Reject legacy apply requests; existing scene structure is never edited here."""
    raise RuntimeError(
        "RIG 구조 진단 제안은 읽기 전용입니다. 기존 노드 rename/reparent와 기존 root 아래 그룹 추가는 지원하지 않습니다. "
        "새 계층이 필요하면 '신규 RIG GRP 계층 생성'을 사용하세요."
    )
