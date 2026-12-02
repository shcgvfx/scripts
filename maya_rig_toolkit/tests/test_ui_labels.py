import unittest
from collections import defaultdict

from maya_rig_toolkit.ui import (
    arm_tab, control_tab, face_tab, leg_tab, rest_tab,
    skeleton_tab, spine_tab, validation_tab,
)
from maya_rig_toolkit.tests.maya_gui_smoke_test import EXPECTED_TABS


class UiLabelTests(unittest.TestCase):
    def test_all_launcher_tab_titles_are_korean(self):
        pages = []
        actions = defaultdict(lambda: None)
        for module in (control_tab, skeleton_tab, spine_tab, arm_tab,
                       leg_tab, face_tab, rest_tab, validation_tab):
            module.register(lambda title, description, buttons, **kwargs: pages.append(
                (title, description, buttons)), actions)
        actual_titles = [
            "컨트롤", "기존 리그 / DRV·ENV", "척추", "팔 IK / FK",
            "다리 IK / FK", "손 / 얼굴", "포즈 복구 / 재빌드", "검증",
        ]
        self.assertEqual([page[0] for page in pages], actual_titles)
        self.assertEqual(EXPECTED_TABS, tuple(actual_titles))

    def test_snapshot_ui_exposes_category_package_and_restore_actions(self):
        pages = []
        rest_tab.register(lambda title, description, buttons, **kwargs: pages.append(
            (title, description, buttons, kwargs)), defaultdict(lambda: None))
        title, description, buttons, options = pages[0]
        labels = {button[0] for button in buttons}
        labels.update(button[0] for button in options.get("advanced_buttons", ()))
        self.assertEqual(title, "포즈 복구 / 재빌드")
        self.assertIn("선택 항목 분류형 snapshot 저장", labels)
        self.assertIn("분류형 snapshot 비교", labels)
        self.assertIn("\uD604\uc7ac \uc120\ud0dd \ubc94\uc704 \uc548\uc804 \ubcf5\uc6d0", labels)
        self.assertIn("Joint 카테고리 복원", labels)
        self.assertIn("Controller 카테고리 복원", labels)
        self.assertIn("Constraint 카테고리 복원", labels)
        self.assertIn("DG utility 카테고리 복원", labels)
        self.assertIn("SkinCluster 웨이트 복원", labels)
        self.assertIn("DAG 기타 카테고리 복원", labels)
        self.assertIn("DG 연결 복원", labels)
        self.assertIn("패키지 열기", {selector[4] for selector in options["selectors"]})


    def test_structure_migration_uses_captured_selection_inputs(self):
        pages = []
        skeleton_tab.register(lambda title, description, buttons, **kwargs: pages.append(
            (title, description, buttons, kwargs)), defaultdict(lambda: None))
        _, _, buttons, options = pages[0]
        self.assertIn('선택 DAG 이동 영향 미리보기', {button[0] for button in buttons})
        self.assertIn('RIG 네이밍·계층 진단 (읽기 전용)', {button[0] for button in buttons})
        self.assertNotIn('구조 개선안 검토 및 적용', {button[0] for button in buttons})
        selectors = {selector[0]: selector for selector in options["selectors"]}
        self.assertIn("structure_sources", selectors)
        self.assertIn("structure_destination", selectors)

    def test_controls_tab_exposes_cog_preview_and_explicit_build(self):
        pages = []
        control_tab.register(lambda title, description, buttons, **kwargs: pages.append(
            (title, description, buttons)), defaultdict(lambda: None))
        labels = {button[0] for button in pages[0][2]}
        self.assertIn("선택 Pelvis 컨트롤에 COG 연결 미리보기", labels)
        self.assertIn("선택 Pelvis 컨트롤에 COG 연결", labels)

if __name__ == "__main__":
    unittest.main()
