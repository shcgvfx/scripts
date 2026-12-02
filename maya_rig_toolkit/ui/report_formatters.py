"""Korean human-readable reports for the Maya launcher."""
from __future__ import annotations


def format_existing_rig_summary(report: dict) -> str:
    """Format a concise current-scene readiness report for a modal dialog."""
    readiness = report.get("joint_input_status", {})
    root_candidates = readiness.get("rigRootCandidates", report.get("rig_root_candidates", []))
    if len(root_candidates) == 1:
        root_text = root_candidates[0]
    elif root_candidates:
        root_text = "여러 개 발견: " + ", ".join(root_candidates)
    else:
        root_text = "찾지 못함"

    constraint_map = report.get("constraints", {})
    constraint_count = sum(len(nodes) for nodes in constraint_map.values())
    roots = report.get("root_paths_by_content", {})
    root_summary = " · ".join(
        "%s %d개" % (label, len(roots.get(key, [])))
        for key, label in (("geometry", "Geometry"), ("skeleton", "Skeleton"),
                           ("controls", "Controls"), ("other", "기타"))
    )
    status = "Joint 없음" if readiness.get("status") == "missing" else "Joint 선택 필요"
    guidance = readiness.get("message") or "각 모듈의 입력 joint를 선택해 검증하세요."

    return "\n".join((
        "현재 씬 준비 상태: %s" % status,
        "RIG root: %s" % root_text,
        "Joint: %d개 · ENV 이름 joint: %d개" %
        (report.get("joint_count", 0), report.get("env_joint_count", 0)),
        "SkinCluster: %d개 · IK Handle: %d개 · Constraint: %d개" %
        (len(report.get("skin_clusters", [])), len(report.get("ik_handles", [])), constraint_count),
        "최상위 DAG 분류: " + root_summary,
        "",
        guidance,
        "",
        "이 분석은 읽기 전용이며 씬 노드를 변경하지 않았습니다.",
    ))
