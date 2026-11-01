"""Run with Maya 2024 mayapy. Uses only a fresh standalone scene."""
import importlib.util
import json
import math
from pathlib import Path

import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds
import maya.api.OpenMaya as om

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("handcluster", str(BASE / "skeleton/handcluster_dialog.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def run():
    cmds.file(new=True, force=True)
    cmds.undoInfo(state=True)
    handles = []
    for i in range(6):
        mesh = cmds.polyCube()[0]
        cmds.move(i * 3, i * 2, i, mesh)
        handle = cmds.cluster(mesh + ".vtx[*]")[1]
        handles.append(handle)
    tips = dict(zip(module.FINGERS, handles[1:]))
    joints = module.create_hand_skeleton(handles[0], tips)
    assert len(joints) == len(cmds.ls(type="joint")) == 20
    assert len(cmds.listRelatives(joints[0], children=True, type="joint")) == 5
    root_position = om.MVector(cmds.xform(joints[0], q=True, ws=True, t=True))
    for finger in module.FINGERS:
        chain = [j for j in joints if "_" + finger + "_" in j.rsplit("|", 1)[-1]]
        assert len(chain) == (3 if finger == "thumb" else 4)
        base_position = om.MVector(cmds.xform(chain[0], q=True, ws=True, t=True))
        tip_position = om.MVector(cmds.xform(chain[-1], q=True, ws=True, t=True))
        assert abs(math.degrees((base_position - root_position).angle(tip_position - base_position)) - 5) < 1e-6
        for parent, child in zip(chain, chain[1:]):
            assert cmds.listRelatives(child, parent=True, fullPath=True) == [parent]
    cmds.undo()
    assert not cmds.ls(type="joint")
    splits = {f: (7, 3) for f in module.FINGERS}
    segments = {f: (2, 1) if f == "thumb" else (2, 1, 1) for f in module.FINGERS}
    zeros = {f: 0 for f in module.FINGERS}
    joints = module.create_hand_skeleton(handles[0], tips, splits, segments, angles=zeros)
    center = cmds.xform(handles[0], q=True, ws=True, rp=True)
    offset = 1
    for f in module.FINGERS:
        tip = cmds.xform(tips[f], q=True, ws=True, rp=True)
        fractions = (0.3, 0.3 + 0.7 * 2 / 3, 1) if f == "thumb" else (0.3, 0.65, 0.825, 1)
        for t in fractions:
            actual = cmds.xform(joints[offset], q=True, ws=True, t=True)
            expected = [a + (b - a) * t for a, b in zip(center, tip)]
            assert math.dist(actual, expected) < 1e-5
            offset += 1
    before = set(cmds.ls(type="joint"))
    for kwargs in ({"prefix": "hand"}, {"prefix": "invalid", "splits": {"thumb": (0, 5)}},
                   {"prefix": "invalid", "segments": {"index": (1, 1)}}):
        try:
            module.create_hand_skeleton(handles[0], tips, **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid input accepted")
        assert set(cmds.ls(type="joint")) == before
    cmds.select(clear=True)
    existing = cmds.joint()
    cmds.setAttr(existing + ".translate", -2, 1, 3)
    cmds.setAttr(existing + ".jointOrient", 15, 20, 30)
    cmds.setAttr(existing + ".rotate", 5, 10, 15)
    cmds.setAttr(existing + ".scale", 1.2, 0.8, 1.1)
    old_child = cmds.joint(position=(2, 1, 4), absolute=True)
    existing = cmds.ls(existing, long=True)[0]
    old_child = cmds.ls(old_child, long=True)[0]
    saved = {n: cmds.xform(n, q=True, ws=True, matrix=True) for n in (existing, old_child)}
    before = set(cmds.ls(type="joint", long=True))
    new = module.create_hand_skeleton(existing, tips, prefix="reuse", root_mode="joint", angles=zeros)
    assert len(new) == 19
    for f in module.FINGERS:
        branch = next(n for n in new if n.endswith("_" + f + "_01_JNT"))
        assert cmds.listRelatives(branch, parent=True, fullPath=True) == [existing]
        chain = [n for n in new if "_" + f + "_" in n.rsplit("|", 1)[-1]]
        c = cmds.xform(existing, q=True, ws=True, t=True)
        tip = cmds.xform(tips[f], q=True, ws=True, rp=True)
        for i, n in enumerate(chain):
            t = 0.5 + 0.5 * i / (len(chain) - 1)
            assert math.dist(cmds.xform(n, q=True, ws=True, t=True),
                             [a + (b - a) * t for a, b in zip(c, tip)]) < 1e-5
            if i < len(chain) - 1:
                matrix = cmds.xform(n, q=True, ws=True, matrix=True)
                axis = matrix[:3]
                direction = [b - a for a, b in zip(c, tip)]
                dot = sum(a * b for a, b in zip(axis, direction))
                assert dot / (math.sqrt(sum(a*a for a in axis)) * math.dist(c, tip)) > 0.99999
    for n, matrix in saved.items():
        assert cmds.xform(n, q=True, ws=True, matrix=True) == matrix
    cmds.undo()
    assert set(cmds.ls(type="joint", long=True)) == before
    # Numeric triangle checks: actual angle, fixed endpoint, exact length ratio,
    # collinear subdivisions, reverse bend and parallel-reference fallback.
    for angle in (0, 5, -5, 25, -60, 150):
        for split in ((5, 5), (7, 3), (2, 9)):
            points = module.finger_points((1, 2, 3), (11, 2, 3), split, (2, 1, 1),
                                           angle=angle, bend_direction=(1, 0, 0))
            origin, base, tip = om.MVector(1, 2, 3), om.MVector(points[0]), om.MVector(points[-1])
            assert math.dist(points[-1], (11, 2, 3)) < 1e-8
            assert abs(math.degrees((base-origin).angle(tip-base)) - abs(angle)) < 1e-6
            assert abs((tip-base).length() / (base-origin).length() - split[0] / split[1]) < 1e-8
            lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
            assert abs(lengths[0] / lengths[1] - 2) < 1e-8
            assert abs(lengths[1] / lengths[2] - 1) < 1e-8
    angles = dict(zip(module.FINGERS, (5, 10, -15, 20, -25)))
    angled = module.create_hand_skeleton(existing, tips, splits, segments, prefix="angled",
                                         root_mode="joint", angles=angles)
    c = om.MVector(cmds.xform(existing, q=True, ws=True, t=True))
    for finger in module.FINGERS:
        chain = [n for n in angled if "_" + finger + "_" in n.rsplit("|", 1)[-1]]
        points = [om.MVector(cmds.xform(n, q=True, ws=True, t=True)) for n in chain]
        u, v = points[0] - c, points[-1] - points[0]
        assert abs(math.degrees(u.angle(v)) - abs(angles[finger])) < 1e-6
        assert abs(v.length() / u.length() - 7 / 3) < 1e-6
        assert math.dist(tuple(points[-1]), cmds.xform(tips[finger], q=True, ws=True, rp=True)) < 1e-6
    cmds.undo()
    assert set(cmds.ls(type="joint", long=True)) == before
    original_orient = module._orient_existing_branch

    def fail_orientation(*args, **kwargs):
        raise RuntimeError("Injected orientation failure")

    module._orient_existing_branch = fail_orientation
    try:
        try:
            module.create_hand_skeleton(existing, tips, prefix="failure", root_mode="joint")
        except RuntimeError as exc:
            assert "Injected" in str(exc)
        else:
            raise AssertionError("Failure was not triggered")
    finally:
        module._orient_existing_branch = original_orient
    assert set(cmds.ls(type="joint", long=True)) == before
    for n, matrix in saved.items():
        assert cmds.xform(n, q=True, ws=True, matrix=True) == matrix
    return {"status": "passed", "checks": ["20 joints", "five branches and parent-child chains",
            "single undo", "custom split and segment positions", "invalid input leaves scene unchanged",
            "existing rotated/scaled root: 19 new joints at expected positions",
            "existing root and child unchanged", "existing root survives undo and failed creation",
            "default 5 degree bend", "signed bend angles preserve endpoints and length ratios",
            "finger subdivisions remain straight", "per-finger bends under rotated/scaled existing root"]}


if __name__ == "__main__":
    try:
        result = run()
        destination = BASE / "validation/results/handcluster_verification.json"
        destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
    finally:
        maya.standalone.uninitialize()
