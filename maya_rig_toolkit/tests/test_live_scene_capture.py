"""External tests for the read-only live Maya DAG capture helper."""
from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from validation.capture_live_maya_scene import capture_scene


class LiveSceneCaptureTests(unittest.TestCase):
    def test_writes_dag_and_skin_inventory_without_scene_edits(self) -> None:
        root = "|CHARACTER_RIG_GRP"
        controls = root + "|CONTROLS_GRP"
        env = root + "|ENVELOPE_GRP"
        env_joint = env + "|M_root_ENV"
        children = {root: [controls, env], controls: [], env: [env_joint], env_joint: []}
        dag_paths = [root, controls, env, env_joint]
        constraint = "M_root_ENV_parentConstraint1"

        def ls(*, assemblies=False, long=False, type=None, dag=False):
            if assemblies:
                return [root]
            if type == "skinCluster":
                return ["body_skinCluster"]
            if dag:
                return dag_paths
            if long and not assemblies:
                return dag_paths + [constraint, "body_skinCluster"]
            return []

        def list_relatives(node, *, children=False, fullPath=False):
            return children_map.get(node, [])

        children_map = children

        def skin_cluster(node, *, query=False, geometry=False, influence=False):
            if geometry:
                return ["|CHARACTER_RIG_GRP|GEOMETRY_GRP|body_GEO"]
            if influence:
                return ["|CHARACTER_RIG_GRP|ENVELOPE_GRP|M_root_ENV"]
            return []

        fake_cmds = types.ModuleType("maya.cmds")
        fake_cmds.ls = ls
        fake_cmds.listRelatives = list_relatives
        fake_cmds.nodeType = lambda node: (
            "joint" if node == env_joint else
            "parentConstraint" if node == constraint else
            "skinCluster" if node == "body_skinCluster" else "transform"
        )
        fake_cmds.skinCluster = skin_cluster
        fake_cmds.about = lambda **kwargs: True if kwargs.get("batch") else "2027"
        fake_cmds.file = lambda **kwargs: "fixture.mb"
        fake_cmds.namespaceInfo = lambda **kwargs: ":"
        fake_maya = types.ModuleType("maya")
        fake_maya.cmds = fake_cmds

        with TemporaryDirectory() as directory:
            output = Path(directory) / "scene.json"
            with patch.dict(sys.modules, {"maya": fake_maya, "maya.cmds": fake_cmds}):
                summary = capture_scene(str(output))

            payload = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(summary["dagNodeCount"], 4)
        self.assertEqual(summary["skinClusterCount"], 1)
        self.assertEqual(payload["rootPaths"], [root])
        self.assertEqual(payload["captureMode"], "maya_batch")
        self.assertFalse(payload["liveInteractiveScene"])
        self.assertEqual(payload["dagNodeTypeCounts"], {"joint": 1, "transform": 3})
        self.assertEqual(payload["dependencyNodeCount"], 2)
        self.assertEqual(payload["dependencyNodeTypeCounts"],
                         {"parentConstraint": 1, "skinCluster": 1})
        self.assertEqual(payload["skinClusters"][0]["influences"],
                         ["|CHARACTER_RIG_GRP|ENVELOPE_GRP|M_root_ENV"])
        self.assertFalse(payload["sceneModifiedByCapture"])


if __name__ == "__main__":
    unittest.main()
