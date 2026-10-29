# 설명: 선택한 노드마다 원형 컨트롤러와 placement > offset > ctrl 그룹을 만듭니다.
# 사용: Maya 2024 Python 탭에서 조인트를 선택한 뒤 파일 전체를 실행합니다.
# 이름: arm_jnt -> arm_ctrl / arm_offset / arm_placement. 마지막 밑줄 구간을 제거합니다.
# 원의 법선은 X축이며 offset의 위치·회전·스케일을 선택 노드에 맞춥니다.
# 하위 조인트 자동 처리와 제약 연결은 하지 않습니다. 조인트만 선택하세요.
# 중복 검사 없이 생성하므로 반복 실행하면 이름에 숫자가 붙을 수 있습니다.

import maya.cmds as cmds

for jnt in cmds.ls(sl=1):
    ctrl, x = cmds.circle(nr=(1,0,0), name=f"{jnt.rsplit('_', 1)[0]}_ctrl")
    cmds.delete(x)
    
    offset = cmds.createNode("transform", name = f"{jnt.rsplit('_',1)[0]}_offset")
    placement = cmds.createNode("transform", name = f"{jnt.rsplit('_',1)[0]}_placement")
    
    cmds.parent(offset, placement)
    cmds.parent(ctrl, offset)
    cmds.matchTransform(offset, jnt)
    