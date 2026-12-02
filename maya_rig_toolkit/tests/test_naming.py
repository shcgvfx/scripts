import unittest
from maya_rig_toolkit.core.naming import suggest_canonical_name, validate_name
from maya_rig_toolkit.core.joint_chain import base_joint_name

class NamingTests(unittest.TestCase):
    def test_valid_control(self): self.assertEqual(validate_name("L_elbow_FK_CTL"), [])
    def test_required_spine_curve_driver_suffix_is_valid(self): self.assertEqual(validate_name("M_spineBase_CVD_JNT"), [])
    def test_top_level_rig_groups_are_documented_exceptions(self): self.assertEqual(validate_name("CONTROLS_GRP"), [])
    def test_namespace_does_not_hide_side_prefix(self): self.assertEqual(validate_name("assetA:rig:L_elbow_FK_CTL"), [])
    def test_full_dag_path_is_supported(self): self.assertEqual(validate_name("|R_rig_GRP|assetA:L_hand_ENV"), [])
    def test_legacy_suffix_is_reported(self): self.assertTrue(validate_name("L_elbow_CTRL"))
    def test_missing_side_is_reported(self): self.assertTrue(validate_name("elbow_CTL"))

    def test_legacy_control_group_suffix_suggests_canonical_name(self):
        self.assertEqual(suggest_canonical_name("assetA:l_elbow_fk_placement", "transform"),
                         "assetA:L_elbow_fk_PLACEMENT_GRP")

    def test_joint_fk_alias_suggests_joint_suffix(self):
        self.assertEqual(suggest_canonical_name("L_sholder_FK", "joint"),
                         "L_shoulder_FK_JNT")

    def test_canonical_name_has_no_suggestion(self):
        self.assertIsNone(suggest_canonical_name("L_elbow_FK_CTL", "transform"))

    def test_lowercase_composite_suffix_is_normalized(self):
        self.assertEqual(suggest_canonical_name("L_arm_fk_jnt", "joint"), "L_arm_FK_JNT")

    def test_master_placement_control_gets_required_root_name(self):
        self.assertTrue(validate_name("M_placement_CTL"))
        self.assertEqual(suggest_canonical_name("M_placement_CTL", "transform"), "M_root_CTL")

    def test_forbidden_suffix_is_detected_case_insensitively(self):
        self.assertTrue(validate_name("L_upper_bnd_jnt"))

    def test_pasted_legacy_joint_names_map_generated_names_without_renaming_sources(self):
        self.assertEqual(base_joint_name("|group|pasted__skeleton|pasted__L_sholder_jnt"),
                         "L_shoulder")
        self.assertEqual(base_joint_name("pasted__M_spine1_jnt"), "M_spine01")
        self.assertEqual(base_joint_name("pasted__L_finger_index_0_jnt"), "L_Index01")
        self.assertEqual(suggest_canonical_name("pasted__L_sholder_jnt", "joint"),
                         "L_shoulder_JNT")

    def test_maya_duplicate_number_after_joint_suffix_is_normalized_for_generated_names(self):
        self.assertEqual(base_joint_name("|L_wrist_drv_jnt1"), "L_wrist")
        self.assertEqual(base_joint_name("L_knee_FK_JNT3"), "L_knee")
        self.assertEqual(base_joint_name("L_finger_index_3_drv_jnt"), "L_Index04")

if __name__=="__main__": unittest.main()
