# Maya Modular Rigging Toolkit

Maya 2027에서 **사용자가 선택한 기존 joint/Outliner 노드**를 바탕으로 컨트롤, FK/IK/DRV 계산 체인, DRV→ENV 연결, 포즈 복구와 분류형 snapshot을 관리하는 툴킷입니다. 기존 scene 구조를 먼저 읽고, 이름/계층 개선은 읽기 전용 제안으로 표시합니다. 기존 노드의 이름 변경이나 이동은 하지 않습니다. 새 RIG 계층은 기존 노드와 이름 충돌이 없는 경우에만 별도로 생성합니다.

## 이번 툴의 범위

- 기존 skeleton 생성기는 포함하지 않습니다. 좌표 입력, 임의 guide 생성, pelvis 생성도 하지 않습니다.
- 선택 joint로 컨트롤을 만들고, 선택한 기존 체인을 입력으로 spine/arm/leg/hand/face 모듈을 구성합니다.
- 기존 노드 이름·부모·orientation을 빌드 과정에서 자동 변경하지 않습니다. 새 RIG 그룹 구조 생성은 별도 기능으로 유지됩니다.
- 선택된 비스킨 joint의 translate/rotate 복구 지점 JSON과 Outliner 범위의 joint/controller/constraint/skinCluster/DG/DAG/connection 분류형 `.mrtpkg`를 지원합니다.
- 스냅샷 비교는 읽기 전용입니다. 복구는 사전 검사와 확인 후 안전 조건을 통과한 기존 노드만 대상으로 합니다. 전체 Maya 씬 백업을 대신하지 않습니다.
- 이름/계층 분석, Rig 검증, 모듈 미리보기는 씬을 수정하지 않습니다. 빌드는 새 노드를 추가하고, DRV→ENV 연결과 복구는 명시적으로 실행해야 합니다.

## 시작

Maya 2027 Script Editor의 Python 탭에서 실행합니다.

```python
import sys
toolkit_root = r"C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts"
if toolkit_root not in sys.path:
    sys.path.insert(0, toolkit_root)
import maya_rig_toolkit.launcher as rig_toolkit
rig_toolkit.show()
```

또는 `maya_rig_toolkit/execute.py`를 Script Editor에서 열어 실행할 수 있습니다.

개발 중 이미 import된 코드를 다시 읽어 창을 열려면:

```python
import maya_rig_toolkit.launcher as rig_toolkit
rig_toolkit.show(reload_modules=True)
```

이 인자는 공개 launcher가 지원합니다. `ui.main_dialog.show()`에 직접 전달하지 마세요.

## 다이얼로그 탭 안내

| 탭 | 목적 | 주로 사용하는 입력 |
|---|---|---|
| 컨트롤 | 선택 joint에 컨트롤 생성, 선택 CTL 기본값 초기화 | joint 또는 `_CTL` 선택 |
| 기존 리그 / DRV·ENV | Outliner 구조 분석, 이름/계층 제안 검토, 빈 RIG 계층 생성, Driver→ENV 검사/연결 | RIG root, Driver/ENV 계층, 출력 그룹을 선택 지정 |
| 척추 | pelvis부터 chest까지 SPL/Spline IK, 독립 UpChest FK | 기존 joint 5개 선택, UpChest는 별도 지정 |
| 팔 IK / FK | shoulder/elbow/wrist FK·IK·DRV와 PV, 포즈 맞춤 | 기존 비스킨 joint 3개 선택 |
| 다리 IK / FK | hip/knee/ankle/ball/toe 체인, reverse foot, 포즈 맞춤 | 기존 비스킨 joint 5개 선택 |
| 손 / 얼굴 | 손가락 FK, neck/head/jaw/tongue 및 선택 facial guide | 지정 버튼으로 joint/chain 선택 등록 |
| 포즈 복구 / 재빌드 | Joint 포즈 JSON, 분류형 snapshot, 비교/복구, module rebuild | Outliner root 또는 joint 계층 |
| 검증 | 이름/계층/축/길이/solver/skin 등 읽기 전용 진단 | 선택 사항 없음; 씬 전체 검사 |

## 버튼 사용 공통 규칙

- **선택 갱신**: 창 상단의 선택 표시를 최신 Maya 선택으로 갱신합니다.
- **현재 선택 지정 / 선택 저장**: 현재 선택을 입력에 기억합니다. 이 버튼은 씬 노드를 생성하거나 옮기지 않습니다. Driver/ENV 지정은 선택 그룹의 하위 joint만 수집하고, constraint/일반 그룹은 무시합니다.
- **미리보기 / 분석 / 진단 / 비교 / 검증**: 읽기 전용입니다.
- **빌드 / 연결 / 복구**: 씬을 바꿀 수 있습니다. 확인 창과 사전 검사 결과를 확인한 뒤 실행합니다.
- **RIG 네이밍·계층 진단**: 읽기 전용입니다. 개선 이름과 그룹 역할을 제안하지만 현재 노드를 rename/reparent하거나 기존 rig root 아래에 그룹을 추가하지 않습니다. 새 scaffold 버튼은 빈 이름 공간에 새 계층만 만듭니다.
- 각 버튼의 tooltip에는 입력과 결과가 표시되고, 하단 로그에는 성공 결과와 오류 상세가 기록됩니다.

상세 버튼별 절차는 [사용 안내](docs/user_guide.md), 설치는 [설치 안내](docs/installation.md), 모듈 입출력은 [아키텍처](docs/architecture.md), 명명 규칙은 [naming conventions](docs/naming_conventions.md)을 참고하세요.

### Outliner 선택 스냅샷 빠른 사용

1. Outliner에서 저장할 rig root 또는 원하는 joint/controller 그룹을 선택합니다. constraint나 skinCluster 같은 DG 노드 자체를 직접 선택해도 됩니다. 여러 root를 함께 선택해도 됩니다.
2. `포즈 복구 / 재빌드` 탭에서 `선택 항목 분류형 snapshot 저장`을 누릅니다. 먼저 저장할 카테고리를 체크하고, root 경로와 선택 카테고리별 항목 수를 확인한 다음 새 `.mrtpkg` 파일로 저장합니다. 선택하지 않은 카테고리는 비워 둡니다. SkinCluster를 선택하면 웨이트가 XML로 포함됩니다.
3. 복구할 때는 `패키지 열기`로 해당 `.mrtpkg`를 선택합니다. 비교·복구할 때마다 Outliner에서 대상 root나 노드를 선택해야 합니다. 선택이 비어 있으면 전체 패키지로 범위를 넓히지 않고 작업을 중단합니다. 패키지 전체를 다루려면 저장 당시 root를 Outliner에서 모두 선택하세요.
4. 한 번에 안전 복구하려면 대상 root 또는 DG 노드를 선택하고 `현재 선택 범위 안전 복원`을 누릅니다. 미리보기에서 적용/제외 카테고리를 확인하고 승인합니다. joint, controller, constraint, skinCluster 등 한 종류만 복구하려면 `고급 복구`를 펼친 뒤 해당 카테고리 버튼을 누릅니다.

카테고리 선택을 달리해 여러 패키지로 나누어 저장할 수 있습니다. 각 패키지는 한 파일이며, 포함되지 않은 카테고리는 빈 상태로 남습니다. 기존에 매칭되는 노드만 수정하며 삭제된 joint/constraint/utility를 생성하거나 계층을 재구성하지 않습니다. 따라서 구조가 사라졌거나 크게 바뀐 씬은 Maya 씬 백업 또는 별도 모듈 Rebuild로 복구해야 합니다. SkinCluster는 기존 cluster와 geometry topology/influence가 snapshot과 일치해야 웨이트를 적용할 수 있습니다. DG 노드를 직접 선택한 경우 그 노드와 연결된 관련 기록을 대상으로 하며, 해당 노드 아래 DAG 자손은 검색하지 않습니다.

### 두 종류의 복구 파일

| 파일 | 저장 대상 | 권장 용도 | 복원 범위 |
|---|---|---|---|
| Joint 복구 `.json` | 선택 joint 계층의 translate/rotate와 rest 비교용 matrix 및 joint 정보 | 비스킨 computation skeleton의 포즈를 기억하고 원래 포즈로 돌리기 | 선택 skeleton joint의 translate/rotate. 계층·orientation·skin/key/connection 조건이 달라지면 중단 |
| 분류형 snapshot `.mrtpkg` | 선택 Outliner root 범위의 joint, `_CTL`, constraint, skinCluster 웨이트, 직접 연결된 DG 노드/plug, 기타 DAG | rig branch의 여러 종류 데이터를 한 번에 백업하고 필요한 카테고리만 선택 복원 | 현재 존재하며 ID/type/계층과 보호 조건이 맞는 노드 및 skin weights. 사라진 노드나 구조는 재생성하지 않음 |

캐릭터 branch의 다종 데이터 백업은 `.mrtpkg`, 특정 계산 joint 계층의 포즈 기준점 복구는 `.json`을 사용하세요. 둘 다 현재 씬을 저장하지 않으므로 주요 변경 전에는 Maya scene 파일도 별도로 저장해야 합니다.

카테고리 복원 버튼은 해당 유형만 대상으로 확인합니다. 노드 카테고리는 기존 노드·타입·부모가 일치하고 채널에 키·연결·잠금이 없는 경우만 적용합니다. 별도 `DG 연결 복원`은 저장된 정확한 source/destination plug만 기존 노드 사이에 연결하며, reference·잠금·목적지 입력 충돌·자료형 차이·순환 위험을 사전 검사합니다. 강제 연결이나 노드 생성/삭제, 이름 변경, reparent는 하지 않습니다. 적용 후 새 cycle이 검출되면 연결을 되돌립니다. Snapshot 비교는 연결 변경을 `connections_changed`로 보고하고, 별도 `connections` category에서는 빠진 edge와 endpoint를 보고합니다. 이 비교는 DAG 노드의 local/world matrix와 SkinCluster의 geometry UUID, polygon topology, influence 구성도 검사합니다. Skin 웨이트 수치는 snapshot XML과 현재 export를 비교해 `skin_weights_changed`로 보고합니다. SkinCluster 웨이트 복원은 같은 skinCluster, geometry UUID, polygon topology와 influence UUID가 모두 일치할 때만 적용합니다. ENV 또는 skinCluster 영향 joint는 Joint category 복원 대상이 아닙니다. 복원은 적용 전에 현재 웨이트를 임시 백업하고, 오류 시 변경 속성/웨이트/새 연결을 되돌립니다. `verified`는 속성·transform·connection 적용 후 확인 여부이며, Skin 웨이트 import는 명령 성공까지만 확인하므로 결과 비교를 별도로 실행하세요.

**복구 범위 제한:** `.mrtpkg`는 기존 노드의 제한된 값/연결과 선택적인 skin weight를 기록합니다. animation key, tangent, 사라진 노드, custom attribute 정의, plug-in 고유 데이터는 완전 백업하지 않습니다. 구조가 삭제/변경됐거나 애니메이션까지 되돌려야 하면 사용자가 관리하는 별도 Maya 씬 백업을 사용하세요. 이 툴은 `.ma`/`.mb` 파일을 자동으로 열거나 저장하지 않습니다.

## 실행

Maya 2027 Script Editor의 Python 탭에서 실행합니다.

```python
import sys
toolkit_root = r"C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts"
if toolkit_root not in sys.path:
    sys.path.insert(0, toolkit_root)
import maya_rig_toolkit.launcher as rig_toolkit
rig_toolkit.show()
```

이미 열린 창은 재실행 시 하나만 유지됩니다. 개발 중 모듈까지 다시 읽으려면:

```python
import importlib
import maya_rig_toolkit.launcher as rig_toolkit
importlib.reload(rig_toolkit)
rig_toolkit.show(reload_modules=True)
```

단일 실행 파일은 `maya_rig_toolkit/execute.py`입니다. Maya Script Editor에서 이 파일을 열어 실행할 수도 있습니다. 파일 위치 기준으로 툴킷 경로를 찾습니다. 파일을 편집기에 복사해 실행하는 MCA 방식에서는 `__file__`이 없으므로 위처럼 `scripts` 루트를 `sys.path`에 추가한 다음 `rig_toolkit.show()`를 호출하세요.

## 신규 RIG 그룹 구조

`기존 리그 / DRV·ENV` 탭의 **신규 RIG GRP 계층 미리보기 → 신규 RIG GRP 계층 생성**을 사용합니다. 이름 충돌이 있으면 생성을 거부합니다. 빈 그룹과 root/motion/cog 컨트롤을 새로 만들며 기존 노드의 이름, 값, 부모 관계는 바꾸지 않습니다.

```text
CHARACTER_RIG_GRP
├─ CONTROLS_GRP
│  └─ M_root_PLACEMENT_GRP
│     └─ M_root_OFFSET_GRP
│        └─ M_root_CTL
│           └─ M_motion_PLACEMENT_GRP
│              └─ M_motion_OFFSET_GRP
│                 └─ M_motion_CTL
│                    └─ M_cog_PLACEMENT_GRP
│                       └─ M_cog_OFFSET_GRP
│                          └─ M_cog_CTL
├─ SKELETON_GRP
├─ ENVELOPE_GRP
├─ SYSTEMS_GRP
├─ GEOMETRY_GRP
└─ SETUP_GRP
```

### 그룹별 역할과 현재 동작

| 그룹 | 용도 | 현재 툴킷 동작 |
|---|---|---|
| `CHARACTER_RIG_GRP` | 캐릭터 리그 전체의 최상위 DAG 그룹 | 하위 리그 그룹을 모읍니다. |
| `CONTROLS_GRP` | animator가 조작하는 컨트롤과 그 그룹 | Root/Motion/COG 컨트롤 hierarchy를 둡니다. 전체 그룹을 motion constraint에는 연결하지 않습니다. |
| `SKELETON_GRP` | FK/IK/DRV/SPL 등 비스킨 계산 joint | `M_motion_CTL` parent constraint로 위치·회전을 받습니다. 모듈 빌드 시 새 계산 체인이 추가됩니다. |
| `ENVELOPE_GRP` | 메시 변형용 skin influence joint만 두는 영역 | `M_motion_CTL` parent constraint로 위치·회전을 받습니다. 스킨 joint를 자동 생성하거나 재배치하지 않습니다. |
| `SYSTEMS_GRP` | IK Handle, locator, reverse-foot pivot, spline curve 등 시스템용 DAG 노드 | `M_motion_CTL` parent constraint로 위치·회전을 받습니다. 모듈 빌드 시 관련 DAG 노드를 둡니다. |
| `GEOMETRY_GRP` | 캐릭터 mesh와 관련 geometry transform | `M_motion_CTL` parent constraint로 위치·회전을 받습니다. 기존 geometry를 이동하거나 재부모화하지 않습니다. |
| `SETUP_GRP` | guide, rest 참조용 DAG 표시, setup 보조물의 자리 | 현재는 빈 placeholder입니다. 툴킷은 guide나 rest locator를 자동 생성하지 않습니다. |

Constraint는 DG 계산을 수행하지만 Maya의 DAG node이기도 해서 Outliner에서 constrained transform 아래에 표시될 수 있습니다. 이를 일반 transform처럼 재부모화하지 마세요. `network` metadata, `blendMatrix`, `multMatrix` 등 일반 utility DG 노드는 transform group에 넣지 않고 metadata/연결로 관리합니다. 이 구분은 [Autodesk Maya 2027 parentConstraint 문서](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/Nodes/parentConstraint.html)에 설명된 node inheritance와 일치합니다.

팔/다리 빌드의 `계산 체인 출력 그룹`은 사용자가 기존 transform을 지정할 수 있습니다. 기본값은 `SKELETON_GRP`지만, FK/IK chain을 컨트롤과 함께 관리하려면 `CONTROLS_GRP` 또는 이미 준비한 module group을 지정할 수 있습니다. 이는 새로 만드는 chain의 배치만 정하며 기존 joint를 이동하지 않습니다. ENV joint는 별도 `ENVELOPE_GRP`에 둡니다.

### 컨트롤 의미

- `M_root_CTL`: 캐릭터 배치와 전체 uniform scale. `M_global_CTL`을 별도로 만들지 않고 root에 통합했습니다. Scale Y/Z는 Scale X를 따라갑니다.
- `M_motion_CTL`: 캐릭터 궤적과 루트 모션. 주요 계산/변형/시스템/geometry 그룹을 제어합니다.
- `M_cog_CTL`: pelvis 중심의 무게중심/몸통 이동을 위한 컨트롤입니다. scaffold 생성만으로는 pelvis에 연결되지 않습니다. 컨트롤 탭에서 `M_pelvis_CTL`을 선택하고 **선택 Pelvis 컨트롤에 COG 연결**을 실행해야 동작하며, 이때 기존 pelvis placement에 parentConstraint가 추가됩니다. 미리보기는 읽기 전용이고, 연결 전에 키/잠금/입력 및 hierarchy 순환을 검사합니다.
- Pelvis: 사용자 제작 영역입니다. RIG 계층 생성은 pelvis joint/control을 만들지 않습니다. Spine 빌드는 `M_pelvis_CTL`이 이미 있어야 하며 이를 재사용합니다.

현재 검사한 기존 Maya 씬의 연결은 새 scaffold와 다릅니다. `M_motion_CTL`은 Systems/Skeleton/Envelope/Geometry 각 그룹의 parentConstraint target이며, 네 그룹의 translate/rotate를 구동합니다. `M_cog_CTL_parentConstraint1`은 `BASE_CONTROL_GRP`를 target으로 받아 `M_cog_CTL`의 translate/rotate 채널을 구동하므로, 이 씬에서 COG는 현재 독립적으로 포즈를 주는 컨트롤이라고 단정할 수 없습니다. `M_pelvis_CTL`도 현재 graph 검색에서 발견되지 않았습니다. 세부 경로와 범위는 [씬 분석](docs/scene_assessment.md)을 참고하세요.

읽기 전용 RIG audit는 `CONTROLS_GRP` 아래 비스킨 FK/IK 계산 joint와 module IK Handle을 자동 오류로 보지 않고 INFO로 보고합니다. 해당 배치는 기존 module 구성일 수 있습니다. SkinCluster influence가 `CONTROLS_GRP` 아래 발견되면 ENV 분리 여부를 확인하도록 WARNING을 표시합니다. 어느 경우에도 기존 DAG를 자동 이동하지 않습니다.

각 animator control은 `_PLACEMENT_GRP → _OFFSET_GRP → _CTL` 구조를 씁니다. Root/Motion/COG placement hierarchy를 포함한 uniform scale 동작은 별도 Maya 통합 테스트에서 확인했습니다.

## UI 사용 순서

### 컨트롤

기존 joint를 선택하고 `선택 joint에 컨트롤 생성`을 실행합니다. 표준 suffix와 소문자 legacy suffix를 인식하며, Maya가 `_JNT`/`_DRV_JNT` 뒤에 붙인 중복 번호는 생성 이름을 정할 때만 제거합니다. 예: `L_wrist_drv_jnt1` → `L_wrist_CTL`. 이는 새 control 이름에만 적용하고 source joint는 rename하지 않습니다. 이름이 충돌하면 중단합니다. 원본 joint의 행렬, jointOrient, 부모, skinCluster를 변경하지 않습니다. Pelvis에 COG를 연결할 때는 `M_pelvis_CTL`을 선택해 미리보기 후 연결 버튼을 실행합니다. 이 작업은 기존 pelvis placement에 constraint를 추가하므로 확인 대화상자에서 대상을 검토하세요. Reset은 선택한 `_CTL` 중 잠금·연결·키가 없는 채널만 기본값으로 돌립니다.

### 기존 리그 / DRV·ENV

- `기존 Rig 구조 분석`: 현재 DAG/joint/skinCluster/IK 구조를 읽기 전용 요약합니다.
- `현재 선택 지정`: Driver 또는 ENV root 그룹/joint를 지정합니다. 그룹 아래 joint만 수집합니다. 선택에 transform 그룹과 constraint 등 DG 노드가 함께 있어도 joint만 저장하며, 선택 그룹이나 constraint를 리그 hierarchy에 수정/추가하지 않습니다. 연결하려는 branch가 맞는지 미리보기에서 joint 경로와 대응 결과를 확인하세요.
- 출력 그룹 지정: 기존 transform 그룹을 하나씩 선택합니다. 이미 `CONTROLS_GRP`, `SKELETON_GRP`, `SYSTEMS_GRP`가 있으면 해당 이름을 기본값으로 사용합니다.
- `Driver → ENV 연결 미리보기`: joint 이름 대응, 선택 체인 구조, bone length, skin 영향, 기존 rotate 입력, 기존 DG/DAG 피드백 순환을 검사합니다.
- `Driver → ENV 회전 연결`: 확인 후 새 orientConstraint로 ENV rotate를 연결합니다. ENV의 기존 translate, jointOrient, skin weights와 rest world matrix를 유지해야 하는 연결 명령입니다. 이미 rotate 입력이 있거나 연결 후 순환이 예상되면 중단합니다. 빌드 실패 시 Toolkit이 생성한 constraint/metadata만 정리합니다. 기존 노드를 그대로 보존해야 한다면 미리보기까지만 실행하세요.

### 척추 / 팔 / 다리

- Spine: pelvis, spine01, spine02, spine03, chest 순서로 joint 5개를 선택합니다. Spline IK 끝은 chest이며 pelvis control은 사용자가 만든 `M_pelvis_CTL`을 재사용합니다.
- Arm: shoulder, elbow, wrist 순으로 비스킨 joint 3개를 선택합니다. 새 FK/IK/DRV 체인, RP IK, PV와 컨트롤을 생성합니다.
- Leg: hip, knee, ankle, ball, toe 순으로 비스킨 joint 5개를 선택합니다. ankle/ball/toe 위치에서 reverse-foot pivot을 자동 추정해 미리보기에 표시하고 FK/IK/DRV와 RP/SC IK를 만듭니다.
- FK/IK 맞춤: 대응하는 DRV joint들을 계층 순서대로 선택합니다. 기존 rig의 control 이름/체인이 일치해야 합니다. 결과 pose를 보존하지 못하거나 키가 있는 전환이면 거부됩니다.

### 손 / 얼굴

`손 / 얼굴` 탭에서 각 항목을 Outliner에서 선택하고 옆의 `현재 선택 지정` 버튼으로 등록합니다. wrist 아래에 다섯 finger branch가 있는 legacy 구조라면 wrist 결과 joint 하나를 선택하고 `선택 손목에서 다섯 손가락 자동 지정`을 눌러 이름 기준으로 다섯 chain을 한 번에 등록할 수 있습니다. 자동 판별은 읽기 전용이며 분기/이름 모호성/누락이 있으면 중단합니다. 수동으로 등록할 때 손은 wrist 결과 joint 하나와 Thumb/Index/Middle/Ring/Pinky 각각의 시작 joint 또는 연속 guide chain을 지정합니다. 시작 joint 아래 child chain이 한 갈래면 자동 수집하고, 분기되면 중단합니다. 얼굴은 neck chain, head/jaw joint, Tongue 4-joint chain, head/neck 결과 attachment를 지정합니다. Eye, teeth, eyelid, eyebrow, cheek, nose, lip guide는 선택 기능이며 필요한 항목만 지정합니다. 이 입력 선택은 이름이나 좌표를 직접 입력하지 않습니다. 모든 모듈은 기존 guide를 수정하지 않고, 기존 이름 충돌이나 ENV/skinned 입력이 있으면 빌드 전에 중단합니다. 오른쪽 자동 생성은 UI에서 제공하지 않습니다.

### 포즈 복구 / 재빌드

- **선택 skeleton 포즈 스냅샷 저장**: 선택 joint의 translate/rotate와 비교용 DAG/matrix 정보를 새 JSON 파일로 저장합니다.
- **선택 skeleton 포즈 비교**: 선택 joint와 snapshot 차이를 읽기 전용으로 보고합니다.
- **선택 skeleton에 스냅샷 적용**: 변경 대상과 이전/이후 값을 먼저 보여주고 확인을 받습니다. 선택한 비스킨 skeleton joint의 translate/rotate만 적용합니다. ENV/skinned, reference, keyed, 잠금/연결 채널, 부모 구조 또는 jointOrient 불일치가 있으면 전부 중단합니다. jointOrient, skinCluster, animation key는 변경하지 않습니다.
- **Rest 상태 검증**: snapshot 기준과 현재 상태의 호환성을 확인합니다. 자동 복원은 하지 않습니다.
- **모듈 재빌드**: 선택 metadata의 소유 노드만 미리보기/검증한 뒤 재생성합니다. 위험한 외부 연결이나 애니메이션이 있으면 중단합니다.

### 검증

`Rig 전체 검증`은 명명, 계층, joint 축/길이, solver, skin, scale과 감지 가능한 연결 문제를 읽기 전용으로 보고합니다. 컨트롤의 translate/rotate 채널에 constraint나 기타 DG 입력이 있으면 WARNING으로 표시하므로, 의도된 연결인지와 해당 채널의 애니메이션 가능 여부를 확인할 수 있습니다. 이 경고는 연결이 반드시 잘못됐다는 뜻이 아니며 자동 수정은 하지 않습니다.

## 기존 노드 변경 정책

- 선택 지정, 미리보기, 분석, 검증, 비교는 씬을 바꾸지 않습니다.
- 새 RIG 그룹 생성과 FK/IK/DRV 빌드는 새 노드를 추가합니다. 기존 skeleton joint를 자동 이동·개명·재부모화하지 않습니다.
- 스냅샷 적용은 사용자가 명시적으로 승인한 경우에만 선택된 비스킨 skeleton의 translate/rotate를 변경합니다.
- Driver→ENV 연결도 명시적인 빌드 작업이며 ENV rotate 연결을 추가합니다. 기존 입력이 있으면 중단합니다.
- Maya GUI 작업 씬에는 이 문서/코드 수정을 적용하지 않았습니다. Maya 통합 테스트는 별도 disposable mayapy 세션에서 실행합니다.

## 테스트

외부 테스트:

```powershell
python -m compileall -q maya_rig_toolkit
python -m unittest discover -s maya_rig_toolkit/tests -p "test_*.py" -v
```

Maya 2027 통합 테스트:

```powershell
$env:MRT_ALLOW_SCENE_RESET="1"
& "C:\Program Files\Autodesk\Maya2027\bin\mayapy.exe" -m unittest maya_rig_toolkit.tests.maya_integration_tests -v
```

## 알려진 제한

- 손/얼굴 builder는 `손 / 얼굴` 탭에서 선택 기반 입력으로 사용할 수 있습니다. Interactive Maya GUI에서 실제 캐릭터 guide를 지정해 빌드하는 end-to-end 검증은 아직 하지 않았습니다.
- reverse-foot pivot은 joint 위치에서 추정합니다. 특수한 발 모양이나 신발 rig는 결과 확인이 필요합니다.
- COG는 현재 skeleton에 연결되어 있지 않습니다.
- Interactive Maya GUI에서 각 버튼을 실제 캐릭터 씬에 적용한 검증은 별도로 필요합니다.

상세 자료: [설치 안내](docs/installation.md), [사용 안내](docs/user_guide.md), [아키텍처](docs/architecture.md), [성능 측정](docs/performance.md), [현재 씬 분석](docs/scene_assessment.md).

- Stretch/Soft IK 기능은 구현하지 않았습니다. 실제 캐릭터의 애니메이션 연속성, 발 접지 유지, Interactive Maya 버튼 실행은 아직 검증되지 않았습니다.

## 선택 항목 분류형 snapshot

1. Outliner에서 보관할 DAG 루트(예: character 그룹, skeleton 그룹 또는 mesh)를 선택합니다. 선택 루트의 하위 DAG와 직접 연결된 dependency node를 함께 찾습니다.
2. `포즈 복구 / 재빌드` 탭에서 `선택 항목 분류형 snapshot 저장`을 누릅니다. 저장 카테고리 선택 창에서 저장할 종류를 고르고, 다음 미리보기에서 선택 root의 전체 DAG 경로와 카테고리별 항목 수를 확인합니다.
3. 선택한 `joints`, `controllers`, `constraints`, `skinClusters`, `dgNodes`, `dagNodes`, `connections` 데이터만 새 `.mrtpkg`에 저장합니다. 카테고리를 달리해 저장 동작을 반복하면 Joint 전용, Controller 전용 등 별도 패키지로 분리할 수 있습니다. SkinCluster 웨이트는 `deformerWeights` XML로 포함하고, DG 연결은 source/destination UUID·plug 기록으로 포함합니다.
4. `패키지 열기`로 저장본을 지정합니다. `분류형 snapshot 비교`를 누를 때는 Outliner에서 대상 root나 노드를 선택해야 합니다. 선택이 없으면 전체 패키지로 확장하지 않고 작업을 중단합니다.
5. `Joint/Controller/Constraint/DG/SkinCluster/DAG 카테고리 복원` 또는 `DG 연결 복원`을 누르면 상세 미리보기가 열립니다. 적용 예정 노드·속성·plug, 건너뛸 잠금/연결/키 속성, 복원 차단 사유를 확인한 뒤 `표시 항목 복원`을 눌러 적용합니다. 차단 사유가 있으면 씬을 바꾸지 않고 상세 이유를 보여줍니다.
6. `현재 선택 범위 안전 복원`은 현재 Outliner 선택 범위의 카테고리를 각각 사전 검사합니다. 안전 항목은 하나의 상세 미리보기에 묶어 보여주고, 차단된 카테고리는 제외 이유를 표시합니다. 확인 후 표시된 안전 카테고리만 한 번에 적용합니다. 선택이 없으면 중단하며, 패키지 전체를 다룰 때는 저장 당시 root들을 모두 선택하세요.

복원은 같은 기존 노드가 UUID/경로와 타입으로 식별되고 구조와 보호 조건이 맞는 경우에만 제한적으로 적용합니다. reference 소속 노드는 복원 전에 차단합니다. 별도 `DG 연결 복원`은 snapshot에 기록된 정확한 source/destination plug만 재연결하며, 목적지 입력 충돌·잠금·자료형 차이·DG 순환이 있으면 거부합니다. force 연결, 노드/constraint 생성·삭제, 이름 변경, reparent는 하지 않으며, 적용 후 새 cycle이 검출되면 이번 작업의 연결을 되돌립니다. 이 기능은 누락 노드를 만들지 않고, snapshot에 포함되지 않은 그래프까지 복구하지 않습니다. skinCluster는 기존 cluster, geometry UUID/topology, influence UUID가 모두 맞아야 웨이트를 가져옵니다. Joint/Controller/일반 DAG 복원은 안전한 transform 및 속성 값에 한정되며, 키가 있거나 연결·잠금된 채널은 적용을 거부합니다. Constraint와 DG 복원은 해당 노드 속성을 대상으로 합니다. Rest JSON과 `.mrtpkg`는 기존 파일을 덮어쓰지 않으며 저장 중 실패하면 이번 작업이 만든 불완전 파일을 정리합니다. 완전한 씬/리그 백업은 Maya 씬 파일과 별도 백업 체계를 사용하세요.


## Snapshot 복구 범위

`connections` 카테고리는 일반 rig/DG plug edge만 복원합니다. SkinCluster의 deformer input/output 연결과 `_ENV` 또는 skinCluster 영향 joint가 포함된 edge는 미리보기에서 건너뜁니다. SkinCluster 웨이트는 `SkinCluster 웨이트 복원` 경로로만 적용하며, skin graph 재연결이나 ENV 변환 연결 변경은 이 snapshot 복원으로 처리하지 않습니다.

분류형 snapshot은 선택 root와 그 하위 DAG 및 직접 연결 dependency node의 값을 카테고리별로 저장합니다. `.mrtpkg` 한 파일 안에 `joints`, `controllers`, `constraints`, `skinClusters`, `dgNodes`, `dagNodes`, `connections` 데이터가 분리되어 있으며, 복원 탭에서 필요한 카테고리만 선택해 미리보기 후 적용할 수 있습니다. 저장 범위 확인 창에 표시된 root가 의도한 범위인지 먼저 확인하세요.

이 기능은 삭제된 노드 생성, 이름 변경, reparent, 전체 constraint/utility 그래프 재생성까지 하는 완전한 씬 복원은 아닙니다. 매칭되는 기존 노드의 안전한 속성과 transform, 저장된 정확한 DG plug 연결을 복원하고, skinCluster는 같은 geometry/topology/influence 구성일 때만 웨이트를 가져옵니다. 구조나 저장되지 않은 연결이 사라졌다면 별도 모듈 Rebuild 또는 Maya 씬 백업이 필요합니다.


## 포즈 복구 탭 사용 순서

일상적인 복구는 탭의 핵심 버튼을 사용하고, 세부 카테고리 복원과 Rebuild는 접힌 고급 영역에서 열어 사용합니다. 복원은 항상 미리보기와 확인 단계를 거칩니다.

- **현재 선택 계층을 복구 지점으로 저장**: 선택 joint 또는 joint를 담은 그룹의 translate/rotate 복구용 JSON을 저장합니다.
- **기억된 스냅샷 전체 비교**: 저장된 joint 복구 지점과 현재 씬을 비교합니다.
- **기억된 스냅샷 전체 복구**: 안전 검사를 통과한 기존 skeleton joint의 translate/rotate만 복원합니다.
- **Rest 상태 검증**: 씬을 바꾸지 않고 저장된 rest 상태를 검사합니다.
- **선택 항목 분류형 snapshot 저장**: 먼저 저장 카테고리를 고른 뒤 선택 root의 전체 DAG 경로와 해당 카테고리별 항목 수를 확인합니다. 확인하면 선택한 데이터만 분류형 .mrtpkg로 저장하며 SkinCluster를 포함할 때 웨이트 XML도 기록합니다.
- **분류형 snapshot 비교**: Outliner에서 선택한 범위의 씬 노드와 열어 둔 snapshot을 비교합니다. 선택이 없으면 실행하지 않습니다. Skin 웨이트 XML도 대조하므로 대형 메시에서는 시간이 걸릴 수 있습니다.
- **현재 선택 범위 안전 복원**: 현재 Outliner 선택 범위에서 카테고리별 안전 검사를 한 번에 진행합니다. 문제가 있는 카테고리는 제외하고 나머지를 함께 미리보기한 뒤 승인받아 복원합니다.


## 선택 DAG 이동 영향 미리보기

선택 원본과 목표 그룹 사이의 연결, 키, constraint, skin influence, 월드 행렬을 읽기 전용으로 조사합니다. 노드를 이동하지 않습니다.

- 이동 원본 ? 원본 저장
- 이동 대상 그룹 ? 대상 저장

