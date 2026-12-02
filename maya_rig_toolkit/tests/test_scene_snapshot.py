import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from maya_rig_toolkit.modules.scene_snapshot import (
    CATEGORIES, SCHEMA_VERSION, load_package, preview_apply, save_package,
    scope_package_to_selection, _connection_records, filter_package_categories,
)


class _SelectionCmds:
    def __init__(self):
        self.selection = ["|rig|renamedJoint_JNT"]
        self.uuids = {
            "|rig": "root-uuid",
            "|rig|renamedJoint_JNT": "joint-uuid",
            "|rig|renamedJoint_JNT|renamedHand_CTL": "control-uuid",
        }
        self.descendants = {
            "|rig": ["|rig|renamedJoint_JNT", "|rig|renamedJoint_JNT|renamedHand_CTL"],
            "|rig|renamedJoint_JNT": ["|rig|renamedJoint_JNT|renamedHand_CTL"],
        }

    def ls(self, item=None, **kwargs):
        if kwargs.get("selection"):
            return list(self.selection)
        if kwargs.get("uuid"):
            return [self.uuids[item]] if item in self.uuids else []
        return [item] if item in self.uuids else []

    def listRelatives(self, node, **kwargs):
        return self.descendants.get(node, [])

    def objectType(self, node, **kwargs):
        return node.startswith("|")


class _DependencyNodeSelectionCmds(_SelectionCmds):
    def __init__(self):
        super().__init__()
        self.selection = ["constraint1"]
        self.uuids["constraint1"] = "constraint-uuid"

    def listRelatives(self, node, **kwargs):
        if node == "constraint1":
            raise AssertionError("Dependency nodes must not be queried for DAG descendants")
        return super().listRelatives(node, **kwargs)

    def objectType(self, node, **kwargs):
        return node.startswith("|")


class _ReferencedNodeCmds:
    def ls(self, item=None, **kwargs):
        if kwargs.get("uuid"):
            return []
        return [item] if item == "|referenceNS|M_referenced_CTL" else []

    def nodeType(self, node):
        return "transform"

    def referenceQuery(self, node, **kwargs):
        return True


class SceneSnapshotPackageTests(unittest.TestCase):
    def test_category_filter_keeps_only_selected_categories_and_connection_records(self):
        snapshot = {"roots": ["|rig"], "categories": {
            category: [{"name": category}] for category in CATEGORIES
        }}
        filtered = filter_package_categories(snapshot, ["controllers", "connections"])
        self.assertEqual(filtered["categories"]["controllers"], [{"name": "controllers"}])
        self.assertEqual(filtered["categories"]["connections"], [{"name": "connections"}])
        self.assertTrue(all(not filtered["categories"][category]
                            for category in CATEGORIES if category not in {"controllers", "connections"}))
        self.assertEqual(filtered["includedCategories"], ["controllers", "connections"])
        self.assertEqual(snapshot["categories"]["joints"], [{"name": "joints"}])

    def test_category_filter_rejects_empty_or_unknown_categories(self):
        snapshot = {"categories": {category: [] for category in CATEGORIES}}
        with self.assertRaisesRegex(ValueError, "하나 이상"):
            filter_package_categories(snapshot, [])
        with self.assertRaisesRegex(ValueError, "알 수 없는"):
            filter_package_categories(snapshot, ["notARealCategory"])

    def test_category_only_package_round_trips_with_other_categories_empty(self):
        snapshot = {"schemaVersion": SCHEMA_VERSION, "packageType": "maya_scene_snapshot",
                    "roots": ["|rig"], "skinWeightFiles": [],
                    "categories": {category: [] for category in CATEGORIES}}
        snapshot["categories"]["controllers"] = [{"name": "|rig|M_root_CTL"}]
        filtered = filter_package_categories(snapshot, ["controllers"])
        with tempfile.TemporaryDirectory() as directory:
            path = save_package(None, filtered, str(Path(directory) / "controller_only.mrtpkg"))
            loaded = load_package(path)
        self.assertEqual(loaded["includedCategories"], ["controllers"])
        self.assertEqual(loaded["categories"]["controllers"], [{"name": "|rig|M_root_CTL"}])
        self.assertTrue(all(not loaded["categories"][category]
                            for category in CATEGORIES if category != "controllers"))

    def test_snapshot_restore_preflight_blocks_referenced_nodes(self):
        node = "|referenceNS|M_referenced_CTL"
        snapshot = {"categories": {"controllers": [{
            "name": node, "uuid": None, "type": "transform", "userAttributes": {},
        }]}}
        report = preview_apply(_ReferencedNodeCmds(), snapshot, ["controllers"])
        self.assertFalse(report["canApply"])
        self.assertTrue(any("reference 소속" in item["reason"] for item in report["issues"]))

    def test_selection_scope_uses_uuid_and_includes_connected_dg_records(self):
        snapshot = {"categories": {
            "joints": [{"name": "|oldRig|oldJoint", "uuid": "joint-uuid"}],
            "controllers": [{"name": "|oldRig|oldJoint|oldHand_CTL", "uuid": "control-uuid"}],
            "constraints": [{"name": "oldConstraint", "uuid": "constraint-uuid",
                             "connectionSignature": [{"otherUuid": "joint-uuid"}]}],
            "skinClusters": [{"name": "skinCluster1", "uuid": "skin-uuid",
                              "connectionSignature": [{"otherUuid": "joint-uuid"}]}],
            "dgNodes": [{"name": "oldUtility", "uuid": "utility-uuid",
                          "connectionSignature": [{"otherUuid": "control-uuid"}]},
                         {"name": "unrelatedUtility", "uuid": "unrelated-uuid",
                          "connectionSignature": [{"otherUuid": "outside-uuid"}]}],
            "dagNodes": [{"name": "|outside", "uuid": "outside-uuid"}],
        }}
        scoped = scope_package_to_selection(_SelectionCmds(), snapshot)
        self.assertEqual([r["uuid"] for r in scoped["categories"]["joints"]], ["joint-uuid"])
        self.assertEqual([r["uuid"] for r in scoped["categories"]["controllers"]], ["control-uuid"])
        self.assertEqual([r["uuid"] for r in scoped["categories"]["constraints"]], ["constraint-uuid"])
        self.assertEqual([r["uuid"] for r in scoped["categories"]["skinClusters"]], ["skin-uuid"])
        self.assertEqual([r["uuid"] for r in scoped["categories"]["dgNodes"]], ["utility-uuid"])
        self.assertEqual(scoped["categories"]["dagNodes"], [])
        self.assertEqual(snapshot["categories"]["dgNodes"][1]["uuid"], "unrelated-uuid")

    def test_selection_scope_accepts_direct_dependency_node_selection(self):
        snapshot = {"categories": {"constraints": [{"name": "constraint1",
                                                       "uuid": "constraint-uuid"}]}}
        scoped = scope_package_to_selection(_DependencyNodeSelectionCmds(), snapshot)
        self.assertEqual(scoped["selectionScope"]["roots"], ["constraint1"])
        self.assertEqual(scoped["categories"]["constraints"],
                         snapshot["categories"]["constraints"])

    def test_empty_selection_refuses_whole_package_scope(self):
        cmds = _SelectionCmds()
        cmds.selection = []
        snapshot = {"categories": {"joints": [{"uuid": "one"}],
                                   "controllers": [{"uuid": "two"}]}}
        with self.assertRaisesRegex(ValueError, "Outliner.*선택"):
            scope_package_to_selection(cmds, snapshot)
        with self.assertRaisesRegex(ValueError, "Outliner.*선택"):
            scope_package_to_selection(cmds, snapshot, selection=[])

    def test_connection_records_are_directional_and_deduplicated(self):
        records = {
            "controllers": [{"name": "|rig|source_CTL", "uuid": "source",
                             "connectionSignature": [{"direction": "outgoing", "localAttribute": "translateX",
                                                      "otherUuid": "destination", "otherNode": "|rig|destination",
                                                      "otherAttribute": "translateY"}]}],
            "dgNodes": [{"name": "|rig|destination", "uuid": "destination",
                         "connectionSignature": [{"direction": "incoming", "localAttribute": "translateY",
                                                  "otherUuid": "source", "otherNode": "|rig|source_CTL",
                                                  "otherAttribute": "translateX"}]}],
        }
        edges = _connection_records(records)
        self.assertEqual(len(edges), 1)
        self.assertEqual(edges[0]["sourceUuid"], "source")
        self.assertEqual(edges[0]["destinationUuid"], "destination")
        self.assertEqual(edges[0]["sourceAttribute"], "translateX")
        self.assertEqual(edges[0]["destinationAttribute"], "translateY")

    def test_selection_scope_keeps_connection_when_either_endpoint_is_selected(self):
        snapshot = {"categories": {"connections": [
            {"category": "connections", "sourceUuid": "joint-uuid", "destinationUuid": "utility-uuid"},
            {"category": "connections", "sourceUuid": "outside-uuid", "destinationUuid": "unrelated-uuid"},
        ]}}
        scoped = scope_package_to_selection(_SelectionCmds(), snapshot)
        self.assertEqual(scoped["categories"]["connections"], [snapshot["categories"]["connections"][0]])

    def test_old_package_without_connection_category_loads_as_empty(self):
        snapshot = {"schemaVersion": SCHEMA_VERSION, "packageType": "maya_scene_snapshot",
                    "roots": [], "skinWeightFiles": [], "categories": {"joints": []}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.mrtpkg"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("snapshot.json", json.dumps(snapshot))
            loaded = load_package(str(path))
        self.assertEqual(loaded["categories"]["connections"], [])

    def test_empty_category_package_round_trip(self):
        snapshot = {"schemaVersion": SCHEMA_VERSION, "packageType": "maya_scene_snapshot",
                    "roots": ["|rig"], "skinWeightFiles": [],
                    "categories": {key: [] for key in CATEGORIES}}
        with tempfile.TemporaryDirectory() as directory:
            path = save_package(None, snapshot, str(Path(directory) / "scene.mrtpkg"))
            loaded = load_package(path)
            self.assertEqual(loaded["roots"], ["|rig"])
            self.assertEqual(set(loaded["categories"]), set(CATEGORIES))

    def test_package_refuses_overwrite(self):
        snapshot = {"schemaVersion": SCHEMA_VERSION, "packageType": "maya_scene_snapshot",
                    "roots": [], "skinWeightFiles": [], "categories": {key: [] for key in CATEGORIES}}
        with tempfile.TemporaryDirectory() as directory:
            path = save_package(None, snapshot, str(Path(directory) / "scene.mrtpkg"))
            with self.assertRaises(FileExistsError):
                save_package(None, snapshot, path)

    def test_failed_package_write_removes_partial_output(self):
        snapshot = {"schemaVersion": SCHEMA_VERSION, "packageType": "maya_scene_snapshot",
                    "roots": [], "skinWeightFiles": [], "categories": {key: [] for key in CATEGORIES}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scene.mrtpkg"
            with patch("maya_rig_toolkit.modules.scene_snapshot.zipfile.ZipFile",
                       side_effect=OSError("simulated archive write failure")):
                with self.assertRaisesRegex(OSError, "simulated archive write failure"):
                    save_package(None, snapshot, str(path))
            self.assertFalse(path.exists())

    def test_invalid_package_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.mrtpkg"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("snapshot.json", json.dumps({"schemaVersion": 99}))
            with self.assertRaises(ValueError):
                load_package(str(path))


if __name__ == "__main__":
    unittest.main()
