# 사용자 안내

## 기본 원칙

툴킷은 기존 skeleton이나 RIG 계층을 자동 정리하지 않습니다. `RIG 네이밍·계층 진단 (읽기 전용)`은 그룹 역할, 하위 노드, 네이밍 문제와 개선 이름을 보고합니다. 이 진단은 기존 노드 rename/reparent 또는 기존 root 아래 그룹 생성을 실행하지 않습니다. 새 RIG scaffold가 필요하면 별도 `신규 RIG GRP 계층 생성`을 사용합니다. 이름 충돌이 없을 때 새 빈 계층만 만들며 기존 노드를 가져오거나 수정하지 않습니다. 포즈 스냅샷 적용은 선택한 비스킨 joint의 translate/rotate 등을 변경할 수 있으므로 미리보기와 확인이 필수입니다.

기존 씬마다 계층과 노드 상태가 다르므로 먼저 `기존 Rig 구조 분석`과 선택한 root의 `선택 RIG 구조 진단`을 사용하세요. Driver/ENV 선택 지정은 선택한 그룹 아래의 joint만 수집하고 일반 transform 및 constraint 노드는 무시합니다.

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

## 권장 작업 흐름

1. `기존 리그 / DRV·ENV`에서 기존 Rig 구조 분석을 실행합니다.
2. 검사할 `CHARACTER_RIG_GRP` 또는 리그 최상위 transform을 Outliner에서 하나 선택하고 `선택 RIG 구조 진단`을 실행합니다. 이름, 직계 그룹, 하위 joint/mesh/curve/locator/IK handle 및 skin influence 수를 보고합니다. 하위 `environment_bkup` 같은 backup/copy 후보와 `group2` 같은 Maya 기본 그룹명도 경고로 나열하지만 자동 rename/reparent하지 않습니다.
3. 이름 제안은 진단 로그에서 전체 DAG path와 함께 확인하고 수동 검토 자료로 사용합니다. 툴킷의 구조 진단 버튼은 읽기 전용이며 해당 제안을 실행하지 않습니다. 새 계층이 필요하면 `신규 RIG GRP 계층 미리보기`에서 이름 충돌을 확인한 뒤 `신규 RIG GRP 계층 생성`을 사용하세요. 이 빌드는 새 root와 그룹/컨트롤만 만들며 기존 노드를 이동하지 않습니다.
   선택한 rig root 밖의 rig 이름 DAG branch는 별도 진단 경고로 표시합니다. backup/module일 수 있으므로 자동 reparent하지 않으며, 중복 short name은 Outliner에서 선택한 node 또는 full DAG path로 확인합니다.
4. 필요하면 미리보기 후 `신규 RIG GRP 계층 생성`을 실행합니다. 새 rig 그룹과 `M_root → M_motion → M_cog`만 만들며 기존 노드는 이동하거나 수정하지 않습니다. pelvis는 직접 만듭니다.
5. `컨트롤` 탭에서 기존 비스킨 joint를 선택해 컨트롤을 생성합니다. 팔 또는 다리 탭에서 guide joint를 선택해 빌드하고, 미리보기로 입력 joint, 이름 충돌, solver, 발 pivot을 확인합니다.
   손 FK를 만들 때는 `손 / 얼굴` 탭에서 손목 결과 joint 하나와 각 finger의 시작 joint를 지정할 수 있습니다. 시작 joint 아래가 하나의 연속 체인이면 child joints를 자동 수집합니다. 손목처럼 child joint가 여러 갈래인 joint를 finger root로 선택하면 안전을 위해 중단됩니다. 시작 joint 대신 해당 finger의 chain 전체를 여러 선택해도 됩니다.
   기존 wrist joint 아래 다섯 branch가 모두 있고 joint 이름에 `thumb/index/middle/ring/pinky`가 포함된 경우, wrist 하나를 선택해 `선택 손목에서 다섯 손가락 자동 지정`을 누르면 다섯 체인을 한 번에 등록합니다. 이 작업은 읽기 전용이며 이름이 모호하거나 branch가 추가/누락되면 오류로 중단합니다.
6. `Driver 계층`, `ENV 계층`에 각 기존 그룹을 선택 지정해 연결 미리보기를 실행합니다. 기존 ENV rotate 입력이 있으면 연결을 거부합니다. 연결 버튼은 새 orientConstraint를 추가하므로, 기존 연결을 그대로 유지해야 하면 실행하지 마세요.
7. `포즈 복구 / 재빌드` 탭에서 복구 지점에 포함할 joint 또는 skeleton 그룹을 선택하고 `현재 선택 계층을 복구 지점으로 저장`합니다. JSON 파일은 새 타임스탬프 이름으로 저장되고, 경로는 Maya 재실행 후에도 기억됩니다. 선택 joint가 없으면 전체 씬을 대신 저장하지 않고 오류를 표시합니다. 적용 도중 채널 쓰기가 실패하면 이미 바뀐 translate/rotate 값을 이전 상태로 되돌립니다.
8. Outliner에서 노드/그룹을 선택하고 `선택 항목 분류형 snapshot 저장`을 실행합니다. 먼저 저장 카테고리를 체크하면 선택 대상과 하위 노드, 직접 연결된 DG utility 중 체크한 종류만 `.mrtpkg`에 저장됩니다. 카테고리를 달리해 여러 번 저장하면 종류별 패키지를 따로 만들 수 있습니다. SkinCluster를 포함하면 JSON manifest와 함께 웨이트 XML을 기록합니다. 비교나 복구를 실행할 때도 Outliner에서 대상 노드/그룹을 선택해야 합니다. 선택이 없으면 패키지 전체로 자동 확장하지 않고 중단합니다. 패키지 전체가 필요하면 저장 당시 root들을 모두 선택하세요.
9. Joint, Controller, Constraint, DG utility, 기타 DAG는 카테고리별 복원을 제공합니다. 복원 버튼은 적용 전에 상세 미리보기를 띄웁니다. 펼친 상세 내용에서 적용 대상 노드와 속성, 잠금·입력 연결·키 때문에 건너뛸 속성, 복원 차단 사유를 확인하고 `표시 항목 복원`을 눌러 진행합니다. 건너뛴 속성이 있으면 안전한 항목만 적용하는 부분 복원입니다. 복원 차단 사유가 있으면 해당 카테고리를 적용하지 않습니다. 별도 `DG 연결 복원` 버튼은 snapshot에 저장된 기존 source/destination plug 연결을 복구합니다. 노드 UUID/경로, plug, 자료형, reference, 잠금, 목적지의 기존 입력을 검사하고 DG 입력 경로 순환이 예상되면 막습니다. 적용 전후 Maya API `MItDependencyGraph`의 plug-level 의존성 순회로 실제 DG 순환만 검사하고, 문제가 생기면 이번 작업에서 연결한 plug를 끊어 되돌립니다. constraint parentInverse 입력/출력에서 생기는 node-level 오탐은 차단 근거로 사용하지 않습니다. Force 연결은 사용하지 않습니다.

Snapshot 비교는 node별 연결 plug를 비교해 변경을 `connections_changed`로 보고하며, 별도 `connections` category에서는 연결 누락/끝점 누락을 보여줍니다. DAG node local/world matrix, SkinCluster geometry UUID·polygon topology·influence 구성도 검사합니다. Skin 웨이트 수치는 snapshot XML과 현재 export를 비교해 `skin_weights_changed`로 보고합니다. SkinCluster 복원은 기존 cluster/geometry/influence UUID와 topology가 모두 일치할 때만 weights를 적용합니다. 웨이트 이외의 skin 설정·연결은 복원하지 않습니다.

이 기능은 누락된 node나 constraint를 만들지 않으며, snapshot에 포함되지 않은 graph까지 재구성하지 않습니다. 적용 결과는 분류형 snapshot 비교로 확인하세요. 복원은 적용 전 현재 웨이트를 임시 백업하고, 실패 시 변경한 속성과 웨이트를 되돌립니다. `verified`는 attribute/transform/connection 적용 후 확인 여부입니다. Skin 웨이트 import는 Maya import 성공까지만 확인하므로 비교를 별도로 실행해야 합니다.
8. 복구 시 joint를 다시 선택하지 말고 `기억된 스냅샷 전체 비교` 또는 `기억된 스냅샷 전체 복구`를 실행합니다. 복구 전에 변경되는 joint 이름을 보여줍니다. 적용은 translate/rotate만 변경하며, 하나라도 ENV/skinned, 참조됨, keyed, 잠금, 입력 연결 또는 parent mismatch면 전체를 중단합니다. jointOrient와 skinCluster는 건드리지 않습니다.
9. 스냅샷 파일을 바꿔야 할 때만 `스냅샷 파일 선택`을 누릅니다. 기준값으로 복구할 때는 복구할 현재 pose를 다시 저장하지 말고, 원래 저장한 복구 지점을 유지하세요.

RIG 진단은 선택한 transform 아래의 DAG 역할과 이름을 기준으로 적합성을 판단합니다. DG 연결, constraint 중복, 복잡한 공간 의존성을 완전히 자동 판정하는 도구는 아니므로 진단 결과는 검토 자료입니다. 비어 있지 않은 외부 그룹은 월드 행렬만 보존해 이동하는 것으로 충분하지 않을 수 있어 자동 이동 제안에서 제외합니다.

## 컨트롤 및 계층

각 생성 컨트롤은 `_PLACEMENT_GRP → _OFFSET_GRP → _CTL` 구조입니다. RIG 계층 생성은 pelvis joint/control을 만들지 않으며, root와 global 역할을 하나의 `M_root_CTL`로 통합합니다. 사용자는 pelvis 및 필요한 기존 리그 계층을 직접 관리합니다.

### Motion과 COG 연결

`M_motion_CTL`은 새 scaffold의 `SKELETON_GRP`, `ENVELOPE_GRP`, `SYSTEMS_GRP`, `GEOMETRY_GRP`를 이동·회전시키는 상위 이동 컨트롤입니다. `M_cog_CTL`은 pelvis 근처에서 몸통/무게중심을 조절할 목적으로 별도로 둡니다. scaffold를 만든 직후에는 COG와 pelvis 사이에 연결이 없으므로 COG만 움직여도 joint는 반응하지 않습니다.

현재 MCA Maya에서 확인한 기존 씬의 실제 연결은 새 scaffold와 다릅니다. `M_motion_CTL`은 `SYSTEMS_GRP`, `SKELETON_GRP`, `ENVELOPE_GRP`, `GEOMETRY_GRP` 각각에 연결된 parentConstraint의 target이며 각 그룹의 translate/rotate를 구동합니다. 반면 `M_cog_CTL_parentConstraint1`은 `BASE_CONTROL_GRP`를 target으로 받아 `M_cog_CTL` translate/rotate 채널을 구동합니다. 이 상태에서는 `M_cog_CTL`이 독립적으로 포즈를 주는 animator control인지 확정할 수 없고, graph 검색에서 `M_pelvis_CTL`도 발견되지 않았습니다. 전체 상세 경로는 [현재 씬 분석](scene_assessment.md)에 있습니다.

Rig 전체 검증은 `_CTL`/legacy `_ctl` 노드의 translate와 rotate 채널에 입력 연결이 있는지 확인해 WARNING으로 보고합니다. 예를 들어 constraint가 `M_cog_CTL`의 채널을 구동하면 연결된 채널과 입력 노드를 함께 표시합니다. 이는 검토 알림이며 자동 연결 해제나 수정은 하지 않습니다. 리그 설계상 의도된 구동인지, 애니메이션 키를 줄 수 있는 채널인지 확인하세요.

Pelvis를 직접 만든 다음 컨트롤 탭에서 `M_pelvis_CTL`을 선택하고 `선택 Pelvis 컨트롤에 COG 연결 미리보기`를 실행하세요. 검사가 통과하면 `선택 Pelvis 컨트롤에 COG 연결`을 눌러 확인합니다. 툴은 새 `M_cog_pelvis_parentConstraint`를 만들어 COG가 Pelvis 컨트롤의 placement 공간을 움직이게 합니다. 기존 pelvis placement에 애니메이션 키, 잠금 채널, 입력 연결이 있거나 reference 소속이면 중단합니다. 기존 joint/ENV/skinCluster에는 손대지 않습니다. 이미 연결된 상태도 중복 constraint 없이 감지합니다.

`SYSTEMS_GRP`는 IK Handle, spline curve, up locator, reverse-foot pivot처럼 계산에 쓰이는 transform 기반 DAG 노드를 정리하는 그룹입니다. Constraint는 Maya DAG node이면서 DG 계산도 하므로 Outliner에 constrained object 아래 표시될 수 있습니다. 일반 matrix/utility DG node는 transform 그룹에 parent하지 말고 연결/metadata로 관리합니다. 팔·다리 빌드의 `계산 체인 출력 그룹`에는 `CONTROLS_GRP`를 지정할 수 있으므로 FK/IK joint를 컨트롤 module과 같이 정리할 수 있습니다. `SETUP_GRP`는 guide와 rest reference 등 제작 보조물을 둘 위치이며 현재 빌더에서는 빈 그룹으로 남겨 둡니다.

## 버튼 동작

- **현재 선택 지정**: 선택을 메모리에 저장할 뿐 씬 노드를 생성/변경하지 않습니다.
- Driver/ENV 계층 지정은 그룹, joint, constraint가 섞인 선택에서도 joint만 수집합니다. 단일 FK/IK 모듈 체인 입력은 별도로 해당 joint를 직접 선택해야 합니다.
- **미리보기/분석/검증/비교**: 읽기 전용입니다.
- **빌드**: 확인창을 거쳐 새 모듈 노드를 추가합니다. 입력이 이미 연결/스킨 상태거나 이름이 충돌하면 중단합니다.
- **스냅샷 적용**: 선택된 skeleton joint의 translate/rotate를 변경하는 복구 명령입니다. 안전 검사와 명시적 확인이 필요합니다.
- **컨트롤 기본값 복원**: 선택 `_CTL`에서 연결 또는 잠금 없는 채널만 기본값으로 되돌립니다.

## 제한

- 손/얼굴 backend와 선택 기반 UI가 연결되어 있습니다. 손목/손가락 chain 및 목/얼굴 guide를 각 `현재 선택 지정` 버튼으로 등록한 뒤 미리보기에서 확인합니다. 현재 R-side builder 입력은 UI에서 노출하지 않습니다.
- 자동 reverse foot pivot은 선택한 ankle/ball/toe 기준의 추정값입니다. 특별한 발 모양이나 신발 rig에서는 preview 결과를 검토해야 합니다.
- Restore는 스켈레톤 관절 키를 지우지 않습니다. keyed/connected channel이 있으면 적용을 전부 중단합니다.
- 작업 씬에 대한 자동 복구, ENV joint 복원, bind pose 강제 변경은 하지 않습니다.

- Stretch/Soft IK 기능은 구현하지 않았습니다. 실제 캐릭터의 애니메이션 연속성, 발 접지 유지, Interactive Maya 버튼 실행은 아직 검증되지 않았습니다.

## Outliner 선택형 분류 snapshot

`DG 연결 복원`은 일반 rig/DG plug edge만 대상으로 합니다. SkinCluster input/output edge와 `_ENV` 또는 skinCluster influence joint가 포함된 연결은 `건너뛴 항목`으로 보고하며 재연결하지 않습니다. Skin 웨이트는 별도 `SkinCluster 웨이트 복원`에서 기존 cluster에 적용합니다. 이 두 경로는 skin graph/ENV 연결을 복원하거나 바꾸지 않습니다.

Outliner에서 백업 범위의 루트나 개별 노드를 선택하고 **선택 항목 분류형 snapshot 저장**을 누릅니다. 저장 카테고리 선택창에서 Joint, Controller, Constraint, SkinCluster 웨이트, DG utility, DAG, 연결 중 필요한 항목을 체크합니다. 다음 확인창에서 선택 root의 전체 DAG 경로와 체크한 카테고리의 항목 수를 확인한 뒤 저장 파일을 지정합니다. 카테고리를 달리해 여러 번 저장하면 종류별 패키지를 나눠 보관할 수 있습니다. 저장할 때 기존 파일을 덮어쓰지 않습니다.

복원할 때 **패키지 열기**로 저장본을 선택하고, Outliner에서 대상 그룹이나 노드를 선택한 뒤 비교 또는 원하는 카테고리 복원을 실행합니다. 패키지 안에서 선택 범위에 해당하는 노드만 대상으로 합니다. 선택이 없으면 전체 패키지 복원이 시작되지 않으므로, 패키지 전체가 필요하면 저장 당시 root들을 모두 선택하세요. 적용 전 미리보기와 확인 창을 읽고, 로그에서 적용 결과를 확인하세요.

한 번에 복구하려면 `현재 선택 범위 안전 복원`을 사용합니다. 카테고리를 각각 사전 검사해 안전한 카테고리만 묶고, 키가 있거나 ENV/skinned joint 때문에 차단된 카테고리는 제외 사유와 함께 보여줍니다. 확인창에서 대상 노드와 카테고리를 확인하고 승인하면 안전 항목을 한 번에 적용합니다.

복원에는 기존 노드의 제한된 속성/변환값, skin 웨이트, snapshot에 저장된 정확한 DG plug 연결이 포함됩니다. `DG 연결 복원`은 기존 source와 destination을 UUID 또는 전체 경로로 찾아 플러그가 남아 있고 자료형이 일치하며 목적지 입력이 비어 있을 때만 연결합니다. reference, 잠금, 입력 충돌, 예상 DG 순환은 차단하고, 적용 전후 Maya API `MItDependencyGraph` plug-level 의존성 순회에서 실제 DG 순환이 확인되면 연결을 되돌립니다. node-level 순환 오탐은 차단 근거로 사용하지 않습니다. 노드/constraint 생성, 삭제, reparent, rename은 하지 않습니다. Maya reference 노드는 미리보기에서 차단됩니다. ENV/skinned joint, keyed/locked/connected 채널, 구조가 달라진 joint는 안전 검사에서 제외 또는 중단됩니다.

**중요한 복구 한계:** 분류형 snapshot은 전체 Maya 씬 백업이 아닙니다. 애니메이션 키/탄젠트, 삭제된 노드 재생성, custom attribute 정의, plug-in 전용 데이터는 복구하지 않습니다. 화면의 저장/복원 미리보기에도 이 제한을 표시합니다. 전체 구조나 animation까지 복구해야 하는 경우 별도 씬 백업을 사용하세요. Toolkit은 `.ma`/`.mb`를 자동으로 열거나 저장하지 않습니다.

### joint 하위 control placement 경고

RIG 구조 진단은 control/placement transform이 joint의 하위에 있으면 `control_space_under_joint` WARNING을 보여줍니다. 의도된 attachment일 수도 있어 툴킷은 자동으로 이동하지 않습니다. 의도된 구조인지, 제어가 계산 joint를 다시 드라이브하지 않는지, world-space와 부모 space가 중복 적용되지 않는지를 Maya Node Editor와 포즈 테스트로 확인하세요. 이것은 진단결과이며 연결 순환 증명은 아닙니다.



## 선택 DAG 이동 영향 미리보기

선택 원본과 목표 그룹 사이의 연결, 키, constraint, skin influence, 월드 행렬을 읽기 전용으로 조사합니다. 노드를 이동하지 않습니다.

1. **이동 원본 ? 원본 저장**: 옮길 transform/joint를 선택해 저장합니다. 그룹을 선택하면 하위 전체가 포함됩니다.
2. **이동 대상 그룹 ? 대상 저장**: 목표 transform 그룹 하나를 선택해 저장합니다.
3. **선택 DAG 이동 영향 미리보기**

선택한 노드의 영향을 확인했습니다. 이 미리보기는 실제 이동을 실행하지 않습니다.

riskLevel: low / review / blocked
?? ?? ??: full DAG path, UUID, sourceParent, destination, keyedPlugs, connections, constraintNodes, skinInfluences, referencedNodes, sourceAncestorContext, destinationContext, worldMatrixBefore, worldMatrixExpectedAfterParentAbsolute.
월드 행렬 유지 기준: parent -absolute (실제 적용 결과는 여기서 검증하지 않았습니다).
