# 체인 로컬 축 자동 정렬 — Maya 2024/2027

`joint_axis_twist_dialog.py`를 실행합니다. 외부 패키지나 다른 스크립트가 필요하지 않습니다.

```python
import runpy
runpy.run_path(
    r"C:\Users\tkd14\Documents\mca_preferences\MCAEditor\scripts\skeleton\joint_axis_twist_dialog.py",
    run_name="__main__"
)
```

1. 기준으로 남길 체인과 정렬할 체인들을 함께 선택합니다. 각 시작 joint만 선택하거나 하위 joint 전체를 선택해도 됩니다.
2. 창의 **선택 joint 전체를 Input에 넣고 자동 매칭**을 누릅니다. 창을 열기 전에 선택했다면 자동으로 불러옵니다. 전체 선택에서 체인별 루트를 찾고 하위 joint 중복을 제거합니다.
3. **기준 체인**에서 유지할 체인을 선택합니다. 손가락 예시에서는 엄지의 시작 joint를 고릅니다.
4. 기본 옵션 **유지할 로컬 축 X / 대상을 향할 로컬 축 +Z**를 사용합니다.
5. 연결 미리보기를 확인하고 **자동 정렬 적용**을 한 번 누릅니다.

각 joint가 현재 향하는 X축 방향을 보존하고 그 축 주위로만 비틉니다.
월드 X축을 기준으로 하지 않습니다. 위치, 뼈 길이, 기준 체인은 유지됩니다.
Z축은 앞 체인의 같은 단계 joint를 향하는 방향으로 맞춥니다.
대상이 X축에 수직이 아니면, X축 방향을 보존하면서 도달할 수 있는 방향으로 투영합니다.

기준부터 체인 시작점이 가까운 순서로 연결합니다. 손가락 종류나 이름을 판별하지 않습니다.
자동 순서가 의도와 다르면 자동 연결을 해제하고 Input에서 체인 순서를 바꿉니다.
Input에는 전체 경로 또는 유일한 joint 이름을 줄바꿈/쉼표/공백으로 구분해 붙여넣을 수 있습니다.
Input 편집 후 다시 매칭하거나 바로 적용하면 변경된 Input을 읽습니다.
체인 길이가 다르면 대상 체인의 마지막 joint를 반복 사용합니다.
예: 정렬 체인 4개 / 대상 체인 3개 → 1→1, 2→2, 3→3, 4→3.

기준 체인과 정렬할 체인들이 모두 입력되어야 합니다. 최소 2개 체인이 필요합니다.
선택한 시작 joint에 바로 분기가 있으면 각 child 체인을 수집합니다.
체인 중간에 분기가 있으면 분기 아래의 시작 joint들을 직접 선택하라는 오류를 표시합니다.

결과는 Rotate에 적용하며 Joint Orient와 Rotate Order는 유지합니다.
Gimbal X 링처럼 rotateX만 변경하는 것을 보장하지는 않습니다.
현재 joint X축 방향 보존을 우선하므로 회전 순서에 따라 여러 Rotate 값이 바뀔 수 있습니다.
Ctrl+Z 한 번으로 적용 전체를 복원합니다. 적용 중 검증 실패 시 전체를 되돌립니다.

스키닝·IK·애니메이션 연결이 없는 스켈레톤 정렬용입니다.
잠금/연결된 채널, 인스턴스, 참조 노드, 비기본 스케일·피벗·오프셋 행렬 등은 오류를 표시하고 중단합니다.

Autodesk 공식 문서:
- [Rotate Tool / Gimbal](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Basics/files/GUID-C2D0F80C-812B-465D-A634-DB6ECFABFCB3.htm)
- [xform](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/xform.html)
- [listRelatives](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/listRelatives.html)
- [Maya 2027 xform](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/xform.html)
- [Maya 2027 listRelatives](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/listRelatives.html)
