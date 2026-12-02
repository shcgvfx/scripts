"""Non-destructive duplicate and validate computation joint chains."""
import re


def leaf_name(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def base_joint_name(node):
    name = leaf_name(node)
    if name.casefold().startswith("pasted__"):
        name = name[len("pasted__"):]
    # Maya appends a trailing integer when a requested DAG name is occupied,
    # e.g. legacy `L_wrist_drv_jnt` becomes `L_wrist_drv_jnt1`. Normalize only
    # a number following a recognized joint suffix; anatomical indices remain.
    name = re.sub(r"(?i)(_ENV|_FK_JNT|_IK_JNT|_DRV_JNT|_SPL_JNT|_JNT)\d+$", r"\1", name)
    for suffix in ("_ENV", "_FK_JNT", "_IK_JNT", "_DRV_JNT", "_SPL_JNT", "_JNT"):
        if name.casefold().endswith(suffix.casefold()):
            base = name[:-len(suffix)]
            # Normalize aliases only for generated nodes. The legacy source DAG
            # names and their hierarchy remain untouched.
            aliases = {
                "L_sholder": "L_shoulder", "R_sholder": "R_shoulder",
                "M_upchest": "M_upChest",
                "M_spine1": "M_spine01", "M_spine2": "M_spine02",
                "M_spine3": "M_spine03",
                "M_neck1": "M_neck01", "M_neck2": "M_neck02",
            }
            base = aliases.get(base, base)
            finger = re.match(r"^([LR])_finger_(thumb|index|middle|ring|pinky)_(\d+)$", base, re.IGNORECASE)
            if finger:
                side, kind, index = finger.groups()
                base = "%s_%s%02d" % (side, kind.capitalize(), int(index) + 1)
            return base
    raise ValueError("입력 joint 이름에 표준 joint suffix가 없습니다: " + node)


def is_envelope_joint(node):
    return leaf_name(node).casefold().endswith("_env")


def validate_chain(cmds, joints, expected_count=None):
    if expected_count is not None and len(joints) != expected_count:
        raise ValueError("입력 joint 수가 올바르지 않습니다. 필요=%d, 입력=%d" % (expected_count, len(joints)))
    if len(joints) < 2:
        raise ValueError("연속된 joint가 두 개 이상 필요합니다.")
    for joint in joints:
        if not cmds.objExists(joint) or cmds.nodeType(joint) != "joint":
            raise ValueError("joint가 아니거나 존재하지 않습니다: " + joint)
    for parent, child in zip(joints, joints[1:]):
        actual = cmds.listRelatives(child, parent=True, fullPath=True) or []
        parent_path = (cmds.ls(parent, long=True) or [parent])[0]
        if not actual or actual[0] != parent_path:
            raise ValueError("선택 목록이 직계 joint 계층 순서와 다릅니다: %s → %s" % (parent, child))
    return list(joints)


def selected_joint_chain(cmds):
    """Resolve selected joints into one parent-to-child chain.

    The user's selection order is intentionally ignored. A valid selection is
    one contiguous, unbranched joint chain in the DAG, which makes the UI work
    with both viewport and Outliner multi-selection. A single selected joint
    expands down its child joints only when the branch is unambiguous.
    """
    selection = cmds.ls(selection=True, long=True) or []
    if not selection:
        raise ValueError("연결된 joint 체인을 먼저 선택하세요.")

    joints = []
    for node in selection:
        if cmds.nodeType(node) != "joint":
            raise ValueError("선택 항목은 모두 joint여야 합니다: " + node)
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1:
            raise ValueError("선택 joint 경로를 하나로 확인할 수 없습니다: " + node)
        joints.append(matches[0])

    if len(set(joints)) != len(joints):
        raise ValueError("같은 joint가 중복 선택되어 있습니다.")
    if len(joints) == 1:
        # A single selected joint is a convenient chain-root input for finger,
        # neck, and other unbranched modules. Never guess across a branch.
        ordered = [joints[0]]
        while True:
            children = cmds.listRelatives(ordered[-1], children=True, type="joint",
                                          fullPath=True) or []
            if len(children) > 1:
                raise ValueError("선택 joint 아래 체인이 분기됩니다. 시작 joint 하나만 선택하거나, 사용할 연속 chain만 직접 선택하세요: " + ordered[-1])
            if not children:
                break
            ordered.append(children[0])
        if len(ordered) < 2:
            raise ValueError("선택 joint 아래 연속된 자식 joint가 없습니다. chain의 시작 joint 또는 joint 두 개 이상을 선택하세요.")
        return ordered

    selected = set(joints)
    roots = []
    for joint in joints:
        parent = cmds.listRelatives(joint, parent=True, fullPath=True) or []
        if not parent or parent[0] not in selected:
            roots.append(joint)
    if len(roots) != 1:
        raise ValueError("하나의 연속된 joint 체인만 선택하세요. 선택 체인의 시작점이 여러 개입니다.")

    ordered = [roots[0]]
    while True:
        children = cmds.listRelatives(ordered[-1], children=True, type="joint",
                                     fullPath=True) or []
        selected_children = [child for child in children if child in selected]
        if len(selected_children) > 1:
            raise ValueError("분기된 체인입니다. 연결할 한 줄의 joint 체인만 선택하세요.")
        if not selected_children:
            break
        ordered.append(selected_children[0])

    if len(ordered) != len(joints):
        raise ValueError("선택 joint가 하나의 직접 연결된 체인을 이루지 않습니다.")
    return ordered


def selected_joint_hierarchy(cmds):
    """Collect joints below selected joints/groups; ignore other DAG/DG nodes.

    Selection is read-only. Transform groups (including rig/environment roots)
    are expanded to descendant joints. Constraints and other dependency nodes
    are never treated as hierarchy members.
    """
    selection = cmds.ls(selection=True, long=True) or []
    if not selection:
        raise ValueError("먼저 joint 또는 joint를 포함한 그룹을 선택하세요.")

    joints = set()
    for selected in selection:
        resolved = cmds.ls(selected, long=True) or []
        if not resolved:
            continue
        node = resolved[0]
        try:
            node_type = cmds.nodeType(node)
        except RuntimeError:
            continue
        if node_type == "joint":
            joints.add(node)
        elif cmds.objectType(node, isAType="transform"):
            descendants = cmds.listRelatives(node, allDescendents=True,
                                             type="joint", fullPath=True) or []
            joints.update(descendants)
        # Constraints and DG nodes are intentionally ignored.

    if not joints:
        raise ValueError("선택한 항목 아래에서 joint를 찾지 못했습니다.")

    # Parent before child, deterministic for siblings; constraints/transforms
    # between joints do not affect membership, but full DAG paths are retained.
    def dag_depth(path):
        return path.count("|")
    return sorted(joints, key=lambda path: (dag_depth(path), path.casefold(), path))


def duplicate_joint_chain(cmds, joints, suffix, destination_parent, container_name):
    """Clone only listed joints, preserving source hierarchy and rest transforms.

    The chain container copies the source root parent's world matrix. This keeps
    duplicated joint local channels/Joint Orient intact while placing the new
    computation chain under the Toolkit skeleton group.
    """
    validate_chain(cmds, joints)
    if not cmds.objExists(destination_parent):
        raise ValueError("SKELETON parent가 없습니다: " + destination_parent)
    names = [base_joint_name(joint) + suffix for joint in joints]
    collisions = [name for name in [container_name] + names if cmds.objExists(name)]
    if collisions:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(collisions))

    source_parent = (cmds.listRelatives(joints[0], parent=True, fullPath=True) or [None])[0]
    parent_matrix = (cmds.xform(source_parent, query=True, worldSpace=True, matrix=True)
                     if source_parent else [1.0, 0.0, 0.0, 0.0,
                                            0.0, 1.0, 0.0, 0.0,
                                            0.0, 0.0, 1.0, 0.0,
                                            0.0, 0.0, 0.0, 1.0])
    before = [cmds.xform(joint, query=True, worldSpace=True, matrix=True) for joint in joints]
    created = []
    container = cmds.group(empty=True, name=container_name, parent=destination_parent)
    created.append(container)
    cmds.xform(container, worldSpace=True, matrix=parent_matrix)
    clones = []
    try:
        for source, name in zip(joints, names):
            clone = cmds.duplicate(source, parentOnly=True, name=name)[0]
            created.append(clone)
            if clones:
                clone = cmds.parent(clone, clones[-1], relative=True)[0]
            else:
                clone = cmds.parent(clone, container, relative=True)[0]
            clones.append(clone)
        for source, clone, source_matrix in zip(joints, clones, before):
            after = cmds.xform(clone, query=True, worldSpace=True, matrix=True)
            if max(abs(float(a) - float(b)) for a, b in zip(source_matrix, after)) > 1e-5:
                raise RuntimeError("복제 joint의 world matrix가 원본과 달라졌습니다: %s" % source)
        return {"container": container, "joints": clones, "created": created}
    except Exception:
        for node in reversed(created):
            if cmds.objExists(node):
                cmds.delete(node)
        raise


def duplicate_single_joint(cmds, source, suffix, destination_parent, container_name):
    """Clone one computation joint under a matrix-matched container."""
    if not cmds.objExists(source) or cmds.nodeType(source) != "joint":
        raise ValueError("단일 clone source가 joint가 아닙니다: " + source)
    if not cmds.objExists(destination_parent):
        raise ValueError("destination parent가 없습니다: " + destination_parent)
    name = base_joint_name(source) + suffix
    conflicts = [node for node in (container_name, name) if cmds.objExists(node)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다: " + ", ".join(conflicts))
    source_parent = (cmds.listRelatives(source, parent=True, fullPath=True) or [None])[0]
    parent_matrix = (cmds.xform(source_parent, query=True, worldSpace=True, matrix=True)
                     if source_parent else [1.0, 0.0, 0.0, 0.0,
                                            0.0, 1.0, 0.0, 0.0,
                                            0.0, 0.0, 1.0, 0.0,
                                            0.0, 0.0, 0.0, 1.0])
    source_matrix = cmds.xform(source, query=True, worldSpace=True, matrix=True)
    created = []
    try:
        container = cmds.group(empty=True, name=container_name, parent=destination_parent); created.append(container)
        cmds.xform(container, worldSpace=True, matrix=parent_matrix)
        clone = cmds.duplicate(source, parentOnly=True, name=name)[0]; created.append(clone)
        clone = cmds.parent(clone, container, relative=True)[0]
        matrix = cmds.xform(clone, query=True, worldSpace=True, matrix=True)
        if max(abs(float(a) - float(b)) for a, b in zip(source_matrix, matrix)) > 1e-5:
            raise RuntimeError("Clone joint world matrix가 source와 다릅니다: " + source)
        return {"container": container, "joint": clone, "created": created}
    except Exception:
        for node in reversed(created):
            if cmds.objExists(node):
                cmds.delete(node)
        raise
