"""Maya 2024/2027 mayapy integration checks using generated, unnamed scene nodes."""
import importlib.util
import json
from pathlib import Path
import maya.standalone


def main():
    maya.standalone.initialize(name="python")
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("twist", root / "skeleton/joint_axis_twist_dialog.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    results = []
    cmds.undoInfo(state=True)
    for order in range(6):
        for fixed in "XYZ":
            for aim in "XYZ":
                if fixed == aim:
                    continue
                for sign in (-1, 1):
                    cmds.file(new=True, force=True)
                    parent = cmds.createNode("transform")
                    cmds.setAttr(parent + ".rotate", 19, -32, 27)
                    first = cmds.createNode("joint", parent=parent)
                    second = cmds.createNode("joint", parent=first)
                    leaf = cmds.createNode("joint", parent=second)
                    nodes = cmds.ls([first, second, leaf], long=True)
                    for i, node in enumerate(nodes):
                        cmds.setAttr(node + ".translate", 3 + i, 1, -2)
                        cmds.setAttr(node + ".rotateOrder", order)
                        cmds.setAttr(node + ".jointOrient", 17, -11, 23)
                        cmds.setAttr(node + ".rotateAxis", -7, 13, 9)
                        cmds.setAttr(node + ".rotate", 12, 21, -18)
                    targets = [cmds.createNode("joint") for _ in range(2)]
                    for i, target in enumerate(targets):
                        cmds.setAttr(target + ".translate", -3, 8 + i, 11 - i)
                    before = {n: tool._matrix(n) for n in nodes}
                    jo = {n: cmds.getAttr(n + ".jointOrient")[0] for n in nodes}
                    ra = {n: cmds.getAttr(n + ".rotateAxis")[0] for n in nodes}
                    pairs = list(zip(nodes[:2], targets))
                    tool.apply_twist(pairs, fixed, aim, sign)
                    for node, target in pairs:
                        origin = om.MVector(*before[node][12:15])
                        axis = tool._axis(before[node], fixed)
                        direction = om.MVector(*tool._matrix(target)[12:15]) - origin
                        projected = (direction - axis * (direction * axis)).normal()
                        after = tool._matrix(node)
                        assert tool._axis(after, fixed) * axis > 1 - 1e-5
                        assert tool._axis(after, aim) * projected * sign > 1 - 1e-5
                        assert (om.MVector(*after[12:15]) - origin).length() < 1e-5
                        assert cmds.getAttr(node + ".jointOrient")[0] == jo[node]
                        assert cmds.getAttr(node + ".rotateAxis")[0] == ra[node]
                        assert cmds.getAttr(node + ".rotateOrder") == order
                    assert max(abs(a-b) for a, b in zip(before[nodes[2]], tool._matrix(nodes[2]))) < 1e-5
                    assert not cmds.ls(type="aimConstraint")
                    cmds.undo()
                    for node, matrix in before.items():
                        assert max(abs(a-b) for a, b in zip(matrix, tool._matrix(node))) < 1e-5
                    results.append({"order": order, "fixed": fixed, "aim": aim, "sign": sign})
    # List expansion, branches, repeated sources, undefined projection and rollback.
    cmds.file(new=True, force=True)
    sources = [cmds.createNode("joint")]
    sources.append(cmds.createNode("joint", parent=sources[0]))
    sources = cmds.ls(sources, long=True)
    targets = [cmds.createNode("joint") for _ in range(2)]
    assert tool.make_pairs(sources[:1], targets) == list(zip(sources, cmds.ls(targets, long=True)))
    assert len(tool.make_pairs(sources, targets[:1], "last")) == 2
    for node in targets:
        cmds.setAttr(node + ".translate", 0, 2, 3)
    original = tool._matrix(sources[0])
    old = cmds.xform
    calls = [0]

    def fail_second(*args, **kwargs):
        if "matrix" in kwargs and not kwargs.get("query"):
            calls[0] += 1
            if calls[0] == 2:
                raise RuntimeError("Injected runtime failure")
        return old(*args, **kwargs)

    cmds.xform = fail_second
    try:
        try:
            tool.apply_twist(list(zip(sources, targets)))
            raise AssertionError("Expected rollback")
        except RuntimeError as exc:
            assert "No changes kept" in str(exc), str(exc)
    finally:
        cmds.xform = old
    assert tool._matrix(sources[0]) == original
    assert not cmds.ls(type="aimConstraint")
    assert not cmds.ls("mcaTwistTarget*")
    cmds.setAttr(targets[0] + ".translate", 5, 0, 0)
    try:
        tool.apply_twist([(sources[0], targets[0])])
        raise AssertionError("Expected parallel-axis rejection")
    except RuntimeError as exc:
        assert "fixed axis" in str(exc)
    cmds.setAttr(targets[0] + ".translate", 0, 2, 3)
    cmds.setAttr(sources[0] + ".rotateX", lock=True)
    try:
        tool.apply_twist([(sources[0], targets[0])])
        raise AssertionError("Expected locked-channel rejection")
    except RuntimeError as exc:
        assert "Locked/driven" in str(exc)
    cmds.setAttr(sources[0] + ".rotateX", lock=False)
    cmds.createNode("joint", parent=sources[0])
    try:
        tool.make_pairs(sources[:1], targets)
        raise AssertionError("Expected branch rejection")
    except RuntimeError as exc:
        assert "exactly one joint child" in str(exc)
    # Arbitrary names, root-only/all-descendant input and unequal chain lengths.
    cmds.file(new=True, force=True)
    hand = cmds.createNode("transform")
    cmds.setAttr(hand + ".rotate", 13, -29, 42)
    chains = []
    for i, length in enumerate((3, 4, 4, 4, 4)):
        chain = []
        for depth in range(length):
            node = cmds.createNode("joint", parent=chain[-1] if chain else hand)
            cmds.setAttr(node + ".translate", *( (0, i * 3, 0) if not depth else (2, 0, 0)))
            chain.append(cmds.ls(node, long=True)[0])
        chains.append(chain)
    roots = [c[0] for c in chains]
    flattened = [n for c in chains for n in c]
    assert tool.parse_input("\n".join(flattened)) == flattened
    assert tool.capture_chains(tool.parse_input("\n".join(flattened))) == chains
    assert tool.parse_input(", ".join(repr(n.rsplit("|", 1)[-1]) for n in flattened)) == flattened
    try:
        tool.parse_input("")
        raise AssertionError("Expected empty input rejection")
    except RuntimeError:
        pass
    assert tool.capture_chains(roots) == chains
    assert tool.capture_chains([n for c in reversed(chains) for n in c]) == list(reversed(chains))
    shuffled = [chains[i] for i in (3, 1, 0, 4, 2)]
    pairs, ordered = tool.build_chain_pairs(shuffled, 2)
    assert ordered == chains
    assert len(pairs) == 16
    assert pairs[3] == (chains[1][3], chains[0][2])
    explicit, manual = tool.build_chain_pairs(shuffled, 2, False)
    assert manual == [chains[0], chains[3], chains[1], chains[4], chains[2]]
    before = {n: tool._matrix(n) for c in chains for n in c}
    tool.apply_twist(pairs)
    for node in chains[0]:
        assert tool._matrix(node) == before[node], "Reference chain changed"
    for source, target in pairs:
        after = tool._matrix(source)
        assert tool._axis(after, "X") * tool._axis(before[source], "X") > 1 - 1e-5
        assert max(abs(a-b) for a,b in zip(after[12:15], before[source][12:15])) < 1e-5
    cmds.undo()
    for node, matrix in before.items():
        assert max(abs(a-b) for a,b in zip(tool._matrix(node), matrix)) < 1e-5
    # Follow the adjacent chain's FINAL aim axis, for every axis/sign/order.
    follow_cases = 0
    for order in range(6):
        for aim in "XYZ":
            for sign in (-1, 1):
                cmds.file(new=True, force=True)
                chains = []
                for c in range(4):
                    chain = []
                    for depth in range(3):
                        node = cmds.createNode("joint", **({"parent": chain[-1]} if chain else {}))
                        cmds.setAttr(node + ".translate", *((2, 0, 0) if depth else (0, c * 4, c)))
                        cmds.setAttr(node + ".rotateOrder", order)
                        cmds.setAttr(node + ".jointOrient", 12, -17, 9)
                        cmds.setAttr(node + ".rotate", 10 + c * 7, 18, -23)
                        chain.append(cmds.ls(node, long=True)[0])
                    chains.append(chain)
                pairs, ordered = tool.build_chain_pairs(chains)
                followers = list(zip(ordered[0], ordered[1]))
                before = {n: tool._matrix(n) for c in chains for n in c}
                fixed = "Y" if aim == "X" else "X"
                tool.apply_twist(pairs, fixed, aim, sign, followers)
                for source, target in followers:
                    dot = tool._axis(tool._matrix(source), aim) * tool._axis(tool._matrix(target), aim)
                    assert dot > 1 - 1e-5, (order, aim, sign, source, dot)
                for node, matrix in before.items():
                    assert max(abs(a-b) for a,b in zip(tool._matrix(node)[12:15], matrix[12:15])) < 1e-5
                cmds.undo()
                for node, matrix in before.items():
                    assert max(abs(a-b) for a,b in zip(tool._matrix(node), matrix)) < 1e-5
                follow_cases += 1
    # A selected common parent joint splits into child chains without names.
    cmds.file(new=True, force=True)
    hub = cmds.createNode("joint")
    branches = [cmds.createNode("joint", parent=hub) for _ in range(3)]
    assert len(tool.capture_chains([hub])) == 3
    output = root / "validation/results/joint_axis_twist.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps({"passed": True, "axis_order_cases": len(results),
                                  "rollback": True, "pair_expansion": True,
                                  "locked_channel_rejection": True, "branch_rejection": True,
                                  "generic_chain_cases": True, "reference_unchanged": True,
                                  "unequal_lengths": True, "automatic_and_manual_order": True,
                                  "follow_axis_cases": follow_cases}, indent=2), encoding="utf-8")
    print(output.read_text())
    maya.standalone.uninitialize()


if __name__ == "__main__":
    main()
