"""Run in MCA's Python editor. Select root joints, then run this file.

Existing Python_1.py convention: name_jnt -> name_ctrl / name_offset /
name_placement. Only placement groups are reparented; world poses are kept.
Preview: apply_controller_hierarchy(dry_run=True)
"""

import maya.cmds as cmds


def _unique(name):
    matches = cmds.ls(name, long=True) or []
    if len(matches) != 1:
        raise RuntimeError("Expected one node named {!r}, found {}".format(name, len(matches)))
    return matches[0]


def _base(joint):
    return joint.rsplit("|", 1)[-1].rsplit("_", 1)[0]


def apply_controller_hierarchy(dry_run=False):
    """Mirror direct joint parents for selected joint subtrees.

    Missing controllers/groups are reported and skipped. Roots without a joint
    parent retain their current parent. No controllers or constraints are made.
    Any execution failure rolls back this operation in a single undo chunk.
    """
    roots = cmds.ls(selection=True, long=True, type="joint") or []
    if not roots:
        cmds.warning("Select at least one root joint, then run again.")
        return []

    joints = set(roots)
    for root in roots:
        joints.update(cmds.listRelatives(root, allDescendents=True,
                                        fullPath=True, type="joint") or [])

    plan = []
    for joint in sorted(joints, key=lambda node: (node.count("|"), node)):
        parents = cmds.listRelatives(joint, parent=True, fullPath=True) or []
        if not parents or cmds.nodeType(parents[0]) != "joint":
            continue
        base = _base(joint)
        placement_name = base + "_placement"
        parent_ctrl_name = _base(parents[0]) + "_ctrl"
        names = (placement_name, base + "_offset", base + "_ctrl", parent_ctrl_name)
        if any(not cmds.objExists(name) for name in names):
            cmds.warning("Skipped {}: missing {}".format(
                joint, ", ".join(name for name in names if not cmds.objExists(name))))
            continue
        placement, offset, ctrl, parent_ctrl = [_unique(name) for name in names]
        if any(cmds.nodeType(node) != "transform"
               for node in (placement, offset, ctrl, parent_ctrl)):
            raise RuntimeError("Controller/group must be a transform: " + joint)
        if (cmds.listRelatives(ctrl, parent=True, fullPath=True) or []) != [offset]:
            raise RuntimeError("Expected ctrl below offset: " + ctrl)
        if (cmds.listRelatives(offset, parent=True, fullPath=True) or []) != [placement]:
            raise RuntimeError("Expected offset below placement: " + offset)
        if parent_ctrl.startswith(placement + "|") or parent_ctrl == placement:
            raise RuntimeError("Parenting would create a cycle: " + placement)
        if (cmds.listRelatives(placement, parent=True, fullPath=True) or []) == [parent_ctrl]:
            continue
        if cmds.referenceQuery(placement, isNodeReferenced=True):
            raise RuntimeError("Referenced placement cannot be changed: " + placement)
        if any(cmds.lockNode(placement, query=True, lock=True) or []):
            raise RuntimeError("Placement is locked: " + placement)
        plan.append((placement_name, parent_ctrl_name))

    for child, parent in plan:
        print("[Controller hierarchy] {} -> {}".format(child, parent))
    if dry_run or not plan:
        print("[Controller hierarchy] {} changes{}".format(
            len(plan), " (preview only)" if dry_run else ""))
        return plan
    if not cmds.undoInfo(query=True, state=True):
        raise RuntimeError("Enable Maya Undo before applying controller hierarchy.")

    attempted = False
    cmds.undoInfo(openChunk=True, chunkName="ApplyControllerHierarchy")
    try:
        for child, parent in plan:
            # Resolve fresh paths because preceding operations move ancestors.
            child_path, parent_path = _unique(child), _unique(parent)
            attempted = True
            cmds.parent(child_path, parent_path, absolute=True)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if attempted:
            cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)
    print("[Controller hierarchy] Applied {} changes. Undo: Ctrl+Z".format(len(plan)))
    return plan


if __name__ == "__main__":
    apply_controller_hierarchy()
