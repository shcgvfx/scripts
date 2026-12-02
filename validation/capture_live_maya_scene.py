"""Capture a read-only DAG inventory from the interactive Maya session.

Run this in Maya's Script Editor or dispatch ``capture_scene`` through an
already configured local Maya command port. The script never changes the scene.
"""
from __future__ import annotations

import json
import os
import tempfile
from collections import Counter
from datetime import datetime, timezone
from typing import Any


def capture_scene(output_path: str | None = None) -> dict[str, Any]:
    """Write an inventory of DAG nodes and skin influences without editing Maya."""
    import maya.cmds as cmds

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if output_path is None:
        output_path = os.path.join(
            project_root, "validation", "results", "live_maya_scene_graph.json"
        )

    records: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    dag_paths = set(cmds.ls(dag=True, long=True) or [])

    def visit(path: str, parent: str | None) -> None:
        node_type = cmds.nodeType(path)
        children = cmds.listRelatives(path, children=True, fullPath=True) or []
        children = [child for child in children if child in dag_paths]
        records.append(
            {
                "path": path,
                "name": path.rsplit("|", 1)[-1],
                "type": node_type,
                "parent": parent,
                "children": list(children),
            }
        )
        counts[node_type] += 1
        for child in children:
            visit(child, path)

    roots = [root for root in (cmds.ls(assemblies=True, long=True) or [])
             if root in dag_paths]
    for root in roots:
        visit(root, None)

    skin_clusters = []
    for node in cmds.ls(type="skinCluster") or []:
        skin_clusters.append(
            {
                "name": node,
                "geometry": cmds.skinCluster(node, query=True, geometry=True) or [],
                "influences": cmds.skinCluster(node, query=True, influence=True) or [],
            }
        )

    dependency_nodes = [node for node in (cmds.ls(long=True) or [])
                        if node not in dag_paths]
    dependency_counts: Counter[str] = Counter(
        cmds.nodeType(node) for node in dependency_nodes
    )

    batch_mode = bool(cmds.about(batch=True))
    payload = {
        "schemaVersion": 1,
        "capturedAtUtc": datetime.now(timezone.utc).isoformat(),
        "mayaVersion": cmds.about(version=True),
        "captureMode": "maya_batch" if batch_mode else "maya_interactive",
        "liveInteractiveScene": not batch_mode,
        "sceneFile": cmds.file(query=True, sceneName=True),
        "currentNamespace": cmds.namespaceInfo(currentNamespace=True),
        "rootPaths": roots,
        "dagNodeCount": len(records),
        "dagNodeTypeCounts": dict(sorted(counts.items())),
        "dagNodes": records,
        "dependencyNodeCount": len(dependency_nodes),
        "dependencyNodeTypeCounts": dict(sorted(dependency_counts.items())),
        "dependencyNodes": [
            {"name": node, "type": cmds.nodeType(node)} for node in dependency_nodes
        ],
        "skinClusters": skin_clusters,
        "sceneModifiedByCapture": False,
    }

    output_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(output_dir, exist_ok=True)
    handle, temporary_path = tempfile.mkstemp(
        prefix=".live_maya_scene_graph_", suffix=".tmp", dir=output_dir
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary_path, output_path)
    except Exception:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)
        raise

    return {
        "outputPath": os.path.abspath(output_path),
        "dagNodeCount": len(records),
        "skinClusterCount": len(skin_clusters),
        "mayaVersion": payload["mayaVersion"],
    }
