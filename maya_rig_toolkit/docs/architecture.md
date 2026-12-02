# 툴킷 아키텍처

## 런타임 경계

- `core/`는 네이밍, DAG 변환, joint 복제, metadata, 로깅, undo helper를 담당합니다. 테스트와 재사용을 위해 함수는 `maya.cmds`를 인자로 받습니다.
- `modules/`는 Maya scene 작업 단위입니다. 빌더는 노드 생성 전에 입력을 검사하고 생성 노드, 출력, metadata 노드, scene 변경 여부를 반환합니다.
- `ui/`는 Maya 메인 창에 연결되는 PySide6 다이얼로그입니다. Maya scene 변경은 메인 스레드에서 동기 실행하며 worker thread에서는 `maya.cmds`를 호출하지 않습니다.
- `tests/test_*.py`는 일반 Python 단위 테스트입니다. `tests/maya_integration_tests.py`는 `maya.standalone` 전용이며 `MRT_ALLOW_SCENE_RESET=1`을 명시한 disposable scene에서만 초기화합니다.
- `docs/scene_assessment.md`는 확인한 구형 hierarchy를 기록합니다. 툴킷은 기존 노드를 소유하거나 이름을 바꾸지 않고 옆에 새 노드를 추가합니다.

## 씬 소유권 및 모듈 계약

각 빌드 모듈은 Maya `network` 노드에 모듈명/버전, 소유 노드 message 연결, guide 경로, JSON 입출력 attachment, rest metadata를 기록합니다. `ENVELOPE_GRP`와 `skinCluster`는 toolkit-owned 노드로 등록하지 않습니다. DG utility node는 transform group 아래에 parent하지 않습니다.

Rebuild는 dry-run 우선입니다. Preview는 키가 있는 소유 노드, 누락되거나 모호한 입력, 보호 노드, 목록에 없는 DAG 자식, metadata에 선언되지 않은 외부 입력, 의도하지 않은 외부 소비자, root 이외 namespace를 차단합니다. 확인 후 실행하면 해당 metadata의 소유 노드만 임시 이름으로 옮기고, 저장된 입력으로 다시 빌드한 다음 새 metadata를 검증하고 기존 소유 DAG 루트와 DG 노드를 삭제합니다. Builder나 검증이 실패하면 새로 만든 모듈 노드만 제거하고 Maya UUID로 기존 이름을 복구합니다. Undo chunk는 사용 편의를 위한 묶음이며 트랜잭션/자동 복구로 취급하지 않습니다. 키가 있는 모듈은 수동으로 키를 보존한 후 재빌드해야 합니다.

## 현재 모듈 계약

| 모듈 | 입력 | 출력 | 현재 구현 |
|---|---|---|---|
| `hierarchy_builder` | 선택적 root 이름 | rig 그룹 6개, ROOT/MOTION/COG controls | UI 미리보기/확인으로 신규 생성; 기존 이름 충돌 시 중단; root uniform scale, motion이 skeleton/ENV/systems/geometry를 제어, COG는 현재 미연결 |
| `control_builder` | 소스 joint, shape/size | placement/offset/control 그룹 | 소스 joint 보존 |
| `env_bridge` | 순서가 명시된 DRV 및 skin-bound ENV 체인 | ENV rotate만 구동하는 orientConstraint | 길이/rest 검사, translate/JO/skin 데이터 보존 |
| `spine_builder` | pelvis/spine01-03/chest 순서의 guide | SPL joint, spline IK, curve, controls/up objects | Maya 2027.3에서 Advanced Twist enum 값/라벨 확인 |
| `upchest_builder` | chest 결과 및 별도 upChest guide | 독립 FK control/driver | upChest는 spline chain 밖에 유지 |
| `arm_builder` | shoulder/elbow/wrist guide, upChest attachment, World/Root/UpChest targets | FK/IK/DRV chain, RP handle, 독립 IK/PV space switches | 현재 L side만 지원; target과 start attachment를 명시 |
| `leg_builder` | hip/knee/ankle/ball/toe, 측정 pivot 위치, bank 부호, World/Root/Pelvis targets | FK/IK/DRV chain, RP/SC handles, reverse foot, 독립 IK/PV space switches; pelvis target은 FK/IK/DRV chain container와 설정 controls에 적용 | 현재 L side만 지원; pivot과 target을 명시 |
| `hand_builder` | wrist 결과 및 손가락 5개, 각 3개 guide | FK driver/control, hand automation | 현재 L hand만 지원 |
| `face_builder` | neck/head/jaw/tongue guide와 attachments, 선택적 feature guide | driver, FK/aim controls, teeth attachments | 명시된 feature만 생성 |
| `rest_manager` | 선택 joint와 JSON snapshot | 저장/비교 및 명시적 선택 joint 복원 | Preview-first; translate/rotate만 적용하고 ENV/skinned/keyed/connected/locked joint 거부 |
| `scene_snapshot` | Outliner에서 선택한 DAG 루트 및 직접 연결된 dependency nodes | joint/controller/constraint/skinCluster/DG/DAG/plug connection별 `.mrtpkg` 저장·비교·복원 | UUID 우선 식별. 별도 `connections` 복원은 저장된 정확한 plug edge만 대상으로 reference/plug/충돌/자료형/upstream cycle을 사전 검사하고, 적용 뒤 `cycleCheck` 후 새 연결을 확인/rollback. 전체 graph나 누락 node 재생성은 하지 않음. geometry topology와 influence UUID가 정확히 일치할 때만 기존 skinCluster weights 적용 |
| `space_switch` | driven space group, parent target, placement | enum/constraint switch | target 구성은 caller가 지정 |
| `ik_fk_match` | 결과 joint와 control placement | 월드 공간 placement 갱신 | key나 switch 설정 변경 없음 |
| `rig_reset` | 선택 control | 편집 가능한 기본값으로 reset | key/연결/잠금 채널은 건너뜀 |
| `module_rebuild` | module metadata network | 검증된 재빌드 또는 읽기 전용 Preview | 위험한 외부 dependency와 animation은 차단 |
| `rig_validator` | 현재 Maya scene | ERROR/WARNING/INFO 진단 | 비파괴, 자동 수정 없음 |

## 남은 한계

Toolkit UI는 skeleton joint를 생성하지 않지만 신규 RIG 그룹 계층은 미리보기/확인 후 생성합니다. `SETUP_GRP`는 현재 비어 있는 자리이며 guide/rest DAG helper를 자동 생성하지 않습니다. Metadata와 constraint/math 유틸리티는 transform group 밖의 DG node로 관리합니다. 사용자가 pelvis control과 기존 rig output groups를 관리합니다. Arm/leg builders는 지정된 출력 그룹 아래에 새 계산 체인을 추가하며 가이드 joint는 보존합니다. Root/global 단계는 scaffold helper에서 M_root에 통합되어 있습니다. Leg UI는 ankle/ball/toe에서 pivot을 추정하므로 특수 발은 별도 검토가 필요합니다. 손/얼굴 모듈은 선택 기반 입력 UI가 있으며 미리보기 후 빌드합니다. 스냅샷 복원은 선택한 비스킨 joint의 translate/rotate만 적용하며 jointOrient, skin, 키를 수정하지 않습니다. IK/FK matching은 표준 테스트 체인에서 검증했고, 모든 사용자 애니메이션 클립에 대해 보장하지 않습니다.

## UUID 조회 방식

Snapshot 비교와 module rebuild은 Maya `cmds.ls(uuid, long=True)`로 UUID를 노드 경로로 직접 해결합니다([Autodesk Maya 2027 ls 문서](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/ls.html)). 저장 항목마다 전체 scene을 다시 순회하지 않으며, 외부 단위 테스트에서 전체 scene enumeration이 없는 경로를 검증합니다.
