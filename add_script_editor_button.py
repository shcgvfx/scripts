# 설명: Custom 선반에 Maya 기본 Script Editor를 여는 버튼을 추가합니다.
# 사용: Maya 2024에서 Custom 선반이 존재할 때 Python 탭에서 전체를 실행합니다.
# MCA Editor가 아닌 Maya 기본 편집기를 엽니다. 반복 실행하면 버튼이 중복 생성됩니다.

import maya.cmds as cmds

cmds.shelfButton(
    parent="Custom",
    label="Script Editor",
    annotation="Open Maya's native Script Editor (separate from MCA Editor)",
    image1="commandButton.png",
    sourceType="mel",
    command='tearOffPanel "Script Editor" "scriptEditorPanel" true;',
)
