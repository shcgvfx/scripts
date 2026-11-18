import maya.cmds as cmds

for jnt in cmds.ls(sl=True, type="joint") or []:
    base = jnt.replace("_jnt", "")

    placement = cmds.createNode(
        "transform",
        name=base + "_placement"
    )
    cmds.matchTransform(placement, jnt)

    offset = cmds.createNode(
        "transform",
        name=base + "_offset"
    )
    cmds.matchTransform(offset, jnt)

    # placement > offset > jnt
    cmds.parent(offset, placement)
    cmds.parent(jnt, offset)