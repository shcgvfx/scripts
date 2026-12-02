"""Attach the scaffold COG control to a user-provided pelvis control."""
from __future__ import annotations

from maya_rig_toolkit.core.transactions import undo_chunk


CONSTRAINT_NAME = "M_cog_pelvis_parentConstraint"


def _long_path(cmds, node: str, expected_type: str) -> str:
    matches = cmds.ls(node, long=True, type=expected_type) or []
    if len(matches) != 1:
        raise ValueError("%s 타입 노드를 하나로 특정할 수 없습니다: %s" % (expected_type, node))
    return matches[0]


def _parent(cmds, node: str) -> str | None:
    return (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]


def _is_descendant(cmds, node: str, possible_ancestor: str) -> bool:
    parent = _parent(cmds, node)
    while parent:
        if parent == possible_ancestor:
            return True
        parent = _parent(cmds, parent)
    return False


def _has_animation_or_input(cmds, node: str, attributes: tuple[str, ...]) -> list[str]:
    blocked = []
    for attribute in attributes:
        plug = node + "." + attribute
        if cmds.getAttr(plug, lock=True):
            blocked.append(plug + " (잠금)")
        if cmds.keyframe(plug, query=True, keyframeCount=True) or 0:
            blocked.append(plug + " (키 있음)")
        if cmds.listConnections(plug, source=True, destination=False) or []:
            blocked.append(plug + " (입력 연결 있음)")
    return blocked


def preflight_cog_attachment(cmds, pelvis_control: str) -> dict:
    """Validate a COG-to-pelvis control attachment without editing the scene."""
    pelvis_control = _long_path(cmds, pelvis_control, "transform")
    pelvis_leaf = pelvis_control.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
    if pelvis_leaf != "M_pelvis_CTL":
        raise ValueError("M_pelvis_CTL을 선택하세요. 현재 선택: " + pelvis_leaf)

    offset = _parent(cmds, pelvis_control)
    placement = _parent(cmds, offset) if offset else None
    if (not offset or not placement
            or not offset.rsplit("|", 1)[-1].endswith("_OFFSET_GRP")
            or not placement.rsplit("|", 1)[-1].endswith("_PLACEMENT_GRP")):
        raise ValueError("Pelvis 컨트롤은 PLACEMENT_GRP → OFFSET_GRP → M_pelvis_CTL 구조여야 합니다.")

    cog_matches = cmds.ls("M_cog_CTL", long=True, type="transform") or []
    if len(cog_matches) != 1:
        raise ValueError("M_cog_CTL을 하나로 찾을 수 없습니다. 신규 RIG 계층을 먼저 만드세요.")
    cog_control = cog_matches[0]
    cog_offset = _parent(cmds, cog_control)
    cog_placement = _parent(cmds, cog_offset) if cog_offset else None
    if (not cog_offset or not cog_placement
            or not cog_offset.rsplit("|", 1)[-1].endswith("_OFFSET_GRP")
            or not cog_placement.rsplit("|", 1)[-1].endswith("_PLACEMENT_GRP")):
        raise ValueError("M_cog_CTL hierarchy가 PLACEMENT_GRP → OFFSET_GRP → CTL 규칙과 다릅니다.")

    if _is_descendant(cmds, placement, cog_control):
        return {"canBuild": False, "alreadyConnected": True, "pelvisControl": pelvis_control,
                "pelvisPlacement": placement, "cogControl": cog_control,
                "cogPlacement": cog_placement, "constraint": None,
                "sceneChanged": False,
                "message": "Pelvis placement이 이미 COG control 아래에 있어 계층으로 연결되어 있습니다."}
    if _is_descendant(cmds, cog_placement, placement):
        raise ValueError("Pelvis와 COG 계층 관계가 순환을 만들 수 있어 연결을 중단합니다.")

    existing = cmds.ls(CONSTRAINT_NAME, long=True, type="parentConstraint") or []
    if existing:
        for constraint in existing:
            targets = cmds.parentConstraint(constraint, query=True, targetList=True) or []
            target_paths = [cmds.ls(target, long=True) or [target] for target in targets]
            output_plugs = cmds.listConnections(
                constraint, source=False, destination=True, plugs=True) or []
            driven_nodes = set()
            for plug in output_plugs:
                owner = plug.rsplit(".", 1)[0]
                driven_nodes.update(cmds.ls(owner, long=True) or [])
            if (len(target_paths) == 1 and target_paths[0][0] == cog_control
                    and placement in driven_nodes):
                return {"canBuild": False, "alreadyConnected": True,
                        "pelvisControl": pelvis_control, "pelvisPlacement": placement,
                        "cogControl": cog_control, "cogPlacement": cog_placement,
                        "constraint": constraint, "sceneChanged": False,
                        "message": "M_cog_CTL이 기존 parentConstraint로 Pelvis placement를 제어합니다."}
        raise ValueError("동일 이름 constraint가 이미 있습니다. 기존 연결 상태를 먼저 확인하세요: " + existing[0])

    target_blockers = _has_animation_or_input(
        cmds, placement, tuple("%s%s" % (channel, axis)
                               for channel in ("translate", "rotate") for axis in "XYZ"))
    if target_blockers:
        raise ValueError("Pelvis placement에 키/잠금/입력 연결이 있습니다: " + ", ".join(target_blockers))

    cog_blockers = _has_animation_or_input(
        cmds, cog_placement, tuple("%s%s" % (channel, axis)
                                   for channel in ("translate", "rotate") for axis in "XYZ"))
    if cog_blockers:
        raise ValueError("M_cog placement에 키/잠금/입력 연결이 있습니다: " + ", ".join(cog_blockers))

    if cmds.referenceQuery(placement, isNodeReferenced=True):
        raise ValueError("Reference 소속 Pelvis 컨트롤에는 constraint를 추가하지 않습니다.")
    if cmds.referenceQuery(cog_placement, isNodeReferenced=True):
        raise ValueError("Reference 소속 M_cog placement는 이동하지 않습니다.")

    return {"canBuild": True, "alreadyConnected": False, "pelvisControl": pelvis_control,
            "pelvisPlacement": placement, "cogControl": cog_control,
            "cogPlacement": cog_placement, "constraint": CONSTRAINT_NAME,
            "sceneChanged": False,
            "message": "M_cog placement를 Pelvis placement 위치로 맞춘 뒤 parentConstraint를 추가합니다. "
                       "기존 joint와 skinCluster는 변경하지 않습니다."}


def build_cog_attachment(cmds, pelvis_control: str) -> dict:
    """Position the toolkit COG placement and constrain a selected pelvis placement.

    The only existing rig input modified is the selected pelvis control's
    placement group, through a newly-created maintain-offset parentConstraint.
    """
    preview = preflight_cog_attachment(cmds, pelvis_control)
    if preview["alreadyConnected"]:
        return dict(preview, verified=True)
    if not preview["canBuild"]:
        raise RuntimeError("COG 연결 사전 검사를 통과하지 못했습니다.")

    cog_placement = preview["cogPlacement"]
    pelvis_placement = preview["pelvisPlacement"]
    old_matrix = cmds.xform(cog_placement, query=True, worldSpace=True, matrix=True)
    created_constraint = None
    try:
        with undo_chunk(cmds, "Attach COG to Pelvis Control"):
            pelvis_matrix = cmds.xform(pelvis_placement, query=True, worldSpace=True, matrix=True)
            cmds.xform(cog_placement, worldSpace=True, matrix=pelvis_matrix)
            created_constraint = cmds.parentConstraint(
                preview["cogControl"], pelvis_placement, maintainOffset=True,
                name=CONSTRAINT_NAME)[0]
            targets = cmds.parentConstraint(created_constraint, query=True, targetList=True) or []
            if len(targets) != 1 or cmds.ls(targets[0], long=True) != [preview["cogControl"]]:
                raise RuntimeError("생성한 COG constraint의 target 검증에 실패했습니다.")
        return {**preview, "constraint": created_constraint, "sceneChanged": True,
                "verified": True}
    except Exception:
        if created_constraint and cmds.objExists(created_constraint):
            cmds.delete(created_constraint)
        if cmds.objExists(cog_placement):
            cmds.xform(cog_placement, worldSpace=True, matrix=old_matrix)
        raise
