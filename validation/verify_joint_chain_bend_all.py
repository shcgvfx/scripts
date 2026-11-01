"""Verify master-angle and per-joint override flows in Maya standalone."""
import importlib.util
import json
import math
from pathlib import Path
import maya.standalone


def main():
    maya.standalone.initialize(name="python")
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("bend_all", root / "skeleton/joint_chain_bend_dialog.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    editor_namespace = {"__name__": "mca_editor_validation"}
    exec(compile((root / "skeleton/joint_chain_bend_dialog.py").read_text(encoding="utf-8"),
                 "<mca_editor>", "exec"), editor_namespace)
    assert callable(editor_namespace["show_dialog"])
    assert "__file__" not in editor_namespace
    cmds.undoInfo(state=True)
    chains = []
    for row, count in enumerate((3, 4, 4, 4, 4)):
        chain = []
        for depth in range(count):
            joint = cmds.createNode("joint", **({"parent": chain[-1]} if chain else {}))
            cmds.setAttr(joint + ".translate", *((0, row * 3, 0) if not depth else (2, 0, 0)))
            chain.append(cmds.ls(joint, long=True)[0])
        chains.append(chain)
    jobs = tool.capture_chains([n for chain in chains for n in chain])
    baseline = {n: cmds.xform(n, query=True, worldSpace=True, matrix=True) for chain in chains for n in chain}
    for axis in ("z", "y"):
        settings = tool.resolve_bend_settings(jobs, 12, axis)
        assert all(all(a == 12 for a in s["angles"]) for s in settings)
        settings[-1]["angles"][-1] = -7
        tool.apply_bend(jobs, settings)
        for job, setting in zip(jobs, settings):
            points = [om.MVector(tool._position(tool._path(uid))) for uid in job["ids"]]
            for end in (0, -1):
                assert math.dist(tuple(points[end]), job["points"][end]) < 1e-6
            for i, expected in enumerate(setting["angles"], 1):
                measured = math.degrees((points[i]-points[i-1]).angle(points[i+1]-points[i]))
                assert abs(measured - abs(expected)) < 1e-6
        tool.apply_bend(jobs, reset=True)
        for node, before in baseline.items():
            assert max(abs(a-b) for a,b in zip(before, cmds.xform(node, query=True, worldSpace=True, matrix=True))) < 1e-6
    tool.apply_bend(jobs, tool.resolve_bend_settings(jobs, 5, "z"))
    cmds.undo()
    for node, before in baseline.items():
        assert max(abs(a-b) for a,b in zip(before, cmds.xform(node, query=True, worldSpace=True, matrix=True))) < 1e-6
    result = {"passed": True, "chains": len(jobs), "master_angle": True,
              "per_joint_override": True, "fixed_endpoints": True, "axes": ["y", "z"], "reset_and_undo": True,
              "mca_exec_without_file": True}
    (root / "validation/results/joint_chain_bend_all.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))
    maya.standalone.uninitialize()


if __name__ == "__main__":
    main()
