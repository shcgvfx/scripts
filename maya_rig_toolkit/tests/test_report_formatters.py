import unittest

from maya_rig_toolkit.ui.report_formatters import format_existing_rig_summary


class ExistingRigReportFormatterTests(unittest.TestCase):
    def test_missing_joint_scene_shows_actionable_readiness(self):
        report = {
            "joint_count": 0,
            "env_joint_count": 0,
            "skin_clusters": [],
            "ik_handles": [],
            "constraints": {"parentConstraint": [], "pointConstraint": []},
            "root_paths_by_content": {
                "geometry": ["|working"], "skeleton": [], "controls": [], "other": []
            },
            "rig_root_candidates": [],
            "joint_input_status": {
                "status": "missing", "rigRootCandidates": [],
                "message": "joint를 준비하세요. 자동 생성하지 않습니다.",
            },
        }

        text = format_existing_rig_summary(report)

        self.assertIn("현재 씬 준비 상태: Joint 없음", text)
        self.assertIn("RIG root: 찾지 못함", text)
        self.assertIn("Geometry 1개", text)
        self.assertIn("joint를 준비하세요", text)
        self.assertIn("읽기 전용", text)

    def test_namespaced_rig_root_and_joint_counts_are_displayed(self):
        report = {
            "joint_count": 24,
            "env_joint_count": 12,
            "skin_clusters": ["skinA"],
            "ik_handles": ["armIK", "legIK"],
            "constraints": {"parentConstraint": ["constraintA"]},
            "root_paths_by_content": {
                "geometry": [], "skeleton": ["|char:CHARACTER_RIG_GRP"],
                "controls": [], "other": [],
            },
            "joint_input_status": {
                "status": "selection_required",
                "rigRootCandidates": ["|char:CHARACTER_RIG_GRP"],
                "message": "입력 joint를 선택하세요.",
            },
        }

        text = format_existing_rig_summary(report)

        self.assertIn("RIG root: |char:CHARACTER_RIG_GRP", text)
        self.assertIn("Joint: 24개 · ENV 이름 joint: 12개", text)
        self.assertIn("SkinCluster: 1개 · IK Handle: 2개 · Constraint: 1개", text)


if __name__ == "__main__":
    unittest.main()
