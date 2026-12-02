import unittest

from maya_rig_toolkit.ui.rest_tab import (
    format_safe_restore_preview,
    format_scene_snapshot_capture_preview,
    format_snapshot_preview,
)


class SnapshotUiCopyTests(unittest.TestCase):
    def test_capture_preview_states_animation_and_missing_node_limits(self):
        text = format_scene_snapshot_capture_preview({
            "roots": ["|character"],
            "categories": {"joints": [{"name": "|character|hip"}]},
        })

        self.assertIn("애니메이션 키/탄젠트", text)
        self.assertIn("누락된 노드 생성", text)

    def test_category_restore_preview_states_limits(self):
        text = format_snapshot_preview(
            {"plan": [{"node": "|rig|joint", "transform": {"translate": [0, 0, 0]}}],
             "skipped": [], "issues": [], "canApply": True},
            "joints", "|rig",
        )

        self.assertIn("애니메이션 키/탄젠트", text)
        self.assertIn("누락된 노드 생성", text)

    def test_safe_restore_preview_states_animation_limit(self):
        text = format_safe_restore_preview({
            "applyCategories": [], "blockedCategories": [],
            "unchangedCategories": [], "preview": {"plan": []},
        }, "|rig")

        self.assertIn("애니메이션 키/탄젠트", text)


if __name__ == "__main__":
    unittest.main()
