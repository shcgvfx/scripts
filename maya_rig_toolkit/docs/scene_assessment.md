# 현재 Maya 씬 분석

마지막 갱신: 2026-11-24 03:27 UTC. 현재 활성 씬에서 최신으로 확인한 내용은 아래 `2026-11-24 03:27 UTC refresh` 절입니다. scene state는 변경될 수 있으므로 실제 작업 전에 Maya에서 다시 읽기 전용 진단하세요.

## 2026-11-24 03:27 UTC refresh

MCA Maya 2027의 Outliner 캡처와 `inspect_maya_graph(scope="selection")`를 읽기 전용으로 조회했습니다. 현재 Outliner에서 선택된 `|L_wrist_drv_jnt1` 계층은 25개 joint이며, 손목 아래 Thumb/Index/Middle/Ring/Pinky 각각이 인덱스 0–4의 5-joint chain으로 보입니다. 이름은 소문자 `drv_jnt` 형식입니다. 이는 toolkit의 표준 예시인 손가락별 3 articulation 및 `_DRV_JNT` 표기와 다르므로 이름/개수만으로 자동 변환하지 않고, 기존 사용 목적을 확인한 뒤 체인을 선택해 별도 모듈을 설정해야 합니다.

동일한 scene graph 검색에서 `|CHARACTER_RIG_GRP`와 그 하위 `CONTROLS_GRP`, `BASE_CONTROL_GRP`, `L_Leg_ctl_grp` 및 FK joint/control 계층을 확인했습니다. 이 결과는 검색어에 대한 최대 20개 경로와 전체 일치 수 573으로 제한된 검색입니다. Outliner 캡처도 펼쳐진 선택 영역만 보여 주므로 전체 rig 구조의 최신 재집계로 간주하지 않습니다.

이번 조회는 MCA read-only graph/outliner만 사용했습니다. 선택, DAG, DG 연결을 바꾸지 않았으며 `.ma`/`.mb` 파일을 열거나 수정·저장하지 않았습니다.

## 2026-11-24 03:15 UTC refresh

MCA Maya 2027의 scene graph 조회에서 전체 1,674개 노드와 `|CHARACTER_RIG_GRP` 하위 647개 경로를 확인했습니다. 최상위 여섯 그룹은 `CONTROLS_GRP`, `SKELETON_GRP`, `ENVELOPE_GRP`, `SYSTEMS_GRP`, `GEOMETRY_GRP`, `SETUP_GRP`입니다. Outliner 캡처에는 `L_arm_ctl_grp` 아래 FK joint와 FK 컨트롤 계층, IK 컨트롤·핸들·joint가 함께 표시됩니다.

이번에는 그룹 이름만 확인하지 않고 연결도 조회했습니다.

- `M_motion_CTL`은 `M_motion_*_parentConstraint` 네 개의 타깃입니다. 제약 출력이 각각 `SYSTEMS_GRP`, `SKELETON_GRP`, `ENVELOPE_GRP`, `GEOMETRY_GRP`의 translate/rotate에 연결돼 있습니다. 따라서 이 씬의 motion 컨트롤은 몸체 계산·스킨·지오메트리·시스템 그룹을 함께 이동·회전시키는 상위 모션 컨트롤 역할을 합니다.
- `M_cog_CTL_parentConstraint1`은 `BASE_CONTROL_GRP`를 타깃으로 하고 출력이 `M_cog_CTL.translate/rotate`에 연결돼 있습니다. 따라서 해당 채널은 constraint가 구동하며, 현재 연결 상태만으로 `M_cog_CTL`이 독립적으로 무게중심 포즈를 애니메이션한다고 볼 수 없습니다. `M_cog_CTL`을 실제 animator control로 의도한 것인지, base 그룹을 따라가는 attachment인지 별도 확인이 필요합니다. 기존 연결은 바꾸지 않았습니다.
- `SETUP_GRP` 검색에서는 자기 자신 외의 하위 노드가 없습니다. 현재 씬에는 setup guide나 reference transform이 이 그룹 아래에 정리돼 있지 않은 것으로 보입니다. JSON rest snapshot은 외부 파일에 저장하는 기능이므로 `SETUP_GRP`가 비어 있어도 저장은 가능합니다.
- 기존 Outliner에는 `_ctl_grp`, `_FK_grp`, `_FK_jnt`, `_placement`, `_offset`, `_ctl`처럼 대소문자와 suffix가 toolkit strict 규칙과 다른 이름이 있습니다. `L_sholder` 오타도 관측됐습니다. 이는 진단·rename 제안 대상으로 기록하며, 기존 이름 변경과 joint 이동은 실행하지 않습니다.
- 기존 FK/IK 계산 joint와 핸들이 control module 그룹 안에 포함된 사례가 있습니다. 사용자가 선호한 방식과도 맞는 실사용 구조이므로 이를 일괄적인 오류로 분류하지 않습니다. 새 toolkit 빌드에서 FK/IK 계산 chain의 부모 그룹은 선택적으로 지정할 수 있어야 하며, ENV chain은 별도 유지해야 합니다.

조회는 MCA read-only graph/node/outliner 도구로만 수행했습니다. Maya selection·노드·연결을 변경하지 않았고 `.ma`/`.mb` 파일을 열거나 저장하지 않았습니다. 이는 컨트롤 의미와 구조를 판단한 관측 자료이지, 해당 리그의 animation quality나 cycle-free 상태를 검증한 결과는 아닙니다.

## 2026-11-24 02:37 UTC Outliner refresh

Maya 2027 MCP의 `CHARACTER_RIG_GRP` 검색은 root 포함 674개 노드 경로를 반환했습니다. Outliner 캡처에는 팔 FK 컨트롤의 `PLACEMENT`/`OFFSET`/`CTL` 계층, 별도의 FK joint chain, IK 컨트롤 계층과 finger control branch가 보입니다. 표시 구간에서 `L_sholder` 오타, `_placement`/`_offset`/`_ctl` 소문자·접미사 변형이 관측됐습니다. 이는 캡처에 보이는 부분에 한정된 관찰입니다.

각 그룹 검색 결과는 그룹 자기 자신을 포함합니다. 당시에는 graph 경로만으로 constraint의 DAG 상속을 확인하지 못해 DAG 자식 여부를 보류했습니다. 이 부분은 03:15 Maya 2027 node-type 확인으로 정정합니다. `parentConstraint`는 DG 계산을 수행하면서 `kDagNode`/`kTransform`을 상속합니다. `M_motion_systems_parentConstraint`의 plug 연결은 `M_motion_CTL` 입력과 `SYSTEMS_GRP` translate/rotate 출력으로 확인했습니다.

Master control 검색에서는 `M_root_CTL → M_motion_CTL → M_cog_CTL` DAG가 확인됩니다. `M_cog_CTL_parentConstraint1`은 `BASE_CONTROL_GRP`를 target으로 받고 constraint translate/rotate 출력을 `M_cog_CTL`의 translate/rotate 채널에 연결합니다. 따라서 이 연결 상태에서 COG transform 채널은 constraint에 의해 구동됩니다. `M_pelvis_CTL` 이름은 현재 graph 검색에서 발견되지 않았습니다. 이 씬의 COG가 pelvis animation을 직접 구동한다고 단정할 수 없고, 기존 연결에 추가 연결을 만들지 않습니다. 이 결론은 조회한 constraint와 이름 검색 범위에 한정됩니다.

- `CONTROLS_GRP`: 266개. transform 105, joint 19, parentConstraint 4, nurbsCurve 62, ikHandle 3, poleVectorConstraint 1, pointConstraint 1, ikEffector 3, mesh 2. 하위에 `BASE_CONTROL_GRP` 및 `L_arm_ctl_grp`가 있고 control과 계산 요소가 함께 있습니다.
- `SKELETON_GRP`: 94개. transform 3, joint 85, parentConstraint 5, ikEffector 1.
- `ENVELOPE_GRP`: 181개. transform 5, joint 170, parentConstraint 5, orientConstraint 1. `environment`와 `environment_bkup` 모두 포함되므로 전체 joint 수가 skin influence 수라는 뜻은 아닙니다.
- `SYSTEMS_GRP`: graph 결과 2개. transform 그룹과 연결 constraint 1개이며, 별도 시스템 DAG 하위 transform은 검색되지 않았습니다.
- `GEOMETRY_GRP`: 126개. transform 61, mesh shape 64, parentConstraint 1.
- `SETUP_GRP`: 그룹 1개만 있어 하위 노드는 없습니다.

전체 Outliner가 펼쳐진 캡처가 아니므로 보이지 않는 형제/자식 관계는 단정하지 않습니다. 구조 개선안은 읽기 전용으로 기록하고 기존 joint, controller, constraint, skinCluster는 수정하거나 이동하지 않습니다.

## 2026-11-24 02:27 UTC read-only refresh

Maya 2027 MCP의 scene 검색에서 `|CHARACTER_RIG_GRP` 아래 674개 노드 경로를 확인했습니다. `SYSTEMS_GRP` 아래에는 `M_motion_systems_parentConstraint` 1개가 검색됐고, `SETUP_GRP`는 그룹 자체만 검색돼 하위 노드는 없었습니다. 현재 graph에서 `skinCluster` 유형 2개를 확인했습니다. 이 검색 결과만으로 각 skinCluster의 geometry/influence 연결이나 rig cycle 여부를 단정하지 않습니다.

이번에도 노드/연결/selection을 변경하지 않았고 `.ma`/`.mb` 파일을 저장하거나 수정하지 않았습니다. 앞서 기록된 그룹별 상세 내용은 02:20 조회 자료이며, 이번 refresh에서 전체 그룹을 다시 집계한 것으로 해석하지 않습니다.

## 2026-11-24 02:20 UTC current RIG hierarchy

Maya 2027 MCP의 `inspect_maya_graph`로 현재 scene graph를 읽기 전용 조회했습니다. 전체 node count는 1,711이며 `|CHARACTER_RIG_GRP`와 여섯 개 표준 transform group(`CONTROLS_GRP`, `SKELETON_GRP`, `ENVELOPE_GRP`, `SYSTEMS_GRP`, `GEOMETRY_GRP`, `SETUP_GRP`)이 확인됩니다. Outliner screenshot capture도 읽기 전용으로 호출했습니다. 어떤 `.ma`/`.mb` 파일도 저장하거나 수정하지 않았습니다.

확인된 구조 근거:

- `SKELETON_GRP` query는 96개 이름 경로를 반환했습니다. 하위 `skeleton` transform 아래 `root_drv_jnt`, `M_pelvis_drv_jnt`, `L_hip_drv_jnt` 등 소문자 `_drv_jnt` suffix의 계산 chain과 constraint가 포함됩니다.
- `ENVELOPE_GRP` query는 182개 이름 경로를 반환했습니다. `environment`와 `environment_bkup` branch가 있고, backup branch 안에 `_env` 소문자 suffix의 joint들이 포함됩니다.
- `SYSTEMS_GRP` 검색은 `M_motion_systems_parentConstraint` 한 노드를 반환했고, `SETUP_GRP` 검색은 child를 반환하지 않았습니다. 이는 현재 조회 범위에서 별도 systems DAG hierarchy/setup child가 보이지 않았다는 뜻입니다.
- `CONTROLS_GRP`의 실제 경로에는 `L_Leg_ctl_grp`, `L_Leg_FK_grp`, `L_Leg_IK_grp`, `_placement`/`_offset`/`_ctl` suffix의 컨트롤, 계산 joint 및 IK Handle/PV가 포함됩니다. strict `_CTL`, `_PLACEMENT_GRP`, `_OFFSET_GRP` naming과 다르고 controls 역할 그룹 안에 계산 요소가 섞인 사례입니다.
- scene graph에서 `skinCluster` node 두 개도 확인됩니다. 이 조회만으로 어떤 geometry/influence 조합인지, bind pose가 유효한지, cycle이나 double-transform이 있는지는 단정하지 않습니다.

작업 방침: 이들은 기존 rig 상태 진단 항목으로만 다룹니다. 자동 rename/reparent, ENV joint 변경, skinCluster 변경, constraint 변경은 하지 않습니다. 툴의 `RIG 네이밍·계층 진단 (읽기 전용)`은 full DAG path별 진단과 이름 제안만 표시합니다. 기존 계층에 제안을 적용하지 않으며, 신규 scaffold는 충돌 없는 이름 공간에 별도로 생성합니다. 변경 작업 전에는 `.ma` scene 복제본에서 별도로 검증하세요.

### 2026-11-24 02:25 UTC refresh

MCP read-only 재조회에서 scene graph는 1,708 nodes, `|CHARACTER_RIG_GRP` 검색 결과는 679 nodes였습니다. `SKELETON_GRP` 96개, `ENVELOPE_GRP` 182개, `SYSTEMS_GRP` 검색 1개 constraint, `SETUP_GRP` 검색 0개 결과는 직전 조회와 동일했습니다. 이 차이는 graph count 재조회 값만 기록하며 원인을 추정하지 않습니다. Maya scene은 수정하거나 저장하지 않았습니다.

## 조회 및 범위

연결된 Maya 2027 씬을 MCA Maya MCP로 읽기 전용 조회했습니다. 씬 노드, 연결, selection을 변경하지 않았으며 Computer Use는 사용하지 않았습니다. Maya 런타임은 API 20270300, Python 3.13.9, Qt 6.8.3입니다.

## 2026-11-23 13:34 UTC active scene

재조회 결과 현재 씬은 앞서 기록한 `CHARACTER_RIG_GRP` 씬과 다릅니다. 전체 scene graph는 391개 node이며 `CHARACTER_RIG_GRP` 검색 결과는 0개입니다. 현재 Outliner에는 `monkey_base`, `vanellope_reference`, 선택된 `working` transform, 기본 카메라/세트가 보입니다. `working` 아래에는 `polySurface1`, `polySurface4`, `polySurface5`, `group1`이 있고, `group1` 아래에는 `pSphere1`, `polySurface2`, `polySurface3`가 있습니다.

현재 DAG inventory는 73개 경로입니다. camera 4개, transform 31개, mesh 38개이며 joint, skinCluster, constraint, IK handle은 graph 응답에 없습니다. 따라서 현재 씬은 rig 구조 audit 또는 joint 기반 FK/IK/DRV-ENV 빌드를 시작할 skeleton 상태가 아닙니다. 새 skeleton 생성 기능은 사용자 요청대로 툴킷에서 제외되어 있으므로, 먼저 사용자가 만든/import한 joint hierarchy가 있어야 합니다.

`vanellope_reference`는 Outliner에서 reference 모양 아이콘과 `ground:` namespace가 보이는 model tree입니다. scene inspection만으로 reference editability 상태를 독립 검증하지 않았으므로, 해당 가지는 참조 자산으로 간주해 수정하지 않는 것이 안전합니다. `working`은 mesh/transform 위주 모델링 대상이며 용도를 추정해 이름을 바꾸거나 계층을 변경하지 않습니다.

기계 판독 자료: `validation/results/mca_current_scene_summary_20261123_1334.json`. 이번 확인은 read-only입니다. 이전 `CHARACTER_RIG_GRP` 조사는 13:24 UTC에 반환된 별도 scene 상태를 기록한 것이며, 현재 씬 상태로 오인하면 안 됩니다.

`analyze_existing_rig`에 joint 입력 상태와 `CHARACTER_RIG_GRP` 후보 경로 보고를 추가했습니다. 현재처럼 joint가 없는 scene에 대한 mayapy disposable-scene 회귀 테스트를 추가했으며, 분석이 씬 노드를 바꾸지 않는 것도 확인했습니다. 재검증 결과: 외부 45 PASS, Maya integration 83 PASS, compileall PASS, PySide6 offscreen smoke PASS. 대화형 Maya 창과 live scene의 버튼 실행은 NOT TESTED입니다. 자세한 결과: `validation/results/local_verification_20261123_1338.json`.

namespace가 붙은 `CHARACTER_RIG_GRP`도 진단 결과에서 찾도록 보완하고 회귀 테스트했습니다. 최신 결과는 외부 45 PASS, Maya 2027 integration 84 PASS, compileall PASS, PySide6 offscreen smoke PASS입니다. 결과 요약: `validation/results/local_verification_20261123_1340.json`.

## 2026-11-23 15:03 UTC active scene refresh

MCA Maya MCP에서 scene graph의 전체 노드 수 512를 다시 확인하고 Outliner를 캡처했습니다. 캡처에 `working` 모델링 transform과 접힌 `group`이 보이며, scene graph에서 skeleton root `|group|pasted__skeleton`을 조회했습니다. 이 subtree는 95개 노드로 구성되며 transform 2개, joint 85개, orientConstraint 1개, parentConstraint 6개, ikEffector 1개입니다.

현재 관측된 skeleton source는 `pasted__` 접두사와 소문자 `_jnt` suffix를 사용합니다. `L_sholder`/`R_sholder` 철자가 일관되지 않고 L/R branch와 scapula joint가 모두 있습니다. 관측된 spine에는 chest orientConstraint, 전체 skeleton에는 기존 constraint가 있으므로 joint 값이나 부모를 수정하지 말고 각 빌드 미리보기에서 source dependency를 확인해야 합니다. 기존 이름을 직접 고치거나 두 side branch를 자동 생성/삭제하면 안 됩니다.

검색된 전체 scene graph 기준 `CHARACTER_RIG_GRP`, `_CTL`, skinCluster, ikHandle은 없습니다. 따라서 현 씬에서 RIG 구조 감사/개선은 표준 rig root에 적용할 대상이 없고, Driver→ENV 연결도 ENV와 SkinCluster가 없어 빌드 불가입니다. 사용자가 정확한 chain joint를 선택한 뒤 새 control/계산 chain을 만드는 것은 tool의 독립 모듈 미리보기를 통해 준비할 수 있습니다.

기계 판독 요약: `validation/results/mca_current_scene_summary_20261123_1503.json`. Outliner 캡처는 현재 펼쳐진 항목만 표시하며 full DAG 관계/노드 존재는 graph inventory와 joint 상세 조회를 기준으로 했습니다. 전체 검사는 MCA의 read-only 조회이고 씬은 수정되지 않았습니다. `mayapy` disposable fixture에서 최신 관측된 arm/leg/spine local translate와 jointOrient 패턴을 재생해 모듈 빌드/기본 IK 동작/원본 보존을 검사했습니다. 이는 live scene에서 빌드를 실행했다는 뜻이 아닙니다.

## 2026-11-23 15:09 UTC read-only refresh

MCA Maya MCP로 scene graph와 Outliner를 다시 읽었습니다. 전체 scene node count는 512로 유지됐습니다. 검색 결과 `|group|pasted__skeleton` 및 그 85개 joint branch가 현재 graph에 있으며, `CHARACTER_RIG_GRP`, `environment`, `skinCluster`, `_CTL` 검색은 0개였습니다. Outliner 캡처의 현재 보이는 root rows에는 `monkey_base`, `vanellope_reference`, `working`, 접힌 `group`, `retopoGuide_*` 노드가 나타납니다. 화면에 보이는 줄은 Outliner 전체 목록이 아니며, skeleton의 상세 계층은 full-path graph 결과를 기준으로 합니다.

이번 확인은 읽기 전용입니다. 이전 상세 snapshot(15:03)의 source transforms 및 node type counts가 바뀌지 않은 것으로 검색/총계에서 확인됐지만, 모든 개별 plug를 재수집하지 않았으므로 새 상세 snapshot이라고 간주하지 않습니다. 현재 씬에서 builder나 복구 버튼을 실행하지 않았습니다.

## 2026-11-23 15:26 UTC read-only refresh

MCA Maya MCP의 전체 graph 응답은 514 nodes입니다. `|working|monkey_retopo_face` transform과 자식 mesh shape 두 노드가 15:09 확인 이후 추가됐습니다. 현재 Outliner 캡처의 보이는 root rows에는 `monkey_base`, `vanellope_reference`, `working`, 접힌 `group`, `retopoGuide_*`가 있습니다. 선택 조회는 `|working|monkey_retopo_face` 하나를 반환했습니다.

현재 graph에서 `|group|pasted__skeleton` subtree 95 nodes를 재확인했습니다. 이전 상세 조회에서 확인한 분포는 85 joints, 7 constraints, 1 ikEffector, 2 transforms입니다. 전체 검색에서 `CHARACTER_RIG_GRP`, `environment`, `skinCluster`, `ikHandle`, `_CTL`은 각각 0개였습니다. 따라서 현재 selection은 리그 입력이 아니며, skeleton snapshot/chain capture 전에 사용자가 `|group|pasted__skeleton`을 선택해야 합니다. 기계 판독 refresh: `validation/results/mca_current_scene_refresh_20261123_1526.json`; 상세 source joint 값: `validation/results/mca_current_scene_summary_20261123_1503.json`.

모든 검사는 read-only였고 artist scene을 수정하지 않았습니다. 두 개의 추가 node는 모델 geometry로 분류되며 RIG/ENV 기능에 연결된 것으로 판단하지 않았습니다.

`기존 Rig 구조 분석` 클릭 시 joint/RIG root/skin/IK/constraint 카운트와 다음 작업을 요약하는 한국어 대화상자를 추가했습니다. Offscreen UI smoke가 joint 없는 fixture에서 이 대화상자 내용과 반복 실행 단일 창을 확인했습니다. 전체 재검증: 외부 47 PASS, Maya 2027 integration 84 PASS, compileall PASS, PySide6 smoke PASS. 결과: `validation/results/local_verification_20261123_1344.json`.

## 2026-11-23 13:44 UTC active scene refresh

MCA Maya MCP를 다시 조회했습니다. Outliner의 `working` 아래에 `monkey_retopo` transform/mesh가 추가되어 전체 graph가 391개에서 393개로, DAG 경로가 73개에서 75개로 증가했습니다. 네 페이지의 node 수 합계와 고유 이름 수가 모두 393으로 일치했습니다. 현재 group은 `CHARACTER_RIG_GRP` 0개, joint 0개, skinCluster 0개, constraint 0개, IK handle 0개로 이전 진단과 동일하게 joint 기반 빌드 준비 상태가 아닙니다.

기계 판독 요약: `validation/results/mca_current_scene_summary_20261123_1344.json`. 씬은 read-only로 조회했고 geometry/Outliner를 변경하지 않았습니다.

## 2026-11-23 13:24 UTC live refresh

MCA Maya MCP의 `CHARACTER_RIG_GRP` 검색 결과에서 root 포함 677개 노드를 읽었습니다. Outliner 캡처에는 왼쪽 다리 FK control branch와 `SKELETON_GRP|skeleton|root|M_pelvis_jnt` branch가 함께 보였습니다. 캡처는 화면에 펼쳐진 구간만 나타내므로 상세 parent 관계는 full DAG path graph 결과를 기준으로 합니다.

| Rig root 그룹 | subtree 노드 수 | 유형 분포에서 확인된 혼합 |
|---|---:|---|
| `CONTROLS_GRP` | 261 | transform 135, joint 26, nurbsCurve 69, IK handle 4, effector 4, constraint 21, mesh 2 |
| `SKELETON_GRP` | 100 | transform 3, joint 85, effector 1, constraint 11 |
| `ENVELOPE_GRP` | 186 | transform 5, joint 170, constraint 11 |
| `SYSTEMS_GRP` | 2 | transform 1, parentConstraint 1 |
| `GEOMETRY_GRP` | 126 | transform 61, mesh 64, parentConstraint 1 |
| `SETUP_GRP` | 1 | transform 1 |

현재 상태에서도 6개 최상위 그룹 이름은 의도한 역할 분류와 맞지만, 실제 콘텐츠는 완전히 분리되지 않았습니다. 특히 `CONTROLS_GRP` 아래에 계산용 joint, IK handle, effector, mesh가 있습니다. Outliner에서 control placement/offset/control이 서로 중첩된 다리 FK 계층, `L_sholder` 오탈자 및 소문자 legacy suffix가 관찰됩니다. `SYSTEMS_GRP`에는 transform 하나만 있고 그 아래 DAG 시스템 계층은 확인되지 않았습니다. 이는 구조 개선을 검토할 근거이지 자동 이동·이름 변경을 실행할 근거는 아닙니다.

Rig subtree에서 `_placement`, `_offset`, `_ctl`, `_env`, `_jnt` 소문자 suffix 또는 `sholder` 오탈자에 걸리는 경로가 다수 확인됐습니다. 네이밍 정리는 연결·키·reference·skin influence를 포함한 항목별 미리보기와 개별 승인으로만 진행해야 합니다. FK control과 FK joint의 중첩은 설계상 목적일 수도 있어 hierarchy만으로 이중 변환이나 오류라고 단정하지 않습니다.

기계 판독 요약: `validation/results/mca_live_rig_summary_20261123_1324.json`. Inspector 및 Outliner 캡처 모두 read-only였으며, live scene은 수정하지 않았습니다.

### 현재 로컬 검증

2026-11-23 재실행에서 외부 단위 테스트 45개, Maya 2027 `mayapy` disposable-scene 통합 테스트 82개가 모두 통과했습니다. PySide6 6.8.3 offscreen 런처 smoke도 PASS이며, 8개 탭과 snapshot 저장/복원 흐름을 검사했습니다. Python compileall도 PASS입니다.

- `validation/results/external_tests_20261123_1325.txt`
- `validation/results/maya_integration_20261123_1325.txt`
- `validation/results/pyside6_ui_smoke_20261123_1325.json`
- `validation/results/compileall_20261123_1325.txt`

실제 열려 있는 Maya main window에 대한 부모 연결, live production rig의 버튼 동작, 저장·복원은 아직 NOT TESTED입니다. 테스트는 별도의 mayapy 프로세스와 disposable scene에서 실행했습니다.

## 2026-11-23 11:48 UTC live refresh

MCA Maya MCP의 scene graph 조회에서 전체 1,647개 노드와 `|CHARACTER_RIG_GRP` 아래 696개 노드를 확인했습니다. 표준 top-level 6개 그룹은 모두 검색됐습니다. 그룹별 현재 subtree count는 `CONTROLS_GRP` 280, `SKELETON_GRP` 100, `ENVELOPE_GRP` 186, `SYSTEMS_GRP` 2, `GEOMETRY_GRP` 126, `SETUP_GRP` 1입니다. root 자체 1개를 더하면 696개입니다.

이번 조회에서 확인한 구조 차이는 다음과 같습니다.

- `CONTROLS_GRP`에는 컨트롤 외에 계산 joint, mesh, IK handle이 섞여 있습니다. 기존 parent/solver 연결은 검사하지 않은 상태에서 재배치하면 안 됩니다.
- `SKELETON_GRP|skeleton` 아래 샘플 naming은 `root`, `M_pelvis_jnt`, `M_spine1_jnt`, `M_chest_jnt`, `M_upchest_jnt`, `L_sholder_jnt` 등입니다. 신규 toolkit convention과 다르지만, 이 씬에서는 원본 이름을 보존하고 진단/선택 매핑을 제공해야 합니다.
- `ENVELOPE_GRP` 아래 `environment`와 `environment_bkup` 두 트리가 검색됩니다. 샘플 suffix는 소문자 `_env`이므로 backup tree와 중복 이름 가능성을 full path/UUID로 구분해야 합니다.
- `SYSTEMS_GRP`는 두 노드만 검색됐고, `SETUP_GRP`는 그룹 자신만 검색됐습니다. 현재 역할 분리가 scaffold 이름만큼 완성되어 있지는 않습니다.
- 왼쪽 다리 Outliner에는 소문자 `placement/offset`, `_ctl_grp`, `_Handler` 표기와 역발(reverse foot) joint branch가 함께 보입니다. `L_ball_IK` 하위에는 control placement와 별도의 IK handle도 검색됩니다. 이 관계만으로 의도 오류나 DG cycle을 단정하지 않습니다.

이 보고서의 기계 판독 요약은 `validation/results/mca_live_rig_summary_20261123_1148.json`입니다. 조회는 read-only이며 production scene을 수정하지 않았습니다. 계층 진단은 rename/reparent 전에 관련 제약, 연결, 애니메이션, skinCluster 영향까지 미리보기로 제시해야 합니다.

## 2026-11-23 10:58 UTC live refresh

MCA Maya MCP가 scene node total 1,637을 반환했습니다. `CHARACTER_RIG_GRP` 검색 범위에서는 686개 노드를 읽었고, top-level transform 여섯 개가 모두 존재합니다. 현재 선택은 `|CHARACTER_RIG_GRP|CONTROLS_GRP|BASE_CONTROL_GRP|L_Leg_ctl_grp|L_Leg_IK_grp|L_Leg_Reverse_CTL_GRP|L_leg_placement|L_leg_offset|L_Leg_IK_ctl|reverse_antcgi|L_heel_IK|L_toe_IK|L_ball_down_IK|L_ball_IK|group2` 하나입니다. 따라서 이 상태에서 snapshot을 저장하면 character 전체가 아니라 `group2`와 그 하위/직접 연결 노드 범위가 됩니다.

| Rig root 그룹 | 노드 수 | 주요 관측 |
|---|---:|---|
| `CONTROLS_GRP` | 273 | `BASE_CONTROL_GRP`, `M_root_PLACEMENT_GRP`; joint 27개, mesh 2개, ikHandle 1개 포함 |
| `SKELETON_GRP` | 97 | `skeleton` 아래 joint 85개와 `ikEffector` 1개; 이 root 범위에 ikHandle 없음 |
| `ENVELOPE_GRP` | 186 | `environment`와 `environment_bkup` 두 joint tree가 함께 있음; joint 총 170개와 constraint 포함 |
| `SYSTEMS_GRP` | 2 | transform 아래 DAG child 없음; parentConstraint 1개 |
| `GEOMETRY_GRP` | 126 | `nezuk_GRP`; mesh shape 64개 |
| `SETUP_GRP` | 1 | DAG child 없는 빈 transform |

현재 reverse-foot처럼 보이는 branch는 이전 10:25 관측의 world-root `|L_leg_placement`와 달리 rig 내부에 있습니다: `CONTROLS_GRP|BASE_CONTROL_GRP|L_Leg_ctl_grp|L_Leg_IK_grp|L_Leg_Reverse_CTL_GRP|L_leg_placement|L_leg_offset|L_Leg_IK_ctl|reverse_antcgi|L_heel_IK|L_toe_IK|L_ball_down_IK|L_ball_IK|L_ankle_IK`. `L_ball_IK` 아래에는 추가로 이름이 일반적인 `group2|group3|nurbsCircle1` curve branch가 있습니다. Outliner에서 현재 선택된 `group2`는 이 깊은 branch 내부입니다. 이름/부모를 자동으로 고치거나 옮기지 않습니다.

전체 scene graph type inventory에서 ikHandle은 2개였고, rig 내부 `L_arm_IK_Handler`와 `|bkup` 안의 같은 이름 복사본입니다. `SKELETON_GRP`에는 `effector7`이 있지만 현재 검사 결과에서 spline IK handle은 확인되지 않았습니다. Solver type node `ikSplineSolver`가 있다는 사실만으로 live spline system이 구성됐다고 보지 않습니다. `skinCluster11`은 `IK_spline_Handler_CRVShapeOrig`에서 geometry를 받아 `IK_spline_Handler_CRVShape`로 출력하며, influence matrix 입력은 `M_chest_IK_jnt`와 `M_pelvis_IK_jnt`입니다. 따라서 기존 curve/skin 연결을 일반 character mesh skin으로 취급하거나 수정하지 않습니다.

이 관측에 따르면 top-level six-group scaffold는 존재하지만 실제 역할은 분리되어 있지 않습니다. 특히 계산 joint·mesh·IK handle이 `CONTROLS_GRP`에 있고, backup ENV tree가 `ENVELOPE_GRP` 안에 있으며, `SYSTEMS_GRP`는 비어 있습니다. 이는 review 항목이지 자동 reparent/rename 제안이 아닙니다. character root 전체 snapshot은 duplicate backup tree를 포함할 수 있으므로 복구 목적에 맞는 좁은 module root를 선택하는 편이 낫습니다.

기계 판독 요약: `validation/results/mca_live_rig_summary_20261123_1058.json`. 조회는 read-only이며 scene을 수정하지 않았습니다.

## 2026-11-23 10:25 UTC incremental check

MCA Maya MCP의 graph query는 현재 scene node count 1,540을 반환했습니다. Outliner 캡처는 일부만 표시했으므로 full hierarchy의 갱신으로 간주하지 않습니다. 화면과 full DAG path query에서 다음 항목을 확인했습니다.

- `|L_leg_placement`는 `|CHARACTER_RIG_GRP` 바깥의 world-root transform입니다. 하위 경로는 `L_leg_offset → L_Leg_IK_ctl → reverse_antcgi`이며 그 아래에 `L_heel_jnt`, `L_ball_down_jnt`, `L_ball_jnt`, `L_ankle_jnt`, `L_toe_jnt`가 있습니다.
- 별도로 `|CHARACTER_RIG_GRP|CONTROLS_GRP|BASE_CONTROL_GRP|L_Leg_ctl_grp|L_Leg_IK_grp|L_reverse_foot_IK_ctl_grp|L_heel_placement|L_heel_offset|L_heel_jnt`라는 rig 내부 reverse-foot control branch도 존재합니다. 두 branch 사이의 연결/기능 관계는 이 Outliner 캡처만으로 단정하지 않습니다.
- Maya MCP에 short name `L_heel_jnt`, `L_ball_down_jnt`, `L_ball_jnt`, `L_ankle_jnt`, `L_toe_jnt`를 전달하면 각각 4, 4, 5, 5, 7개의 경로가 나와 ambiguous 오류가 납니다. 위의 정확한 full path를 전달하면 node 검사가 됩니다. 툴킷 입력과 metadata는 full DAG path/UUID를 우선 사용해야 합니다.
- `|CHARACTER_RIG_GRP|SKELETON_GRP|skeleton|root|M_pelvis_jnt|L_hip_jnt|L_knee_jnt|L_ankle_jnt`는 joint이며 local translate는 약 `(0, -4.76616, -0.0000183)`입니다. 이 값만으로 joint orientation을 수정할 이유는 없으며 validator 진단 자료로만 봅니다.

이 incremental query 결과는 `validation/results/mca_live_rig_summary_20261123_1025.json`에 저장했습니다. 씬은 read-only로 확인했고 rename, reparent, 생성, 속성 변경은 수행하지 않았습니다.

## 이전 live 상태 (2026-11-23 07:09 UTC)

MCA Maya MCP의 전체 scene graph를 페이지 단위로 읽어 요약했습니다. Maya 2027, 전체 DG/DAG 1,519 nodes이며 `|CHARACTER_RIG_GRP` 아래 결과는 577개입니다. 이 rig root의 직접 하위 표준 그룹 여섯 개는 모두 있습니다. 아래 그룹별 수치는 해당 subtree에 포함된 node type 기준입니다.

| 직접 그룹 | 내부 joint | mesh shape | 주요 관찰 |
|---|---:|---:|---|
| `CONTROLS_GRP` | 22 | 2 | `BASE_CONTROL_GRP`와 `M_root_PLACEMENT_GRP`가 직접 자식. 왼쪽 arm/leg controls와 계산 joint, IK handle 등이 섞여 있음 |
| `SKELETON_GRP` | 85 | 0 | `skeleton` subgroup, `M_motion_skeleton_parentConstraint`가 있음 |
| `ENVELOPE_GRP` | 85 | 0 | `environment` subgroup, `M_motion_envelope_parentConstraint`가 있음 |
| `SYSTEMS_GRP` | 0 | 0 | transform DAG 자식 없이 `M_motion_systems_parentConstraint`만 확인 |
| `GEOMETRY_GRP` | 0 | 64 | `nezuck_GRP` 아래 mesh shapes, `M_motion_geometry_parentConstraint`가 있음 |
| `SETUP_GRP` | 0 | 0 | 현재 비어 있음 |

이 수치로 볼 때 root의 그룹 명칭은 기본 6분류에 맞지만, 실제 구성은 역할 분리가 덜 되어 있습니다. 특히 Controls 아래 joint와 geometry 표시 mesh, live IK handle이 있고 Systems는 parent constraint 외에 live DAG 시스템 노드가 없습니다. 이미 작동 중일 수 있는 parenting/constraint 관계를 이름만 보고 옮기면 동작이 변할 수 있으므로 기존 노드는 이동/rename하지 않습니다. `M_root_PLACEMENT_GRP`와 `BASE_CONTROL_GRP`도 각기 다른 책임을 가질 수 있어 한 그룹으로 병합하지 않습니다.

이번 전체 scene graph에는 joint 468개, `skinCluster` type 노드 1개, ikHandle 2개가 반환됐습니다. joint와 IK handle 수에는 백업 tree가 포함됩니다. `|CHARACTER_RIG_GRP` 내부에는 ikHandle `L_arm_IK_Handler` 하나가 있고 `L_wrist_IK_ctl` 아래에 위치합니다. 다른 하나는 `|bkup` 아래에 있습니다. Graph 상 현재 root에는 spline IK handle/solver가 보이지 않아 spine solver를 작동 상태로 단정할 수 없습니다. `skinCluster11`은 `IK_spline_Handler_CRVShapeOrig` 입력과 `IK_spline_Handler_CRVShape` 출력에 연결되고 `M_chest_IK_jnt`, `M_pelvis_IK_jnt`를 influence로 가집니다. 이번 graph에서는 mesh에 연결된 skinCluster가 확인되지 않았습니다. ngSkinTools layer-data와 shellDeformer node도 있으므로 mesh deformation 전체가 없다고 단정하지 않고, 별도 skin/deformer 검사를 권고합니다.

Rig 내부의 SKELETON/ENVELOPE에는 L/R 팔·다리·손가락 체인이 있습니다. 오른쪽 체인은 `R_scapula_jnt/_env`를 포함하고, 오른쪽 finger joint는 일부 0–4 번호를 사용합니다. 기존 오른쪽 체인은 그대로 보존해야 합니다. 툴킷이 R arm/leg/hand controls를 자동 생성하는 근거는 아니며, 현재 자동 module builder도 L만 대상입니다. README의 snapshot·진단 기능은 full DAG path와 UUID를 사용해 `|bkup`의 동명 노드와 구분하도록 설계되어야 합니다.

이번 조회는 read-only입니다. MCP inspector가 짧은 이름으로 `R_scapula_env`, `R_scapula_jnt`, `L_arm_IK_Handler`를 요청했을 때 `|bkup`과 `|CHARACTER_RIG_GRP` 양쪽의 중복 이름 때문에 모호성 오류가 났습니다. full DAG path를 지정하면 노드 검사가 성공했습니다. 기존 UI/빌더에서 short name만으로 노드를 찾는 코드는 백업 트리가 존재하는 씬에서 모호할 수 있으므로 full path 기반 preflight가 필요합니다.

라이브 graph는 총 940개 노드, 648개 DAG 경로, 273개 joint를 반환했습니다. 이 수에는 27개의 ngSkinTools layer-data 노드와 1개의 USD settings 노드가 포함됩니다. 2026-11-22 11:43 UTC selection 조회는 12개 transform을 반환했습니다. 대상은 왼손 Index/Middle/Pinky/Ring의 articulation 1–3 control이며, full DAG 경로는 live inventory JSON에 저장했습니다.

주요 DAG 루트와 graph 내 경로 수:

- nezuk_GRP: 124
- environment: 92
- base_ctL_grp: 198
- One_Finger: 8
- ETC: 5
- skeleton: 95
- skeleton1: 87
- L_heel_placement: 19

전체 이름/타입 목록은 validation/results/mca_live_scene_inventory_20261122.json에 저장했습니다.

## 기존 리그 구조

- environment에는 소문자 _env joint 체인이 있습니다. skeleton과 skeleton1은 별도의 계산/가이드 joint 계열입니다.
- base_ctL_grp 아래에 legacy control 그룹과 body_ctL_grp가 있습니다. 컨트롤 그룹명은 _placement, _offset, _ctl 표기를 사용합니다.
- 이름에는 L_sholder_IK 같은 기존 철자 및 대소문자 차이가 있습니다. 기존 이름은 자동 변경하지 않습니다.
- L_heel_placement에 reverse-foot처럼 보이는 pivot 계층은 있으나, 해당 계층만으로 live IK 연결을 추정하지 않습니다.

## IK / skin 연결에서 확인한 사항

Arm:
- L_arm_IK_Handler는 ikRPsolver를 사용하고 L_sholder_IK에서 시작합니다.
- effector2의 DAG 부모는 L_elbow_IK지만 translate 입력은 L_wrist_IK에서 옵니다. effector 부모만으로 chain 끝을 판단하지 않습니다.
- arm pole vector constraint가 있습니다.

Spine:
- IK_spline_Handler는 ikSplineSolver를 사용하고 M_pelvis_jnt에서 시작합니다.
- effector7은 DAG상 M_spine3_jnt 아래에 있지만 effector.translateX/Y/Z 입력은 M_chest_jnt에서 옵니다. 따라서 실제 spline IK 종단은 chest입니다. 기존 spline에 upChest를 포함했다는 증거는 없습니다.

Leg:
- 씬 graph에서 ikHandle은 arm과 spine 두 개만 찾았습니다. leg IK handle은 없습니다. 기존 leg control/pivot 계층의 실제 solver 구동은 구성되지 않았거나 확인되지 않은 상태입니다.

Skin:
- 7개 geometry skinCluster는 각각 실제 mesh shape에 연결되어 있으며 같은 23개 influence를 가집니다. 중심 torso/head/face와 왼쪽 arm 영향입니다. leg와 오른쪽 arm influence는 이 cluster 목록에 없습니다.
- skinCluster11은 IK_spline_Handler_CRVShape에 연결되고 M_chest_IK_jnt, M_pelvis_IK_jnt 두 influence를 가집니다.
- 이 목록은 조회한 skinCluster의 influence 사실만 나타냅니다. 다른 mesh가 unskinned라고 단정하지 않습니다.
- 상세 경로와 보존 전제는 validation/results/mca_live_rig_diagnostics_20261122.json에 있습니다.

## 툴킷 적용 원칙

1. 기존 DAG를 rename/reparent하지 않고, 생성 노드만 module metadata로 소유합니다.
2. 기존 ENV, skinCluster, geometry, animation key는 자동 수정하지 않습니다.
3. 새 builder는 명시한 guide/attachment만 사용하며 이름 충돌과 skin-bound 입력은 사전 차단합니다.
4. 현재 leg handle이 없으므로 leg builder는 기존 pivot을 먼저 검토하는 preview와 입력 검증 후 별도 module로 생성합니다.
5. spine은 이미 chest endpoint를 사용합니다. future builder도 chest 종단과 독립 UpChest FK를 유지해야 합니다.

## 검증 상태

- Python 단위 테스트: PASS 17 / FAIL 0.
- Maya 2027.3 standalone 통합 테스트: PASS 37 / FAIL 0.
- Python compileall 및 JSON 구문 검사: PASS.
- Interactive Maya GUI 런처 반복 실행 smoke test: NOT TESTED. 실행 스크립트는 tests/maya_gui_smoke_test.py이며 docs/installation.md에 방법이 있습니다.
- 실제 캐릭터 애니메이션 품질 및 각 공간 조합의 연속 프레임 검증: NOT TESTED.

현재 live scene의 모든 조회는 read-only였습니다.

## 최신 CHARACTER_RIG_GRP 검사 (2026-11-23)

이후 연결된 씬을 MCA Maya MCP로 다시 조회했습니다. 현재 Outliner에 `CHARACTER_RIG_GRP`가 있고, 아래 표준 top-level 그룹 여섯 개가 확인됩니다: `CONTROLS_GRP`, `SKELETON_GRP`, `ENVELOPE_GRP`, `SYSTEMS_GRP`, `GEOMETRY_GRP`, `SETUP_GRP`. 해당 root나 노드에는 변경을 가하지 않았습니다.

| 영역 | 확인된 DAG 구조 | 관찰 및 권고 |
|---|---|---|
| Controls | `CONTROLS_GRP → BASE_CONTROL_GRP → L_Leg_ctl_grp / L_arm_ctl_grp` | 컨트롤 hierarchy 안에서 `_placement`, `_offset`, `_ctl`처럼 suffix 대소문자가 규약과 다릅니다. 전체 Controls subtree 검색에는 12개 joint와 2개 mesh가 포함됩니다. 계산 joint와 FK/IK 표시 mesh가 의도된 예외인지 별도로 확인해야 합니다. |
| Skeleton | `SKELETON_GRP → skeleton` | 내부 그룹 `skeleton`은 표준 suffix가 아닙니다. subtree 검색에서 85개 joint를 확인했습니다. 대소문자 및 내부 namespace/분기 구조를 수동 검토해야 합니다. |
| Envelope | `ENVELOPE_GRP → environment` | 내부 그룹 `environment`는 표준 suffix가 아닙니다. subtree 검색에서 85개 joint를 확인했습니다. 영향 joint 여부는 개별 skinCluster 연결로 확인해야 하며, 이름만으로 skin influence라고 단정하지 않습니다. |
| Systems | 표준 `SYSTEMS_GRP` 노드는 있으나 그 아래 DAG 자식이 없습니다. | 읽기 결과에서 `SYSTEMS_GRP` 아래 live system DAG 노드가 보이지 않습니다. IK handle 등 기존 연결을 확인한 뒤 시스템 그룹의 의도된 역할을 정리할 필요가 있습니다. |
| Geometry | `GEOMETRY_GRP → nezuk_GRP` | Geometry subtree는 별도 관리되고 있습니다. 기존 geometry를 이동하지 않습니다. |
| Setup | `SETUP_GRP` | 현재 빈 그룹입니다. placeholder라면 적절합니다. |

현재 `L_arm_IK_Handler`의 full DAG 경로는 `CONTROLS_GRP/BASE_CONTROL_GRP/L_arm_ctl_grp/L_arm_IK_grp/L_wrist_IK_placement/L_wrist_IK_offset/L_wrist_IK_ctl/L_arm_IK_Handler`입니다. 즉 handle이 손목 IK control subtree에 있습니다. 이 관계는 작동에 영향을 줄 수 있으므로, 이름이나 그룹 정리를 위해 handle을 `SYSTEMS_GRP`로 옮기는 변경은 제안하지 않습니다. 전체 graph를 페이지 끝까지 조회했을 때 `CHARACTER_RIG_GRP` 아래 ikHandle은 이 arm handle 하나였고, `SKELETON_GRP`에는 `effector7`이 남아 있습니다. 이전 11월 22일에는 spline handle이 관측됐으므로, 현재 spline solver 상태는 이전 기록과 달라졌을 가능성이 있습니다. DG 연결을 추가로 확인하기 전에는 spline이 유효하거나 orphan이라고 단정하지 않습니다. 별도 `bkup`에도 백업용 arm handle 및 leg/control 계층이 있습니다.

이번 검사로 기존 rig의 주요 이슈가 root 그룹 누락이 아니라 내부 suffix 대소문자, Controls/Skeleton/Envelope 역할 혼재 가능성, 비어 있는 Systems DAG 계층임을 확인했습니다. 새 RIG 구조 진단은 이제 선택 root 아래 모든 transform/joint 이름과 Controls/System 그룹의 mesh/joint/DAG inventory를 검사하도록 확장했습니다. 이 진단은 보고만 하며, 기존 계층을 자동 이동하거나 rename하지 않습니다.

## 최신 라이브 관측 추가 (2026-11-22 11:52 UTC)

이 문서 앞부분의 940개 노드 기록은 이전 시점의 스냅샷입니다. 최신 MCA graph 재조회 결과는 968개 노드, DAG 경로 648개, joint 273개입니다. 증가분은 multiplyDivide +14, unitConversion +14였고 DAG/joint 수는 동일했습니다. 정확한 비교와 선택 상태는 [라이브 씬 변경 기록](../../validation/results/mca_live_scene_delta_20261122_1152.md)을 참고하십시오. 조회는 읽기 전용이며 씬을 수정하지 않았습니다.


## 2026-11-23 09:57 UTC live read-only recapture

MCA Maya MCP의 Maya 2027 scene graph를 다시 조회했습니다. 전체 씬은 1,539개 노드이며 `|CHARACTER_RIG_GRP` 하위는 573개입니다. 조회는 read-only였고 씬을 수정하지 않았습니다. 원시 요약은 [MCA 라이브 리그 요약](../../validation/results/mca_live_rig_summary_20261123_latest.json)에 기록했습니다.

| 직접 그룹 | 전체 하위 노드 | 주요 노드 유형 | 관찰 |
|---|---:|---|---|
| `CONTROLS_GRP` | 252 | transform 141, curve 71, joint 19, mesh 2, constraint 17, IK Handle/Effector 각 1 | `BASE_CONTROL_GRP` 아래 controls뿐 아니라 계산 joint, mesh, IK 및 constraint도 함께 있음. `M_root_PLACEMENT_GRP`도 직접 자식 |
| `SKELETON_GRP` | 97 | joint 85, transform 3, parentConstraint 7, orientConstraint 1, effector 1 | chain container 이름이 `skeleton` |
| `ENVELOPE_GRP` | 94 | joint 85, transform 3, parentConstraint 5, orientConstraint 1 | chain container 이름이 `environment` |
| `SYSTEMS_GRP` | 2 | transform 1, parentConstraint 1 | DAG 자식 없음 |
| `GEOMETRY_GRP` | 126 | mesh 64, transform 61, parentConstraint 1 | `nezuk_GRP` 아래 geometry가 분리되어 있음 |
| `SETUP_GRP` | 1 | transform 1 | 비어 있음 |

최상위 role group 여섯 개는 모두 존재하지만 내용 분리는 불완전합니다. 특히 `CONTROLS_GRP`의 joint 19개와 mesh 2개, IK handle/effector는 이름만으로 역할을 정하기 어렵습니다. `SKELETON_GRP`와 `ENVELOPE_GRP`에는 각 85개 joint가 있으나 컨테이너 이름은 toolkit 규칙과 다릅니다. `SYSTEMS_GRP`는 현재 live 시스템 DAG 노드를 보유하지 않습니다. geometry 분리는 비교적 명확합니다.

master control DAG는 `M_root_CTL → M_motion_CTL → M_cog_CTL` 순서이고 각 control에 `PLACEMENT_GRP → OFFSET_GRP → CTL` 계층이 확인됩니다. 사용자가 요청한 root/global 중복 제거 방향 및 pelvis를 직접 구성하는 작업 흐름과 잘 맞는 구조입니다. 별도 `M_global_CTL`은 이 경로에서 보이지 않습니다. 다만 root scale과 output-group scale 연결의 실제 평가 결과는 별도 검증해야 합니다.

이 구조는 진단 제안의 근거로 사용하되, 기존 그룹·joint·constraint·mesh를 자동으로 rename하거나 이동하지 않습니다. 실제 연결 그래프와 스키닝 여부를 확인하고 사용자가 개별 제안을 승인한 경우에만 구조 편집을 수행해야 합니다. 전체 씬의 이름 수가 과거 요약과 다른 점은 씬이 변했음을 보여주므로, 과거 카운트를 현재 상태로 간주하지 않습니다.


## 2026-11-23 09:57 UTC global scale 진단 범위

툴킷 validator는 `M_global_CTL` 또는 compact scaffold의 `M_root_CTL`을 master scale host 후보로 보고 uniform scale 및 `SKELETON_GRP`, `ENVELOPE_GRP`, `SYSTEMS_GRP`, `GEOMETRY_GRP`의 scale 전달 연결을 진단합니다. Maya standalone fixture에서 namespace, 비균일 scale 오류, output group 연결 누락 경고를 테스트했습니다.

이 테스트는 toolkit 규약의 진단 동작을 검증한 것이며 현재 legacy live rig가 이 규약을 따르거나 global scale에서 double-transform이 없다는 증거는 아닙니다. Live rig 연결 전체를 확인하기 전에는 validator 결과를 바탕으로 scale 연결을 자동 수정하지 않습니다.
## 2026-11-23 11:18 UTC 선택 범위 갱신

MCA Maya MCP에서 scene graph 총 1,636개 노드와 현재 Outliner 선택 1개를 read-only로 확인했습니다. 선택은 캐릭터 전체가 아니라 다음 transform입니다.

`|CHARACTER_RIG_GRP|CONTROLS_GRP|BASE_CONTROL_GRP|L_Leg_ctl_grp|L_Leg_IK_grp|L_Leg_Reverse_CTL_GRP|L_leg_placement|L_leg_offset|L_Leg_IK_ctl|reverse_antcgi|L_heel_IK|L_toe_IK|L_ball_down_IK|L_ball_IK|L_ball_IK_ctl_placement`

Outliner에서 이 항목의 하위는 `L_ball_IK_ctl_offset > nurbsCircle1`로 보입니다. 이 root로 분류형 snapshot을 만들면 character 전체가 아니라 선택 root와 그 하위 DAG, 직접 연결된 dependency node가 범위입니다. 더 넓은 범위를 저장하려면 원하는 상위 그룹을 선택해야 합니다. 자동 rename/reparent/scene 변경은 하지 않았습니다. 전체 role-group 수치는 새로 측정하지 않았으며, 마지막 전체 계층 분석은 10:58 UTC 기록을 유지합니다.

## 2026-11-23 11:31 UTC 선택 branch 재확인

MCA Maya MCP read-only 조회에서 scene graph는 1,639개 node, Outliner selection은 1개 transform입니다. 선택 DAG 경로는 아래와 같습니다.

`|CHARACTER_RIG_GRP|CONTROLS_GRP|BASE_CONTROL_GRP|L_Leg_ctl_grp|L_Leg_IK_grp|L_Leg_Reverse_CTL_GRP|L_leg_placement|L_leg_offset|L_Leg_IK_ctl|reverse_antcgi|L_heel_IK|L_toe_IK|L_ball_down_IK|L_ball_IK|L_ball_IK_ctl_placement|L_ball_IK_ctl_offset|L_ball_IK_ctl_grp`

Outliner에서 `L_ball_IK_ctl_placement > L_ball_IK_ctl_offset` 아래에 선택된 transform이 보입니다. 11:18 UTC 조회의 1,636 nodes / `L_ball_IK_ctl_placement` selection과 비교해 상태가 달라졌으나 변경 원인은 확인하지 않았습니다. 선택 root는 조상 transform이나 character 전체가 아니므로, snapshot 시 상위 DAG 또는 인접한 여러 모듈은 포함하지 않습니다. 노드는 수정하지 않았습니다. machine-readable 관측: `validation/results/mca_live_selection_20261123_1131.json`.

## 2026-11-23 11:35 UTC joint/control branch 관측 (11:42 UTC path verified)

MCA Maya MCP read-only graph에서 scene은 1,639 nodes, selection은 `L_ankle_IK` joint로 확인됐습니다. Outliner 캡처에서 `L_ball_IK_ctl_placement`은 `L_ankle_IK`의 직접 부모가 아니라 `L_ball_IK` joint 하위에 있고, `L_ankle_IK`와 형제 branch입니다. 실제 DAG 경로와 판단 유보는 `validation/results/mca_live_branch_20261123_1142.json`에 기록했습니다.

이 placement은 computation joint `L_ball_IK` 하위에 있어 double transform/evaluation feedback 의심 후보입니다. 추가 MCA plug 검사에서 `L_ball_IK` rotate와 placement worldMatrix에 direct DG connection은 보이지 않았고, placement 아래 `L_ball_sch_IK_Handler`는 `ikSCsolver`와 `L_ball_jnt` startJoint, `effector8`를 가집니다. 이 정보만으로 evaluation cycle을 증명할 수 없으므로 자동 이동하지 않습니다. 툴킷 구조 진단에 `control_space_under_joint` WARNING을 추가했고, Maya fixture에서 읽기 전용 진단을 검증합니다.

## 2026-11-23 12:27 UTC 라이브 재조회

MCA Maya MCP 읽기 전용 graph 조회에서 장면 노드 1,652개와 `|CHARACTER_RIG_GRP` 및 하위 노드 697개(root 포함)를 확인했습니다. 기존 역할 그룹 여섯 개는 계속 존재합니다. 현재 subtree 개수는 `CONTROLS_GRP` 281, `SKELETON_GRP` 100, `ENVELOPE_GRP` 186, `SYSTEMS_GRP` 2, `GEOMETRY_GRP` 126, `SETUP_GRP` 1입니다. 11:48 조회보다 scene 전체는 5개, rig subtree는 1개 늘었습니다.

역할 그룹 분리는 아직 완성되지 않았습니다. `CONTROLS_GRP`에 계산 joint와 live IK/effector/constraint 노드가 포함됩니다. `SKELETON_GRP`에는 joint 85개와 하위 constraint/effector가 있습니다. `ENVELOPE_GRP`는 joint 170개, `environment`와 `environment_bkup` 두 체인, constraint 11개를 포함합니다. `SYSTEMS_GRP`는 그룹과 constraint 하나만 검색됩니다. `SETUP_GRP`는 자식 DAG 노드가 없습니다. `GEOMETRY_GRP`는 mesh shape 64개와 transform 61개를 포함합니다.

기존 네이밍에는 소문자 `_placement`, `_offset`, `_ctl`, `_env` suffix와 `L_sholder` 표기가 관측됩니다. 이는 다음 이름 검토를 위한 진단 결과이며, 자동 rename 지시가 아닙니다. 연결, 애니메이션, skinCluster, 노드 ID를 확인하기 전에는 변경하면 안 됩니다. 기존 scapula branch는 소스 계층에 남겨두고 자동 삭제하지 않습니다. 툴킷은 구조 수정을 제안하더라도 각 항목을 사용자가 열어 확인하고 승인하도록 유지해야 합니다.

`CONTROLS_GRP` graph 조회는 281개 중 최대 200개까지 반환되어 node type 전체 분포는 확인하지 못했습니다. 이 조회는 evaluation cycle 없음, animation continuity 또는 skin preservation을 증명하지 않습니다. 장면을 수정하지 않았습니다. 기계 판독 보고서: `validation/results/mca_live_rig_summary_20261123_1228.json`.



## 2026-11-23 12:57 UTC ? Maya 2027 MCP read-only refresh

MCA Maya MCP returned four pages for the `CHARACTER_RIG_GRP` search. Each page reported a total of 705, and the concatenated results contained 705 unique entries. The count includes the root. No Maya scene edits were made. Detailed counts are in `validation/results/mca_live_rig_summary_20261123_1258.json`.

- The six expected direct role groups exist: `CONTROLS_GRP`, `SKELETON_GRP`, `ENVELOPE_GRP`, `SYSTEMS_GRP`, `GEOMETRY_GRP`, and `SETUP_GRP`. Their names and top-level roles are appropriate.
- `CONTROLS_GRP` contains 32 joints and 4 IK handles, in addition to controls, curves, constraints, effectors, and 2 meshes. The current hierarchy mixes animator controls with computation/solver content. Moving nodes to `SKELETON_GRP` or `SYSTEMS_GRP` may disrupt constraints, animation, spaces, or evaluation, so no bulk move is recommended.
- `SYSTEMS_GRP` has no meaningful system DAG content in this inventory, while `SETUP_GRP` is empty. Keep both groups; populate them through explicit future builds or reviewed organization.
- `ENVELOPE_GRP` contains 170 joints and backup-like `environment` branches. Verify skin influences and branch ownership before any rename or movement. The scene already has R-prefixed nodes; this is not authorization to generate more R modules.
- Names include lowercase legacy suffixes such as `_placement`, `_offset`, `_ctl`, `_env`, and `_jnt`; arm branches contain the spelling `sholder`. The structural audit now attaches deterministic `suggestedLeafName` values for clear normalization cases, but it does not apply them. Check collisions and dependencies before manual renaming.

### Structure assessment

The top-level group structure is suitable. The main inconsistency is the content placed inside those groups. A safe cleanup should begin with a per-node dependency preview covering animation keys, skin influence membership, constraints, space-switch connections, and before/after world matrices. Preserve the current branches until that evidence is available.


## 2026-11-23 13:54 UTC 최신 MCA 재확인

MCA Maya 2027의 read-only graph에서 총 393개 scene node를 반환했습니다. Outliner screenshot에는 world root 아래 `monkey_base`, `vanellope_reference`, `working`이 보입니다. `working` 아래에는 `polySurface1`, `group1`, `polySurface4`, `polySurface5`, `monkey_retopo`가 보이고 `group1` 아래에는 `polySurface2`, `pSphere1`, `polySurface3`가 있습니다.

현재 graph 검색/전체 노드 페이지에서 `CHARACTER_RIG_GRP`, joint, skinCluster, constraint, IK handle은 확인되지 않았습니다. 따라서 과거 705/1,652/1,639 node 리그 관측은 현재 상태로 간주하지 않습니다. 현재 씬에서 기존 skeleton 기반 컨트롤/IK-FK/DRV-ENV 빌드나 리그 복구는 입력 skeleton이 생길 때까지 수행할 수 없습니다. 모델 그룹의 transform과 mesh는 그대로 두며, read-only 관측만 했습니다.

Machine-readable observation: [`mca_current_scene_summary_20261123_1354.json`](../../validation/results/mca_current_scene_summary_20261123_1354.json).


## 2026-11-23 14:13 UTC 최신 MCA 재확인

MCA Maya 2027 전체 scene graph를 3페이지에서 모두 조회했습니다. 총 417 nodes이며 DAG node는 75개(transform 32, mesh 39, camera 4)입니다. `CHARACTER_RIG_GRP`, joint, skinCluster, constraint, IK handle은 다시 확인되지 않았습니다.

Outliner에는 `monkey_base`, `vanellope_reference`, `working`과 12개 `retopoGuide_*` objectSet이 보입니다. `working`에는 기존 polySurface와 `monkey_retopo` mesh가 있고, `group1` 아래에는 `polySurface2`, `pSphere1`, `polySurface3`가 있습니다. 최근 추가된 것은 retopo guide sets이며 rig/skeleton은 아닙니다. 해당 model/guide 구조를 그대로 두었고 read-only 조회만 수행했습니다.

Machine-readable observation: [`mca_current_scene_summary_20261123_1413.json`](../../validation/results/mca_current_scene_summary_20261123_1413.json).

## 2026-11-23 14:44 UTC 현재 씬 재확인

MCA Maya 2027에서 전체 scene graph 513개를 읽고 Outliner를 다시 캡처했습니다. 현재 Outliner에는 `group > pasted__skeleton`이 보입니다. 해당 skeleton subtree는 95개 node(85 joints, 7 constraints, 1 ikEffector, 1 transform)이며, 전체 씬에서 `_CTL` 이름 검색 결과는 0개입니다. SkinCluster와 IK handle도 없습니다. 표준 `CHARACTER_RIG_GRP`는 없습니다.

이는 14:13 관측과 달라졌습니다. 현재 skeleton은 과거에 가져온 `pasted__` prefix, lowercase `_jnt`, `L_sholder`/`R_sholder` 표기와 기존 constraint를 포함합니다. L/R 가지와 scapula도 존재합니다. 기존 데이터를 유지하면서 작업하려면 snapshot부터 저장하고, 선택한 joint chain 별로 검사한 후 FK/IK/DRV 및 별도 ENV 생성을 진행해야 합니다. 이름 변경이나 hierarchy 변경은 전체 경로·연결·skin 상태를 별도로 점검하고 사용자가 승인하기 전까지 적용하지 않습니다.

이번 Outliner/graph 조회는 read-only이며 scene 수정은 없었습니다. 기계 판독 요약은 [`mca_current_scene_summary_20261123_1444.json`](../../validation/results/mca_current_scene_summary_20261123_1444.json)입니다.

## 2026-11-23 15:03 UTC 체인 값 재확인 및 빌더 fixture 검사

MCA Maya MCP 전체 graph는 512 nodes로 반환되었습니다. `|group|pasted__skeleton` subtree는 95 nodes이며 85 joints, 7 constraints, 1 ikEffector, 2 transforms입니다. SkinCluster, IK handle, `_CTL`, `CHARACTER_RIG_GRP`는 없습니다. 14:44 조회 이후 전체 node 수가 하나 줄었습니다. 삭제/변경 원인은 확인하지 않았습니다.

실제 scene의 선택 source 값을 Maya MCP로 읽었습니다. 팔 체인은 `pasted__L_sholder_jnt → pasted__L_elbow_jnt → pasted__L_wrist_jnt`이며 jointOrient는 각각 `(0, 0, -143)`, `(41, 0, 0)`, `(0, 115, 0)`입니다. 다리는 hip/knee/ankle/ball/toe 순이며 hip과 ball에 3축 회전값이 있고, 발 관절의 local offset에는 X/Z 성분도 있습니다. Spine child translateY 길이는 spine01 1.674, spine02 0.291, spine03 0.284, chest 0.499입니다. Joint 좌표/회전값을 정규화하거나 자동 수정하지 않았습니다.

이 값을 별도 disposable Maya 2027 fixture에 재구성해 검증했습니다. Arm builder는 legacy 이름, 관측 jointOrient, 그리고 constraint-driven elbow guide를 사용해 빌드 후 source matrix·parent·constraint를 유지했습니다. Leg builder는 관측 jointOrient/발 offset으로 FK/IK/DRV 및 RP/SC/SC handles를 만들고 IK control 이동에 따라 결과 ankle이 움직이는 것을 통과했습니다. Spine builder는 관측 local length와 legacy names, chest orientConstraint를 재현해 Spline IK를 생성하고 source joints를 보존했습니다. **이는 Maya fixture 검증이며 연결된 실제 Maya scene에 빌드한 결과가 아닙니다.**

최신 machine-readable scene observation: [`mca_current_scene_summary_20261123_1503.json`](../../validation/results/mca_current_scene_summary_20261123_1503.json). 전체 검증 결과는 `coverage_status.md`의 15:03 체크포인트에 기록했습니다. 라이브 Maya 씬은 계속 read-only입니다.
