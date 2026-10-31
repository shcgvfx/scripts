"""Maya standalone regression: preserved child world transforms and Undo."""
import importlib.util
from pathlib import Path
import maya.standalone


def main():
    maya.standalone.initialize(name="python")
    import maya.cmds as cmds
    spec = importlib.util.spec_from_file_location(
        "aim_dialog", Path(__file__).resolve().parents[1] / "skeleton/aim_joint_dialog.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    attrs = ("translate", "rotate", "scale", "jointOrient", "rotateAxis")

    def values(node):
        return [cmds.getAttr(node + "." + attr)[0] for attr in attrs]

    for order in range(6):
        for sign in (-1, 1):
            cmds.file(new=True, force=True)
            cmds.undoInfo(state=True)
            nodes = [cmds.joint(position=point) for point in
                     ((0, 0, 0), (2, 3, 1), (4, 5, -1), (7, 6, 2))]
            selected = nodes[1]
            cmds.setAttr(selected + ".rotateOrder", order)
            cmds.setAttr(selected + ".rotateAxis", 0, 0, 0)
            cmds.setAttr(selected + ".jointOrient", 7, 23, -16)
            before = [values(node) for node in nodes]
            world = [module._matrix(node) for node in nodes]
            parents = [cmds.listRelatives(node, parent=True) for node in nodes]
            cmds.select(selected)
            module.aim_selected_joints(sign)
            for i in (0, 2, 3):
                assert max(abs(a-b) for a,b in zip(module._matrix(nodes[i]), world[i])) < 1e-5, (order, sign, nodes[i])
            assert [cmds.listRelatives(node, parent=True) for node in nodes] == parents
            assert all(abs(v) < 1e-5 for v in cmds.getAttr(selected + ".rotate")[0])
            cmds.undo()
            for node, saved in zip(nodes, before):
                assert max(abs(a-b) for row, old in zip(values(node), saved)
                           for a,b in zip(row, old)) < 1e-5, ("undo", node)
    for count in (0, 1, 2):
        cmds.file(new=True, force=True)
        parent = cmds.joint(position=(0, 0, 0))
        children = []
        for point in ((2, 3, 1), (-1, 4, 2)):
            cmds.select(parent)
            children.append(cmds.joint(position=point))
        selected = cmds.ls([parent] + children[:count], long=True)
        target, end, description = module._aim_reference(selected[0], set(selected))
        expected = (2, 3, 1) if count == 1 else (0.5, 3.5, 1.5)
        assert max(abs(a-b) for a, b in zip(target, expected)) < 1e-5
        assert module._end_joint(selected[0]) == selected[0]
        before = [module._matrix(child) for child in children]
        cmds.select(selected)
        angle = (-90, 90, 180)[count]
        origin = module._position(selected[0])
        original_up, _ = module._up_position(origin, target, end)
        axis = (target - origin).normal()
        vector = module.om.MVector(*original_up) - origin
        projected = (vector - axis * (vector * axis)).normal()
        import math
        expected_z = (projected * math.cos(math.radians(angle))
                      + (axis ^ projected) * math.sin(math.radians(angle)))
        module.aim_selected_joints(twist_degrees=angle)
        actual_z = module.om.MVector(*module._matrix(selected[0])[8:11]).normal()
        assert actual_z * expected_z > 1 - 1e-5
        for child, saved in zip(children, before):
            assert max(abs(a-b) for a,b in zip(module._matrix(child), saved)) < 1e-5
        cmds.undo()
    print("PASS: 12 rotation/sign cases and 3 branch selection cases; world transforms and Undo")


if __name__ == "__main__":
    main()
