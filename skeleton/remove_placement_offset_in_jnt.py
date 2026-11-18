import maya.cmds as cmds

# 선택된 joint 경로를 저장하고, 가장 깊은 joint부터 처리
joints = cmds.ls(sl=True, type="joint", long=True) or []
joints.sort(key=lambda path: path.count("|"), reverse=True)

for original_path in joints:
    # 앞 단계에서 부모 경로가 바뀌었을 수 있으므로 이름으로 다시 찾음
    joint_name = original_path.rsplit("|", 1)[-1]
    matches = cmds.ls(joint_name, long=True) or []

    if len(matches) != 1:
        cmds.warning("{}: 조인트를 하나로 특정할 수 없어 건너뜁니다.".format(joint_name))
        continue

    jnt = matches[0]
    offset = cmds.listRelatives(jnt, parent=True, fullPath=True) or []

    if not offset or not offset[0].rsplit("|", 1)[-1].endswith("_offset"):
        cmds.warning("{}: 바로 위에 _offset 그룹이 없어 건너뜁니다.".format(jnt))
        continue

    placement = cmds.listRelatives(offset[0], parent=True, fullPath=True) or []

    if not placement or not placement[0].rsplit("|", 1)[-1].endswith("_placement"):
        cmds.warning("{}: _offset 위에 _placement 그룹이 없어 건너뜁니다.".format(jnt))
        continue

    original_parent = cmds.listRelatives(placement[0], parent=True, fullPath=True) or []

    # 그룹을 지우기 전에 joint를 그룹 밖으로 이동
    if original_parent:
        cmds.parent(jnt, original_parent[0])
    else:
        cmds.parent(jnt, world=True)

    cmds.delete(offset[0])
    cmds.delete(placement[0])