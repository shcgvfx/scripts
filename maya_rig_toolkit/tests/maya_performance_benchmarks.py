"""Informational Maya 2027 benchmarks for common toolkit read operations.

Run only in a disposable mayapy process. Results are measurements, not pass/fail
thresholds, because Maya hardware and scene complexity vary between machines.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import platform
import statistics
import sys
import time
from pathlib import Path

import maya.standalone

try:
    maya.standalone.initialize(name="python")
except RuntimeError:
    # The module may be imported in an already initialized mayapy process.
    pass

import maya.cmds as cmds

from maya_rig_toolkit.core.joint_chain import selected_joint_hierarchy
from maya_rig_toolkit.modules.rest_manager import capture_snapshot
from maya_rig_toolkit.modules.rig_validator import validate_scene
from maya_rig_toolkit.modules.scene_snapshot import capture_selection


def _measure(function, repeats: int) -> dict:
    samples = []
    for _ in range(repeats):
        started = time.perf_counter()
        function()
        samples.append(time.perf_counter() - started)
    return {
        "repeats": repeats,
        "seconds": [round(value, 6) for value in samples],
        "medianSeconds": round(statistics.median(samples), 6),
        "minimumSeconds": round(min(samples), 6),
        "maximumSeconds": round(max(samples), 6),
    }


def _build_disposable_scene(joint_count: int) -> tuple[str, list[str]]:
    cmds.file(new=True, force=True)
    root = cmds.group(empty=True, name="M_benchmark_GRP")
    joints = []
    for index in range(joint_count):
        joint = cmds.createNode(
            "joint", name="M_benchmark%04d_JNT" % index, parent=root)
        cmds.setAttr(joint + ".translateY", 1.0)
        joints.append(cmds.ls(joint, long=True)[0])
    return cmds.ls(root, long=True)[0], joints


def _assert_disposable_empty_scene() -> None:
    """Refuse to reset any opened or modified Maya batch scene."""
    scene_path = cmds.file(query=True, sceneName=True) or ""
    is_modified = bool(cmds.file(query=True, modified=True))
    if scene_path or is_modified:
        raise RuntimeError(
            "저장 경로가 있거나 수정된 batch scene에서는 benchmark를 실행하지 않습니다. "
            "새 mayapy 프로세스에서 실행하세요. (scene=%r, modified=%s)" %
            (scene_path, is_modified))


def run_benchmarks(counts=(100, 500, 1000), repeats=3) -> dict:
    """Measure validator, rest capture, Outliner snapshot and selection scan."""
    if not cmds.about(batch=True):
        raise RuntimeError(
            "이 성능 측정은 사용자 씬을 초기화하지 않도록 mayapy batch에서만 실행합니다.")
    _assert_disposable_empty_scene()
    if repeats < 1 or any(count < 1 for count in counts):
        raise ValueError("joint 수와 반복 횟수는 1 이상이어야 합니다.")

    results = []
    for count in counts:
        root, joints = _build_disposable_scene(count)
        cmds.select(root, replace=True)
        selected_count = len(selected_joint_hierarchy(cmds))
        if selected_count != count:
            raise RuntimeError("성능 fixture joint 수가 일치하지 않습니다: %d != %d" %
                               (selected_count, count))

        results.append({
            "jointCount": count,
            "dagNodeCount": count + 1,
            "selectionHierarchy": _measure(
                lambda: selected_joint_hierarchy(cmds), repeats),
            "rigValidation": _measure(lambda: validate_scene(cmds), repeats),
            "restSnapshotCapture": _measure(
                lambda: capture_snapshot(
                    cmds, joints=joints, rig_id="benchmark",
                    module_id="rest_capture", allow_pose=True), repeats),
            "categorizedSceneSnapshotCapture": _measure(
                lambda: capture_selection(
                    cmds, selection=[root], include_skin_weights=False), repeats),
        })

    return {
        "schemaVersion": 1,
        "capturedAtUtc": datetime.now(timezone.utc).isoformat(),
        "mayaVersion": cmds.about(version=True),
        "pythonVersion": sys.version,
        "platform": platform.platform(),
        "batchMode": bool(cmds.about(batch=True)),
        "scenePolicy": "Only disposable batch scenes were created; no artist scene is saved.",
        "thresholdPolicy": "Informational; no hardware-independent pass/fail threshold.",
        "results": results,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", nargs="+", type=int, default=(100, 500, 1000))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    result = run_benchmarks(args.counts, args.repeats)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
