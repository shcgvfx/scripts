"""Reverse-foot DAG builder with explicit pivot positions and bank-sign data."""

PIVOT_ORDER = ("heel", "outBank", "inBank", "toe", "ball", "ankle")
PIVOT_NAMES = {
    "heel": "heelPivot_GRP", "outBank": "outBankPivot_GRP",
    "inBank": "inBankPivot_GRP", "toe": "toePivot_GRP",
    "ball": "ballPivot_GRP", "ankle": "anklePivot_GRP",
}


def validate_bank_signs(bank_signs):
    if not isinstance(bank_signs, dict) or set(bank_signs) != {"inside", "outside"}:
        raise ValueError("bank_signs에 inside/outside 회전 부호를 명시하세요.")
    if any(value not in (-1, 1) for value in bank_signs.values()):
        raise ValueError("inside/outside bank 회전 부호는 -1 또는 +1이어야 합니다.")
    if bank_signs["inside"] == bank_signs["outside"]:
        raise ValueError("inside와 outside bank 회전 부호는 반대 방향이어야 합니다.")
    return dict(bank_signs)


def validate_pivot_positions(pivot_positions):
    required = set(PIVOT_ORDER)
    if not isinstance(pivot_positions, dict) or set(pivot_positions) != required:
        raise ValueError("pivot_positions는 heel/outBank/inBank/toe/ball/ankle 위치를 모두 포함해야 합니다.")
    result = {}
    for key, position in pivot_positions.items():
        if len(position) != 3:
            raise ValueError("%s pivot는 world XYZ 위치 3개가 필요합니다." % key)
        result[key] = tuple(float(value) for value in position)
    return result


def validate_pivots(cmds, pivots):
    missing = [pivot for pivot in pivots if not cmds.objExists(pivot)]
    return {"valid": not missing, "missing": missing, "sceneChanged": False}


def create_reverse_foot_pivots(cmds, side, systems_parent, pivot_positions,
                               reference_matrix, module_prefix=None):
    """Create nested reverse-foot pivots; each transform has one DAG parent.

    `bank_signs` is consumed by the leg builder and deliberately not inferred
    from L/R labels. Pipeline setup must supply signs measured for its foot axes.
    """
    if side != "L":
        raise ValueError("현재 reverse-foot 자동 생성은 L_만 지원합니다.")
    positions = validate_pivot_positions(pivot_positions)
    prefix = module_prefix or "L"
    root_name = "L_REVERSE_FOOT_GRP"
    names = [root_name] + ["L_" + PIVOT_NAMES[key] for key in PIVOT_ORDER]
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 pivot 노드를 덮어쓰지 않습니다: " + ", ".join(conflicts))
    if not cmds.objExists(systems_parent):
        raise ValueError("SYSTEMS parent가 없습니다: " + systems_parent)

    root = cmds.group(empty=True, name=root_name, parent=systems_parent)
    matrix = list(reference_matrix)
    matrix[12:15] = positions["heel"]
    cmds.xform(root, worldSpace=True, matrix=matrix)
    created = [root]
    parent = root
    pivots = {}
    for key in PIVOT_ORDER:
        node = cmds.group(empty=True, name="L_" + PIVOT_NAMES[key])
        created.append(node)
        pivot_matrix = list(reference_matrix)
        pivot_matrix[12:15] = positions[key]
        cmds.xform(node, worldSpace=True, matrix=pivot_matrix)
        node = cmds.parent(node, parent, absolute=True)[0]
        pivots[key] = node
        parent = node
    return {"root": root, "pivots": pivots, "created": created,
            "pivotOrder": list(PIVOT_ORDER), "singleParentPerHandle": True}
