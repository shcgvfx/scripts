import maya.cmds as cmds

for jnt in cmds.ls(sl=True, type="joint") or []:
    ctrl, _ = cmds.circle(name=jnt.replace("_FK", "_ctl"))

    # 컨트롤을 X축으로 90도 회전한 뒤 회전값을 Freeze
    # cmds.rotate(90, 0, 0, ctrl, relative=True, objectSpace=True)
    # cmds.makeIdentity(
        # ctrl,
        # apply=True,
        # translate=False,
        # rotate=True,
        # scale=False,        # normal=False
    # )
#
    placement = cmds.createNode(
        "transform",
        name=jnt.replace("_FK", "_placement")
    )

    cmds.parent(ctrl, placement)
    cmds.matchTransform(placement, jnt)

    offset = cmds.createNode(
        "transform",
        name=jnt.replace("_FK", "_offset")
    )

    cmds.matchTransform(offset, ctrl)
    cmds.parent(offset, placement)
    cmds.parent(ctrl, offset)

    # offset 로컬값 초기화
    cmds.setAttr(offset + ".translate", 0, 0, 0, type="double3")
    cmds.setAttr(offset + ".rotate", 0, 0, 0, type="double3")
    cmds.setAttr(offset + ".scale", 1, 1, 1, type="double3")