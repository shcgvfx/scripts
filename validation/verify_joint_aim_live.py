"""Run inside interactive Maya. Synthetic fixture only; undo all test edits."""
import importlib.util
import json
from pathlib import Path

import maya.cmds as cmds


def verify():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("joint_aim_live", root / "skeleton/aim_joint_dialog.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    selection = cmds.ls(selection=True, long=True)
    modified = cmds.file(query=True, modified=True)
    context = "Move"
    preserve = cmds.manipMoveContext(context, query=True, preserveChildPosition=True)
    setup_closed = aimed = False
    cmds.undoInfo(openChunk=True, chunkName="MCA temporary aim verification")
    try:
        group = cmds.createNode("transform", name="mcaAimVerification#")
        cmds.select(group)
        chain = [cmds.joint(position=p) for p in ((0, 9, 0), (1, 5, 2), (2, 0, 0))]
        chain = cmds.ls(chain, long=True)
        initial = [cmds.xform(n, query=True, worldSpace=True, matrix=True) for n in chain]
        cmds.select(chain, replace=True)
        cmds.undoInfo(closeChunk=True)
        setup_closed = True
        module.aim_selected_joints(-1)
        aimed = True
        assert not cmds.manipMoveContext(context, query=True, preserveChildPosition=True)
        assert not cmds.ls("mcaAimTarget*", "mcaAimUp*")
        cmds.undo()
        aimed = False
        for node, before in zip(chain, initial):
            after = cmds.xform(node, query=True, worldSpace=True, matrix=True)
            assert max(abs(a - b) for a, b in zip(before, after)) < 1e-5, "Undo did not restore fixture"
        print("PASS: interactive Move Preserve Children OFF; one Undo restores all joint matrices")
    finally:
        if not setup_closed:
            cmds.undoInfo(closeChunk=True)
        if aimed:
            cmds.undo()
        cmds.undo()  # Undo the setup chunk, including selection changes.
        cmds.manipMoveContext(context, edit=True, preserveChildPosition=preserve)
        cmds.select(selection, replace=True) if selection else cmds.select(clear=True)
        cmds.file(modified=modified)
    result = {"interactive_preserve_children_and_single_undo": True}
    (root / "validation/results/joint_aim_live.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


verify()
