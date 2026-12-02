"""Rest recovery and selected scene snapshot UI registration."""


def format_snapshot_preview(preview, category, scope):
    """Format a readable, bounded summary of a category restore preflight."""
    category_labels = {
        "joints": "조인트",
        "controllers": "컨트롤러",
        "constraints": "제약 노드",
        "dgNodes": "DG 유틸리티",
        "skinClusters": "SkinCluster 웨이트",
        "dagNodes": "기타 DAG 노드",
        "connections": "DG 연결",
    }
    plan = preview.get("plan", [])
    skipped = preview.get("skipped", [])
    issues = preview.get("issues", [])
    lines = [
        "카테고리: %s" % category_labels.get(category, category),
        "범위: %s" % scope,
        "적용 예정: %d개" % len(plan),
        "건너뛸 속성: %d개" % len(skipped),
        "복원 차단 사유: %d개" % len(issues),
        "",
        "[적용 예정 항목]",
    ]
    for item in plan[:40]:
        if "attribute" in item:
            label = "%s.%s" % (item["node"], item["attribute"])
        elif "transform" in item:
            label = item["node"] + " (translate/rotate)"
        elif "connection" in item:
            label = item["connection"]["source"] + " -> " + item["connection"]["destination"]
        else:
            label = item["node"] + " (skin weights)"
        lines.append("  · " + label)
    if len(plan) > 40:
        lines.append("  · 외 %d개" % (len(plan) - 40))
    if not plan:
        lines.append("  없음")
    for title, records in (("건너뛴 항목", skipped), ("복원 차단 사유", issues)):
        if not records:
            continue
        lines.extend(["", "[%s]" % title])
        for item in records[:40]:
            node = item.get("node", "(노드 미확인)")
            attribute = item.get("attribute")
            label = "%s.%s" % (node, attribute) if attribute else node
            reason = item.get("reason", "안전 검사에서 복원할 수 없습니다.")
            lines.append("  · %s — %s" % (label, reason))
        if len(records) > 40:
            lines.append("  · 외 %d개" % (len(records) - 40))
    if preview.get("canApply"):
        lines.extend(["", "적용을 진행하면 위 적용 예정 항목만 기존 노드에 기록합니다.",
                      "애니메이션 키/탄젠트와 누락된 노드 생성은 복구하지 않습니다. 전체 씬 복구를 대신하지 않습니다."])
    else:
        lines.extend(["", "안전하게 적용할 수 없어 씬을 변경하지 않습니다."])
    return "\n".join(lines)


def format_scene_snapshot_capture_preview(snapshot):
    """Summarize the exact Outliner roots and captured category counts before saving."""
    labels = {
        "joints": "조인트",
        "controllers": "컨트롤러",
        "constraints": "제약 노드",
        "skinClusters": "SkinCluster",
        "dgNodes": "DG 유틸리티",
        "dagNodes": "기타 DAG 노드",
        "connections": "DG 연결",
    }
    categories = snapshot.get("categories", {})
    lines = ["선택 root와 하위/직접 연결 노드를 다음 범위로 저장합니다.", ""]
    for key, label in labels.items():
        lines.append("%s: %d개" % (label, len(categories.get(key, []))))
    lines.extend(["", "[선택 root]"])
    roots = snapshot.get("roots", [])
    for root in roots[:20]:
        lines.append("  · " + root)
    if len(roots) > 20:
        lines.append("  · 외 %d개" % (len(roots) - 20))
    if not roots:
        lines.append("  없음")
    lines.extend(["", "선택한 root 범위가 의도한 대상인지 확인하세요.",
                  "이 패키지는 기존 노드 데이터 복구용입니다. 애니메이션 키/탄젠트와 누락된 노드 생성은 저장하지 않습니다."])
    return "\n".join(lines)


def format_safe_restore_preview(result, scope):
    """Show one concise summary for the primary, selection-scoped recovery flow."""
    labels = {
        "joints": "조인트", "controllers": "컨트롤러", "constraints": "제약 노드",
        "skinClusters": "SkinCluster 웨이트", "dgNodes": "DG 유틸리티",
        "dagNodes": "기타 DAG", "connections": "DG 연결",
    }
    lines = ["복원 범위: %s" % scope, "", "[적용 가능한 카테고리]"]
    categories = result.get("applyCategories", [])
    per_category = result.get("perCategory", {})
    for category in categories:
        preview = per_category.get(category, {})
        lines.append("  • %s: 적용 %d개, 건너뜀 %d개" % (
            labels.get(category, category), len(preview.get("plan", [])),
            len(preview.get("skipped", []))))
    if not categories:
        lines.append("  없음")
    blocked = result.get("blockedCategories", [])
    if blocked:
        lines.extend(["", "[안전 검사로 제외된 카테고리]"])
        for category in blocked:
            preview = per_category.get(category, {})
            reasons = preview.get("issues", [])
            first_reason = reasons[0] if reasons else {}
            reason_text = "{}: {}".format(
                first_reason.get("node", ""),
                first_reason.get("reason", "사전 검사를 통과하지 못했습니다."))
            lines.append("  • %s: %s" % (
                labels.get(category, category),
                reason_text if reasons else "함께 적용할 수 없어 제외했습니다."))
    unchanged = result.get("unchangedCategories", [])
    if unchanged:
        lines.extend(["", "[변경 사항 없음]"])
        lines.extend("  • %s" % labels.get(category, category) for category in unchanged)
    combined = result.get("preview", {})
    plan = combined.get("plan", [])
    lines.extend(["", "[적용 예정 항목]"])
    for item in plan[:40]:
        if "connection" in item:
            label = item["connection"]["source"] + " -> " + item["connection"]["destination"]
        elif "attribute" in item:
            label = "%s.%s" % (item["node"], item["attribute"])
        elif "transform" in item:
            label = item["node"] + " (translate/rotate)"
        else:
            label = item.get("node", "노드 미상") + " (skin weights)"
        lines.append("  • " + label)
    if len(plan) > 40:
        lines.append("  • 그 외 %d개" % (len(plan) - 40))
    if not plan:
        lines.append("  없음")
    if combined.get("issues"):
        lines.extend(["", "[전체 적용 검사]"])
        lines.extend("  • %s: %s" % (item.get("node", "노드 미상"),
                                     item.get("reason", "차단됨"))
                     for item in combined["issues"][:20])
    lines.extend(["", "미리보기 승인 후 적용합니다. 노드 생성·삭제·이름 변경·재배치는 하지 않습니다.",
                  "애니메이션 키/탄젠트 복구도 지원하지 않습니다."])
    return "\n".join(lines)


def register(add_page, actions):
    add_page(
        "\ud3ec\uc988 \ubcf5\uad6c / \uc7ac\ube4c\ub4dc",
        "\uc120\ud0dd joint \ud3ec\uc988 \ubcf5\uad6c\uc640 Outliner \uc120\ud0dd \ud56d\ubaa9\uc758 \ubd84\ub958\ud615 snapshot\uc744 \uad00\ub9ac\ud569\ub2c8\ub2e4. snapshot\uc740 \uc120\ud0dd \ub8e8\ud2b8\uc640 \ud558\uc704 DAG \ub178\ub4dc\ub97c \uae30\ub85d\ud558\uace0, \uae30\uc874 \ub178\ub4dc\ub9cc \ube44\uad50\xb7\ubcf5\uc6d0\ud569\ub2c8\ub2e4.",
        [
                    ("\ud604\uc7ac \uc120\ud0dd \uacc4\uce35\uc744 \ubcf5\uad6c \uc9c0\uc810\uc73c\ub85c \uc800\uc7a5", actions["capture_rest"],
                     "\uc120\ud0dd joint \ub610\ub294 joint\ub97c \ub2f4\uc740 \uadf8\ub8f9\uc758 translate/rotate \ubcf5\uad6c\uc6a9 JSON\uc744 \uc800\uc7a5\ud569\ub2c8\ub2e4."),
                    ("\uae30\uc5b5\ub41c \uc2a4\ub0c5\uc0f7 \uc804\uccb4 \ube44\uad50", actions["compare_rest"], "\uc800\uc7a5\ub41c joint \ubcf5\uad6c \uc9c0\uc810\uacfc \ud604\uc7ac \uc52c\uc744 \ube44\uad50\ud569\ub2c8\ub2e4."),
                    ("\uae30\uc5b5\ub41c \uc2a4\ub0c5\uc0f7 \uc804\uccb4 \ubcf5\uad6c", actions["apply_rest"], "\uc548\uc804 \uac80\uc0ac\ub97c \ud1b5\uacfc\ud55c \uae30\uc874 skeleton joint\uc758 translate/rotate\ub9cc \ubcf5\uc6d0\ud569\ub2c8\ub2e4."),
                    ("Rest \uc0c1\ud0dc \uac80\uc99d", actions["validate_rest"], "\uc52c\uc744 \ubc14\uafb8\uc9c0 \uc54a\uace0 \uc800\uc7a5\ub41c rest \uc0c1\ud0dc\ub97c \uac80\uc0ac\ud569\ub2c8\ub2e4."),
                    ("\uc120\ud0dd \ud56d\ubaa9 \ubd84\ub958\ud615 snapshot \uc800\uc7a5", actions["capture_scene_package"],
                     "\uc800\uc7a5 \uce74\ud14c\uace0\ub9ac\ub97c \uba3c\uc800 \uace0\ub974\uace0, \uc120\ud0dd root\uc758 \uc804\uccb4 DAG \uacbd\ub85c\uc640 \ud56d\ubaa9 \uc218\ub97c \ud655\uc778\ud55c \ub4a4 .mrtpkg\ub85c \uc800\uc7a5\ud569\ub2c8\ub2e4. SkinCluster\ub97c \uace0\ub974\uba74 skin \uc6e8\uc774\ud2b8 XML\ub3c4 \ud3ec\ud568\ud569\ub2c8\ub2e4."),
                    ("\ubd84\ub958\ud615 snapshot \ube44\uad50", actions["compare_scene_package"],
                     "\uc5f4\uc5b4 \ub454 snapshot\uc744 \uc52c\uc758 \ub300\uc751 \ub178\ub4dc\uc640 \ube44\uad50\ud569\ub2c8\ub2e4. \uc544\ubb34\uac83\ub3c4 \uc120\ud0dd\ud558\uc9c0 \uc54a\uc73c\uba74 \ubaa8\ub4e0 \uce74\ud14c\uace0\ub9ac\ub97c \ube44\uad50\ud569\ub2c8\ub2e4. Skin \uc6e8\uc774\ud2b8 XML\ub3c4 \ub300\uc870\ud558\ubbc0\ub85c \ub300\ud615 \uba54\uc2dc\uc5d0\uc11c\ub294 \uc2dc\uac04\uc774 \uac78\ub9b4 \uc218 \uc788\uc2b5\ub2c8\ub2e4."),
                    ("\ud604\uc7ac \uc120\ud0dd \ubc94\uc704 \uc548\uc804 \ubcf5\uc6d0", actions["restore_scene_package_safe"],
                     "\ud604\uc7ac Outliner \uc120\ud0dd \ubc94\uc704\uc5d0\uc11c \uce74\ud14c\uace0\ub9ac\ubcc4 \uc548\uc804 \uac80\uc0ac\ub97c \ud55c \ubc88\uc5d0 \uc9c4\ud589\ud569\ub2c8\ub2e4. \ubb38\uc81c\uac00 \uc788\ub294 \uce74\ud14c\uace0\ub9ac\ub294 \uc81c\uc678\ud558\uace0 \ub098\uba38\uc9c0\ub97c \ud568\uaed8 \ubbf8\ub9ac\ubcf4\uae30\ud55c \ub4a4 \uc2b9\uc778\ubc1b\uc544 \ubcf5\uc6d0\ud569\ub2c8\ub2e4."),
        ],
        selectors=[
                    ("snapshot", "Joint \ubcf5\uad6c \uc2a4\ub0c5\uc0f7", actions["select_snapshot"],
                     "\uc800\uc7a5\ud55c joint \ubcf5\uad6c\uc6a9 JSON \ud30c\uc77c\uc744 \uc120\ud0dd\ud569\ub2c8\ub2e4.", "\ud30c\uc77c \uc120\ud0dd"),
                    ("scene_package", "\ubd84\ub958\ud615 snapshot \ud328\ud0a4\uc9c0", actions["select_scene_package"],
                     "\uc800\uc7a5\ud55c .mrtpkg \ubd84\ub958\ud615 \ud328\ud0a4\uc9c0\ub97c \uc5fd\ub2c8\ub2e4.", "\ud328\ud0a4\uc9c0 \uc5f4\uae30"),
        ],
        advanced_buttons=[
                    ("Joint \uce74\ud14c\uace0\ub9ac \ubcf5\uc6d0", actions["apply_snapshot_joints"], "\uc800\uc7a5\ub41c \uae30\uc874 joint \uc18d\uc131\uacfc \uc548\uc804\ud55c \ubcc0\ud658\uac12\uc744 \ubcf5\uc6d0\ud569\ub2c8\ub2e4. ENV/skinned joint\ub294 \ubcf5\uc6d0\ud558\uc9c0 \uc54a\uc2b5\ub2c8\ub2e4."),
                    ("Controller \uce74\ud14c\uace0\ub9ac \ubcf5\uc6d0", actions["apply_snapshot_controls"], "\ubbf8\ub9ac\ubcf4\uae30\uc5d0\uc11c \uc801\uc6a9 \ud56d\ubaa9\uacfc \uc5f0\uacb0\u00b7\ud0a4\u00b7\uc7a0\uae08\uc73c\ub85c \uac74\ub108\ub6f8 \uc18d\uc131\uc744 \ud655\uc778\ud55c \ub4a4 \ubcf5\uc6d0\ud569\ub2c8\ub2e4."),
                    ("Constraint \uce74\ud14c\uace0\ub9ac \ubcf5\uc6d0", actions["apply_snapshot_constraints"], "\uae30\uc874 constraint\uc758 \uc548\uc804\ud55c \uc18d\uc131\ub9cc \ubcf5\uc6d0\ud569\ub2c8\ub2e4. \uc5f0\uacb0\uc740 \ubcc4\ub3c4 DG \uc5f0\uacb0 \ubcf5\uc6d0\uc5d0\uc11c \ucc98\ub9ac\ud569\ub2c8\ub2e4."),
                    ("DG utility \uce74\ud14c\uace0\ub9ac \ubcf5\uc6d0", actions["apply_snapshot_dg"], "\uc9c1\uc811 \uc5f0\uacb0\ub41c \uacc4\uc0b0/animation utility \ub178\ub4dc\uc758 \uc548\uc804\ud55c \uc18d\uc131\ub9cc \ubcf5\uc6d0\ud569\ub2c8\ub2e4. \uc5f0\uacb0\uc740 \ubcc4\ub3c4 \uce74\ud14c\uace0\ub9ac\uc5d0\uc11c \ucc98\ub9ac\ud569\ub2c8\ub2e4."),
                    ("SkinCluster \uc6e8\uc774\ud2b8 \ubcf5\uc6d0", actions["apply_snapshot_skin"],
                     "\uae30\uc874 skinCluster\uc5d0\ub9cc \uc801\uc6a9\ud569\ub2c8\ub2e4. Geometry UUID\u00b7polygon topology\u00b7influence UUID\uac00 snapshot\uacfc \ubaa8\ub450 \uac19\uc544\uc57c \ud558\uba70, weights\ub9cc \ubc14\uafc9\ub2c8\ub2e4."),
                    ("DAG \uae30\ud0c0 \uce74\ud14c\uace0\ub9ac \ubcf5\uc6d0", actions["apply_snapshot_dag"], "\uc120\ud0dd \ubc94\uc704\uc758 \uae30\ud0c0 DAG \ub178\ub4dc \uc18d\uc131\uacfc \uc548\uc804\ud55c \ubcc0\ud658\uac12\uc744 \ubcf5\uc6d0\ud569\ub2c8\ub2e4."),
                    ("DG \uc5f0\uacb0 \ubcf5\uc6d0", actions["apply_snapshot_connections"], "\uae30\uc874 \ub178\ub4dc\uc758 \uc800\uc7a5\ub41c \uc5f0\uacb0\ub9cc \ubcf5\uc6d0\ud569\ub2c8\ub2e4. \ub05d\uc810\u00b7plug\u00b7\uc790\ub8cc\ud615\u00b7\uc7a0\uae08\u00b7\uc785\ub825 \ucda9\ub3cc\u00b7DG \uc21c\ud658\uc744 \uac80\uc0ac\ud558\uace0 \ubbf8\ub9ac\ubcf4\uae30 \ud6c4 \uc7ac\uc5f0\uacb0\ud569\ub2c8\ub2e4. SkinCluster graph\uc640 ENV/skinned joint \uc5f0\uacb0\uc740 \uac74\ub4dc\ub9ac\uc9c0 \uc54a\uc2b5\ub2c8\ub2e4. \ub178\ub4dc \uc0dd\uc131\uc774\ub098 \uae30\uc874 \uc785\ub825 \ub36e\uc5b4\uc4f0\uae30\ub294 \ud558\uc9c0 \uc54a\uc2b5\ub2c8\ub2e4."),
                    ("\ubaa8\ub4c8 Rebuild \ubbf8\ub9ac\ubcf4\uae30", actions["preview_rebuild"], "\uc18c\uc720 \ub178\ub4dc\uc640 \uc758\uc874\uc131\uc744 \ud655\uc778\ud558\ub294 \uc77d\uae30 \uc804\uc6a9 \ubbf8\ub9ac\ubcf4\uae30\uc785\ub2c8\ub2e4."),
                    ("\ubaa8\ub4c8 Rebuild \uc2e4\ud589", actions["rebuild_module"], "\uc2b9\uc778\ub41c toolkit \uc18c\uc720 \ub178\ub4dc\ub9cc \ub300\uc0c1\uc73c\ub85c \uc2e4\ud589\ud569\ub2c8\ub2e4."),
        ],
    )
