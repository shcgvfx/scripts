import maya.cmds as cmds

for jnt in cmds.ls(sl=True, type="joint") or []:
    ctrl, _ = cmds.circle(name=jnt.replace("_jnt", "_ctl"))
    ctr =
    placement = cmds.createNode(
        "transform",
        name=jnt.replace("_jnt", "_placement")
    )

    cmds.parent(ctrl, placement)
    cmds.matchTransform(placement, jnt)

    # placement의 로컬 X 회전에 90도 추가
    cmds.setAttr(placement + ".rotateX", cmds.getAttr(placement + ".rotateX") + 90)

    # placement 아래에 offset 그룹 생성
    offset = cmds.createNode(
        "transform",
        name=jnt.replace("_jnt", "_offset")
    )

    # 컨트롤의 월드 변환을 offset에 맞춤
    cmds.matchTransform(offset, ctrl)
    cmds.parent(offset, placement)
    cmds.parent(ctrl, offset)

    # offset 로컬값 초기화
    cmds.setAttr(offset + ".translate", 0, 0, 0, type="double3")
    cmds.setAttr(offset + ".rotate", 0, 0, 0, type="double3")
    cmds.setAttr(offset + ".scale", 1, 1, 1, type="double3")