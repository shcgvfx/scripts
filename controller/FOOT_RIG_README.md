# Maya 2024/2027 발 컨트롤 스크립트

## 기존 발 좌표 보정

`align_foot_rig.py` 전체 실행 → 창에서 그룹/조인트 확인 → Bank 방식 선택 → **Preview** → **Apply**.

Outliner에서 **L_Foot_ctrlGrp 또는 R_Foot_ctrlGrp 하나만 선택**하면 내부 IK 연결에서 원본 Ankle·Ball·Toe를 찾아 자동 입력합니다. 창을 연 상태에서 선택을 바꿔도 자동 갱신되며 **선택에서 가져오기** 버튼으로 다시 읽을 수 있습니다. IK가 아직 없는 리그는 ctrlGrp과 원본 Hip/Ankle 또는 Ankle·Ball·Toe를 함께 선택하세요. 선택 순서는 무관하며 드래그로 하위 노드가 같이 선택되어도 처리합니다. 여러 발이나 반대쪽 원본 조인트가 섞이면 중단하고 이름 필드를 비웁니다. 창 제목의 **v2**가 선택 자동 감지 버전입니다.

- `Rev_Ankle`, `Rev_Ball`, `Rev_Toe`의 월드 위치를 각각 원본 Ankle, Ball, Toe와 일치시킵니다.
- `Rev_Pivot = (Ball.x, 0, Ball.z)`
- `Rev_Heel = (Ankle.x, 0, Ankle.z)`
- Y가 높이인 Y-up 씬에서 X·Z를 유지하는 바닥 투영입니다.
- 부모/자식 구조와 기존 연결을 유지합니다. 조인트 회전이나 jointOrient를 변경하지 않습니다.
- 하위 컨트롤 그룹과 IK Handle의 월드 행렬을 보존하므로, 기존 IK 타깃 오프셋과 원본 다리 포즈를 유지합니다. **IK Handle 자체를 Rev 조인트 원점에 스냅하는 도구는 아닙니다.**
- Bank는 `Keep current world positions`를 선택하면 기존 위치를 유지합니다. 배치 기준이 확정되지 않았으므로 자동 이동하지 않습니다.
- 별도 선택 항목은 Heel→Pivot의 XZ 투영선에 수직이고 Ball의 바닥 위치를 지나는 선에 두 Bank를 배치합니다. 기존 XZ 폭과 C/E의 좌우 방향을 유지합니다. 사용자가 이 항목을 선택한 경우에만 적용합니다.
- 잠금/입력 연결로 이동할 수 없는 채널, 참조 리그, 다른 역발 계층은 오류로 중단합니다.
- 성공한 적용은 Ctrl+Z 한 번으로 취소합니다. 검증 실패 시 해당 작업을 복원합니다.

## 같은 구조 새로 생성

오른쪽 `r_hip` 체인을 선택하면 namespace뿐 아니라 내부 그룹·컨트롤·조인트·IK·Constraint·커브 이름도 `R_`/`r_`로 생성됩니다. 예: `RFootRig:R_Foot_ctrlGrp`, `RFootRig:r_foot_ctrl`, `RFootRig:r_foot_rotate_ctrl`. 오른쪽 발 컨트롤과 발 회전 컨트롤의 실제 로컬 scale은 `(-1, 1, 1)`입니다. 커브 및 회전 컨트롤 배치는 왼쪽의 X 반전이며, 발 방향과 원본 조인트 위치에 맞춰 배치합니다. 중첩 컨트롤의 이중 반전을 방지하도록 부모 프레임을 보상하며 IK 좌표·roll/bank 동작도 좌우 대칭으로 검증했습니다. 이 변경은 새로 생성하는 리그에 적용됩니다.

`Build captured foot rig v3 (namespace reuse)`에서는 이전 리그 삭제 후 같은 namespace를 다시 사용할 수 있습니다. 빈 namespace는 그대로 재사용하며, 살아 있는 DAG 노드가 없고 생성기에서 만든 외부 연결 없는 잔여 노드만 남았다면 Build 작업 안에서 자동 정리합니다. 살아 있는 발/PV 그룹, 다른 데이터 또는 다른 리그로 이어지는 연결이 있으면 중단합니다. 자동 정리와 재생성은 한 번의 Undo로 되돌아갑니다.

`build_foot_rig.py` 전체 실행 → **기존 IK가 없는** 원본 Hip 또는 Hip→Knee→Ankle→Ball→Toe 전체 선택 → 자동 입력된 다섯 조인트 확인 → **생성 / Create**.

창에는 Hip·Knee·Ankle·Ball·Toe 입력칸과 생성 버튼 하나가 있습니다. 선택 순서와 무관하게 부모/자식 순서로 입력하며, 선택을 해제하면 모든 칸을 비웁니다. 입력칸은 수동 편집도 가능하고 생성 시 직접 연결된 5개 조인트 체인인지 검사합니다. Bank 선택 옵션은 없고 대칭·직각 보정 경로를 사용합니다. namespace는 조인트의 l_/r_ 접두어에 따라 LFootRig/RFootRig로 정합니다. 원본 발의 일직선 여부는 검사하지 않습니다. Rev Ankle/Ball/Toe의 원본 좌표와 Pivot=Ball 아래, Heel=Ankle 아래를 유지합니다. CBank/EBank는 Pivot에서 같은 거리에 놓고 Heel→Pivot의 바닥 선과 수직으로 배치합니다.

세 파일을 같은 폴더에 두세요.

1. `build_foot_rig.py`
2. `align_foot_rig.py`
3. `foot_rig_template.ma`

생성 순서:

1. 입력 체인·이름 충돌·기존 IK 검사
2. 캡처한 커브 16개와 컨트롤 그룹/역발 조인트 생성
3. 발의 XZ 방향과 길이에 맞춰 템플릿 배치
4. 원본 roll/bank의 condition, blendColors, unitConversion 연결 재현
5. 요청한 Rev 조인트, Pivot, Heel 좌표 적용
6. Hip→Ankle, Ankle→Ball, Ball→Toe의 IK Handle 3개 생성
7. 원본 템플릿의 방향·거리 비율로 Pole Vector를 무릎 앞쪽에 배치하고 Constraint 생성
8. 원본 다리 위치와 생성 결과 검사

새 노드는 입력한 namespace 아래에 생성됩니다. 입력 조인트를 교체하거나 복제본으로 대체하지 않습니다. 세 IK는 원본과 같은 `ikRPsolver` 유형을 사용하되, 이 발 전용 solver를 생성합니다. 현재 굽힘을 preferredAngle로 저장하고 solver 오차 기준을 1e-8로 설정해 거의 직선인 무릎의 초기 포즈도 유지합니다. 기존 오른발 등 다른 solver의 설정은 변경하지 않습니다.

현재 씬의 Ankle 그룹에 달린 orientConstraint는 **입력 target만 있고 출력이 그룹 회전에 연결되어 있지 않았습니다.** 생성 스크립트는 그 상태를 보존하며, target은 입력 Hip 위의 최상위 조인트로 연결합니다. 그룹 회전을 구동하도록 임의로 연결하지 않습니다.

지원 조건: Maya 2024 및 2027, Y-up, cm 단위, 정확히 5개 조인트의 직접 체인, 꺾인 무릎, 참조되지 않고 회전이 잠기거나 외부 구동되지 않은 타깃. 기존 발 리그의 위치만 수정하려면 생성기가 아닌 보정기를 사용하세요.

PV 거리는 다리 전체 길이로 밀어내지 않고, 원본 템플릿의 무릎→PV 거리 비율(다리 길이의 약 24%)을 유지합니다. 발의 XZ 방향에 맞춰 앞쪽 방향을 옮기며 오른쪽 체인은 좌우 방향을 반전합니다. 현재 무릎의 굽힘 평면과 새 PV 방향이 다르면 IK twist로 보상해 원본 다리 자세를 유지합니다. `reposition_foot_pole(hip, toe, control, group, handle)`은 기존 PV의 위치와 twist만 보정하고 한 번의 Undo를 지원합니다.

커브는 현재 씬에서 캡처한 모양을 유지하며 새 발 길이에 비례하여 배치합니다. 메시의 외곽을 분석해 Heel 또는 Bank 폭을 자동 추정하지 않습니다. 생성과 보정은 각각 한 번의 Undo로 취소할 수 있습니다.

## Python 호출

```python
import sys
sys.path.insert(0, r'C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts/controller')
import align_foot_rig
align_foot_rig.align_foot_rig(bank_mode='keep', dry_run=True)  # 좌표 미리보기
align_foot_rig.align_foot_rig(bank_mode='keep', dry_run=False)

import build_foot_rig
build_foot_rig.build_foot_rig('my_hip', 'my_toe', namespace='NewFootRig', bank_mode='keep')
```

## 검증

기존 리그를 임시 보정 후 Undo하여 좌표·연결·원본 조인트 행렬 복원을 검사했습니다. 별도의 임시 조인트 체인에서 생성, 커브 수, IK 3개, Pole Constraint, 회전 컨트롤의 실제 평가, 기존 IK 중복 생성 거부, 씬 전역 설정 유지, Undo 복원을 검사했습니다. `validation/results/foot_alignment_verification.json`, `foot_builder_verification.json`에 결과가 기록됩니다.

참고: [Maya 2024 xform](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/xform.html), [ikHandle](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/ikHandle.html), [Maya 2027 xform](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/xform.html), [ikHandle](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/ikHandle.html).
