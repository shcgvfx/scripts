"""Read-only DAG hierarchy diagnostics."""
from dataclasses import dataclass

@dataclass(frozen=True)
class HierarchyIssue:
    node: str
    severity: str
    message: str

def validate_control_hierarchy(cmds, nodes=None):
    issues = []
    candidates = nodes or (cmds.ls(dag=True, long=True) or [])
    for node in candidates:
        leaf = node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
        if not leaf.endswith("_CTL"):
            continue
        parent = (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
        parent_leaf = parent.rsplit("|", 1)[-1].rsplit(":", 1)[-1] if parent else ""
        base = leaf[:-4]
        expected_offset = base + "_OFFSET_GRP"
        expected_placement = base + "_PLACEMENT_GRP"
        if not parent or not parent_leaf.endswith("_OFFSET_GRP"):
            issues.append(HierarchyIssue(node, "WARNING", "CTL의 직접 부모가 *_OFFSET_GRP가 아닙니다."))
            continue
        if parent_leaf != expected_offset:
            issues.append(HierarchyIssue(node, "WARNING", "CTL과 OFFSET 이름의 base가 일치하지 않습니다. 기대값: " + expected_offset))
        placement = (cmds.listRelatives(parent, parent=True, fullPath=True) or [None])[0]
        placement_leaf = placement.rsplit("|", 1)[-1].rsplit(":", 1)[-1] if placement else ""
        if not placement or not placement_leaf.endswith("_PLACEMENT_GRP"):
            issues.append(HierarchyIssue(node, "WARNING", "OFFSET의 직접 부모가 *_PLACEMENT_GRP가 아닙니다."))
        elif placement_leaf != expected_placement:
            issues.append(HierarchyIssue(node, "WARNING", "CTL과 PLACEMENT 이름의 base가 일치하지 않습니다. 기대값: " + expected_placement))
        offset_translate = cmds.getAttr(parent + ".translate")[0]
        offset_rotate = cmds.getAttr(parent + ".rotate")[0]
        offset_scale = cmds.getAttr(parent + ".scale")[0]
        if (max(abs(float(value)) for value in offset_translate + offset_rotate) > 1e-5 or
                max(abs(float(value) - 1.0) for value in offset_scale) > 1e-5):
            issues.append(HierarchyIssue(parent, "WARNING", "OFFSET_GRP 기본 변환이 중립값이 아닙니다."))
    return issues
