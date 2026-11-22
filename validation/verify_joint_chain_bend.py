"""Maya 2024/2027 mayapy verification; operates only in a fresh standalone scene."""
import importlib.util
import json
import math
from pathlib import Path

import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds
import maya.api.OpenMaya as om

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bend", str(BASE / "skeleton/joint_chain_bend_dialog.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def matrices(chains):
    return [cmds.xform(n, q=True, ws=True, matrix=True) for c in chains for n in c]


def same(a, b):
    assert len(a) == len(b)
    assert all(abs(x-y) < 1e-6 for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def run():
    cmds.file(new=True, force=True)
    cmds.undoInfo(state=True)
    parent = cmds.createNode("transform")
    cmds.setAttr(parent + ".rotate", 15, 25, 35)
    cmds.setAttr(parent + ".translate", 1, 2, 3)
    chains = []
    for f in range(5):
        cmds.select(clear=True)
        chain = []
        for i in range(3 if f == 0 else 4):
            chain.append(cmds.joint(position=(i * (i+1), f*3, 0)))
        cmds.joint(chain[0], edit=True, orientJoint="xyz", secondaryAxisOrient="yup", children=True)
        cmds.joint(chain[-1], edit=True, orientJoint="none")
        cmds.parent(chain[0], parent, relative=True)
        chains.append([cmds.ls(n, long=True)[0] for n in chain])
    original = matrices(chains)
    parent_before = cmds.xform(parent, q=True, ws=True, matrix=True)
    nodes_before = set(cmds.ls(long=True))
    jobs = module.capture_chains([n for chain in chains for n in chain])
    chains = [[module._path(uid) for uid in job["ids"]] for job in jobs]
    original = matrices(chains)
    assert len(jobs) == 5
    assert len(module.capture_chains([c[0] for c in chains])) == 5
    overrides = [{"enabled": False, "axis": "x", "angles": [40] * (len(c)-2)} for c in chains]
    defaults = module.resolve_bend_settings(jobs, 7, "z", overrides)
    assert all(s["axis"] == "z" and all(a == 7 for a in s["angles"]) for s in defaults)
    overrides[-1] = {"enabled": True, "axis": "y", "angles": [12] * (len(chains[-1])-2)}
    mixed = module.resolve_bend_settings(jobs, 9, "z", overrides)
    assert all(s["axis"] == "z" and all(a == 9 for a in s["angles"]) for s in mixed[:-1])
    assert mixed[-1] == {"axis": "y", "angles": overrides[-1]["angles"]}
    module.apply_bend(jobs, mixed)
    for job, setting in zip(jobs, mixed):
        points = [om.MVector(module._position(module._path(uid))) for uid in job["ids"]]
        for i, expected in enumerate(setting["angles"], 1):
            actual = math.degrees((points[i]-points[i-1]).angle(points[i+1]-points[i]))
            assert abs(actual - abs(expected)) < 1e-6
        for index in (0, -1):
            assert math.dist(tuple(points[index]), job["points"][index]) < 1e-6
    overrides[-1]["enabled"] = False
    assert module.resolve_bend_settings(jobs, 9, "z", overrides)[-1]["angles"] == [9] * (len(chains[-1])-2)
    module.apply_bend(jobs, reset=True)
    same(original, matrices(chains))
    for axis in ("z", "y"):
        settings = [{"axis": axis, "angles": [3, -2][:len(c)-2]} for c in chains]
        report = module.apply_bend(jobs, settings)
        assert len(report) == 5
        for job, chain, setting in zip(jobs, chains, settings):
            points = [om.MVector(module._position(n)) for n in chain]
            assert math.dist(tuple(points[0]), job["points"][0]) < 1e-6
            assert math.dist(tuple(points[-1]), job["points"][-1]) < 1e-6
            ratios = []
            for i, (a, b) in enumerate(zip(points, points[1:])):
                direction = b-a
                m = cmds.xform(chain[i], q=True, ws=True, matrix=True)
                assert om.MVector(m[:3]).normal() * direction.normal() > 1-1e-6
                ratios.append(direction.length()/math.dist(job["points"][i], job["points"][i+1]))
            assert max(ratios)-min(ratios) < 1e-6
            assert min(ratios) >= 1
            for i, angle in enumerate(setting["angles"], 1):
                measured = math.degrees((points[i]-points[i-1]).angle(points[i+1]-points[i]))
                assert abs(measured-abs(angle)) < 1e-6
        after = matrices(chains)
        module.apply_bend(jobs, settings)
        same(after, matrices(chains))
        module.apply_bend(jobs, reset=True)
        same(original, matrices(chains))
    module.apply_bend(jobs)
    cmds.undo()
    same(original, matrices(chains))
    twist = [{"axis": "x", "angles": [3]*(len(c)-2)} for c in chains]
    module.apply_bend(jobs, twist)
    for job, chain in zip(jobs, chains):
        for n, p in zip(chain, job["points"]):
            assert math.dist(module._position(n), p) < 1e-6
        for i, n in enumerate(chain[1:-1], 1):
            assert abs(cmds.getAttr(n + ".rotateX") - job["local"][i]["rotate"][0] - 3) < 1e-6
    module.apply_bend(jobs, reset=True)
    same(original, matrices(chains))
    cmds.setAttr(chains[-1][1] + ".rotateZ", lock=True)
    try:
        module.apply_bend(jobs)
    except ValueError:
        pass
    else:
        raise AssertionError("Locked joint accepted")
    same(original, matrices(chains))
    cmds.setAttr(chains[-1][1] + ".rotateZ", lock=False)
    original_orientation = module._world_orientation

    def fail(*args, **kwargs):
        raise RuntimeError("Injected failure")

    module._world_orientation = fail
    try:
        try:
            module.apply_bend(jobs)
        except RuntimeError as exc:
            assert "Injected" in str(exc)
        else:
            raise AssertionError("Expected injected failure")
    finally:
        module._world_orientation = original_orientation
    same(original, matrices(chains))
    assert nodes_before == set(cmds.ls(long=True))
    assert cmds.xform(parent, q=True, ws=True, matrix=True) == parent_before
    return {"status": "passed", "checks": ["five chains, three/four joints, rotated ancestor",
            "fixed start/end", "per-joint angles on local Y/Z", "+X aims at child",
            "uniform segment length correction", "repeat Apply is absolute", "Reset restores loaded pose",
            "one-step Undo", "X twist preserves positions", "locked channels reject atomically",
            "runtime failure rolls back", "no new nodes or changes to ancestor",
            "default angle used without copy", "disabled overrides ignored", "enabled override has priority",
            "disabling override restores default", "mixed defaults and overrides preserve endpoints"]}


if __name__ == "__main__":
    try:
        result = run()
        (BASE / "validation/results/joint_chain_bend.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
    finally:
        maya.standalone.uninitialize()
