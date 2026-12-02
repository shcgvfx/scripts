import unittest

from maya_rig_toolkit.ui.rest_tab import (
    format_scene_snapshot_capture_preview,
    format_safe_restore_preview,
    format_snapshot_preview,
)


class SnapshotPreviewFormattingTests(unittest.TestCase):
    def test_preview_lists_apply_skip_and_block_reasons(self):
        preview = {
            "canApply": False,
            "plan": [{"node": "|rig|M_hand_CTL", "attribute": "curl", "value": 0.5}],
            "skipped": [{"node": "|rig|M_hand_CTL", "attribute": "spread",
                         "reason": "속성에 애니메이션 키가 있습니다."}],
            "issues": [{"node": "|rig|M_hand_ENV", "reason": "ENV joint는 복원하지 않습니다."}],
        }
        report = format_snapshot_preview(preview, "controllers", "현재 선택 범위")
        self.assertIn("카테고리: 컨트롤러", report)
        self.assertIn("M_hand_CTL.curl", report)
        self.assertIn("M_hand_CTL.spread", report)
        self.assertIn("애니메이션 키", report)
        self.assertIn("M_hand_ENV", report)
        self.assertIn("씬을 변경하지 않습니다", report)

    def test_preview_details_are_bounded(self):
        preview = {"canApply": True,
                   "plan": [{"node": "node%d" % index, "transform": {}}
                            for index in range(45)],
                   "skipped": [], "issues": []}
        report = format_snapshot_preview(preview, "joints", "전체 패키지")
        self.assertIn("외 5개", report)
        self.assertNotIn("node44", report)

    def test_connection_restore_preview_shows_exact_plug_edge(self):
        preview = {"canApply": True,
                   "plan": [{"node": "|rig|source.tx -> |rig|destination.ty",
                             "connection": {"source": "|rig|source.translateX",
                                            "destination": "|rig|destination.translateY"}}],
                   "skipped": [], "issues": []}
        report = format_snapshot_preview(preview, "connections", "선택 범위")
        self.assertIn("카테고리: DG 연결", report)
        self.assertIn("|rig|source.translateX -> |rig|destination.translateY", report)

    def test_capture_preview_reports_exact_roots_and_category_counts(self):
        root = "|CHARACTER_RIG_GRP|CONTROLS_GRP|L_ball_IK_ctl_placement"
        snapshot = {
            "roots": [root],
            "categories": {
                "joints": [], "controllers": [], "constraints": [],
                "skinClusters": [], "dgNodes": [],
                "dagNodes": [{"name": root}, {"name": root + "|L_ball_IK_ctl_offset"}],
            },
        }
        report = format_scene_snapshot_capture_preview(snapshot)
        self.assertIn(root, report)
        self.assertIn("기타 DAG 노드: 2개", report)
        self.assertIn("조인트: 0개", report)


    def test_safe_restore_preview_shows_applied_and_blocked_categories(self):
        result = {
            "applyCategories": ["controllers"],
            "blockedCategories": ["joints"],
            "unchangedCategories": [],
            "perCategory": {
                "controllers": {"plan": [{"node": "|rig|L_hand_CTL", "transform": {}}], "skipped": []},
                "joints": {"issues": [{"node": "|rig|L_wrist_ENV", "reason": "ENV joint protected"}]},
            },
            "preview": {"plan": [{"node": "|rig|L_hand_CTL", "transform": {}}], "issues": []},
        }
        report = format_safe_restore_preview(result, "current selection")
        self.assertIn("|rig|L_hand_CTL", report)
        self.assertIn("L_wrist_ENV", report)
        self.assertIn("ENV joint protected", report)


if __name__ == "__main__":
    unittest.main()
