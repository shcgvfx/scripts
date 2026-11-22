"""Run with Maya 2024 or 2027 mayapy; creates synthetic joints in a standalone scene."""
import importlib.util
import json
from pathlib import Path

import maya.standalone


def main():
    maya.standalone.initialize(name="python")
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("joint_aim", root / "skeleton/aim_joint_dialog.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cmds.undoInfo(state=True)
    if not cmds.manipMoveContext("Move", exists=True):
        cmds.manipMoveContext("Move")
    results = []

    def matrix(node):
        return cmds.xform(node, query=True, worldSpace=True, matrix=True)

    def close(a, b):
        assert max(abs(x - y) for x, y in zip(a, b)) < 1e-5, (a, b)

    for sign in (1, -1):
        for straight in (False, True):
            cmds.file(new=True, force=True)
            group = cmds.createNode("transform")
            cmds.setAttr(group + ".rotate", 17, -23, 31)
            nodes = []
            points = ((2, 12, 1), (3, 7, 3), (4, 2, 5) if straight else (4, 2, 0),
                      (5, -3, 7) if straight else (4, 0, 5))
            for point in points:
                nodes.append(cmds.joint(position=point))
            for node in nodes:
                cmds.setAttr(node + ".rotate", 7, -11, 13)
            for node, point in zip(nodes, points):
                cmds.xform(node, worldSpace=True, translation=point)
            nodes = cmds.ls(nodes, long=True)
            ids = [cmds.ls(n, uuid=True)[0] for n in nodes]
            before = [matrix(n) for n in nodes]
            orient_before = [cmds.getAttr(n + ".jointOrient")[0] for n in nodes]
            up_points = [module._up_position(module._position(n), module._position(nodes[i + 1]), nodes[-1])[0]
                         for i, n in enumerate(nodes[:-1])]
            cmds.select(nodes, replace=True)
            report = module.aim_selected_joints(sign)
            nodes = [cmds.ls(uid, long=True)[0] for uid in ids]
            assert len([line for line in report if line.startswith("AIM")]) == 3
            for i, node in enumerate(nodes):
                close(matrix(node)[12:15], before[i][12:15])
                if i < 3:
                    close(cmds.getAttr(node + ".rotate")[0], (0, 0, 0))
                    x = om.MVector(*matrix(node)[:3]).normal()
                    aim = (om.MVector(*matrix(nodes[i + 1])[12:15]) - om.MVector(*matrix(node)[12:15])).normal()
                    assert x * aim > 1 - 1e-5
                    up = om.MVector(*up_points[i]) - om.MVector(*matrix(node)[12:15])
                    projected = (up - aim * (up * aim)).normal()
                    z = om.MVector(*matrix(node)[8:11]).normal() * sign
                    assert z * projected > 1 - 1e-5
                else:
                    close(matrix(node), before[i])
                    close(cmds.getAttr(node + ".jointOrient")[0], orient_before[i])
            assert not cmds.ls(type="aimConstraint")
            assert not cmds.ls("mcaAimTarget*", "mcaAimUp*")
            assert not cmds.manipMoveContext("Move", query=True, preserveChildPosition=True)
            cmds.undo()
            for i, node in enumerate(nodes):
                close(matrix(node), before[i])
            results.append({"sign": sign, "straight": straight, "passed": True})

    # Inject a failure after detachment and constraint creation: verify rollback.
    cmds.select(nodes[0], replace=True)
    snapshot = [matrix(n) for n in nodes]
    original = cmds.makeIdentity
    def fail(*args, **kwargs):
        raise RuntimeError("Injected freeze failure")
    cmds.makeIdentity = fail
    try:
        try:
            module.aim_selected_joints()
            raise AssertionError("Expected failure")
        except RuntimeError as exc:
            assert "rolled back" in str(exc), str(exc)
    finally:
        cmds.makeIdentity = original
    for i, node in enumerate(nodes):
        close(matrix(node), snapshot[i])
    assert not cmds.ls(type="aimConstraint")
    assert not cmds.ls("mcaAimTarget*", "mcaAimUp*")
    assert not cmds.manipMoveContext("Move", query=True, preserveChildPosition=True)
    results.append({"runtime_failure_rollback": True})
    # Unselected descendants keep their full matrices when only the root aims.
    cmds.select(nodes[0], replace=True)
    module.aim_selected_joints()
    for i in range(1, len(nodes)):
        close(matrix(nodes[i]), snapshot[i])
    cmds.undo()
    results.append({"unselected_descendant_matrices": True})
    # Branches and driven rotations must fail during preflight, without edits.
    cmds.setAttr(nodes[0] + ".rotateX", lock=True)
    try:
        module.aim_selected_joints()
        raise AssertionError("Locked channel accepted")
    except RuntimeError as exc:
        assert "Locked/driven" in str(exc)
    finally:
        cmds.setAttr(nodes[0] + ".rotateX", lock=False)
    cmds.select(clear=True)
    branch = cmds.joint(position=(0, 0, 0))
    cmds.parent(branch, nodes[0])
    cmds.select(nodes[0], replace=True)
    try:
        module.aim_selected_joints()
        raise AssertionError("Branch accepted")
    except RuntimeError as exc:
        assert "unbranched" in str(exc)
    results.append({"locked_and_branched_preflight": True})
    path = root / "validation/results/joint_aim.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("PASS", json.dumps(results))
    maya.standalone.uninitialize()


if __name__ == "__main__":
    main()
