import maya.cmds as cmds

for ctrl in cmds.ls(sl=True, type="transform") or []:
    # 이미 컨트롤러가 아닌 그룹(transform) 선택은 제외할 이름 규칙이 있다면
    # 아래 이름 생성 부분을 프로젝트 규칙에 맞게 바꿔주세요.
    base = ctrl.replace("_ctl", "")

    placement = cmds.createNode(
        "transform",
        name=base + "_placement"
    )
    cmds.matchTransform(placement, ctrl)

    # 기존 컨트롤의 부모 아래에 placement를 넣어 월드 위치 유지
    old_parent = cmds.listRelatives(ctrl, parent=True, fullPath=True)
    if old_parent:
        cmds.parent(placement, old_parent[0])

    offset = cmds.createNode(
        "transform",
        name=base + "_offset"
    )
    cmds.matchTransform(offset, ctrl)

    # placement > offset > ctrl
    cmds.parent(offset, placement)
    cmds.parent(ctrl, offset)

    cmds.setAttr(offset + ".translate", 0, 0, 0, type="double3")
    cmds.setAttr(offset + ".rotate", 0, 0, 0, type="double3")
    cmds.setAttr(offset + ".scale", 1, 1, 1, type="double3")