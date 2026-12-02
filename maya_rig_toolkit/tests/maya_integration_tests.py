"""Maya 2027 standalone integration suite; scene reset requires explicit opt-in."""
import os
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch
import maya.standalone

try:
    maya.standalone.initialize(name="python")
except RuntimeError:
    pass

import maya.cmds as cmds
from maya_rig_toolkit.modules.arm_builder import build_arm
from maya_rig_toolkit.modules.control_builder import build_control, build_from_selection
from maya_rig_toolkit.modules.cog_builder import build_cog_attachment, preflight_cog_attachment
from maya_rig_toolkit.modules.face_builder import build_face
from maya_rig_toolkit.modules.hand_builder import (
    build_hand, discover_finger_chains, preflight_hand,
)
from maya_rig_toolkit.modules.leg_builder import build_leg
from maya_rig_toolkit.modules.rig_validator import analyze_existing_rig, validate_scene, _validate_uniform_scale
from maya_rig_toolkit.modules.rig_structure_manager import (
    apply_rig_structure_proposals, audit_rig_structure,
)
from maya_rig_toolkit.modules.structure_migration import preview_dag_reparent
from maya_rig_toolkit.modules.spine_builder import build_spine
from maya_rig_toolkit.modules.space_switch import create_space_switch, switch_space
from maya_rig_toolkit.modules.rig_reset import reset_control
from maya_rig_toolkit.modules.ik_fk_match import (
    match_fk_controls, match_ik_controls, match_fk_to_ik, match_ik_to_fk,
)
from maya_rig_toolkit.core.joint_chain import base_joint_name, selected_joint_chain, selected_joint_hierarchy
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.modules.module_rebuild import _resolve_uuid, preview_rebuild, rebuild_module
from maya_rig_toolkit.tests.maya_performance_benchmarks import run_benchmarks
from maya_rig_toolkit.modules.hierarchy_builder import build_hierarchy
from maya_rig_toolkit.modules.env_bridge import build_env_bridge, preflight_env_bridge
from maya_rig_toolkit.modules.upchest_builder import build_upchest_fk
from maya_rig_toolkit.modules.rest_manager import (
    apply_snapshot, capture_snapshot, compare_snapshot, preview_snapshot_apply, validate_rest,
)
from maya_rig_toolkit.modules.scene_snapshot import (
    _node_by_uuid, capture_selection, save_package, load_package, preview_apply, apply_package,
    compare_package, scope_package_to_selection, preview_safe_categories,
)
from maya_rig_toolkit.core.hierarchy import validate_control_hierarchy
from maya_rig_toolkit.core.matrix_utils import matrix_delta_report


@unittest.skipUnless(os.environ.get("MRT_ALLOW_SCENE_RESET") == "1",
                     "안전 가드: disposable Maya 세션에서만 MRT_ALLOW_SCENE_RESET=1로 실행하세요.")
class MayaIntegrationTests(unittest.TestCase):
    def setUp(self):
        cmds.file(new=True, force=True)
        self.root = cmds.group(empty=True, name="CHARACTER_RIG_GRP")
        self.controls = cmds.group(empty=True, name="CONTROLS_GRP", parent=self.root)
        self.skeleton = cmds.group(empty=True, name="SKELETON_GRP", parent=self.root)
        self.systems = cmds.group(empty=True, name="SYSTEMS_GRP", parent=self.root)

    def test_scene_snapshot_splits_outliner_selection_by_category(self):
        parent = cmds.group(empty=True, name="SnapshotRoot_GRP", parent=self.root)
        joint = cmds.createNode("joint", name="M_spine01_ENV", parent=parent)
        control = cmds.group(empty=True, name="M_root_CTL", parent=parent)
        utility = cmds.createNode("multiplyDivide", name="SnapshotUtility_MDV")
        cmds.connectAttr(control + ".translateX", utility + ".input1X")
        cmds.circle(name="M_root_CTLShapeSource", normal=(0, 1, 0))
        constraint = cmds.pointConstraint(joint, control, maintainOffset=True)[0]
        snapshot = capture_selection(cmds, [parent], include_skin_weights=False)
        self.assertIn(cmds.ls(joint, long=True)[0], [item["name"] for item in snapshot["categories"]["joints"]])
        self.assertIn(cmds.ls(control, long=True)[0], [item["name"] for item in snapshot["categories"]["controllers"]])
        self.assertIn(constraint, [item["name"] for item in snapshot["categories"]["constraints"]])
        self.assertIn(utility, [item["name"] for item in snapshot["categories"]["dgNodes"]])
        self.assertFalse(snapshot["skinWeightFiles"])

    def test_cog_attachment_moves_only_cog_placement_and_drives_pelvis_control_space(self):
        cmds.delete(self.root)
        build_hierarchy(cmds)
        pelvis_placement = cmds.group(empty=True, name="M_pelvis_PLACEMENT_GRP", parent=self.controls)
        pelvis_offset = cmds.group(empty=True, name="M_pelvis_OFFSET_GRP", parent=pelvis_placement)
        pelvis_control = cmds.group(empty=True, name="M_pelvis_CTL", parent=pelvis_offset)
        cmds.xform(pelvis_placement, worldSpace=True, translation=(3.0, 5.0, -2.0))

        before = cmds.xform(pelvis_placement, query=True, worldSpace=True, translation=True)
        preview = preflight_cog_attachment(cmds, pelvis_control)
        self.assertTrue(preview["canBuild"])
        self.assertFalse(preview["sceneChanged"])
        result = build_cog_attachment(cmds, pelvis_control)
        self.assertTrue(result["verified"])
        self.assertEqual(cmds.getAttr(pelvis_placement + ".translateX", lock=True), False)
        after = cmds.xform(pelvis_placement, query=True, worldSpace=True, translation=True)
        for actual, expected in zip(after, before):
            self.assertAlmostEqual(actual, expected, places=5)

        cog_control = result["cogControl"]
        cmds.setAttr(cog_control + ".translateX", 2.0)
        moved = cmds.xform(pelvis_placement, query=True, worldSpace=True, translation=True)
        self.assertGreater(moved[0], after[0] + 1.0)
        self.assertTrue(preflight_cog_attachment(cmds, pelvis_control)["alreadyConnected"])

    def test_cog_attachment_rejects_animated_pelvis_placement_without_changes(self):
        cmds.delete(self.root)
        build_hierarchy(cmds)
        pelvis_placement = cmds.group(empty=True, name="M_pelvis_PLACEMENT_GRP", parent=self.controls)
        pelvis_offset = cmds.group(empty=True, name="M_pelvis_OFFSET_GRP", parent=pelvis_placement)
        pelvis_control = cmds.group(empty=True, name="M_pelvis_CTL", parent=pelvis_offset)
        cmds.setKeyframe(pelvis_placement, attribute="translateX", time=1, value=0)
        cog_placement = cmds.ls("M_cog_PLACEMENT_GRP", long=True)[0]
        before = cmds.xform(cog_placement, query=True, worldSpace=True, matrix=True)
        with self.assertRaisesRegex(ValueError, "키 있음"):
            preflight_cog_attachment(cmds, pelvis_control)
        after = cmds.xform(cog_placement, query=True, worldSpace=True, matrix=True)
        self.assertEqual(after, before)

    def test_scene_snapshot_accepts_directly_selected_constraint_node(self):
        joint = cmds.createNode("joint", name="M_snapshotDirectConstraint_ENV")
        control = cmds.group(empty=True, name="M_snapshotDirectConstraint_CTL")
        constraint = cmds.pointConstraint(joint, control, maintainOffset=True)[0]
        snapshot = capture_selection(cmds, [constraint], include_skin_weights=False)
        self.assertIn(constraint, [item["name"] for item in snapshot["categories"]["constraints"]])
        self.assertEqual(snapshot["roots"], cmds.ls(constraint, long=True))

    def test_scene_snapshot_accepts_directly_selected_skin_cluster(self):
        mesh = cmds.polyCube(name="SnapshotDirectSkin_GEO")[0]
        influence = cmds.createNode("joint", name="M_snapshotDirectSkin_ENV")
        skin = cmds.skinCluster(influence, mesh, name="SnapshotDirect_skinCluster")[0]
        snapshot = capture_selection(cmds, [skin], include_skin_weights=False)
        self.assertEqual([item["name"] for item in snapshot["categories"]["skinClusters"]], [skin])
        self.assertEqual(snapshot["roots"], cmds.ls(skin, long=True))

    def test_scene_snapshot_classifies_legacy_lowercase_control_suffix(self):
        parent = cmds.group(empty=True, name="LegacySnapshotRoot_GRP", parent=self.controls)
        control = cmds.group(empty=True, name="L_legacy_ctl", parent=parent)
        snapshot = capture_selection(cmds, [parent], include_skin_weights=False)
        control_path = cmds.ls(control, long=True)[0]
        self.assertIn(control_path, [item["name"] for item in snapshot["categories"]["controllers"]])

    def test_scene_snapshot_compare_reports_dg_connection_changes(self):
        source_a = cmds.group(empty=True, name="SnapshotSourceA_GRP", parent=self.controls)
        source_b = cmds.group(empty=True, name="SnapshotSourceB_GRP", parent=self.controls)
        utility = cmds.createNode("multiplyDivide", name="SnapshotConnection_MDV")
        cmds.connectAttr(source_a + ".translateX", utility + ".input1X")
        snapshot = capture_selection(cmds, [utility], include_skin_weights=False)
        cmds.disconnectAttr(source_a + ".translateX", utility + ".input1X")
        cmds.connectAttr(source_b + ".translateX", utility + ".input1X")
        differences = compare_package(cmds, snapshot, ["dgNodes"])
        self.assertTrue(any(item["kind"] == "connections_changed" for item in differences), differences)

    def test_scene_snapshot_restores_exact_saved_connection_after_safe_preview(self):
        source = cmds.group(empty=True, name="SnapshotRestoreConnectionSource_GRP", parent=self.controls)
        destination = cmds.group(empty=True, name="SnapshotRestoreConnectionDestination_GRP", parent=self.controls)
        cmds.connectAttr(source + ".translateX", destination + ".translateY")
        snapshot = capture_selection(cmds, [source], include_skin_weights=False)
        self.assertEqual(len(snapshot["categories"]["connections"]), 1)
        with tempfile.TemporaryDirectory() as directory:
            package_path = save_package(cmds, snapshot, os.path.join(directory, "connection_restore.mrtpkg"))
            snapshot = load_package(package_path)
        self.assertEqual(len(snapshot["categories"]["connections"]), 1)
        scoped = scope_package_to_selection(cmds, snapshot, [source])
        self.assertEqual(len(scoped["categories"]["connections"]), 1)
        cmds.disconnectAttr(source + ".translateX", destination + ".translateY")
        missing = compare_package(cmds, snapshot, ["connections"])
        self.assertTrue(any(item["kind"] == "connection_missing" for item in missing), missing)
        preview = preview_apply(cmds, snapshot, ["connections"])
        self.assertTrue(preview["canApply"], preview)
        result = apply_package(cmds, snapshot, ["connections"])
        self.assertTrue(result["verified"], result)
        self.assertTrue(result["connectionsChanged"], result)
        self.assertTrue(cmds.isConnected(source + ".translateX", destination + ".translateY"))
        self.assertFalse(compare_package(cmds, snapshot, ["connections"]))

    def test_scene_snapshot_connection_category_restores_constraint_output_edge(self):
        target = cmds.group(empty=True, name="SnapshotConstraintTarget_GRP", parent=self.controls)
        driven = cmds.group(empty=True, name="SnapshotConstraintDriven_GRP", parent=self.controls)
        constraint = cmds.pointConstraint(target, driven, maintainOffset=False,
                                          name="SnapshotConstraint_pointConstraint")[0]
        snapshot = capture_selection(cmds, [driven], include_skin_weights=False)
        constraint_uuid = cmds.ls(constraint, uuid=True)[0]
        driven_uuid = cmds.ls(driven, uuid=True)[0]
        edge = next(item for item in snapshot["categories"]["connections"]
                    if item["sourceUuid"] == constraint_uuid
                    and item["destinationUuid"] == driven_uuid
                    and item["sourceAttribute"].startswith("constraintTranslate"))
        source_plug = cmds.ls(constraint, long=True)[0] + "." + edge["sourceAttribute"]
        destination_plug = cmds.ls(driven, long=True)[0] + "." + edge["destinationAttribute"]
        cmds.disconnectAttr(source_plug, destination_plug)
        preview = preview_apply(cmds, snapshot, ["connections"])
        self.assertTrue(preview["canApply"], preview)
        result = apply_package(cmds, snapshot, ["connections"])
        self.assertTrue(result["verified"], result)
        self.assertTrue(cmds.isConnected(source_plug, destination_plug))

    def test_safe_category_preview_skips_blocked_joints_and_keeps_controller_restore(self):
        root = cmds.group(empty=True, name="SnapshotSafeRestoreRoot_GRP", parent=self.controls)
        joint = cmds.createNode("joint", name="L_safeRestore_JNT", parent=root)
        control = cmds.group(empty=True, name="L_safeRestore_CTL", parent=root)
        snapshot = capture_selection(cmds, [root], include_skin_weights=False)
        cmds.setAttr(joint + ".translateX", lock=True)

        result = preview_safe_categories(cmds, snapshot)

        self.assertTrue(result["canApply"], result)
        self.assertIn("controllers", result["applyCategories"], result)
        self.assertIn("dagNodes", result["applyCategories"], result)
        self.assertNotIn("joints", result["applyCategories"], result)
        self.assertEqual(result["blockedCategories"], ["joints"], result)
        self.assertIn("controllers", result["perCategory"])
        self.assertIn("joints", result["perCategory"])
        applied = apply_package(cmds, snapshot, result["applyCategories"])
        self.assertTrue(applied["verified"], applied)
        self.assertTrue(cmds.getAttr(joint + ".translateX", lock=True))
        self.assertTrue(cmds.objExists(control))

    def test_scene_snapshot_connection_restore_blocks_destination_conflict(self):
        source_a = cmds.group(empty=True, name="SnapshotConflictSourceA_GRP", parent=self.controls)
        source_b = cmds.group(empty=True, name="SnapshotConflictSourceB_GRP", parent=self.controls)
        destination = cmds.group(empty=True, name="SnapshotConflictDestination_GRP", parent=self.controls)
        cmds.connectAttr(source_a + ".translateX", destination + ".translateY")
        snapshot = capture_selection(cmds, [source_a], include_skin_weights=False)
        cmds.disconnectAttr(source_a + ".translateX", destination + ".translateY")
        cmds.connectAttr(source_b + ".translateX", destination + ".translateY")
        preview = preview_apply(cmds, snapshot, ["connections"])
        self.assertFalse(preview["canApply"])
        self.assertTrue(any("다른 입력" in item["reason"] for item in preview["issues"]), preview)
        self.assertTrue(cmds.isConnected(source_b + ".translateX", destination + ".translateY"))

    def test_scene_snapshot_connection_restore_blocks_dependency_cycle(self):
        source = cmds.group(empty=True, name="SnapshotCycleSource_GRP", parent=self.controls)
        destination = cmds.group(empty=True, name="SnapshotCycleDestination_GRP", parent=self.controls)
        cmds.connectAttr(source + ".translateX", destination + ".translateX")
        snapshot = capture_selection(cmds, [source], include_skin_weights=False)
        cmds.disconnectAttr(source + ".translateX", destination + ".translateX")
        cmds.connectAttr(destination + ".translateX", source + ".translateX")
        preview = preview_apply(cmds, snapshot, ["connections"])
        self.assertFalse(preview["canApply"])
        self.assertTrue(any("순환" in item["reason"] for item in preview["issues"]), preview)
        self.assertTrue(cmds.isConnected(destination + ".translateX", source + ".translateX"))

    def test_scene_snapshot_generic_connection_restore_skips_skincluster_graph(self):
        mesh = cmds.polyPlane(name="SnapshotProtectedSkinMesh_GEO", subdivisionsX=1, subdivisionsY=1)[0]
        influence = cmds.createNode("joint", name="M_snapshotProtected_ENV")
        skin = cmds.skinCluster(influence, mesh, toSelectedBones=True,
                                name="M_snapshotProtected_skinCluster")[0]
        snapshot = capture_selection(cmds, [mesh], include_skin_weights=False)
        preview = preview_apply(cmds, snapshot, ["connections"])
        protected = [item for item in preview["skipped"] if "SkinCluster" in item["reason"]]
        self.assertTrue(protected, preview)
        self.assertFalse(any(skin in item.get("connection", {}).get("source", "")
                             or skin in item.get("connection", {}).get("destination", "")
                             for item in preview["plan"]))

    def test_scene_snapshot_connection_restore_ignores_node_level_cycle_false_positive(self):
        target = cmds.group(empty=True, name="SnapshotFalsePositiveTarget_GRP", parent=self.controls)
        driven = cmds.group(empty=True, name="SnapshotFalsePositiveDriven_GRP", parent=self.controls)
        constraint = cmds.pointConstraint(target, driven, maintainOffset=False)[0]
        snapshot = capture_selection(cmds, [driven], include_skin_weights=False)
        constraint_uuid = cmds.ls(constraint, uuid=True)[0]
        driven_uuid = cmds.ls(driven, uuid=True)[0]
        edge = next(item for item in snapshot["categories"]["connections"]
                    if item["sourceUuid"] == constraint_uuid
                    and item["destinationUuid"] == driven_uuid
                    and item["sourceAttribute"].startswith("constraintTranslate"))
        source = cmds.ls(constraint, long=True)[0] + "." + edge["sourceAttribute"]
        destination = cmds.ls(driven, long=True)[0] + "." + edge["destinationAttribute"]
        cmds.disconnectAttr(source, destination)
        with patch.object(cmds, "cycleCheck", return_value=["node-level false positive"]):
            result = apply_package(cmds, snapshot, ["connections"])
        self.assertTrue(result["verified"], result)
        self.assertTrue(cmds.isConnected(source, destination))

    def test_scene_snapshot_connection_restore_rolls_back_actual_plug_cycle(self):
        source = cmds.group(empty=True, name="SnapshotRealCycleSource_GRP", parent=self.controls)
        destination = cmds.group(empty=True, name="SnapshotRealCycleDestination_GRP", parent=self.controls)
        source = cmds.ls(source, long=True)[0]
        destination = cmds.ls(destination, long=True)[0]
        source_plug = source + ".translateX"
        destination_plug = destination + ".translateY"
        cmds.connectAttr(source_plug, destination_plug)
        snapshot = capture_selection(cmds, [source], include_skin_weights=False)
        cmds.disconnectAttr(source_plug, destination_plug)
        original_connect = cmds.connectAttr
        def connect_with_injected_reverse(source_arg, destination_arg, **kwargs):
            original_connect(source_arg, destination_arg, **kwargs)
            if source_arg == source_plug and destination_arg == destination_plug:
                original_connect(destination_plug, source_plug)

        with patch.object(cmds, "connectAttr", side_effect=connect_with_injected_reverse):
            with self.assertRaisesRegex(RuntimeError, "Actual plug dependency cycle"):
                apply_package(cmds, snapshot, ["connections"])
        self.assertFalse(cmds.isConnected(source_plug, destination_plug))
        self.assertTrue(cmds.isConnected(destination_plug, source_plug))
        cmds.disconnectAttr(destination_plug, source_plug)

    def test_scene_snapshot_compare_reports_world_matrix_changes_from_parent_motion(self):
        parent = cmds.group(empty=True, name="SnapshotMatrixParent_GRP", parent=self.controls)
        child = cmds.group(empty=True, name="SnapshotMatrixChild_GRP", parent=parent)
        snapshot = capture_selection(cmds, [child], include_skin_weights=False)
        cmds.setAttr(parent + ".translateX", 4.0)
        differences = compare_package(cmds, snapshot, ["dagNodes"])
        self.assertTrue(any(item["kind"] == "world_matrix_changed" for item in differences), differences)

    def test_scene_snapshot_compare_reports_skin_influence_changes(self):
        mesh = cmds.polyPlane(name="SnapshotInfluenceMesh_GEO", subdivisionsX=1, subdivisionsY=1)[0]
        first_joint = cmds.createNode("joint", name="M_snapshotInfluenceA_ENV")
        added_joint = cmds.createNode("joint", name="M_snapshotInfluenceB_ENV")
        skin = cmds.skinCluster(first_joint, mesh, toSelectedBones=True,
                                name="M_influence_skinCluster")[0]
        snapshot = capture_selection(cmds, [mesh], include_skin_weights=False)
        cmds.skinCluster(skin, edit=True, addInfluence=added_joint, weight=0.0, lockWeights=False)
        differences = compare_package(cmds, snapshot, ["skinClusters"])
        self.assertTrue(any(item["kind"] == "skin_influences_changed" for item in differences), differences)

    def test_scene_snapshot_uses_uuid_for_duplicate_short_names_after_rename(self):
        first_root = cmds.group(empty=True, name="SnapshotA_GRP", parent=self.controls)
        second_root = cmds.group(empty=True, name="SnapshotB_GRP", parent=self.controls)
        original = cmds.group(empty=True, name="L_duplicate_CTL", parent=first_root)
        cmds.group(empty=True, name="L_duplicate_CTL", parent=second_root)
        snapshot = capture_selection(cmds, [first_root], include_skin_weights=False)
        original_path = cmds.ls(original, long=True)[0]
        cmds.rename(original_path, "L_renamed_CTL")
        differences = compare_package(cmds, snapshot, ["controllers"])
        self.assertFalse(any(item["kind"] == "missing_or_ambiguous" for item in differences), differences)

    def test_uuid_lookups_resolve_namespaced_nodes_from_nonroot_namespace(self):
        cmds.namespace(add="uuidLookupNS")
        node = cmds.createNode("transform", name="uuidLookupNS:M_lookup_CTL", parent=self.controls)
        node_uuid = (cmds.ls(node, uuid=True) or [None])[0]
        cmds.namespace(setNamespace="uuidLookupNS")
        try:
            snapshot_node = _node_by_uuid(cmds, node_uuid)
            rebuild_node = _resolve_uuid(cmds, node_uuid)
            self.assertEqual((cmds.ls(snapshot_node, uuid=True) or [None])[0], node_uuid)
            self.assertEqual((cmds.ls(rebuild_node, uuid=True) or [None])[0], node_uuid)
        finally:
            cmds.namespace(setNamespace=":")

    def test_scene_snapshot_package_exports_skin_weight_xml(self):
        mesh = cmds.polyPlane(name="SnapshotMesh_GEO", subdivisionsX=1, subdivisionsY=1)[0]
        first_joint = cmds.createNode("joint", name="M_snapshotJointA_ENV")
        second_joint = cmds.createNode("joint", name="M_snapshotJointB_ENV")
        cmds.setAttr(second_joint + ".translateX", 1.0)
        skin = cmds.skinCluster(first_joint, second_joint, mesh, toSelectedBones=True,
                                name="M_snapshot_skinCluster")[0]
        cmds.skinPercent(skin, mesh + ".vtx[0]", transformValue=[(first_joint, 1.0), (second_joint, 0.0)],
                         normalize=True)
        snapshot = capture_selection(cmds, [mesh], include_skin_weights=True)
        self.assertEqual(snapshot["categories"]["skinClusters"][0]["name"], skin)
        import tempfile, zipfile
        with tempfile.TemporaryDirectory() as directory:
            path = save_package(cmds, snapshot, os.path.join(directory, "skin.mrtpkg"))
            loaded = load_package(path)
            self.assertTrue(loaded["categories"]["skinClusters"][0]["weightsFile"])
            with zipfile.ZipFile(path) as archive:
                self.assertIn(loaded["categories"]["skinClusters"][0]["weightsFile"], archive.namelist())
            self.assertFalse(compare_package(cmds, loaded, ["skinClusters"]))
            cmds.skinPercent(skin, mesh + ".vtx[0]", transformValue=[(first_joint, 0.0), (second_joint, 1.0)],
                             normalize=True)
            weight_differences = compare_package(cmds, loaded, ["skinClusters"])
            self.assertTrue(any(item["kind"] == "skin_weights_changed" for item in weight_differences),
                            weight_differences)
            restored = apply_package(cmds, loaded, ["skinClusters"])
            self.assertFalse(restored["verified"])
            self.assertEqual(restored["weightsImported"], [skin])
            self.assertIn("분류형 snapshot 비교", restored["verificationNote"])
            self.assertAlmostEqual(cmds.skinPercent(skin, mesh + ".vtx[0]", query=True, transform=first_joint), 1.0)
            self.assertFalse(compare_package(cmds, loaded, ["skinClusters"]))

    def test_scene_snapshot_rejects_env_and_skin_influence_restore(self):
        parent = cmds.group(empty=True, name="SnapshotEnvRoot_GRP", parent=self.root)
        env = cmds.createNode("joint", name="M_safe_ENV", parent=parent)
        snapshot = capture_selection(cmds, [parent], include_skin_weights=False)
        report = preview_apply(cmds, snapshot, ["joints"])
        self.assertFalse(report["canApply"])
        self.assertTrue(any("ENV" in item["reason"] for item in report["issues"]))

    def test_scene_snapshot_restores_unkeyed_controller_custom_attr_and_transform(self):
        control = cmds.group(empty=True, name="M_test_CTL", parent=self.controls)
        cmds.addAttr(control, longName="testSetting", attributeType="double", defaultValue=0.0, keyable=True)
        cmds.setAttr(control + ".translateX", 3.0)
        cmds.setAttr(control + ".testSetting", 2.5)
        snapshot = capture_selection(cmds, [control], include_skin_weights=False)
        cmds.setAttr(control + ".translateX", 9.0)
        cmds.setAttr(control + ".testSetting", 8.0)
        result = apply_package(cmds, snapshot, ["controllers"])
        self.assertTrue(result["verified"])
        self.assertAlmostEqual(cmds.getAttr(control + ".translateX"), 3.0)
        self.assertAlmostEqual(cmds.getAttr(control + ".testSetting"), 2.5)

    def test_scene_snapshot_preview_lists_keyed_and_connected_attributes_as_skipped(self):
        control = cmds.group(empty=True, name="M_preview_CTL", parent=self.controls)
        cmds.addAttr(control, longName="keyedSetting", attributeType="double", defaultValue=0.0, keyable=True)
        cmds.addAttr(control, longName="connectedSetting", attributeType="double", defaultValue=0.0, keyable=True)
        utility = cmds.createNode("multiplyDivide", name="M_preview_multiplyDivide")
        cmds.connectAttr(utility + ".outputX", control + ".connectedSetting")
        snapshot = capture_selection(cmds, [control], include_skin_weights=False)
        cmds.setKeyframe(control, attribute="keyedSetting", value=2.0)
        preview = preview_apply(cmds, snapshot, ["controllers"])
        skipped = {(item["attribute"], item["reason"]) for item in preview["skipped"]}
        self.assertTrue(preview["canApply"])
        self.assertIn(("keyedSetting", "속성에 애니메이션 키가 있습니다."), skipped)
        self.assertIn(("connectedSetting", "속성에 입력 연결이 있습니다."), skipped)
        self.assertTrue(any(item.get("transform") for item in preview["plan"]))

    def test_scene_snapshot_preflight_blocks_maya_reference_nodes(self):
        with tempfile.TemporaryDirectory() as directory:
            reference_file = os.path.join(directory, "referenced_control.ma")
            cmds.file(new=True, force=True)
            control = cmds.group(empty=True, name="M_reference_CTL")
            cmds.addAttr(control, longName="curl", attributeType="double", defaultValue=0.0, keyable=True)
            cmds.file(rename=reference_file)
            cmds.file(save=True, type="mayaAscii", force=True)

            cmds.file(new=True, force=True)
            cmds.file(reference_file, reference=True, namespace="snapshotRef", mergeNamespacesOnClash=False)
            referenced = cmds.ls("snapshotRef:M_reference_CTL", long=True, type="transform")
            self.assertEqual(len(referenced), 1)
            snapshot = capture_selection(cmds, referenced, include_skin_weights=False)
            preview = preview_apply(cmds, snapshot, ["controllers"])

        self.assertFalse(preview["canApply"])
        self.assertTrue(any("reference 소속" in item["reason"] for item in preview["issues"]))

    def test_scene_snapshot_rolls_back_prior_writes_when_a_later_write_fails(self):
        from unittest.mock import patch
        control = cmds.group(empty=True, name="M_rollback_CTL", parent=self.controls)
        cmds.addAttr(control, longName="testSetting", attributeType="double", defaultValue=0.0, keyable=True)
        cmds.setAttr(control + ".translateX", 3.0)
        cmds.setAttr(control + ".testSetting", 2.5)
        snapshot = capture_selection(cmds, [control], include_skin_weights=False)
        cmds.setAttr(control + ".translateX", 9.0)
        cmds.setAttr(control + ".testSetting", 8.0)
        original_set_attr = cmds.setAttr
        failed = {"value": False}

        def fail_once(plug, *args, **kwargs):
            if plug.endswith("|M_rollback_CTL.translate") and not failed["value"]:
                failed["value"] = True
                raise RuntimeError("injected setAttr failure")
            return original_set_attr(plug, *args, **kwargs)

        with patch.object(cmds, "setAttr", side_effect=fail_once):
            with self.assertRaisesRegex(RuntimeError, "변경 전 상태로 되돌렸습니다"):
                apply_package(cmds, snapshot, ["controllers"])
        self.assertAlmostEqual(cmds.getAttr(control + ".translateX"), 9.0)
        self.assertAlmostEqual(cmds.getAttr(control + ".testSetting"), 8.0)

    def test_scene_snapshot_rolls_back_skin_weights_when_import_reports_failure(self):
        from unittest.mock import patch
        import tempfile
        mesh = cmds.polyPlane(name="SnapshotRollbackMesh_GEO", subdivisionsX=1, subdivisionsY=1)[0]
        first_joint = cmds.createNode("joint", name="M_rollbackSkinA_ENV")
        second_joint = cmds.createNode("joint", name="M_rollbackSkinB_ENV")
        cmds.setAttr(second_joint + ".translateX", 1.0)
        skin = cmds.skinCluster(first_joint, second_joint, mesh, toSelectedBones=True,
                                name="M_rollback_skinCluster")[0]
        cmds.skinPercent(skin, mesh + ".vtx[0]", transformValue=[(first_joint, 1.0), (second_joint, 0.0)],
                         normalize=True)
        snapshot = capture_selection(cmds, [mesh], include_skin_weights=True)
        with tempfile.TemporaryDirectory() as directory:
            loaded = load_package(save_package(cmds, snapshot, os.path.join(directory, "rollback.mrtpkg")))
            cmds.skinPercent(skin, mesh + ".vtx[0]", transformValue=[(first_joint, 0.0), (second_joint, 1.0)],
                             normalize=True)
            original_weights = cmds.deformerWeights
            failed = {"value": False}

            def import_then_fail_once(*args, **kwargs):
                result = original_weights(*args, **kwargs)
                if kwargs.get("im") and not failed["value"]:
                    failed["value"] = True
                    raise RuntimeError("injected weight import failure")
                return result

            with patch.object(cmds, "deformerWeights", side_effect=import_then_fail_once):
                with self.assertRaisesRegex(RuntimeError, "변경 전 상태로 되돌렸습니다"):
                    apply_package(cmds, loaded, ["skinClusters"])
            self.assertAlmostEqual(cmds.skinPercent(skin, mesh + ".vtx[0]", query=True, transform=first_joint), 0.0)

    @staticmethod
    def _matrix_equal(a, b, tolerance=1e-6):
        return max(abs(float(x) - float(y)) for x, y in zip(a, b)) <= tolerance

    def test_structure_migration_preview_reports_keys_connections_and_preserves_scene(self):
        destination = cmds.group(empty=True, name="M_structureDestination_GRP", parent=self.root)
        source = cmds.group(empty=True, name="M_structureSource_GRP", parent=self.controls)
        child = cmds.group(empty=True, name="M_structureChild_GRP", parent=source)
        utility = cmds.createNode("multiplyDivide", name="M_structureProbe_MDV")
        cmds.connectAttr(utility + ".outputX", child + ".translateZ")
        cmds.setKeyframe(child, attribute="translateX", time=1, value=2.0)
        cmds.xform(source, worldSpace=True, translation=(4.0, 2.0, -1.0))
        source_path = cmds.ls(source, long=True)[0]
        child_path = cmds.ls(child, long=True)[0]
        destination_path = cmds.ls(destination, long=True)[0]
        before_dag = cmds.ls(dag=True, long=True) or []
        before_matrix = cmds.xform(source_path, query=True, worldSpace=True, matrix=True)

        report = preview_dag_reparent(
            cmds, [source_path, child_path], destination_path)

        operation = report["operations"][0]
        self.assertFalse(report["sceneChanged"])
        self.assertFalse(report["automaticallyApplicable"])
        self.assertEqual(report["effectiveRootCount"], 1)
        self.assertEqual(operation["source"], source_path)
        self.assertEqual(operation["destination"], destination_path)
        self.assertEqual(operation["riskLevel"], "review")
        self.assertIn(child_path + ".translateX", operation["keyedPlugs"])
        self.assertTrue(any("translateZ" in plug for pair in operation["connections"] for plug in pair))
        self.assertEqual(operation["worldMatrixBefore"], before_matrix)
        self.assertEqual(operation["worldMatrixExpectedAfterParentAbsolute"], before_matrix)
        self.assertEqual(cmds.ls(dag=True, long=True) or [], before_dag)
        self.assertEqual(cmds.listRelatives(source_path, parent=True, fullPath=True)[0],
                         cmds.ls(self.controls, long=True)[0])

    def test_structure_migration_preview_flags_animated_destination_context(self):
        source = cmds.group(empty=True, name="M_contextSource_GRP", parent=self.controls)
        target_parent = cmds.group(empty=True, name="M_animatedTargetParent_GRP", parent=self.root)
        destination = cmds.group(empty=True, name="M_contextDestination_GRP", parent=target_parent)
        cmds.setKeyframe(target_parent, attribute="translateX", time=1, value=0.0)
        cmds.setKeyframe(target_parent, attribute="translateX", time=10, value=5.0)

        report = preview_dag_reparent(cmds, [source], destination)
        operation = report["operations"][0]

        self.assertEqual(operation["riskLevel"], "review")
        self.assertTrue(any(item["node"] == cmds.ls(target_parent, long=True)[0]
                            and item["keyedPlugs"]
                            for item in operation["destinationContext"]))
        self.assertFalse(report["sceneChanged"])

    def test_structure_migration_preview_blocks_skin_influence_and_target_cycle(self):
        mesh = cmds.polyCube(name="M_structureSkinMesh_GEO")[0]
        source = cmds.group(empty=True, name="M_structureSkinSource_GRP", parent=self.controls)
        joint = cmds.createNode("joint", name="L_structureSkin_ENV", parent=source)
        skin = cmds.skinCluster(joint, mesh, toSelectedBones=True, name="M_structureProbe_SkinCluster")[0]
        destination = cmds.group(empty=True, name="M_structureSkinDestination_GRP", parent=self.root)

        report = preview_dag_reparent(cmds, [source], destination)
        operation = report["operations"][0]
        self.assertEqual(operation["riskLevel"], "blocked")
        self.assertTrue(any(item["skinCluster"] == skin for item in operation["skinInfluences"]))
        with self.assertRaisesRegex(ValueError, "inside a selected source subtree"):
            preview_dag_reparent(cmds, [source], joint)

    def test_rig_structure_audit_is_read_only_and_suggests_alias_rename(self):
        cmds.file(new=True, force=True)
        root = cmds.group(empty=True, name="AUDIT_RIG_GRP")
        legacy = cmds.group(empty=True, name="base_ctl_grp", parent=root)
        before = cmds.ls(dag=True, long=True) or []
        report = audit_rig_structure(cmds, root)
        after = cmds.ls(dag=True, long=True) or []
        self.assertFalse(report["sceneChanged"])
        self.assertEqual(before, after)
        rename = [item for item in report["proposals"]
                  if item["action"] == "rename" and item["node"] == cmds.ls(legacy, long=True)[0]]
        self.assertEqual(len(rename), 1, report)
        self.assertEqual(rename[0]["target"], "CONTROLS_GRP")

    def test_generic_import_wrapper_only_suggests_root_rename_without_editing_existing_nodes(self):
        cmds.file(new=True, force=True)
        wrapper = cmds.group(empty=True, name="group")
        skeleton = cmds.group(empty=True, name="pasted__skeleton", parent=wrapper)
        root_joint = cmds.createNode("joint", name="pasted__root", parent=skeleton)
        joint_uuid = (cmds.ls(root_joint, uuid=True) or [None])[0]
        matrix_before = cmds.xform(root_joint, query=True, worldSpace=True, matrix=True)
        nodes_before = cmds.ls(dag=True, long=True) or []

        report = audit_rig_structure(cmds, wrapper)
        self.assertTrue(report["structureProposalEligible"])
        self.assertEqual(len(report["proposals"]), 1, report["proposals"])
        proposal = report["proposals"][0]
        self.assertEqual(proposal["action"], "rename_root")
        self.assertEqual(proposal["target"], "CHARACTER_RIG_GRP")
        self.assertFalse(proposal["executable"])
        self.assertFalse(any(item["action"] == "create" for item in report["proposals"]))
        self.assertEqual(nodes_before, cmds.ls(dag=True, long=True) or [])

        with self.assertRaisesRegex(RuntimeError, "읽기 전용"):
            apply_rig_structure_proposals(cmds, wrapper, [proposal["id"]])
        self.assertEqual(nodes_before, cmds.ls(dag=True, long=True) or [])
        self.assertEqual(cmds.ls(joint_uuid, long=True)[0], cmds.ls(root_joint, long=True)[0])
        self.assertTrue(self._matrix_equal(
            matrix_before, cmds.xform(root_joint, query=True, worldSpace=True, matrix=True)))

    def test_rig_structure_audit_blocks_proposals_for_modeling_group(self):
        cmds.file(new=True, force=True)
        root = cmds.group(empty=True, name="working")
        mesh, _ = cmds.polyCube(name="workingMesh_GEO")
        cmds.parent(mesh, root)
        before = cmds.ls(dag=True, long=True) or []

        report = audit_rig_structure(cmds, root)

        self.assertFalse(report["sceneChanged"])
        self.assertFalse(report["structureProposalEligible"])
        self.assertEqual(report["proposals"], [])
        self.assertTrue(any(item["category"] == "non_rig_root" for item in report["issues"]))
        self.assertEqual(before, cmds.ls(dag=True, long=True) or [])
        with self.assertRaises(RuntimeError):
            apply_rig_structure_proposals(cmds, root, ["create:working:CONTROLS_GRP"])
        self.assertEqual(before, cmds.ls(dag=True, long=True) or [])

    def test_rig_structure_name_heuristic_does_not_match_unrelated_substring(self):
        cmds.file(new=True, force=True)
        root = cmds.group(empty=True, name="upright")
        mesh, _ = cmds.polyCube(name="uprightMesh_GEO")
        cmds.parent(mesh, root)

        report = audit_rig_structure(cmds, root)

        self.assertFalse(report["structureProposalEligible"])
        self.assertEqual(report["proposals"], [])
        self.assertTrue(any(item["category"] == "non_rig_root" for item in report["issues"]))

    def test_geometry_only_container_is_not_treated_as_rig_root(self):
        cmds.file(new=True, force=True)
        root = cmds.group(empty=True, name="assetRoot_GRP")
        geometry = cmds.group(empty=True, name="geometry_GRP", parent=root)
        mesh, _ = cmds.polyCube(name="asset_GEO")
        cmds.parent(mesh, geometry)

        report = audit_rig_structure(cmds, root)

        self.assertFalse(report["structureProposalEligible"])
        self.assertEqual(report["proposals"], [])

    def test_rig_structure_audit_reports_world_root_module_without_reparent_proposal(self):
        loose = cmds.group(empty=True, name="L_leg_placement")
        offset = cmds.group(empty=True, name="L_leg_offset", parent=loose)
        cmds.createNode("joint", name="L_hip_IK_JNT", parent=offset)
        before = cmds.ls(dag=True, long=True) or []

        report = audit_rig_structure(cmds, self.root)

        after = cmds.ls(dag=True, long=True) or []
        self.assertFalse(report["sceneChanged"])
        self.assertEqual(before, after)
        matches = [item for item in report["issues"]
                   if item["category"] == "external_rig_branch" and item["node"] == "|L_leg_placement"]
        self.assertEqual(len(matches), 1, report["issues"])
        self.assertEqual(matches[0]["candidateCount"], 3)
        self.assertFalse(any(item.get("action") == "parent" and item.get("node") == loose
                             for item in report["proposals"]))

    def test_rig_structure_apply_is_disabled_even_for_individually_selected_proposal(self):
        cmds.file(new=True, force=True)
        root = cmds.group(empty=True, name="AUDIT_RIG_GRP")
        legacy = cmds.group(empty=True, name="base_ctl_grp", parent=root)
        report = audit_rig_structure(cmds, root)
        rename = next(item for item in report["proposals"] if item["action"] == "rename")
        before = cmds.ls(dag=True, long=True) or []
        with self.assertRaisesRegex(RuntimeError, "기존 노드 rename/reparent"):
            apply_rig_structure_proposals(cmds, root, [rename["id"]])
        self.assertEqual(before, cmds.ls(dag=True, long=True) or [])
        self.assertTrue(cmds.objExists(legacy))
        self.assertFalse(cmds.objExists("|AUDIT_RIG_GRP|CONTROLS_GRP"))
        self.assertFalse(cmds.objExists("|AUDIT_RIG_GRP|ENVELOPE_GRP"))

    def test_rig_structure_audit_checks_nested_names_and_group_contents(self):
        legacy_group = cmds.group(empty=True, name="L_leg_controls_grp", parent=self.controls)
        cmds.createNode("joint", name="L_legDriver_JNT", parent=legacy_group)
        cmds.createNode("mesh", name="L_displayShape", parent=legacy_group)

        report = audit_rig_structure(cmds, self.root)
        naming_nodes = {item["node"] for item in report["issues"]
                        if item["category"] == "naming"}
        content_nodes = {item["node"] for item in report["issues"]
                         if item["category"] == "contents"}
        self.assertIn(cmds.ls(legacy_group, long=True)[0], naming_nodes)
        naming_records = [item for item in report["issues"]
                          if item["category"] == "naming" and item["node"] == cmds.ls(legacy_group, long=True)[0]]
        self.assertTrue(naming_records and naming_records[0].get("suggestedLeafName"))
        self.assertIn(cmds.ls(self.controls, long=True)[0], content_nodes)
        self.assertIn(cmds.ls(self.systems, long=True)[0], content_nodes)

    def test_rig_structure_audit_reports_nested_backup_and_default_groups_read_only(self):
        envelope = cmds.group(empty=True, name="ENVELOPE_GRP", parent=self.root)
        cmds.group(empty=True, name="environment", parent=envelope)
        backup = cmds.group(empty=True, name="environment_bkup", parent=envelope)
        leg_joint = cmds.createNode("joint", name="L_ball_IK", parent=self.controls)
        default_group = cmds.group(empty=True, name="group2", parent=leg_joint)
        nested_default = cmds.group(empty=True, name="group3", parent=default_group)

        report = audit_rig_structure(cmds, self.root)
        backup_path = cmds.ls(backup, long=True)[0]
        default_path = cmds.ls(default_group, long=True)[0]
        nested_default_path = cmds.ls(nested_default, long=True)[0]
        backup_issues = [item for item in report["issues"]
                         if item.get("category") == "nested_backup_branch"]
        generic_issues = [item for item in report["issues"]
                          if item.get("category") == "generic_dag_name"]

        self.assertIn(backup_path, {item["node"] for item in backup_issues})
        self.assertTrue({default_path, nested_default_path}.issubset(
            {item["node"] for item in generic_issues}))
        self.assertFalse(any(item.get("node") in {backup_path, default_path, nested_default_path}
                             for item in report["proposals"]))
        self.assertFalse(report["sceneChanged"])

    def test_rig_structure_audit_warns_on_control_placement_under_joint_read_only(self):
        joint = cmds.createNode("joint", name="L_ball_IK", parent=self.skeleton)
        placement = cmds.group(empty=True, name="L_ball_IK_ctl_placement", parent=joint)
        offset = cmds.group(empty=True, name="L_ball_IK_ctl_offset", parent=placement)
        cmds.group(empty=True, name="L_ball_IK_CTL", parent=offset)
        placement_path = cmds.ls(placement, long=True)[0]
        joint_path = cmds.ls(joint, long=True)[0]
        before = cmds.ls(dag=True, long=True) or []

        report = audit_rig_structure(cmds, self.root)

        after = cmds.ls(dag=True, long=True) or []
        issues = [item for item in report["issues"]
                  if item.get("category") == "control_space_under_joint"
                  and item.get("node") == placement_path]
        self.assertEqual(len(issues), 1, report["issues"])
        self.assertEqual(issues[0]["jointAncestor"], joint_path)
        self.assertFalse(any(item.get("action") == "parent" and item.get("node") == placement_path
                             for item in report["proposals"]))
        self.assertEqual(before, after)
        self.assertFalse(report["sceneChanged"])

    def test_rig_structure_audit_treats_module_ik_handles_under_controls_as_info(self):
        start = cmds.joint(name="L_audit_start_JNT", position=(0, 0, 0))
        end = cmds.joint(name="L_audit_end_JNT", position=(0, 3, 0))
        cmds.parent(start, self.controls)
        cmds.select(start, end, replace=True)
        handle, _ = cmds.ikHandle(startJoint=start, endEffector=end,
                                  solver="ikRPsolver", name="L_audit_IKH")
        cmds.parent(handle, self.controls)

        report = audit_rig_structure(cmds, self.root)
        messages = [item for item in report["issues"]
                    if item["category"] == "contents" and item["node"] == cmds.ls(self.controls, long=True)[0]]
        handle_issue = next(item for item in messages if "IK Handle" in item["message"])
        self.assertEqual(handle_issue["severity"], "INFO", report)
        self.assertFalse(report["sceneChanged"])

    def test_rig_structure_audit_only_warns_when_controls_contain_skin_influence(self):
        joint = cmds.joint(name="L_controlEnv_ENV")
        cmds.parent(joint, self.controls)
        mesh = cmds.polyCube(name="L_controlEnv_GEO")[0]
        cmds.skinCluster(joint, mesh, toSelectedBones=True, name="L_controlEnv_skinCluster")
        before = cmds.ls(dag=True, long=True) or []

        report = audit_rig_structure(cmds, self.root)

        after = cmds.ls(dag=True, long=True) or []
        controls_path = cmds.ls(self.controls, long=True)[0]
        content_issues = [item for item in report["issues"]
                          if item.get("category") == "contents" and item.get("node") == controls_path]
        skin_issue = next(item for item in content_issues
                          if "skinCluster influence" in item["message"])
        self.assertEqual(skin_issue["severity"], "WARNING", report)
        self.assertEqual(before, after)
        self.assertFalse(report["sceneChanged"])

    def test_rig_structure_audit_matches_read_only_legacy_hierarchy_inventory(self):
        envelope = cmds.group(empty=True, name="ENVELOPE_GRP", parent=self.root)
        geometry = cmds.group(empty=True, name="GEOMETRY_GRP", parent=self.root)
        cmds.group(empty=True, name="SETUP_GRP", parent=self.root)
        skeleton_branch = cmds.group(empty=True, name="skeleton", parent=self.skeleton)
        root_driver = cmds.createNode("joint", name="root_drv_jnt", parent=skeleton_branch)
        cmds.createNode("joint", name="M_pelvis_drv_jnt", parent=root_driver)
        environment = cmds.group(empty=True, name="environment", parent=envelope)
        backup = cmds.group(empty=True, name="environment_bkup", parent=envelope)
        cmds.createNode("joint", name="L_hip_env", parent=environment)
        cmds.createNode("joint", name="L_hip_env", parent=backup)

        leg_group = cmds.group(empty=True, name="L_Leg_ctl_grp", parent=self.controls)
        fk_group = cmds.group(empty=True, name="L_Leg_FK_grp", parent=leg_group)
        fk_root = cmds.createNode("joint", name="L_hip_FK_jnt", parent=fk_group)
        placement = cmds.group(empty=True, name="L_hip_FK_placement", parent=fk_group)
        offset = cmds.group(empty=True, name="L_hip_FK_offset", parent=placement)
        cmds.group(empty=True, name="L_hip_FK_ctl", parent=offset)
        cmds.createNode("mesh", name="L_arm_FK_MeshShape", parent=geometry)

        start = cmds.joint(name="L_audit_start_JNT", position=(0, 0, 0))
        end = cmds.joint(name="L_audit_end_JNT", position=(0, 2, 0))
        cmds.select(start, end, replace=True)
        handle, _ = cmds.ikHandle(startJoint=start, endEffector=end,
                                  solver="ikRPsolver", name="L_audit_IKH")
        cmds.parent(handle, self.controls)

        before = cmds.ls(dag=True, long=True) or []
        report = audit_rig_structure(cmds, self.root)
        after = cmds.ls(dag=True, long=True) or []
        controls_path = cmds.ls(self.controls, long=True)[0]
        systems_path = cmds.ls(self.systems, long=True)[0]
        backup_path = cmds.ls(backup, long=True)[0]
        issue_pairs = {(item.get("category"), item.get("node")) for item in report["issues"]}

        self.assertFalse(report["sceneChanged"])
        self.assertEqual(before, after)
        self.assertIn(("nested_backup_branch", backup_path), issue_pairs)
        self.assertIn(("contents", controls_path), issue_pairs)
        self.assertIn(("contents", systems_path), issue_pairs)
        control_joint_issue = next(item for item in report["issues"]
                                   if item.get("category") == "contents"
                                   and item.get("node") == controls_path
                                   and item.get("inventory", {}).get("jointCount"))
        self.assertEqual(control_joint_issue["severity"], "INFO", report)
        systems_issue = next(item for item in report["issues"]
                             if item.get("category") == "contents"
                             and item.get("node") == systems_path
                             and "시스템 그룹 아래 IK handle" in item.get("message", ""))
        self.assertEqual(systems_issue["severity"], "INFO", report)
        self.assertTrue(any(item.get("category") == "naming"
                            and item.get("node", "").endswith("L_Leg_ctl_grp")
                            for item in report["issues"]))
        self.assertFalse(any(item.get("node") in {backup_path, controls_path, systems_path}
                             and item.get("action") in {"rename", "parent", "create"}
                             for item in report["proposals"]))

    def test_control_groups_channels_and_source_preservation(self):
        joint = cmds.joint(name="L_elbow_FK_JNT", position=(1, 2, 3))
        before = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
        result = build_control(cmds, joint, size=0.5)
        self.assertEqual(cmds.listRelatives(result["control"], parent=True)[0], result["offset"])
        self.assertTrue(cmds.listRelatives(result["offset"], parent=True)[0].endswith("_PLACEMENT_GRP"))
        self.assertEqual(cmds.getAttr(result["control"] + ".translate")[0], (0.0, 0.0, 0.0))
        self.assertEqual(cmds.getAttr(result["control"] + ".rotate")[0], (0.0, 0.0, 0.0))
        self.assertTrue(self._matrix_equal(before, cmds.xform(joint, query=True, worldSpace=True, matrix=True)))

    def test_control_builder_uses_standard_name_from_maya_renamed_legacy_joint(self):
        joint = cmds.createNode("joint", name="L_wrist_drv_jnt1")
        before = cmds.xform(joint, query=True, worldSpace=True, matrix=True)

        result = build_control(cmds, joint, size=0.4)

        self.assertEqual(result["control"], "L_wrist_CTL")
        self.assertEqual(result["placement"], "L_wrist_PLACEMENT_GRP")
        self.assertTrue(self._matrix_equal(before,
                                           cmds.xform(joint, query=True, worldSpace=True, matrix=True)))

    def test_duplicate_control_fails_without_renaming(self):
        joint = cmds.joint(name="L_duplicate_FK_JNT")
        first = build_control(cmds, joint)
        with self.assertRaises(RuntimeError):
            build_control(cmds, joint)
        self.assertTrue(cmds.objExists(first["control"]))

    def test_control_batch_preflights_alias_collisions_before_creation(self):
        cmds.select(clear=True)
        first_parent = cmds.group(empty=True, name="legacyA_GRP")
        first = cmds.createNode("joint", name="L_sholder_JNT", parent=first_parent)
        second_parent = cmds.group(empty=True, name="legacyB_GRP")
        second = cmds.createNode("joint", name="L_shoulder_JNT", parent=second_parent)
        cmds.select((first, second), replace=True)
        with self.assertRaises(RuntimeError):
            build_from_selection(cmds)
        self.assertFalse(cmds.objExists("L_shoulder_CTL"))
        self.assertTrue(cmds.objExists(first))
        self.assertTrue(cmds.objExists(second))

    def test_skin_cluster_and_env_joint_remain_intact(self):
        joint = cmds.joint(name="L_skinTest_ENV")
        mesh = cmds.polyCube(name="test_GEO")[0]
        skin = cmds.skinCluster(joint, mesh, toSelectedBones=True, name="test_skinCluster")[0]
        influence_before = cmds.skinCluster(skin, query=True, influence=True)
        matrix_before = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
        # Control creation is additive; it does not touch the influence or weights.
        build_control(cmds, joint, base_name="L_skinTest_CTL")
        self.assertTrue(cmds.objExists(skin))
        self.assertEqual(cmds.skinCluster(skin, query=True, influence=True), influence_before)
        self.assertTrue(self._matrix_equal(matrix_before, cmds.xform(joint, query=True, worldSpace=True, matrix=True)))

    def test_selected_joint_chain_orders_selection_by_dag_hierarchy(self):
        cmds.select(clear=True)
        root = cmds.joint(name="L_chainRoot_DRV_JNT", position=(0, 0, 0))
        middle = cmds.joint(name="L_chainMiddle_DRV_JNT", position=(0, 2, 0))
        end = cmds.joint(name="L_chainEnd_DRV_JNT", position=(0, 4, 0))
        cmds.select((end, root, middle), replace=True)
        ordered = selected_joint_chain(cmds)
        self.assertEqual(ordered, [cmds.ls(root, long=True)[0],
                                   cmds.ls(middle, long=True)[0],
                                   cmds.ls(end, long=True)[0]])

    def test_selected_joint_chain_expands_single_unbranched_root(self):
        cmds.select(clear=True)
        root = cmds.createNode("joint", name="L_finger_thumb_0_drv_jnt")
        middle = cmds.createNode("joint", name="L_finger_thumb_1_drv_jnt", parent=root)
        end = cmds.createNode("joint", name="L_finger_thumb_2_drv_jnt", parent=middle)
        cmds.select(root, replace=True)

        ordered = selected_joint_chain(cmds)

        self.assertEqual(ordered, [cmds.ls(node, long=True)[0] for node in (root, middle, end)])

    def test_selected_joint_chain_rejects_single_root_that_branches(self):
        cmds.select(clear=True)
        root = cmds.createNode("joint", name="L_wrist_driver")
        cmds.createNode("joint", name="L_index_root", parent=root)
        cmds.createNode("joint", name="L_thumb_root", parent=root)
        cmds.select(root, replace=True)

        with self.assertRaisesRegex(ValueError, "분기됩니다"):
            selected_joint_chain(cmds)

    def test_selected_joint_chain_rejects_branch_and_disjoint_roots(self):
        cmds.select(clear=True)
        root = cmds.joint(name="M_chainRoot_JNT", position=(0, 0, 0))
        cmds.select(clear=True)
        cmds.select(root, replace=True)
        left = cmds.joint(name="M_chainLeft_JNT", position=(-1, 1, 0))
        cmds.select(clear=True)
        cmds.select(root, replace=True)
        right = cmds.joint(name="M_chainRight_JNT", position=(1, 1, 0))
        cmds.select((root, left, right), replace=True)
        with self.assertRaisesRegex(ValueError, "분기된 체인"):
            selected_joint_chain(cmds)

        cmds.select(clear=True)
        first = cmds.joint(name="L_disjointA_JNT", position=(0, 0, 0))
        cmds.select(clear=True)
        second = cmds.joint(name="L_disjointB_JNT", position=(0, 1, 0))
        cmds.select((first, second), replace=True)
        with self.assertRaisesRegex(ValueError, "시작점이 여러 개"):
            selected_joint_chain(cmds)

    def test_selected_group_collects_only_joint_descendants_in_branches(self):
        cmds.select(clear=True)
        root_group = cmds.group(empty=True, name="environment")
        branch_a = cmds.group(empty=True, name="mouth_grp", parent=root_group)
        cmds.select(clear=True)
        root = cmds.createNode("joint", name="root_ENV", parent=root_group)
        left = cmds.createNode("joint", name="L_arm_ENV", parent=root)
        finger = cmds.createNode("joint", name="L_finger_ENV", parent=left)
        face = cmds.createNode("joint", name="M_jaw_ENV", parent=branch_a)
        for node, position in ((root, (0, 0, 0)), (left, (1, 2, 0)),
                               (finger, (2, 2, 0)), (face, (0, 3, 0))):
            cmds.xform(node, worldSpace=True, translation=position)
        constraint = cmds.orientConstraint(root, face, name="M_jaw_ENV_orientConstraint")[0]
        cmds.select(root_group, replace=True)
        joints = selected_joint_hierarchy(cmds)
        expected = {cmds.ls(node, long=True)[0] for node in (root, left, finger, face)}
        self.assertEqual(set(joints), expected)
        self.assertNotIn(constraint, joints)
        self.assertNotIn(cmds.ls(root_group, long=True)[0], joints)
        cmds.select((root_group, constraint), replace=True)
        mixed_selection_joints = selected_joint_hierarchy(cmds)
        self.assertEqual(set(mixed_selection_joints), expected)

    def test_performance_benchmark_refuses_modified_batch_scene_without_reset(self):
        before = cmds.ls(long=True) or []
        with self.assertRaisesRegex(RuntimeError, "수정된 batch scene"):
            run_benchmarks(counts=(1,), repeats=1)
        self.assertEqual(cmds.ls(long=True) or [], before)

    def test_spine_ends_at_chest_and_uses_verified_twist_enums(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=(0.1 * i * i, i * 2.0, 0.2 * i))
                  for i, name in enumerate(("M_pelvis_JNT", "M_spine01_JNT", "M_spine02_JNT",
                                            "M_spine03_JNT", "M_chest_JNT"))]
        source = [cmds.xform(joint, query=True, worldSpace=True, matrix=True) for joint in guides]
        result = build_spine(cmds, guides, controls_parent=self.controls,
                             skeleton_parent=self.skeleton, systems_parent=self.systems, control_size=0.3)
        self.assertEqual(cmds.ikHandle(result["ikHandle"], query=True, solver=True), "ikSplineSolver")
        self.assertEqual(result["splineJoints"][-1], "M_chest_SPL_JNT")
        handle_path = cmds.ls(result["ikHandle"], long=True)[0]
        spine_data = analyze_existing_rig(cmds)["ik_handle_details"][handle_path]
        self.assertEqual(spine_data["endJoints"], cmds.ls(result["splineJoints"][-1], long=True))
        self.assertFalse(any("upChest" in node for node in result["splineJoints"]))
        self.assertEqual(cmds.getAttr(result["ikHandle"] + ".dForwardAxis"), 2)
        self.assertEqual(cmds.getAttr(result["ikHandle"] + ".dWorldUpAxis"), 8)
        self.assertEqual(cmds.getAttr(result["ikHandle"] + ".dWorldUpType"), 4)
        self.assertTrue(all(self._matrix_equal(matrix, cmds.xform(joint, query=True, worldSpace=True, matrix=True))
                            for matrix, joint in zip(source, guides)))
        cmds.setAttr(result["controls"]["mid"] + ".translateX", 1.0)
        self.assertFalse(cmds.cycleCheck(all=True))

    def test_spine_build_accepts_observed_legacy_joint_lengths_and_names(self):
        parent = cmds.createNode("joint", name="pasted__root")
        guides = []
        for name in ("pasted__M_pelvis_jnt", "pasted__M_spine1_jnt", "pasted__M_spine2_jnt",
                     "pasted__M_spine3_jnt", "pasted__M_chest_jnt"):
            joint = cmds.createNode("joint", name=name, parent=parent)
            guides.append(joint)
            parent = joint
        translations = (
            (0.0, 10.3, -0.17912505),
            (0.0, 1.67368781, 0.0),
            (0.0, 0.29087995, 0.0),
            (0.0, 0.28357315, 0.0),
            (0.0, 0.49949131, 0.0),
        )
        orientations = (
            (-4.31212637, 0.0, -0.00001969),
            (4.31212637, -0.00002025, -0.00002227),
            (0.0, 0.0, 0.00000209),
            (0.0, -0.00000148, 0.00001597),
            (0.0, -0.00000173, 0.00004142),
        )
        for joint, translation, orientation in zip(guides, translations, orientations):
            cmds.setAttr(joint + ".translate", *translation, type="double3")
            cmds.setAttr(joint + ".jointOrient", *orientation, type="double3")
        chest_target = cmds.group(empty=True, name="M_observedChestTarget_GRP")
        cmds.setAttr(chest_target + ".rotateZ", 5.0)
        chest_constraint = cmds.orientConstraint(chest_target, guides[-1],
                                                 maintainOffset=False)[0]
        source_before = [cmds.xform(joint, query=True, worldSpace=True, matrix=True)
                         for joint in guides]
        result = build_spine(cmds, guides, controls_parent=self.controls,
                             skeleton_parent=self.skeleton, systems_parent=self.systems,
                             control_size=0.3)
        self.assertEqual([node.rsplit("|", 1)[-1] for node in result["splineJoints"]],
                         ["M_pelvis_SPL_JNT", "M_spine01_SPL_JNT", "M_spine02_SPL_JNT",
                          "M_spine03_SPL_JNT", "M_chest_SPL_JNT"])
        self.assertEqual(cmds.ikHandle(result["ikHandle"], query=True, solver=True), "ikSplineSolver")
        self.assertTrue(cmds.objExists(chest_constraint))
        for source, matrix in zip(guides, source_before):
            self.assertTrue(self._matrix_equal(matrix, cmds.xform(source, query=True,
                                                                    worldSpace=True, matrix=True)))

    def test_upchest_driver_and_control_follow_chest_result_independently(self):
        cmds.select(clear=True)
        chest_result = cmds.joint(name="M_chest_SPL_JNT", position=(0, 5, 0))
        cmds.select(clear=True)
        guide_parent = cmds.joint(name="M_chest_JNT", position=(0, 5, 0))
        upchest_guide = cmds.joint(name="M_upChest_JNT", position=(0, 6, 0))
        result = build_upchest_fk(cmds, chest_result, upchest_guide,
                                  self.controls, self.skeleton, self.systems, control_size=0.25)
        driver_before = cmds.xform(result["driverJoint"], query=True, worldSpace=True, translation=True)
        control_before = cmds.xform(result["control"], query=True, worldSpace=True, translation=True)
        cmds.setAttr(chest_result + ".translateX", 2.0)
        driver_after = cmds.xform(result["driverJoint"], query=True, worldSpace=True, translation=True)
        control_after = cmds.xform(result["control"], query=True, worldSpace=True, translation=True)
        self.assertAlmostEqual(driver_after[0] - driver_before[0], 2.0, places=5)
        self.assertAlmostEqual(control_after[0] - control_before[0], 2.0, places=5)
        self.assertFalse(cmds.cycleCheck(all=True))
        preview = preview_rebuild(cmds, result["metadata"])
        self.assertTrue(preview["canRebuild"], preview["issues"])
        self.assertTrue(rebuild_module(cmds, result["metadata"], dry_run=False)["verified"])

    def test_arm_rp_solver_three_chains_and_no_guide_edits(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (3, 2, 0)), ("L_wrist_JNT", (6, 0, 1)))]
        source = [cmds.xform(joint, query=True, worldSpace=True, matrix=True) for joint in guides]
        result = build_arm(cmds, guides, self.controls, self.skeleton, self.systems, control_size=0.4)
        self.assertEqual(cmds.ikHandle(result["ikHandle"], query=True, solver=True), "ikRPsolver")
        handle_path = cmds.ls(result["ikHandle"], long=True)[0]
        arm_data = analyze_existing_rig(cmds)["ik_handle_details"][handle_path]
        self.assertEqual(arm_data["endJoints"], cmds.ls(result["ikJoints"][-1], long=True))
        self.assertEqual(len(result["fkJoints"]), 3)
        self.assertEqual(len(result["ikJoints"]), 3)
        self.assertEqual(len(result["driverJoints"]), 3)
        self.assertTrue(all(self._matrix_equal(matrix, cmds.xform(joint, query=True, worldSpace=True, matrix=True))
                            for matrix, joint in zip(source, guides)))
        self.assertFalse(cmds.cycleCheck(all=True))

    def test_arm_ik_and_pv_spaces_switch_independently_without_popping(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (0, 3, 0)),
            ("L_wrist_JNT", (0, 6, 0)))]
        cmds.setAttr(guides[1] + ".jointOrientZ", -20.0)
        root_target = cmds.group(empty=True, name="M_root_CTL")
        upchest = cmds.joint(name="M_upChest_DRV_JNT", position=(0, 5, 0))
        spaces = {"world": self.controls, "root": root_target, "upChest": upchest}
        result = build_arm(cmds, guides, self.controls, self.skeleton, self.systems,
                           start_attachment=upchest, space_targets=spaces, control_size=0.4)
        self.assertEqual((cmds.attributeQuery("space", node="L_arm_IK_CTL", listEnum=True) or [""])[0],
                         "World:Root:UpChest")
        ik_world = cmds.xform(result["ikControl"], query=True, worldSpace=True, matrix=True)
        ik_placement = "L_arm_IK_PLACEMENT_GRP"
        cmds.setAttr(root_target + ".translateX", 4.0)
        switch_space(cmds, "L_arm_IK_SPACE_GRP", ik_placement, "space", 1,
                     attribute_host="L_arm_IK_CTL")
        self.assertTrue(self._matrix_equal(ik_world,
                                           cmds.xform(result["ikControl"], query=True, worldSpace=True, matrix=True),
                                           tolerance=1e-4))
        switch_space(cmds, "L_arm_IK_SPACE_GRP", ik_placement, "space", 2,
                     attribute_host="L_arm_IK_CTL")
        self.assertTrue(self._matrix_equal(ik_world,
                                           cmds.xform(result["ikControl"], query=True, worldSpace=True, matrix=True),
                                           tolerance=1e-4))
        pv_world = cmds.xform(result["poleVectorControl"], query=True, worldSpace=True, matrix=True)
        switch_space(cmds, "L_elbow_PV_SPACE_GRP", "L_elbow_PV_PLACEMENT_GRP", "space", 2,
                     attribute_host="L_elbow_PV_CTL")
        self.assertTrue(self._matrix_equal(pv_world,
                                           cmds.xform(result["poleVectorControl"], query=True, worldSpace=True, matrix=True),
                                           tolerance=1e-4))
        self.assertFalse(cmds.cycleCheck(all=True))
        rebuild_preview = preview_rebuild(cmds, result["metadata"])
        self.assertTrue(rebuild_preview["canRebuild"], rebuild_preview["issues"])
        rebuilt = rebuild_module(cmds, result["metadata"], dry_run=False)
        self.assertTrue(rebuilt["verified"])
        self.assertEqual((cmds.attributeQuery("space", node="L_arm_IK_CTL", listEnum=True) or [""])[0],
                         "World:Root:UpChest")
        module_errors = [item for item in validate_scene(cmds)
                         if item["severity"] == "ERROR" and "L_arm" in item.get("node", "")]
        self.assertEqual(module_errors, [])

    def test_leg_ik_and_pv_spaces_switch_independently_without_popping(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_hip_JNT", (0, 8, 0)), ("L_knee_JNT", (1, 4, 0)),
            ("L_ankle_JNT", (0, 0, 0)), ("L_ball_JNT", (0, -1, 1)),
            ("L_toe_JNT", (0, -2, 2)))]
        pivots = {"heel": (0, -0.4, -0.7), "outBank": (-0.3, -0.1, 0.2),
                  "inBank": (0.3, -0.1, 0.2), "toe": (0, -2, 2),
                  "ball": (0, -1, 1), "ankle": (0, 0, 0)}
        root_target = cmds.group(empty=True, name="M_root_CTL")
        pelvis_target = cmds.group(empty=True, name="M_pelvis_CTL")
        cmds.setAttr(root_target + ".translateX", 3.0)
        cmds.setAttr(pelvis_target + ".translateZ", 2.0)
        spaces = {"world": self.controls, "root": root_target, "pelvis": pelvis_target}
        result = build_leg(cmds, guides, self.controls, self.skeleton, self.systems,
                           pivot_positions=pivots, bank_signs={"inside": 1, "outside": -1},
                           space_targets=spaces, control_size=0.3)
        self.assertEqual((cmds.attributeQuery("space", node="L_leg_IK_CTL", listEnum=True) or [""])[0],
                         "World:Root:Pelvis")
        ik_world = cmds.xform(result["ikControl"], query=True, worldSpace=True, matrix=True)
        hip_before = cmds.xform(result["driverJoints"][0], query=True, worldSpace=True, translation=True)
        cmds.setAttr(pelvis_target + ".translateZ", 5.0)
        hip_after = cmds.xform(result["driverJoints"][0], query=True, worldSpace=True, translation=True)
        self.assertAlmostEqual(hip_after[2] - hip_before[2], 3.0, places=4)
        switch_space(cmds, "L_leg_IK_SPACE_GRP", "L_leg_IK_PLACEMENT_GRP", "space", 1,
                     attribute_host="L_leg_IK_CTL")
        self.assertTrue(self._matrix_equal(ik_world,
                                           cmds.xform(result["ikControl"], query=True, worldSpace=True, matrix=True),
                                           tolerance=1e-4))
        pv_world = cmds.xform(result["pvControl"], query=True, worldSpace=True, matrix=True)
        switch_space(cmds, "L_knee_PV_SPACE_GRP", "L_knee_PV_PLACEMENT_GRP", "space", 2,
                     attribute_host="L_knee_PV_CTL")
        self.assertTrue(self._matrix_equal(pv_world,
                                           cmds.xform(result["pvControl"], query=True, worldSpace=True, matrix=True),
                                           tolerance=1e-4))
        self.assertFalse(cmds.cycleCheck(all=True))
        rebuild_preview = preview_rebuild(cmds, result["metadata"])
        self.assertTrue(rebuild_preview["canRebuild"], rebuild_preview["issues"])
        rebuilt = rebuild_module(cmds, result["metadata"], dry_run=False)
        self.assertTrue(rebuilt["verified"])
        self.assertEqual((cmds.attributeQuery("space", node="L_leg_IK_CTL", listEnum=True) or [""])[0],
                         "World:Root:Pelvis")
        module_errors = [item for item in validate_scene(cmds)
                         if item["severity"] == "ERROR" and "L_leg" in item.get("node", "")]
        self.assertEqual(module_errors, [])

    def test_leg_rp_sc_solvers_and_pivot_handle_parenting(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_hip_JNT", (0, 8, 0)), ("L_knee_JNT", (1, 4, 0)), ("L_ankle_JNT", (0, 0, 0)),
            ("L_ball_JNT", (0, -1, 1)), ("L_toe_JNT", (0, -2, 2)))]
        pivots = {"heel": (0, -0.4, -0.7), "outBank": (-0.3, -0.1, 0.2),
                  "inBank": (0.3, -0.1, 0.2), "toe": (0, -2, 2),
                  "ball": (0, -1, 1), "ankle": (0, 0, 0)}
        result = build_leg(cmds, guides, self.controls, self.skeleton, self.systems,
                           pivot_positions=pivots, bank_signs={"inside": 1, "outside": -1}, control_size=0.3)
        solvers = {key: cmds.ikHandle(handle, query=True, solver=True) for key, handle in result["ikHandles"].items()}
        self.assertEqual(solvers, {"ankle": "ikRPsolver", "ball": "ikSCsolver", "toe": "ikSCsolver"})
        expected_parent = {"ankle": "L_anklePivot_GRP", "ball": "L_ballPivot_GRP", "toe": "L_toePivot_GRP"}
        for key, handle in result["ikHandles"].items():
            self.assertEqual(cmds.listRelatives(handle, parent=True)[0], expected_parent[key])
        self.assertEqual(len(cmds.ls(type="poleVectorConstraint") or []), 1)
        module_errors = [item for item in validate_scene(cmds)
                         if item["severity"] == "ERROR" and
                         ("L_leg" in item.get("node", "") or "L_leg" in item.get("message", ""))]
        self.assertEqual(module_errors, [])
        cmds.setAttr(result["ikControl"] + ".footRoll", 20.0)
        self.assertAlmostEqual(cmds.getAttr("L_ballPivot_GRP.rotateX"), 20.0)
        cmds.setAttr(result["ikControl"] + ".footRoll", 60.0)
        self.assertAlmostEqual(cmds.getAttr("L_ballPivot_GRP.rotateX"), 45.0)
        self.assertAlmostEqual(cmds.getAttr("L_toePivot_GRP.rotateX"), 15.0)
        cmds.setAttr(result["ikControl"] + ".footRoll", -20.0)
        self.assertAlmostEqual(cmds.getAttr("L_heelPivot_GRP.rotateX"), -20.0)
        self.assertAlmostEqual(cmds.getAttr("L_ballPivot_GRP.rotateX"), 0.0)
        self.assertAlmostEqual(cmds.getAttr("L_toePivot_GRP.rotateX"), 0.0)
        cmds.setAttr(result["ikControl"] + ".footBank", 12.0)
        self.assertAlmostEqual(cmds.getAttr("L_inBankPivot_GRP.rotateZ"), 12.0)
        self.assertAlmostEqual(cmds.getAttr("L_outBankPivot_GRP.rotateZ"), -12.0)
        self.assertFalse(cmds.cycleCheck(all=True))
        preview = preview_rebuild(cmds, result["metadata"])
        self.assertTrue(preview["canRebuild"], preview["issues"])
        self.assertTrue(rebuild_module(cmds, result["metadata"], dry_run=False)["verified"])

    def test_leg_ik_fk_matching_preserves_pose_with_zero_foot_offsets(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_hip_JNT", (0, 8, 0)), ("L_knee_JNT", (0, 4, 0)),
            ("L_ankle_JNT", (0, 0, 0)), ("L_ball_JNT", (0, 1, 0)),
            ("L_toe_JNT", (0, 2, 0)))]
        cmds.setAttr(guides[1] + ".jointOrientZ", 15.0)
        pivots = {"heel": (0, -0.4, -0.7), "outBank": (-0.3, -0.1, 0.2),
                  "inBank": (0.3, -0.1, 0.2), "toe": (0, 2, 0),
                  "ball": (0, 1, 0), "ankle": (0, 0, 0)}
        result = build_leg(cmds, guides, self.controls, self.skeleton, self.systems,
                           pivot_positions=pivots, bank_signs={"inside": 1, "outside": -1},
                           control_size=0.3)
        cmds.setAttr("L_hip_FK_CTL.rotateX", 8.0)
        cmds.setAttr("L_knee_FK_CTL.rotateZ", -6.0)
        expected = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                    for node in result["driverJoints"]]
        matched = match_ik_to_fk(
            cmds, *result["driverJoints"][:3], "L_leg_IK_PLACEMENT_GRP",
            "L_knee_PV_PLACEMENT_GRP", result["settingsControl"],
            verify_joints=result["driverJoints"], ik_control=result["ikControl"],
            require_zero_attributes=("footRoll", "heelRoll", "ballRoll", "toeRoll",
                                     "toeTwist", "footBank"),
            solver_joints=result["ikJoints"][:3])
        self.assertTrue(matched["verified"], matched)
        for target, joint in zip(expected, result["driverJoints"]):
            self.assertTrue(self._matrix_equal(target,
                cmds.xform(joint, query=True, worldSpace=True, matrix=True), tolerance=1e-4))

    def test_hand_builds_variable_legacy_finger_chains_and_additive_curl(self):
        cmds.select(clear=True)
        wrist = cmds.joint(name="L_wrist_DRV_JNT", position=(0, 0, 0))
        fingers = {}
        for finger, offset in (("thumb", -1), ("index", -0.5), ("middle", 0),
                               ("ring", 0.5), ("pinky", 1)):
            cmds.select(wrist, replace=True)
            count = 4 if finger == "thumb" else 5
            fingers[finger] = [cmds.joint(name="L_finger_%s_%d_JNT" % (finger, index),
                                          position=(offset, float(index), 0)) for index in range(count)]
        result = build_hand(cmds, wrist, fingers, self.controls, self.skeleton,
                            self.systems, control_size=0.15)
        self.assertEqual(sum(len(data["controls"]) for data in result["fingers"].values()), 24)
        self.assertEqual([len(result["fingers"][finger]["controls"]) for finger in
                          ("thumb", "index", "middle", "ring", "pinky")], [4, 5, 5, 5, 5])
        cmds.setAttr(result["settingsControl"] + ".curl", 20.0)
        self.assertAlmostEqual(cmds.getAttr("L_Index01_FK_OFFSET_GRP.rotateX"), 9.0)
        self.assertEqual(cmds.getAttr("L_Index01_FK_CTL.rotateX"), 0.0)
        self.assertFalse(cmds.cycleCheck(all=True))
        preview = preview_rebuild(cmds, result["metadata"])
        self.assertTrue(preview["canRebuild"], preview["issues"])
        self.assertTrue(rebuild_module(cmds, result["metadata"], dry_run=False)["verified"])

    def test_hand_preflight_accepts_current_lowercase_driver_joint_names(self):
        wrist = cmds.createNode("joint", name="L_wrist_drv_jnt1")
        fingers = {}
        for finger in ("thumb", "index", "middle", "ring", "pinky"):
            chain = []
            parent = None
            for index in range(5):
                name = "L_finger_%s_%d_drv_jnt" % (finger, index)
                if parent:
                    node = cmds.createNode("joint", name=name, parent=parent)
                else:
                    node = cmds.createNode("joint", name=name)
                chain.append(cmds.ls(node, long=True)[0])
                parent = node
            fingers[finger] = chain

        report = preflight_hand(cmds, wrist, fingers)

        self.assertEqual(sum(len(chain) for chain in report["fingers"].values()), 25)
        self.assertEqual(base_joint_name(report["fingers"]["thumb"][0]), "L_Thumb01")
        self.assertEqual(base_joint_name(report["fingers"]["pinky"][-1]), "L_Pinky05")

    def test_hand_hierarchy_discovery_reads_live_style_five_branch_structure(self):
        wrist = cmds.createNode("joint", name="L_wrist_drv_jnt1")
        for finger in ("thumb", "index", "middle", "ring", "pinky"):
            parent = wrist
            for index in range(5):
                parent = cmds.createNode(
                    "joint", name="L_finger_%s_%d_drv_jnt" % (finger, index), parent=parent)
        before = set(cmds.ls(type="joint", long=True) or [])

        report = discover_finger_chains(cmds, wrist)

        self.assertEqual(set(report["fingers"]), {"thumb", "index", "middle", "ring", "pinky"})
        self.assertEqual({finger: len(chain) for finger, chain in report["fingers"].items()},
                         {finger: 5 for finger in report["fingers"]})
        self.assertEqual(set(cmds.ls(type="joint", long=True) or []), before)

    def test_face_builds_aim_and_teeth_attachments_without_cycles(self):
        cmds.select(clear=True)
        neck1 = cmds.joint(name="M_neck01_JNT", position=(0, 0, 0))
        neck2 = cmds.joint(name="M_neck02_JNT", position=(0, 1, 0))
        head = cmds.joint(name="M_head_JNT", position=(0, 2, 0))
        jaw = cmds.joint(name="M_jaw_JNT", position=(0, 1.5, 0))
        cmds.select(jaw, replace=True)
        tongue = [cmds.joint(name="M_tongue%02d_JNT" % (i + 1), position=(0, 1.2 - i * 0.1, 0))
                  for i in range(4)]
        cmds.select(head, replace=True)
        eye = cmds.joint(name="L_eye_JNT", position=(0.5, 2.1, 0))
        lid = cmds.joint(name="L_upperEyelid_JNT", position=(0.5, 2.2, 0))
        upper_teeth = cmds.joint(name="M_upperTeeth_JNT", position=(0, 1.7, 0))
        lower_teeth = cmds.joint(name="M_lowerTeeth_JNT", position=(0, 1.4, 0))
        cmds.select(clear=True)
        neck_attachment = cmds.createNode("joint", name="M_upChest_DRV_JNT")
        head_attachment = cmds.createNode("joint", name="M_headResult_DRV_JNT")
        result = build_face(cmds, [neck1, neck2], head, jaw, tongue, head_attachment,
                            neck_attachment, self.controls, self.skeleton, self.systems,
                            eyes={"L": eye}, face_guides={"upperEyelid": [lid]},
                            teeth_guides={"upper": upper_teeth, "lower": lower_teeth}, control_size=0.2)
        self.assertTrue(cmds.objExists(result["eyes"]["L"]["aimConstraint"]))
        self.assertTrue(cmds.objExists(result["teeth"]["upper"]))
        self.assertTrue(cmds.objExists(result["teeth"]["lower"]))
        self.assertFalse(cmds.cycleCheck(all=True))
        preview = preview_rebuild(cmds, result["metadata"])
        self.assertTrue(preview["canRebuild"], preview["issues"])
        self.assertTrue(rebuild_module(cmds, result["metadata"], dry_run=False)["verified"])

    def test_validator_read_only_smoke(self):
        self.assertIsInstance(validate_scene(cmds), list)

    def test_existing_rig_analysis_classifies_legacy_mixed_roots(self):
        controls = cmds.group(empty=True, name="base_ctL_grp")
        cmds.createNode("joint", name="legacyDriver_JNT", parent=controls)
        heel = cmds.group(empty=True, name="L_heel_placement")
        for index in range(3):
            cmds.createNode("joint", name="heelJoint%d" % index, parent=heel)
        environment = cmds.group(empty=True, name="environment")
        cmds.createNode("joint", name="M_pelvis_env", parent=environment)
        skeleton = cmds.group(empty=True, name="skeleton1")
        cmds.createNode("joint", name="M_pelvis_jnt", parent=skeleton)
        finger_test = cmds.group(empty=True, name="One_Finger")
        for index in range(5):
            cmds.createNode("joint", name="fingerTest%d" % index, parent=finger_test)
        geometry = cmds.group(empty=True, name="nezuk_GRP")
        mesh = cmds.polyCube(name="body_GEO", constructionHistory=False)[0]
        cmds.parent(mesh, geometry)
        skin = cmds.skinCluster("M_pelvis_env", mesh, name="body_skinCluster")[0]

        cmds.select(clear=True)
        arm_start = cmds.joint(name="L_sholder_IK_JNT", position=(0, 0, 0))
        cmds.joint(name="L_elbow_IK_JNT", position=(0, 2, 0))
        arm_end = cmds.joint(name="L_wrist_IK_JNT", position=(1, 4, 0))
        arm_handle, _ = cmds.ikHandle(
            startJoint=arm_start, endEffector=arm_end, solver="ikRPsolver",
            name="L_arm_IKH"
        )
        self.assertEqual(
            cmds.ls(arm_end, long=True),
            ["|L_sholder_IK_JNT|L_elbow_IK_JNT|L_wrist_IK_JNT"],
        )

        before = set(cmds.ls(long=True) or [])
        report = analyze_existing_rig(cmds)
        after = set(cmds.ls(long=True) or [])
        categories = report["root_paths_by_content"]

        self.assertEqual(before, after)
        self.assertIn("|base_ctL_grp", categories["controls"])
        self.assertIn("|L_heel_placement", categories["controls"])
        self.assertIn("|environment", categories["skeleton"])
        self.assertIn("|skeleton1", categories["skeleton"])
        self.assertIn("|One_Finger", categories["other"])
        self.assertIn("|nezuk_GRP", categories["geometry"])
        self.assertEqual(report["skin_cluster_details"][skin]["influences"], ["|environment|M_pelvis_env"])
        self.assertEqual(report["skin_cluster_details"][skin]["geometry"], ["|nezuk_GRP|body_GEO|body_GEOShape"])
        handle_data = report["ik_handle_details"][cmds.ls(arm_handle, long=True)[0]]
        self.assertEqual(handle_data["solvers"], ["ikRPsolver"])
        self.assertEqual(handle_data["startJoints"], ["|L_sholder_IK_JNT"])
        self.assertEqual(handle_data["endJoints"], ["|L_sholder_IK_JNT|L_elbow_IK_JNT|L_wrist_IK_JNT"])
        self.assertEqual(handle_data["endJointResolution"], "effector_translate_connection")
        self.assertFalse(handle_data["queryErrors"])

    def test_existing_rig_analysis_reports_missing_joint_input_without_scene_edits(self):
        # Match the current modeling-only scene: no RIG root and no skeleton joints.
        cmds.delete(self.root)
        before = set(cmds.ls(long=True) or [])
        report = analyze_existing_rig(cmds)
        after = set(cmds.ls(long=True) or [])

        self.assertEqual(before, after)
        self.assertEqual(report["joint_count"], 0)
        self.assertEqual(report["rig_root_candidates"], [])
        self.assertEqual(report["joint_input_status"]["status"], "missing")
        self.assertFalse(report["joint_input_status"]["rigRootFound"])
        self.assertIn("자동 생성하지 않습니다", report["joint_input_status"]["message"])

    def test_existing_rig_analysis_finds_namespaced_rig_root(self):
        cmds.delete(self.root)
        cmds.namespace(add="character")
        root = cmds.group(empty=True, name="character:CHARACTER_RIG_GRP")
        report = analyze_existing_rig(cmds)
        root_path = (cmds.ls(root, long=True) or [None])[0]

        self.assertEqual(report["rig_root_candidates"], [root_path])
        self.assertTrue(report["joint_input_status"]["rigRootFound"])

    def test_validator_reports_namespace_free_name_collisions(self):
        cmds.namespace(add="charA")
        node_a = cmds.joint(name="charA:L_marker_JNT")
        cmds.select(clear=True)
        cmds.namespace(set=":")
        cmds.namespace(add="charB")
        node_b = cmds.joint(name="charB:L_marker_JNT")
        cmds.namespace(set=":")
        node_paths = {cmds.ls(node_a, long=True)[0], cmds.ls(node_b, long=True)[0]}
        report = validate_scene(cmds)
        collisions = [item for item in report
                      if "namespace를 제외한 이름이 중복" in item["message"]]
        self.assertEqual({item["node"] for item in collisions}, node_paths)

    def test_validator_warns_on_driven_control_channels_without_modifying_them(self):
        target = cmds.group(empty=True, name="M_cogSource_GRP")
        control = cmds.group(empty=True, name="M_cog_CTL", parent=self.controls)
        constraint = cmds.parentConstraint(target, control, maintainOffset=True)[0]
        control_path = cmds.ls(control, long=True)[0]
        constraint_path = cmds.ls(constraint, long=True)[0]
        before = cmds.listConnections(
            control_path + ".translateX", source=True, destination=False, plugs=True
        ) or []

        report = validate_scene(cmds)

        findings = [item for item in report
                    if item.get("category") == "control_input" and
                    item.get("node") == control_path]
        self.assertEqual(len(findings), 1, report)
        self.assertEqual(findings[0]["severity"], "WARNING")
        self.assertIn("translateX", findings[0]["message"])
        self.assertIn(constraint_path, findings[0]["message"])
        after = cmds.listConnections(
            control_path + ".translateX", source=True, destination=False, plugs=True
        ) or []
        self.assertEqual(before, after)
        self.assertTrue(cmds.objExists(constraint_path))

    def test_validator_does_not_warn_for_unconnected_control_channels(self):
        control = cmds.group(empty=True, name="L_hand_CTL", parent=self.controls)
        control_path = cmds.ls(control, long=True)[0]

        report = validate_scene(cmds)

        self.assertFalse(any(item.get("category") == "control_input" and
                             item.get("node") == control_path for item in report), report)

    def test_validator_handles_root_translation_and_documented_joint_axis_exceptions(self):
        cmds.select(clear=True)
        root_joint = cmds.joint(name="M_root_JNT", position=(2, 0, 3))
        child_joint = cmds.joint(name="L_knee_JNT", position=(4, 3, 3))
        root_path = cmds.ls(root_joint, long=True)[0]
        child_path = cmds.ls(child_joint, long=True)[0]
        self.assertTrue(cmds.listRelatives(child_joint, parent=True, type="joint"))
        report = validate_scene(cmds)
        self.assertFalse(any(item["node"] == root_path and
                             "translateX/Z" in item["message"] for item in report))
        self.assertTrue(any(item["node"] == child_path and
                            item["severity"] == "WARNING" and "translateX/Z" in item["message"]
                            for item in report))
        exception_report = validate_scene(cmds, {child_path: "foot branch guide"})
        self.assertFalse(any(item["node"] == child_path and
                             item["severity"] == "WARNING" and "translateX/Z" in item["message"]
                             for item in exception_report))
        self.assertTrue(any(item["node"] == child_path and
                            "foot branch guide" in item["message"]
                            for item in exception_report))

    def test_validator_checks_arm_module_solver_chain_and_missing_handle(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 8, 0)), ("L_elbow_JNT", (2, 4, 1)),
            ("L_wrist_JNT", (4, 1, 0)))]
        built = build_arm(cmds, guides, self.controls, self.skeleton, self.systems,
                          control_size=0.4)
        valid_report = validate_scene(cmds)
        module_errors = [item for item in valid_report
                         if item["severity"] == "ERROR" and
                         ("L_arm" in item.get("node", "") or "L_arm" in item.get("message", ""))]
        self.assertEqual(module_errors, [])
        cmds.delete(built["ikHandle"])
        broken_report = validate_scene(cmds)
        self.assertTrue(any(item["severity"] == "ERROR" and
                            "IK Handle이 누락" in item["message"]
                            for item in broken_report))

    def test_space_switch_preserves_world_pose(self):
        space_a = cmds.group(empty=True, name="M_world_SPACE_GRP")
        space_b = cmds.group(empty=True, name="M_root_SPACE_GRP")
        cmds.xform(space_a, worldSpace=True, translation=(2, 0, 0))
        cmds.xform(space_b, worldSpace=True, translation=(-5, 3, 1))
        driven = cmds.group(empty=True, name="L_arm_SPACE_GRP")
        placement = cmds.group(empty=True, name="L_arm_PLACEMENT_GRP", parent=driven)
        cmds.setAttr(placement + ".rotateOrder", 5)
        cmds.xform(placement, worldSpace=True, translation=(4, 5, 6), rotation=(10, 20, 30))
        create_space_switch(cmds, driven, (space_a, space_b), name="L_armIKSpace")
        before = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        switch_space(cmds, driven, placement, "space", 1)
        after = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        self.assertTrue(self._matrix_equal(before, after, tolerance=1e-5))
        self.assertEqual(cmds.getAttr(driven + ".space"), 1)

    def test_keyed_space_switch_preserves_pose_and_refuses_overwriting_current_keys(self):
        space_a = cmds.group(empty=True, name="M_world_SPACE_GRP")
        space_b = cmds.group(empty=True, name="M_root_SPACE_GRP")
        cmds.xform(space_a, worldSpace=True, translation=(2, 0, 0))
        cmds.xform(space_b, worldSpace=True, translation=(-5, 3, 1))
        driven = cmds.group(empty=True, name="L_arm_SPACE_GRP")
        placement = cmds.group(empty=True, name="L_arm_PLACEMENT_GRP", parent=driven)
        cmds.setAttr(placement + ".rotateOrder", 5)
        cmds.xform(placement, worldSpace=True, translation=(4, 5, 6), rotation=(10, 20, 30))
        create_space_switch(cmds, driven, (space_a, space_b), name="L_armIKSpace")
        cmds.setAttr(space_b + ".translateX", -1.0)
        for frame in (1, 10):
            for attribute, value in (("translateX", 4.0 + frame), ("translateY", 5.0),
                                     ("translateZ", 6.0), ("rotateX", 10.0),
                                     ("rotateY", 20.0 + frame), ("rotateZ", 30.0)):
                cmds.setKeyframe(placement, attribute=attribute, time=frame, value=value)
        cmds.currentTime(5, edit=True)
        before = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        result = switch_space(cmds, driven, placement, "space", 1, key=True)
        after = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        self.assertTrue(self._matrix_equal(before, after, tolerance=1e-5))
        self.assertTrue(result["worldMatrixPreserved"])
        self.assertEqual(cmds.getAttr(driven + ".space"), 1)
        self.assertEqual(cmds.keyframe(driven + ".space", query=True, time=(5, 5),
                                       keyframeCount=True), 1)
        self.assertEqual(cmds.keyframe(placement + ".translateX", query=True,
                                       time=(5, 5), keyframeCount=True) or 0, 0)
        self.assertTrue(any(cmds.keyframe(channel, query=True, time=(5, 5), keyframeCount=True)
                            for channel in result["keyedChannels"]
                            if ".target[" in channel))
        with self.assertRaises(RuntimeError):
            switch_space(cmds, driven, placement, "space", 0, key=True)
        self.assertEqual(cmds.getAttr(driven + ".space"), 1)
        self.assertTrue(self._matrix_equal(after,
                                           cmds.xform(placement, query=True, worldSpace=True, matrix=True),
                                           tolerance=1e-5))

    def test_keyed_space_switch_preserves_pre_switch_animation_samples(self):
        space_a = cmds.group(empty=True, name="M_motionA_SPACE_GRP")
        space_b = cmds.group(empty=True, name="M_motionB_SPACE_GRP")
        cmds.setAttr(space_a + ".rotateOrder", 3)
        cmds.setAttr(space_b + ".rotateOrder", 5)
        for frame, value in ((1, 0.0), (20, 12.0)):
            cmds.setKeyframe(space_a, attribute="translateX", time=frame, value=value)
            cmds.setKeyframe(space_b, attribute="translateY", time=frame, value=value * 0.5)
            cmds.setKeyframe(space_a, attribute="rotateZ", time=frame, value=value * 0.5)
            cmds.setKeyframe(space_b, attribute="rotateZ", time=frame, value=value * 2.0)
        driven = cmds.group(empty=True, name="L_motion_SPACE_GRP")
        placement = cmds.group(empty=True, name="L_motion_PLACEMENT_GRP", parent=driven)
        create_space_switch(cmds, driven, (space_a, space_b), name="L_motionSpace")
        for frame, value in ((1, 1.0), (20, 9.0)):
            cmds.setKeyframe(placement, attribute="translateX", time=frame, value=value)
            cmds.setKeyframe(placement, attribute="translateY", time=frame, value=value * 0.2)
        cmds.setKeyframe(driven, attribute="space", time=1, value=0)
        cmds.setKeyframe(driven, attribute="space", time=20, value=0)

        before = {}
        for frame in (2, 5, 9):
            cmds.currentTime(frame, edit=True)
            before[frame] = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        cmds.currentTime(10, edit=True)
        switch_before = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        switch_space(cmds, driven, placement, "space", 1, key=True)
        switch_after = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        self.assertTrue(self._matrix_equal(switch_before, switch_after, tolerance=1e-5))
        later_space_samples = {}
        for frame in (11, 13, 14):
            cmds.currentTime(frame, edit=True)
            later_space_samples[frame] = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        cmds.currentTime(15, edit=True)
        second_switch_before = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        switch_space(cmds, driven, placement, "space", 0, key=True)
        second_switch_after = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
        self.assertTrue(self._matrix_equal(second_switch_before, second_switch_after, tolerance=1e-5))
        for frame, expected in before.items():
            cmds.currentTime(frame, edit=True)
            current = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
            self.assertTrue(self._matrix_equal(expected, current, tolerance=1e-4),
                            "frame %s changed after a later space switch" % frame)
        for frame, expected in later_space_samples.items():
            cmds.currentTime(frame, edit=True)
            current = cmds.xform(placement, query=True, worldSpace=True, matrix=True)
            self.assertTrue(self._matrix_equal(expected, current, tolerance=1e-4),
                            "frame %s changed after switching away from its active space" % frame)

    def test_rest_snapshot_compares_pose_and_refuses_silently_capturing_keyed_joint(self):
        joint = cmds.joint(name="M_restProbe_JNT", position=(0, 2, 0))
        snapshot = capture_snapshot(cmds, [joint], rig_id="testRig", module_id="spine")
        self.assertTrue(validate_rest(cmds, snapshot)["valid"])
        cmds.setAttr(joint + ".rotateY", 15.0)
        differences = compare_snapshot(cmds, snapshot)
        self.assertTrue(any(item["kind"] == "current_pose_difference" for item in differences))
        self.assertFalse(validate_rest(cmds, snapshot)["valid"])
        cmds.setAttr(joint + ".rotateY", 0.0)
        cmds.setKeyframe(joint, attribute="rotateY", time=1, value=0.0)
        cmds.setKeyframe(joint, attribute="rotateY", time=12, value=30.0)
        cmds.currentTime(1, edit=True)
        with self.assertRaises(RuntimeError):
            capture_snapshot(cmds, [joint])
        posed = capture_snapshot(cmds, [joint], allow_pose=True)
        self.assertEqual(posed["captureType"], "pose")
        self.assertTrue(posed["poseIndicators"][0]["keyedTransformPlugs"])

    def test_rest_snapshot_rejects_explicit_empty_selection(self):
        cmds.joint(name="M_emptyCapture_JNT", position=(0, 1, 0))
        with self.assertRaisesRegex(ValueError, "대상 조인트가 없습니다"):
            capture_snapshot(cmds, [])
        cmds.select(clear=True)
        with self.assertRaisesRegex(ValueError, "먼저 joint 또는 joint를 포함한 그룹을 선택"):
            capture_snapshot(cmds)

    def test_rest_snapshot_default_scope_comes_from_selected_outliner_hierarchy(self):
        group = cmds.group(empty=True, name="M_snapshotSelection_GRP")
        selected_joint = cmds.createNode("joint", name="M_selected_JNT", parent=group)
        cmds.createNode("joint", name="M_unselected_JNT")
        cmds.select(group, replace=True)
        snapshot = capture_snapshot(cmds, allow_pose=True)
        self.assertEqual([record["fullDagPath"] for record in snapshot["joints"]],
                         [cmds.ls(selected_joint, long=True)[0]])

    def test_snapshot_apply_restores_only_selected_unskinned_joint_translate_and_rotate(self):
        cmds.select(clear=True)
        root = cmds.createNode("joint", name="M_restoreRoot_JNT")
        child = cmds.createNode("joint", name="M_restoreChild_JNT", parent=root)
        cmds.setAttr(child + ".translateY", 3.0)
        snapshot = capture_snapshot(cmds, [root, child], allow_pose=True)
        cmds.setAttr(child + ".translateY", 5.0)
        cmds.setAttr(child + ".rotateZ", 17.0)
        before = preview_snapshot_apply(cmds, snapshot, [child])
        self.assertTrue(before["canApply"], before)
        self.assertFalse(before["sceneChanged"])
        result = apply_snapshot(cmds, snapshot, [child])
        self.assertTrue(result["verified"])
        self.assertAlmostEqual(cmds.getAttr(child + ".translateY"), 3.0)
        self.assertAlmostEqual(cmds.getAttr(child + ".rotateZ"), 0.0)
        self.assertEqual(cmds.getAttr(child + ".jointOrient")[0], (0.0, 0.0, 0.0))

    def test_rest_snapshot_apply_rolls_back_after_mid_operation_failure(self):
        root = cmds.createNode("joint", name="M_rollbackRoot_JNT")
        child = cmds.createNode("joint", name="M_rollbackChild_JNT", parent=root)
        cmds.setAttr(child + ".translateY", 3.0)
        snapshot = capture_snapshot(cmds, [root, child], allow_pose=True)
        cmds.setAttr(root + ".translateX", 2.0)
        cmds.setAttr(child + ".rotateZ", 11.0)
        child_path = cmds.ls(child, long=True)[0]
        before = {joint: (cmds.getAttr(joint + ".translate")[0],
                          cmds.getAttr(joint + ".rotate")[0]) for joint in (root, child)}
        real_set_attr = cmds.setAttr
        failure_injected = {"value": False}

        def failing_set_attr(plug, *args, **kwargs):
            if plug == child_path + ".rotateY" and not failure_injected["value"]:
                failure_injected["value"] = True
                raise RuntimeError("injected channel write failure")
            return real_set_attr(plug, *args, **kwargs)

        with patch.object(cmds, "setAttr", side_effect=failing_set_attr):
            with self.assertRaisesRegex(RuntimeError, "변경 전 pose로 되돌렸습니다"):
                apply_snapshot(cmds, snapshot, [root, child])
        self.assertTrue(failure_injected["value"])
        for joint, (translate, rotate) in before.items():
            self.assertEqual(tuple(cmds.getAttr(joint + ".translate")[0]), tuple(translate))
            self.assertEqual(tuple(cmds.getAttr(joint + ".rotate")[0]), tuple(rotate))

    def test_snapshot_apply_refuses_skin_bound_joint_without_scene_changes(self):
        joint = cmds.joint(name="L_restoreProtect_JNT", position=(0, 0, 0))
        snapshot = capture_snapshot(cmds, [joint], allow_pose=True)
        mesh = cmds.polyCube(name="restoreProtect_GEO")[0]
        skin = cmds.skinCluster(joint, mesh, toSelectedBones=True,
                                name="restoreProtect_skinCluster")[0]
        cmds.setAttr(joint + ".rotateY", 13.0)
        influences = cmds.skinCluster(skin, query=True, influence=True)
        preview = preview_snapshot_apply(cmds, snapshot, [joint])
        self.assertFalse(preview["canApply"])
        with self.assertRaises(RuntimeError):
            apply_snapshot(cmds, snapshot, [joint])
        self.assertAlmostEqual(cmds.getAttr(joint + ".rotateY"), 13.0)
        self.assertEqual(cmds.skinCluster(skin, query=True, influence=True), influences)

    def test_reset_skips_keyed_channels_and_uses_custom_defaults(self):
        control = cmds.group(empty=True, name="M_reset_CTL")
        cmds.addAttr(control, longName="ikFk", attributeType="double", keyable=True, defaultValue=0.0)
        cmds.setAttr(control + ".ikFk", 1.0)
        cmds.setAttr(control + ".translateX", 5.0)
        cmds.setAttr(control + ".translateY", 2.0)
        cmds.setKeyframe(control, attribute="translateY", time=cmds.currentTime(query=True), value=2.0)
        cmds.setAttr(control + ".rotateZ", lock=True)
        curves_before = cmds.listConnections(control + ".translateY", source=True, type="animCurve") or []
        result = reset_control(cmds, control)
        self.assertEqual(cmds.getAttr(control + ".translateX"), 0.0)
        self.assertEqual(cmds.getAttr(control + ".translateY"), 2.0)
        self.assertEqual(cmds.getAttr(control + ".ikFk"), 0.0)
        self.assertEqual(cmds.getAttr(control + ".rotateZ"), 0.0)
        self.assertEqual(cmds.listConnections(control + ".translateY", source=True, type="animCurve") or [], curves_before)
        self.assertIn(control + ".translateY", result["skipped"])

    def test_fk_and_ik_matching_moves_placements_to_result_pose(self):
        cmds.select(clear=True)
        shoulder = cmds.joint(name="L_shoulder_DRV_JNT", position=(0, 8, 0))
        elbow = cmds.joint(name="L_elbow_DRV_JNT", position=(2, 4, 1))
        wrist = cmds.joint(name="L_wrist_DRV_JNT", position=(4, 1, 0))
        fk_placements, fk_controls = [], []
        for index in range(3):
            base = "L_match%d_FK" % index
            placement = cmds.group(empty=True, name=base + "_PLACEMENT_GRP")
            offset = cmds.group(empty=True, name=base + "_OFFSET_GRP", parent=placement)
            control = cmds.group(empty=True, name=base + "_CTL", parent=offset)
            cmds.setAttr(control + ".rotateX", 7.0 + index)
            fk_placements.append(placement)
            fk_controls.append(control)
        source_matrices = [cmds.xform(joint, query=True, worldSpace=True, matrix=True)
                           for joint in (shoulder, elbow, wrist)]
        result = match_fk_controls(cmds, (shoulder, elbow, wrist), fk_placements)
        self.assertEqual(len(result["matched"]), 3)
        for joint_matrix, control in zip(source_matrices, fk_controls):
            target_matrix = cmds.xform(control, query=True, worldSpace=True, matrix=True)
            self.assertTrue(self._matrix_equal(joint_matrix, target_matrix, tolerance=1e-5))
            self.assertAlmostEqual(cmds.getAttr(control + ".rotateX"),
                                   7.0 + fk_controls.index(control))
        ik_placement = cmds.group(empty=True, name="L_match_IK_PLACEMENT_GRP")
        pv_placement = cmds.group(empty=True, name="L_match_PV_PLACEMENT_GRP")
        matched = match_ik_controls(cmds, shoulder, elbow, wrist, ik_placement, pv_placement)
        self.assertEqual(matched["keyed"], False)
        self.assertLess(max(abs(a - b) for a, b in zip(
            cmds.xform(wrist, query=True, worldSpace=True, translation=True),
            cmds.xform(ik_placement, query=True, worldSpace=True, translation=True))), 1e-5)

    def test_arm_ik_fk_matching_preserves_pose_and_refuses_keyed_mode(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (0, 3, 0)),
            ("L_wrist_JNT", (0, 6, 0)))]
        cmds.setAttr(guides[1] + ".jointOrientZ", -20.0)
        root_target = cmds.group(empty=True, name="M_root_CTL")
        upchest = cmds.joint(name="M_upChest_DRV_JNT", position=(0, 5, 0))
        result = build_arm(
            cmds, guides, self.controls, self.skeleton, self.systems,
            start_attachment=upchest,
            space_targets={"world": self.controls, "root": root_target, "upChest": upchest},
            control_size=0.4)
        cmds.setAttr("L_shoulder_FK_CTL.rotateX", 12.0)
        cmds.setAttr("L_elbow_FK_CTL.rotateZ", -18.0)
        result_matrices = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                           for node in result["driverJoints"]]
        switched_ik = match_ik_to_fk(
            cmds, *result["driverJoints"][:3], result["ikControl"], "L_elbow_PV_PLACEMENT_GRP",
            result["settingsControl"], verify_joints=result["driverJoints"],
            solver_joints=result["ikJoints"])
        self.assertTrue(switched_ik["verified"], switched_ik)
        self.assertEqual(cmds.getAttr(result["settingsControl"] + ".ikFk"), 1.0)
        for expected, joint in zip(result_matrices, result["driverJoints"]):
            self.assertTrue(self._matrix_equal(expected,
                                               cmds.xform(joint, query=True, worldSpace=True, matrix=True),
                                               tolerance=1e-4))

        switched_fk = match_fk_to_ik(
            cmds, result["driverJoints"],
            ["L_shoulder_FK_PLACEMENT_GRP", "L_elbow_FK_PLACEMENT_GRP", "L_wrist_FK_PLACEMENT_GRP"],
            result["settingsControl"], verify_joints=result["driverJoints"])
        self.assertTrue(switched_fk["verified"], switched_fk)
        self.assertEqual(cmds.getAttr(result["settingsControl"] + ".ikFk"), 0.0)

        cmds.setKeyframe(result["settingsControl"], attribute="ikFk",
                         time=cmds.currentTime(query=True), value=0.0)
        before = cmds.xform("L_arm_IK_PLACEMENT_GRP", query=True, worldSpace=True, matrix=True)
        with self.assertRaises(RuntimeError):
            match_ik_to_fk(
                cmds, *result["driverJoints"][:3], result["ikControl"], "L_elbow_PV_PLACEMENT_GRP",
                result["settingsControl"], verify_joints=result["driverJoints"],
                solver_joints=result["ikJoints"])
        self.assertTrue(self._matrix_equal(before,
                                           cmds.xform("L_arm_IK_PLACEMENT_GRP", query=True, worldSpace=True, matrix=True)))

    def test_arm_ik_fk_match_preserves_oblique_guide_rest_pose(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (3.0, 5.0, -2.0)),
            ("L_elbow_JNT", (2.0, 3.5, 0.5)),
            ("L_wrist_JNT", (0.5, 1.0, 2.0)),
        )]
        attachment = cmds.joint(name="M_upChest_DRV_JNT", position=(3.0, 5.0, -2.0))
        result = build_arm(cmds, guides, self.controls, self.skeleton, self.systems,
                           start_attachment=attachment, control_size=0.4)
        expected = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                    for node in result["driverJoints"]]

        matched = match_ik_to_fk(
            cmds, *result["driverJoints"][:3], result["ikControl"],
            "L_elbow_PV_PLACEMENT_GRP", result["settingsControl"],
            verify_joints=result["driverJoints"], ik_control=result["ikControl"],
            solver_joints=result["ikJoints"])
        self.assertTrue(matched["verified"], matched)
        self.assertLessEqual(max(matched["poseDeltas"].values()), matched["tolerance"])
        for target, joint in zip(expected, result["driverJoints"]):
            self.assertTrue(self._matrix_equal(target,
                cmds.xform(joint, query=True, worldSpace=True, matrix=True), tolerance=1e-4))

    def test_arm_match_rejects_off_axis_pose_without_state_changes(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (3, 2, 0)),
            ("L_wrist_JNT", (6, 0, 1)))]
        root_target = cmds.group(empty=True, name="M_root_CTL")
        upchest = cmds.joint(name="M_upChest_DRV_JNT", position=(0, 5, 0))
        result = build_arm(
            cmds, guides, self.controls, self.skeleton, self.systems,
            start_attachment=upchest,
            space_targets={"world": self.controls, "root": root_target, "upChest": upchest},
            control_size=0.4)
        cmds.setAttr("L_shoulder_FK_CTL.rotateX", 12.0)
        cmds.setAttr("L_elbow_FK_CTL.rotateZ", -18.0)
        result_matrices = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                           for node in result["driverJoints"]]
        ik_before = cmds.xform("L_arm_IK_PLACEMENT_GRP", query=True,
                               worldSpace=True, matrix=True)
        pv_before = cmds.xform("L_elbow_PV_PLACEMENT_GRP", query=True,
                               worldSpace=True, matrix=True)
        with self.assertRaisesRegex(RuntimeError, "포즈가 달라졌습니다.*rotation"):
            match_ik_to_fk(
                cmds, *result["driverJoints"][:3], result["ikControl"], "L_elbow_PV_PLACEMENT_GRP",
                result["settingsControl"], verify_joints=result["driverJoints"],
                solver_joints=result["ikJoints"])
        self.assertEqual(cmds.getAttr(result["settingsControl"] + ".ikFk"), 0.0)
        for expected, joint in zip(result_matrices, result["driverJoints"]):
            self.assertTrue(self._matrix_equal(expected,
                cmds.xform(joint, query=True, worldSpace=True, matrix=True), tolerance=1e-4))
        self.assertTrue(self._matrix_equal(ik_before,
            cmds.xform("L_arm_IK_PLACEMENT_GRP", query=True, worldSpace=True, matrix=True)))
        self.assertTrue(self._matrix_equal(pv_before,
            cmds.xform("L_elbow_PV_PLACEMENT_GRP", query=True, worldSpace=True, matrix=True)))

    def test_matrix_delta_report_separates_translation_and_rotation(self):
        node = cmds.group(empty=True, name="M_matrixDelta_GRP")
        first = cmds.xform(node, query=True, worldSpace=True, matrix=True)
        cmds.setAttr(node + ".translateX", 3.0)
        cmds.setAttr(node + ".rotateY", 90.0)
        second = cmds.xform(node, query=True, worldSpace=True, matrix=True)

        report = matrix_delta_report(first, second)

        self.assertAlmostEqual(report["translationDistance"], 3.0, places=5)
        self.assertAlmostEqual(report["rotationDegrees"], 90.0, places=4)
        self.assertGreater(report["matrixMaxDelta"], 1.0)

    def test_pasted_legacy_joint_name_maps_generated_control_without_renaming_source(self):
        source = cmds.joint(name="pasted__L_sholder_jnt", position=(1, 2, 3))
        source_before = cmds.xform(source, query=True, worldSpace=True, matrix=True)
        self.assertEqual(base_joint_name(source), "L_shoulder")
        result = build_control(cmds, source, size=0.5)
        self.assertEqual(result["control"], "L_shoulder_CTL")
        self.assertTrue(cmds.objExists("pasted__L_sholder_jnt"))
        self.assertTrue(self._matrix_equal(source_before,
            cmds.xform(source, query=True, worldSpace=True, matrix=True)))

    def test_arm_builds_from_pasted_legacy_joint_names_without_renaming_sources(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("pasted__L_sholder_jnt", (0, 0, 0)), ("pasted__L_elbow_jnt", (2, -1, 0)),
            ("pasted__L_wrist_jnt", (4, 0, 0)),
        )]
        matrices = [cmds.xform(node, query=True, worldSpace=True, matrix=True) for node in guides]
        result = build_arm(cmds, guides, self.controls, self.skeleton, self.systems, control_size=0.3)
        self.assertTrue(cmds.objExists("pasted__L_sholder_jnt"))
        self.assertEqual([node.rsplit("|", 1)[-1] for node in result["fkJoints"]],
                         ["L_shoulder_FK_JNT", "L_elbow_FK_JNT", "L_wrist_FK_JNT"])
        for source, matrix in zip(guides, matrices):
            self.assertTrue(self._matrix_equal(matrix, cmds.xform(source, query=True, worldSpace=True, matrix=True)))

    def test_arm_build_preserves_constraint_driven_legacy_guides(self):
        guide_root = cmds.createNode("joint", name="M_constraintGuides_root_JNT")
        shoulder = cmds.createNode("joint", name="pasted__L_sholder_jnt", parent=guide_root)
        elbow = cmds.createNode("joint", name="pasted__L_elbow_jnt", parent=shoulder)
        wrist = cmds.createNode("joint", name="pasted__L_wrist_jnt", parent=elbow)
        cmds.setAttr(elbow + ".translateY", -4.0)
        cmds.setAttr(wrist + ".translateY", -4.0)
        target = cmds.group(empty=True, name="L_constraintGuideTarget_GRP")
        cmds.xform(target, worldSpace=True,
                   translation=cmds.xform(elbow, query=True, worldSpace=True, translation=True))
        cmds.setAttr(target + ".rotateZ", 25.0)
        constraint = cmds.parentConstraint(target, elbow, maintainOffset=False)[0]
        source_before = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                         for node in (shoulder, elbow, wrist)]
        parent_before = cmds.listRelatives(elbow, parent=True, fullPath=True)
        result = build_arm(cmds, [shoulder, elbow, wrist], self.controls,
                           self.skeleton, self.systems, control_size=0.3)
        self.assertTrue(cmds.objExists(result["driverJoints"][0]))
        self.assertTrue(cmds.objExists(constraint))
        self.assertEqual(parent_before, cmds.listRelatives(elbow, parent=True, fullPath=True))
        for source, matrix in zip((shoulder, elbow, wrist), source_before):
            self.assertTrue(self._matrix_equal(matrix, cmds.xform(source, query=True,
                                                                    worldSpace=True, matrix=True)))

    def test_arm_build_accepts_observed_legacy_joint_orient_pattern(self):
        guide_root = cmds.createNode("joint", name="M_observedGuideRoot_JNT")
        scapula = cmds.createNode("joint", name="pasted__L_scapula_jnt", parent=guide_root)
        shoulder = cmds.createNode("joint", name="pasted__L_sholder_jnt", parent=scapula)
        elbow = cmds.createNode("joint", name="pasted__L_elbow_jnt", parent=shoulder)
        wrist = cmds.createNode("joint", name="pasted__L_wrist_jnt", parent=elbow)
        cmds.setAttr(shoulder + ".translate", 1.27042444, -0.00028529, -0.00180676,
                     type="double3")
        cmds.setAttr(shoulder + ".jointOrient", 0.0, 0.0, -143.0, type="double3")
        cmds.setAttr(elbow + ".translate", -0.06022079, 3.44947471, 0.0, type="double3")
        cmds.setAttr(elbow + ".jointOrient", 41.0, 0.0, 0.0, type="double3")
        cmds.setAttr(wrist + ".translate", -0.01994418, 3.00631, 0.0200965, type="double3")
        cmds.setAttr(wrist + ".jointOrient", 0.0, 115.0, 0.0, type="double3")
        guides = (shoulder, elbow, wrist)
        source_before = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                         for node in guides]
        result = build_arm(cmds, guides, self.controls, self.skeleton, self.systems,
                           control_size=0.3)
        self.assertEqual([node.rsplit("|", 1)[-1] for node in result["driverJoints"]],
                         ["L_shoulder_DRV_JNT", "L_elbow_DRV_JNT", "L_wrist_DRV_JNT"])
        for source, matrix in zip(guides, source_before):
            self.assertTrue(self._matrix_equal(matrix, cmds.xform(source, query=True,
                                                                    worldSpace=True, matrix=True)))
        settings = result["settingsControl"]
        ik_control = result["ikControl"]
        cmds.setAttr(settings + ".ikFk", 1.0)
        wrist_before = cmds.xform(result["driverJoints"][-1], query=True,
                                  worldSpace=True, translation=True)
        cmds.setAttr(ik_control + ".translateX", 0.5)
        wrist_after = cmds.xform(result["driverJoints"][-1], query=True,
                                 worldSpace=True, translation=True)
        self.assertGreater(sum((a - b) ** 2 for a, b in zip(wrist_before, wrist_after)),
                           1e-4)

    def test_leg_build_accepts_observed_legacy_joint_orient_pattern(self):
        parent = cmds.createNode("joint", name="M_observedLegRoot_JNT")
        guides = []
        for name in ("pasted__L_hip_jnt", "pasted__L_knee_jnt", "pasted__L_ankle_jnt",
                     "pasted__L_ball_jnt", "pasted__L_toe_jnt"):
            joint = cmds.createNode("joint", name=name, parent=parent)
            guides.append(joint)
            parent = joint
        translations = (
            (0.89972095, 0.0, -0.02241026),
            (0.0, -4.5, 0.0),
            (0.0, -4.76616334, 0.0),
            (0.23852974, -0.72218077, 1.28466942),
            (0.0, 0.0, 1.21792369),
        )
        orientations = (
            (1.10288843, 1.10803450, 4.21297656),
            (10.0, 0.0, 0.0),
            (-6.71080338, -0.49448965, -4.19498052),
            (16.89532339, 9.12471276, 2.53620954),
            (0.0, 0.0, 0.0),
        )
        for joint, translation, orientation in zip(guides, translations, orientations):
            cmds.setAttr(joint + ".translate", *translation, type="double3")
            cmds.setAttr(joint + ".jointOrient", *orientation, type="double3")
        positions = {key: cmds.xform(joint, query=True, worldSpace=True, translation=True)
                     for key, joint in zip(("hip", "knee", "ankle", "ball", "toe"), guides)}
        ankle, ball, toe = positions["ankle"], positions["ball"], positions["toe"]
        dx, dz = toe[0] - ankle[0], toe[2] - ankle[2]
        distance = (dx * dx + dz * dz) ** 0.5
        self.assertGreater(distance, 1e-5)
        forward = (dx / distance, dz / distance)
        lateral = (-forward[1], forward[0])
        width = max(distance * 0.15, 0.1)
        pivots = {
            "heel": [ankle[0] - forward[0] * distance * 0.45, ankle[1],
                     ankle[2] - forward[1] * distance * 0.45],
            "outBank": [ball[0] - lateral[0] * width, ball[1], ball[2] - lateral[1] * width],
            "inBank": [ball[0] + lateral[0] * width, ball[1], ball[2] + lateral[1] * width],
            "toe": list(toe), "ball": list(ball), "ankle": list(ankle),
        }
        matrices = [cmds.xform(node, query=True, worldSpace=True, matrix=True) for node in guides]
        result = build_leg(cmds, guides, self.controls, self.skeleton, self.systems,
                           control_size=0.3, pivot_positions=pivots,
                           bank_signs={"inside": 1, "outside": -1})
        self.assertEqual([cmds.ikHandle(handle, query=True, solver=True)
                          for handle in result["ikHandles"].values()],
                         ["ikRPsolver", "ikSCsolver", "ikSCsolver"])
        cmds.setAttr(result["settingsControl"] + ".ikFk", 1.0)
        ankle_before = cmds.xform(result["driverJoints"][2], query=True,
                                  worldSpace=True, translation=True)
        cmds.setAttr(result["ikControl"] + ".translateX", 0.25)
        ankle_after = cmds.xform(result["driverJoints"][2], query=True,
                                 worldSpace=True, translation=True)
        self.assertGreater(sum((a - b) ** 2 for a, b in zip(ankle_before, ankle_after)),
                           1e-4)
        for source, matrix in zip(guides, matrices):
            self.assertTrue(self._matrix_equal(matrix, cmds.xform(source, query=True,
                                                                    worldSpace=True, matrix=True)))

    def test_arm_chains_and_control_spaces_follow_upchest_result(self):
        cmds.select(clear=True)
        attachment = cmds.joint(name="M_upChest_DRV_JNT", position=(0, 0, 0))
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (2, -2, 0)),
            ("L_wrist_JNT", (4, 0, 0)))]
        result = build_arm(cmds, guides, self.controls, self.skeleton, self.systems,
                           control_size=0.3, start_attachment=attachment)
        roots = ("L_shoulder_FK_JNT", "L_shoulder_IK_JNT", "L_shoulder_DRV_JNT")
        before = [cmds.xform(node, query=True, worldSpace=True, translation=True) for node in roots]
        cmds.setAttr(attachment + ".translateX", 3.0)
        for node, position in zip(roots, before):
            after = cmds.xform(node, query=True, worldSpace=True, translation=True)
            self.assertAlmostEqual(after[0] - position[0], 3.0, places=5)
        self.assertEqual(cmds.getAttr(result["metadata"] + ".moduleName"), "L_arm")
        rebuild_preview = preview_rebuild(cmds, result["metadata"])
        self.assertTrue(rebuild_preview["canRebuild"], rebuild_preview["issues"])

    def test_rebuild_preview_and_unanimated_arm_rebuild(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (3, 2, 0)),
            ("L_wrist_JNT", (6, 0, 1)))]
        built = build_arm(cmds, guides, self.controls, self.skeleton, self.systems, control_size=0.4)
        old_metadata_uuid = (cmds.ls(built["metadata"], uuid=True) or [None])[0]
        preview = preview_rebuild(cmds, built["metadata"])
        self.assertTrue(preview["canRebuild"], preview["issues"])
        self.assertFalse(preview["sceneChanged"])
        rebuilt = rebuild_module(cmds, built["metadata"], dry_run=False)
        self.assertTrue(rebuilt["verified"])
        self.assertTrue(cmds.objExists(rebuilt["metadata"]))
        self.assertNotIn(old_metadata_uuid, cmds.ls(uuid=True) or [])
        self.assertEqual(cmds.ikHandle("L_arm_IKH", query=True, solver=True), "ikRPsolver")

    def test_rebuild_blocks_keyed_owned_controls(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (3, 2, 0)),
            ("L_wrist_JNT", (6, 0, 1)))]
        built = build_arm(cmds, guides, self.controls, self.skeleton, self.systems, control_size=0.4)
        cmds.setKeyframe(built["ikControl"] + ".translateX", time=1, value=2)
        report = preview_rebuild(cmds, built["metadata"])
        self.assertFalse(report["canRebuild"])
        self.assertTrue(any("키가 있는 소유 노드" in issue["message"] for issue in report["issues"]))

    def test_rebuild_blocks_missing_guide_and_external_output_consumer(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (3, 2, 0)),
            ("L_wrist_JNT", (6, 0, 1)))]
        built = build_arm(cmds, guides, self.controls, self.skeleton, self.systems, control_size=0.4)
        sink = cmds.createNode("transform", name="externalConsumer_GRP")
        cmds.connectAttr(built["driverJoints"][0] + ".rotate", sink + ".rotate", force=False)
        output_report = preview_rebuild(cmds, built["metadata"])
        self.assertFalse(output_report["canRebuild"])
        self.assertTrue(any(issue.get("externalPlug", "").startswith("externalConsumer_GRP.")
                            for issue in output_report["issues"]))
        cmds.delete(sink)
        cmds.delete(guides[-1])
        missing_report = preview_rebuild(cmds, built["metadata"])
        self.assertFalse(missing_report["canRebuild"])
        self.assertTrue(any("missing" in issue["message"].lower() or "누락" in issue["message"]
                            for issue in missing_report["issues"]))

    def test_rebuild_failure_restores_original_module_by_uuid(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (3, 2, 0)),
            ("L_wrist_JNT", (6, 0, 1)))]
        built = build_arm(cmds, guides, self.controls, self.skeleton, self.systems, control_size=0.4)
        module_uuid = (cmds.ls(built["metadata"], uuid=True) or [None])[0]
        mesh = cmds.polyCube(name="rollback_GEO")[0]
        cmds.skinCluster(guides[0], mesh, toSelectedBones=True, name="rollback_skinCluster")
        with self.assertRaises(RuntimeError):
            rebuild_module(cmds, built["metadata"], dry_run=False)
        self.assertEqual((cmds.ls(built["metadata"], uuid=True) or [None])[0], module_uuid)
        self.assertTrue(cmds.objExists(built["metadata"]))
        self.assertTrue(cmds.objExists("L_arm_IKH"))
        self.assertFalse(any(node.startswith("MRT_BACKUP_") for node in cmds.ls(long=True) or []))

    def test_rebuild_cleanup_failure_keeps_verified_module_and_reports_backups(self):
        cmds.select(clear=True)
        guides = [cmds.joint(name=name, position=position) for name, position in (
            ("L_shoulder_JNT", (0, 0, 0)), ("L_elbow_JNT", (3, 2, 0)),
            ("L_wrist_JNT", (6, 0, 1)))]
        built = build_arm(cmds, guides, self.controls, self.skeleton, self.systems, control_size=0.4)

        def delete_one_backup_then_fail(cmds_arg, renamed):
            metadata_backup = next(item[2] for item in renamed if item[1] == built["metadata"])
            cmds_arg.delete(metadata_backup)
            raise RuntimeError("injected partial old-module cleanup failure")

        with patch("maya_rig_toolkit.modules.module_rebuild._delete_owned_backups",
                   side_effect=delete_one_backup_then_fail):
            result = rebuild_module(cmds, built["metadata"], dry_run=False)

        self.assertTrue(result["rebuilt"])
        self.assertTrue(result["verified"])
        self.assertFalse(result["cleanupComplete"])
        self.assertIn("injected partial old-module cleanup failure",
                      result["cleanupWarnings"][0]["reason"])
        self.assertTrue(result["cleanupWarnings"][0]["remainingBackupNodes"])
        self.assertTrue(cmds.objExists("L_arm_MODULE_META"))
        self.assertTrue(cmds.objExists("L_arm_IKH"))

    def test_hierarchy_builds_master_controls_and_uniform_scale(self):
        cmds.file(new=True, force=True)
        result = build_hierarchy(cmds)
        self.assertEqual(validate_control_hierarchy(cmds), [])
        names = result["masterControls"]
        expected = ("M_root", "M_motion", "M_cog")
        self.assertEqual(tuple(names), expected)
        self.assertEqual(tuple(names.values()), tuple(base + "_CTL" for base in expected))
        self.assertEqual(cmds.listRelatives(names["M_root"], parent=True)[0], "M_root_OFFSET_GRP")
        self.assertEqual(cmds.listRelatives("M_root_OFFSET_GRP", parent=True)[0], "M_root_PLACEMENT_GRP")
        self.assertEqual(cmds.listRelatives("M_motion_PLACEMENT_GRP", parent=True)[0], "M_root_CTL")
        self.assertFalse(cmds.objExists("M_global_CTL"))
        self.assertFalse(cmds.objExists("M_pelvis_CTL"))
        root_control = names["M_root"]
        cmds.setAttr(root_control + ".scaleX", 1.75)
        self.assertAlmostEqual(cmds.getAttr(root_control + ".scaleY"), 1.75)
        self.assertAlmostEqual(cmds.getAttr(root_control + ".scaleZ"), 1.75)
        for group in ("SKELETON_GRP", "ENVELOPE_GRP", "SYSTEMS_GRP", "GEOMETRY_GRP"):
            self.assertAlmostEqual(cmds.getAttr(group + ".scaleX"), 1.75)
            self.assertAlmostEqual(cmds.getAttr(group + ".scaleY"), 1.75)
            self.assertAlmostEqual(cmds.getAttr(group + ".scaleZ"), 1.75)
        geometry = cmds.group(empty=True, name="scaleProbe_GRP", parent="GEOMETRY_GRP")
        cmds.setAttr(geometry + ".translateX", 1.0)
        cmds.setAttr(names["M_root"] + ".translateX", 1.0)
        cmds.setAttr(names["M_motion"] + ".translateX", 2.0)
        world_x = cmds.xform(geometry, query=True, worldSpace=True, translation=True)[0]
        self.assertAlmostEqual(world_x, 6.25, places=4)

    def test_validator_checks_compact_root_uniform_scale_and_group_links(self):
        cmds.file(new=True, force=True)
        result = build_hierarchy(cmds)
        root_control = result["masterControls"]["M_root"]
        scale_issues = [item for item in validate_scene(cmds)
                        if item.get("category") == "global_scale"]
        self.assertEqual(scale_issues, [])

        cmds.disconnectAttr(root_control + ".scaleX", root_control + ".scaleY")
        cmds.setAttr(root_control + ".scaleY", 2.0)
        scale_issues = [item for item in validate_scene(cmds)
                        if item.get("category") == "global_scale"]
        self.assertTrue(any(item["severity"] == "ERROR" and
                            item["node"].endswith("M_root_CTL.scaleY") for item in scale_issues), scale_issues)

    def test_uniform_scale_validator_resolves_namespaced_master_controls(self):
        cmds.file(new=True, force=True)
        cmds.namespace(add="charA")
        rig = cmds.group(empty=True, name="charA:CHARACTER_RIG_GRP")
        controls = cmds.group(empty=True, name="charA:CONTROLS_GRP", parent=rig)
        master = cmds.group(empty=True, name="charA:M_root_CTL", parent=controls)
        for axis in "YZ":
            cmds.connectAttr(master + ".scaleX", master + ".scale" + axis)
        for role in ("SKELETON_GRP", "ENVELOPE_GRP", "SYSTEMS_GRP", "GEOMETRY_GRP"):
            group = cmds.group(empty=True, name="charA:" + role, parent=rig)
            for axis in "XYZ":
                cmds.connectAttr(master + ".scaleX", group + ".scale" + axis)
        report = []
        _validate_uniform_scale(cmds, report)
        self.assertEqual(report, [])

    def test_validator_warns_when_scaffold_output_group_scale_link_is_missing(self):
        cmds.file(new=True, force=True)
        result = build_hierarchy(cmds)
        root_control = result["masterControls"]["M_root"]
        cmds.disconnectAttr(root_control + ".scaleX", "SYSTEMS_GRP.scaleZ")
        scale_issues = [item for item in validate_scene(cmds)
                        if item.get("category") == "global_scale"]
        self.assertTrue(any(item["severity"] == "WARNING" and
                            item["node"] == "|CHARACTER_RIG_GRP|SYSTEMS_GRP.scaleZ"
                            for item in scale_issues), scale_issues)

    def test_spine_reuses_user_pelvis_control_without_name_collision(self):
        cmds.file(new=True, force=True)
        build_hierarchy(cmds)
        pelvis_control = cmds.group(empty=True, name="M_pelvis_CTL", parent="CONTROLS_GRP")
        guides = []
        for name, position in (("M_pelvis_JNT", (0, 0, 0)),
                               ("M_spine01_JNT", (0, 2, 0)),
                               ("M_spine02_JNT", (0, 4, 0)),
                               ("M_spine03_JNT", (0, 6, 0)),
                               ("M_chest_JNT", (0, 8, 0))):
            guides.append(cmds.joint(name=name, position=position))
        result = build_spine(cmds, guides, controls={"pelvis": "M_pelvis_CTL"})
        self.assertEqual(result["controls"]["pelvis"], "M_pelvis_CTL")
        self.assertTrue(cmds.objExists("M_spineMid_CTL"))
        self.assertTrue(cmds.objExists("M_chest_CTL"))
        self.assertEqual(cmds.listRelatives("M_pelvis_CTL", parent=True)[0], "CONTROLS_GRP")
        rebuilt = rebuild_module(cmds, result["metadata"], dry_run=False)
        self.assertTrue(rebuilt["verified"])
        self.assertTrue(cmds.objExists("M_pelvis_CTL"))
        self.assertTrue(cmds.objExists("M_spineMid_CTL"))

    def test_env_bridge_preserves_bind_rest_and_skin_influences_and_rebuilds(self):
        cmds.select(clear=True)
        positions = ((0, 8, 0), (0, 4, 0), (1, 0, 0))
        drivers = []
        envs = []
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_DRV_JNT", "L_elbow_DRV_JNT", "L_wrist_DRV_JNT"), positions)):
            if index:
                cmds.select(drivers[-1], replace=True)
            drivers.append(cmds.joint(name=name, position=position))
        cmds.select(clear=True)
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_ENV", "L_elbow_ENV", "L_wrist_ENV"), positions)):
            if index:
                cmds.select(envs[-1], replace=True)
            envs.append(cmds.joint(name=name, position=position))
        mesh = cmds.polyCube(name="envBridge_GEO")[0]
        skin = cmds.skinCluster(envs, mesh, toSelectedBones=True, name="envBridge_skinCluster")[0]
        matrices = [cmds.xform(node, query=True, worldSpace=True, matrix=True) for node in envs]
        translates = [cmds.getAttr(node + ".translate")[0] for node in envs]
        orientations = [cmds.getAttr(node + ".jointOrient")[0] for node in envs]
        influences = cmds.skinCluster(skin, query=True, influence=True)
        result = build_env_bridge(cmds, drivers, envs, module="L_arm_ENV_BRIDGE")
        self.assertTrue(result["restMatricesPreserved"])
        self.assertEqual(cmds.skinCluster(skin, query=True, influence=True), influences)
        self.assertEqual([cmds.getAttr(node + ".translate")[0] for node in envs], translates)
        self.assertEqual([cmds.getAttr(node + ".jointOrient")[0] for node in envs], orientations)
        for before, node in zip(matrices, envs):
            self.assertTrue(self._matrix_equal(before, cmds.xform(node, query=True, worldSpace=True, matrix=True)))
        self.assertTrue(preview_rebuild(cmds, result["metadata"])["canRebuild"])
        rebuilt = rebuild_module(cmds, result["metadata"], dry_run=False)
        self.assertTrue(rebuilt["verified"])
        self.assertTrue(all(cmds.objExists(node) for node in rebuilt["createdNodes"]))
        self.assertEqual(cmds.skinCluster(skin, query=True, influence=True), influences)

    def test_env_bridge_failure_before_metadata_cleans_owned_constraints_only(self):
        cmds.select(clear=True)
        positions = ((0, 8, 0), (0, 4, 0), (1, 0, 0))
        drivers, envs = [], []
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_DRV_JNT", "L_elbow_DRV_JNT", "L_wrist_DRV_JNT"), positions)):
            if index:
                cmds.select(drivers[-1], replace=True)
            drivers.append(cmds.joint(name=name, position=position))
        cmds.select(clear=True)
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_ENV", "L_elbow_ENV", "L_wrist_ENV"), positions)):
            if index:
                cmds.select(envs[-1], replace=True)
            envs.append(cmds.joint(name=name, position=position))
        mesh = cmds.polyCube(name="envBridgeRollback_GEO")[0]
        skin = cmds.skinCluster(envs, mesh, toSelectedBones=True,
                                name="envBridgeRollback_skinCluster")[0]
        influences = cmds.skinCluster(skin, query=True, influence=True)
        original_lookup = skin_clusters_for_joint
        calls = {"count": 0}

        def changed_skin_lookup(cmds_arg, joint):
            calls["count"] += 1
            result = original_lookup(cmds_arg, joint)
            if calls["count"] > len(envs) * 3:
                return list(result) + ["injectedSkinChange"]
            return result

        with patch("maya_rig_toolkit.modules.env_bridge.skin_clusters_for_joint",
                   side_effect=changed_skin_lookup):
            with self.assertRaisesRegex(RuntimeError, "skinCluster 연결이 변경되었습니다"):
                build_env_bridge(cmds, drivers, envs, module="L_arm_ENV_BRIDGE")

        self.assertFalse(cmds.objExists("L_arm_ENV_BRIDGE_MODULE_META"))
        self.assertFalse(any(cmds.objExists(name) for name in (
            "L_shoulder_ENV_bridge_orientConstraint",
            "L_elbow_ENV_bridge_orientConstraint",
            "L_wrist_ENV_bridge_orientConstraint")))
        self.assertEqual(cmds.skinCluster(skin, query=True, influence=True), influences)

    def test_env_bridge_failure_after_metadata_creation_cleans_metadata_and_constraints(self):
        cmds.select(clear=True)
        positions = ((0, 8, 0), (0, 4, 0), (1, 0, 0))
        drivers, envs = [], []
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_DRV_JNT", "L_elbow_DRV_JNT", "L_wrist_DRV_JNT"), positions)):
            if index:
                cmds.select(drivers[-1], replace=True)
            drivers.append(cmds.joint(name=name, position=position))
        cmds.select(clear=True)
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_ENV", "L_elbow_ENV", "L_wrist_ENV"), positions)):
            if index:
                cmds.select(envs[-1], replace=True)
            envs.append(cmds.joint(name=name, position=position))
        env_matrices = [cmds.xform(node, query=True, worldSpace=True, matrix=True)
                        for node in envs]

        @contextmanager
        def fail_on_undo_chunk_close(*_args, **_kwargs):
            yield
            raise RuntimeError("injected undo chunk close failure")

        with patch("maya_rig_toolkit.modules.env_bridge.undo_chunk", fail_on_undo_chunk_close):
            with self.assertRaisesRegex(RuntimeError, "injected undo chunk close failure"):
                build_env_bridge(cmds, drivers, envs, module="L_arm_ENV_BRIDGE",
                                 require_skin_influences=False)

        self.assertFalse(cmds.objExists("L_arm_ENV_BRIDGE_MODULE_META"))
        self.assertFalse(any(cmds.objExists(name) for name in (
            "L_shoulder_ENV_bridge_orientConstraint",
            "L_elbow_ENV_bridge_orientConstraint",
            "L_wrist_ENV_bridge_orientConstraint")))
        for expected, node in zip(env_matrices, envs):
            self.assertTrue(self._matrix_equal(
                expected, cmds.xform(node, query=True, worldSpace=True, matrix=True)))

    def test_env_bridge_preflight_blocks_existing_driver_feedback_cycle_read_only(self):
        cmds.select(clear=True)
        positions = ((0, 8, 0), (0, 4, 0), (1, 0, 0))
        drivers, envs = [], []
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_DRV_JNT", "L_elbow_DRV_JNT", "L_wrist_DRV_JNT"), positions)):
            if index:
                cmds.select(drivers[-1], replace=True)
            drivers.append(cmds.joint(name=name, position=position))
        cmds.select(clear=True)
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_ENV", "L_elbow_ENV", "L_wrist_ENV"), positions)):
            if index:
                cmds.select(envs[-1], replace=True)
            envs.append(cmds.joint(name=name, position=position))
        mesh = cmds.polyCube(name="envBridgeCycle_GEO")[0]
        skin = cmds.skinCluster(envs, mesh, toSelectedBones=True,
                                name="envBridgeCycle_skinCluster")[0]
        cmds.connectAttr(envs[0] + ".rotateX", drivers[0] + ".rotateX", force=False)
        before_nodes = cmds.ls(dag=True, long=True) or []
        before_influences = cmds.skinCluster(skin, query=True, influence=True)

        with self.assertRaisesRegex(RuntimeError, "DG/DAG 의존성 순환"):
            preflight_env_bridge(cmds, drivers, envs)

        self.assertEqual(before_nodes, cmds.ls(dag=True, long=True) or [])
        self.assertTrue(cmds.isConnected(envs[0] + ".rotateX", drivers[0] + ".rotateX"))
        self.assertEqual(cmds.skinCluster(skin, query=True, influence=True), before_influences)
        self.assertFalse(cmds.objExists("L_shoulder_ENV_bridge_orientConstraint"))

    def test_env_bridge_preflight_blocks_env_dag_ancestor_feedback(self):
        cmds.select(clear=True)
        positions = ((0, 8, 0), (0, 4, 0), (1, 0, 0))
        envs = []
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_ENV", "L_elbow_ENV", "L_wrist_ENV"), positions)):
            if index:
                cmds.select(envs[-1], replace=True)
            envs.append(cmds.joint(name=name, position=position))
        cmds.select(envs[0], replace=True)
        drivers = [cmds.joint(name="L_shoulder_DRV_JNT", position=positions[0])]
        for index, name in enumerate(("L_elbow_DRV_JNT", "L_wrist_DRV_JNT"), start=1):
            cmds.select(drivers[-1], replace=True)
            drivers.append(cmds.joint(name=name, position=positions[index]))
        before_nodes = cmds.ls(dag=True, long=True) or []

        with self.assertRaisesRegex(RuntimeError, "DAG 조상"):
            preflight_env_bridge(cmds, drivers, envs, require_skin_influences=False)

        self.assertEqual(before_nodes, cmds.ls(dag=True, long=True) or [])
        self.assertEqual((cmds.listRelatives(drivers[0], parent=True, fullPath=True) or [None])[0],
                         cmds.ls(envs[0], long=True)[0])

    def test_env_bridge_preflight_blocks_feedback_through_driver_parent_transform(self):
        cmds.select(clear=True)
        positions = ((0, 8, 0), (0, 4, 0), (1, 0, 0))
        envs = []
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_ENV", "L_elbow_ENV", "L_wrist_ENV"), positions)):
            if index:
                cmds.select(envs[-1], replace=True)
            envs.append(cmds.joint(name=name, position=position))
        cmds.select(clear=True)
        drivers = []
        for index, (name, position) in enumerate(zip(
                ("L_shoulder_DRV_JNT", "L_elbow_DRV_JNT", "L_wrist_DRV_JNT"), positions)):
            if index:
                cmds.select(drivers[-1], replace=True)
            drivers.append(cmds.joint(name=name, position=position))
        driver_space = cmds.group(empty=True, name="L_driverSpace_GRP")
        cmds.parent(drivers[0], driver_space, absolute=True)
        cmds.connectAttr(envs[0] + ".rotateY", driver_space + ".rotateY", force=False)
        before_nodes = cmds.ls(dag=True, long=True) or []

        with self.assertRaisesRegex(RuntimeError, "DG/DAG 의존성 순환"):
            preflight_env_bridge(cmds, drivers, envs, require_skin_influences=False)

        self.assertEqual(before_nodes, cmds.ls(dag=True, long=True) or [])
        self.assertTrue(cmds.isConnected(envs[0] + ".rotateY", driver_space + ".rotateY"))
        self.assertFalse(cmds.objExists("L_shoulder_ENV_bridge_orientConstraint"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
