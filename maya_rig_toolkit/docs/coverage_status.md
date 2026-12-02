# 기능 범위 및 검증 상태

## 최신 체크포인트 — 2026-11-24 03:27 UTC

- 기존 사용자 지시를 재확인해 `.ma`/`.mb` 파일을 열거나 수정·저장하지 않았습니다. 현재 Maya는 MCA read-only Outliner/graph 조회로만 확인했습니다.
- Outliner 선택 `|L_wrist_drv_jnt1` 아래 25 joint를 확인했습니다. Thumb/Index/Middle/Ring/Pinky가 각각 인덱스 0–4의 5-joint chain이며, 기존 소문자 `drv_jnt` 이름과 toolkit 기준 예시(3 articulation, `_DRV_JNT`)가 다릅니다. 자동 rename/rebuild 대상이 아니라 사용자 선택 기반 구성 시 참고할 기존 구조입니다. 상세는 `docs/scene_assessment.md`.
- 외부 Python 단위 테스트 56 PASS (`python -m unittest discover -s maya_rig_toolkit/tests -p 'test_*.py'`). 이번 체크포인트에서는 Maya `mayapy` 통합 테스트와 interactive Maya UI를 실행하지 않았습니다. 이전 03:22 결과는 기존 기록을 참고하세요.

## 최신 체크포인트 — 2026-11-24 03:30 UTC

- 복구 snapshot의 실제 범위를 UI 저장/복원 미리보기에서 바로 알 수 있도록 고쳤습니다. `.mrtpkg`는 기존 노드의 제한된 값·연결과 선택적 skin weights를 복원하며, animation key/tangent, 사라진 node 생성, custom attribute 정의, plug-in 전용 데이터를 완전 복구하지 않는다고 README/사용설명서에도 명시했습니다. 별도 Maya 씬 백업은 사용자가 관리하며, toolkit이 `.ma`/`.mb`를 자동으로 열거나 저장하지 않는다는 점도 적었습니다.
- UI 범위 안내 회귀 테스트 3개를 추가했습니다. 외부 Python 단위 테스트 59 PASS. Maya `mayapy` 통합 및 interactive Maya UI는 이번 변경에서 실행하지 않았습니다. `.ma`/`.mb` 파일과 연결된 Maya scene은 건드리지 않았습니다.

## 최신 체크포인트 — 2026-11-24 03:33 UTC

- `손 / 얼굴`의 각 finger 선택 입력은 시작 joint 하나만 선택해도 한 갈래 child joint chain을 자동 수집합니다. 둘 이상의 child branch를 가진 wrist/root 선택은 잘못된 chain을 추정하지 않고 오류로 안내합니다. 전체 chain을 다중 선택하는 기존 방식은 유지했습니다. UI label/tooltip과 README/사용설명서도 갱신했습니다.
- 외부 Python 단위 테스트 63 PASS. Maya 2027 mayapy disposable standalone에서 single-root 확장과 branched-root 거부 통합 테스트 2 PASS. 결과: `../../validation/results/maya_joint_chain_selection_20261124_0333.txt`. 연결된 Maya 씬을 열지 않았고 `.ma`/`.mb` 파일을 열거나 저장하지 않았습니다.

## 최신 체크포인트 — 2026-11-24 03:35 UTC

- 현재 Outliner에서 관측한 소문자 `L_finger_<name>_<index>_drv_jnt` 네이밍과 손가락별 5 joints를 Maya 2027 mayapy fixture에 재현했습니다. `preflight_hand`가 다섯 체인을 모두 허용하고 생성용 표준 이름 `L_Thumb01`–`L_Pinky05`로 해석하는지 통합 검증했습니다.
- 외부 Python 단위 테스트 63 PASS. Maya mayapy 통합 테스트 3 PASS(단일 root chain 확장, 분기 root 거부, live-scene finger naming preflight). 결과: `../../validation/results/maya_hand_selection_20261124_0335.txt`. interactive Maya UI/실제 캐릭터 빌드는 NOT TESTED이며 연결된 scene 및 `.ma`/`.mb` 파일은 건드리지 않았습니다.

## 최신 체크포인트 — 2026-11-24 03:37 UTC

- 기존 씬에서 확인한 `L_wrist_drv_jnt1`를 control builder가 처리하지 못하던 이름 해석 문제를 수정했습니다. 알려진 joint suffix 바로 뒤에 붙은 Maya duplicate 번호만 새 이름 생성용으로 정규화합니다. 실제 builder 테스트에서 새 control이 `L_wrist_CTL`로 생성되고 source joint world matrix가 유지되는지 확인했습니다. source rename은 하지 않습니다.
- 외부 Python 단위 테스트 64 PASS. Maya 2027 mayapy disposable 통합 테스트 4 PASS(legacy wrist control build/source 보존, 단일-root chain 확장, 분기 거부, 손가락 legacy naming 사전 검사). 결과: `../../validation/results/legacy_joint_selection_20261124_0337.txt`. 연결된 Maya scene 및 `.ma`/`.mb` 파일은 건드리지 않았습니다.

## 최신 체크포인트 — 2026-11-24 03:40 UTC

- 손 / 얼굴 탭에 wrist 결과 joint 하나로 이름이 분명한 다섯 finger branch를 읽어 일괄 등록하는 선택 버튼을 추가했습니다. 각 체인은 연속성/분기/누락을 검사하며, 입력 지정 후 기존 guide를 수정하지 않습니다. UI smoke 검사도 새 버튼과 레이블을 확인하도록 수정했습니다.
- Maya 2027 `mayapy` disposable 통합 5 PASS(손 구조 자동 탐색, legacy naming 사전검사, wrist 컨트롤 생성/original matrix 보존, chain root 단일 선택, 분기 root 차단). 외부 Python 64 PASS. PySide6 6.8.3 offscreen UI smoke PASS(8 tabs, 단일 창, hand hierarchy capture button, `scene_modified=false`), `../../validation/results/pyside6_ui_smoke_20261124_0340.json`. Interactive Maya main-window 및 live scene 버튼 동작은 NOT TESTED. 연결된 scene 및 `.ma`/`.mb` 파일을 열거나 저장하지 않았습니다.

## 최신 체크포인트 — 2026-11-24 02:37 UTC

- 사용자 지시에 맞춰 기존 RIG 구조 변경 경로를 비활성화했습니다. RIG 진단은 이름/역할 제안만 남기며, UI에는 기존 노드를 rename/reparent하거나 root 아래 그룹을 추가하는 적용 버튼이 없습니다. 레거시 호출 API도 씬 변경 없이 거부합니다. 별도 신규 RIG scaffold 생성은 유지됩니다.
- Maya 2027 `mayapy` disposable-scene 통합 테스트 103 PASS, 외부 단위 테스트 56 PASS, `compileall` PASS. 검증에는 generic wrapper/root 이름 제안 후 DAG 경로·UUID·월드 행렬이 그대로인지, 직접 apply 요청이 변경 없이 차단되는지가 포함됩니다. PySide6 offscreen smoke PASS(8 tabs, one dialog, `scene_modified=false`), 결과: `../../validation/results/pyside6_ui_smoke_20261124_0234.json`.
- Python/Markdown trailing-whitespace 점검 0건. 실제 연결된 Maya 씬은 이전 MCP 조회 외에 읽거나 수정하지 않았으며, `.ma`/`.mb` 파일은 건드리지 않았습니다. Interactive Maya UI/artist scene 버튼 실행은 NOT TESTED입니다.
- MCA Maya Outliner를 읽기 전용 캡처하고 역할 그룹별 node type을 재집계했습니다. `CONTROLS_GRP` 266, `SKELETON_GRP` 94, `ENVELOPE_GRP` 181, `SYSTEMS_GRP` 2, `GEOMETRY_GRP` 126, `SETUP_GRP` 1 (그룹 자신 포함). 당시 graph 경로만으로 constraint의 DAG 상속을 확인하지 못해 보류했으나, 03:15 Maya 2027 node-type 재확인에서 `parentConstraint`가 `kDagNode`/`kTransform`을 상속함을 확인했습니다. `M_motion_systems_parentConstraint`와 `M_cog_CTL_parentConstraint1`의 연결을 읽었습니다. `BASE_CONTROL_GRP` target constraint가 `M_cog_CTL`의 translate/rotate를 구동하며 `M_pelvis_CTL`은 검색되지 않았습니다. 최신 구조 분석은 `docs/scene_assessment.md`를 참고하세요.

## 최신 체크포인트 — 2026-11-24 02:27 UTC

- 재검증: 외부 단위 테스트 56 PASS, Maya 2027 `mayapy` disposable-scene 통합 테스트 103 PASS, `compileall` PASS. UTF-8 Python/Markdown trailing-whitespace 점검에서 발견된 architecture review 문서 공백 1건을 제거했습니다.
- PySide6 6.8.3 offscreen smoke PASS: 8개 한국어 탭, launcher 재실행 후 창 1개, 선택 입력 버튼 7개, COG 연결 컨트롤, snapshot 복구 preview/취소/확인 경로, `scene_modified=false`. 결과: `../../validation/results/pyside6_ui_smoke_20261124_0227.json`.
- Maya MCP read-only refresh에서 `|CHARACTER_RIG_GRP` 경로 674개, `SYSTEMS_GRP` 아래 parentConstraint 1개, `SETUP_GRP` child 0개, `skinCluster` 유형 노드 2개를 검색했습니다. 수치는 이번 검색 범위에 한정됩니다. 기존 Maya 씬을 편집하거나 `.ma`/`.mb` 파일을 저장하지 않았습니다. 상세: `docs/scene_assessment.md`.
- Interactive Maya main-window parenting과 실제 artist scene에서의 build/restore 버튼 동작은 여전히 NOT TESTED입니다. Offscreen UI smoke 및 disposable-scene mayapy 결과를 그 검증으로 간주하지 않습니다.

## 최신 체크포인트 — 2026-11-24 02:25 UTC

- Maya 2027 MCP를 읽기 전용으로 조회했습니다. 최신 scene graph는 1,708 nodes이며 `|CHARACTER_RIG_GRP` 검색 결과는 679 nodes입니다. 표준 6개 역할 그룹이 확인됩니다. `SKELETON_GRP`의 계산 joint, `ENVELOPE_GRP`의 `environment_bkup`, `CONTROLS_GRP` 아래 IK/계산 요소를 재현한 disposable-scene fixture로 구조 진단이 이름 경고와 위험 역할을 보고하고 DAG를 수정하지 않는지 확인했습니다. 기존 rig는 현재 연결된 상태로 유지했고, 이 조회와 테스트 과정에서 `.ma`/`.mb` 파일을 저장하거나 수정하지 않았습니다. 자세한 내용은 `docs/scene_assessment.md`를 확인하세요.
- CoG의 기존 공백을 수정했습니다. `M_cog_CTL`을 선택된 `M_pelvis_CTL`의 placement에 연결하는 미리보기/빌드 버튼을 컨트롤 탭에 추가했습니다. 빌드는 새 maintain-offset parentConstraint를 만들고, pelvis placement의 키·잠금·입력 및 reference 여부를 검사합니다. joint/ENV/skinCluster는 수정하지 않습니다.
- Maya 2027 mayapy disposable scene integration: 103 PASS. CoG 테스트는 COG 이동 시 pelvis control space가 따라가는지, keyed pelvis placement가 사전 차단되는지 확인합니다. 외부 단위 테스트: 56 PASS. `compileall`: PASS. Maya PySide6 6.8.3 offscreen smoke: PASS, COG 미리보기/연결 버튼 확인, `scene_modified=false`.
- Interactive Maya 창에서 실제 캐릭터 pelvis control을 연결하는 UI 동작은 NOT TESTED입니다. `.ma` 작업 파일에는 변경을 적용하지 않았습니다.

## 최신 체크포인트 — 2026-11-23 15:31 UTC

- Outliner snapshot은 Joint, Controller, Constraint, SkinCluster weights, DG utility, 기타 DAG, DG 연결을 선택 저장합니다. 직접 선택한 constraint/SkinCluster/DG node는 DAG 자손 검색 없이 해당 노드로 처리합니다.
- 실제 MCP에서 읽은 기존 skeleton의 local transform/jointOrient 값을 disposable Maya 2027 fixture에 재구성했습니다. Legacy joint names와 관측 orientation을 사용한 spine/arm/leg builder 검사가 통과했습니다. 기존 constraint가 연결된 arm guide는 source matrix/계층/constraint를 유지한 채 builder가 동작했습니다. Leg IK control 이동 시 DRV ankle 반응도 fixture에서 확인했습니다. 이 결과는 fixture 검증이며 라이브 Maya scene에 build한 것은 아닙니다.
- 외부 단위 테스트 55 PASS, Maya 2027 mayapy disposable integration 100 PASS, compileall PASS, PySide6 6.8.3 offscreen UI smoke PASS. 실행 파일의 두 launch 방식, mixed Driver/ENV selection을 확인했고 benchmark가 dirty batch scene을 초기화 전에 거부하는 테스트도 통과했습니다. 실제 Maya main-window parenting과 사용자 scene build/restore는 NOT TESTED입니다.
- Phase 5 performance benchmark를 Maya 2027 batch에서 100/500/1,000 joint별 3회 실행했습니다. 1,000 joint 중앙값: hierarchy 0.002714s, Validator 0.572806s, Rest capture 1.384733s, Scene snapshot 6.775314s. Artist scene은 사용하지 않았습니다. 상세: [performance report](performance.md), raw `../../validation/results/maya_performance_20261123_1522.json`.
- 최신 MCA Maya 2027 read-only graph는 514 nodes입니다. `|group|pasted__skeleton` subtree는 95 nodes이며 이전 상세 분포는 85 joints, 7 constraints, 1 ikEffector, 2 transforms입니다. `CHARACTER_RIG_GRP`, `environment`, SkinCluster, IK handle, `_CTL`은 검색되지 않았습니다. 현재 selection은 모델 geometry `|working|monkey_retopo_face`입니다. [현재 씬 분석](scene_assessment.md), [최신 refresh JSON](../../validation/results/mca_current_scene_refresh_20261123_1526.json), [상세 JSON](../../validation/results/mca_current_scene_summary_20261123_1503.json).
- 검증 결과: 외부 `../../validation/results/external_tests_20261123_1531.txt`, Maya integration `../../validation/results/maya_integration_20261123_1531.txt`, compileall `../../validation/results/compileall_20261123_1531.txt`, PySide6 smoke `../../validation/results/pyside6_ui_smoke_20261123_1509.json`.
- `execute.py`에서 개발 PC 절대 경로를 제거하고 `__file__` 기반 패키지 경로로 교체했습니다. MCA Editor가 파일 본문을 실행해 `__file__`이 없는 경우 설치된 Maya `sys.path`를 이용하도록 실행 안내를 추가했습니다. 관련 external regression PASS.
- 15:09 UTC MCA 재조회에서도 graph는 512 nodes였고 `pasted__skeleton`, 85-joint source branch가 확인됐습니다. `CHARACTER_RIG_GRP`, `environment`, `skinCluster`, `_CTL` 검색은 0개였습니다. Outliner 재캡처에서 `working`과 접힌 `group`이 보였습니다. 요약: `docs/scene_assessment.md`의 15:09 항목. 이 검사는 read-only입니다.
- README/scene assessment를 현재 observed scene workflow에 맞춰 갱신했습니다. Maya 2027 PySide6 6.8.3 offscreen smoke를 다시 실행해 8개 탭, 중복 실행 뒤 dialog 1개, `scene_modified=false`를 확인했습니다. 결과: `../../validation/results/pyside6_ui_smoke_20261123_1509.json`. 이는 interactive Maya main-window 검증을 대체하지 않습니다.
- Phase 5용 mayapy batch performance benchmark를 추가하고 실행했습니다. 100/500/1,000-joint disposable scene에서 선택 계층 수집, validator, rest capture, 분류형 scene snapshot capture를 3회씩 측정했습니다. 1,000 joints 중앙값은 각각 0.002714s / 0.572806s / 1.384733s / 6.775314s입니다. clean batch scene 요구 및 dirty scene 거부도 검증했습니다. 사용자 씬을 수정하지 않았고 장비 독립 pass/fail 기준은 두지 않았습니다. 코드: `tests/maya_performance_benchmarks.py`; 측정/범위: `docs/performance.md`; raw: `../../validation/results/maya_performance_20261123_1522.json`; guard smoke: `../../validation/results/maya_performance_guard_smoke_20261123_1528.json`.

## 이전 상세 변경 기록

- Selection-based DAG move impact preview (2026-11-23 13:21 UTC): added captured source/destination selectors to the Skeleton/ENV tab and a read-only per-root report covering descendants, UUIDs, source parent, keyed plugs, DG connections, constraints, skin influences, references, ancestor animation/connection context, risk level, and current/expected world matrix. Nested selections collapse to their outer root; target-inside-source is rejected. No reparent operation is executed. Maya disposable integration checks scene preservation, key/connection detection, animated destination context, skin influence blocking, and cycle-target rejection. External tests: 45 PASS; Maya 2027 mayapy integration: 82 PASS; PySide6 6.8.3 offscreen UI smoke: PASS (7 selection buttons and preview dialog route); compileall: PASS. Interactive Maya window and production-scene move execution remain NOT TESTED. Results: `validation/results/external_tests_20261123_1321.txt`, `validation/results/maya_integration_20261123_1321.txt`, `validation/results/pyside6_ui_smoke_20261123_1320.json`, `validation/results/compileall_20261123_1321.txt`.
- Canonical rename suggestions in RIG audit (2026-11-23 12:58 UTC): naming issues now include a deterministic `suggestedLeafName` for safe-to-infer side casing, supported legacy suffix normalization, the known `sholder` typo, and the required `M_root_CTL` master name. Suggestions are diagnostic only and never mutate nodes. External tests: 44 PASS; Maya mayapy integration: 79 PASS; PySide6 offscreen smoke: PASS; compileall: PASS. Current scene refresh: `validation/results/mca_live_rig_summary_20261123_1258.json`; details: `docs/scene_assessment.md`. Results: `validation/results/external_tests_20261123_1305.txt`, `validation/results/maya_integration_20261123_1305.txt`, `validation/results/pyside6_ui_smoke_20261123_1302.json`, `validation/results/compileall_20261123_1305.txt`.
- Advanced restore UI grouping (2026-11-23 13:00 UTC): moved category-specific restore and module Rebuild into a collapsed advanced area. PySide6 smoke verified the collapsed initial state and the integrated safe-restore cancel/confirm routes. External tests: 38 PASS; Maya 2027 mayapy integration: 79 PASS; PySide6 6.8.3 offscreen UI smoke: PASS; compileall: PASS. Interactive Maya window remains NOT TESTED. Results: `validation/results/external_tests_20261123_1252.txt`, `validation/results/maya_integration_20261123_1252.txt`, `validation/results/pyside6_ui_smoke_20261123_1300.json`.

## 이전 체크포인트 — 2026-11-23 14:26 UTC

- 선택 항목 분류형 snapshot 저장에서 포함할 카테고리를 먼저 체크하도록 개선했습니다. Joint, Controller, Constraint, SkinCluster weights, DG utility, 기타 DAG, DG 연결 중 선택한 유형만 `.mrtpkg`에 기록하며, 패키지/씬은 변경하지 않습니다. 카테고리를 달리해 여러 package로 나눠 저장할 수 있습니다.
- 당시 외부 단위 테스트 50 PASS, Maya 2027 mayapy disposable integration 92 PASS, compileall PASS, PySide6 6.8.3 offscreen UI smoke PASS. 결과: `../../validation/results/external_tests_20261123_1427.txt`, `../../validation/results/maya_integration_20261123_1426.txt`, `../../validation/results/compileall_20261123_1426.txt`, `../../validation/results/pyside6_ui_smoke_20261123_1426.json`.
- 당시 MCA 씬 조회는 modeling/retopo 상태로 보였으나, 이후 skeleton이 확인되어 현재 상태로 간주하지 않습니다.

## 이전 체크포인트 — 2026-11-23 14:18 UTC

- 현재 MCA Maya 2027 씬은 모델링/retopo 단계입니다. scene graph 417개, DAG 경로 75개, `CHARACTER_RIG_GRP` 0개, joint/skinCluster/constraint/IK handle 0개. `working` 안에 모델 mesh와 `monkey_retopo`, 별도의 `retopoGuide_*` objectSet 12개가 있습니다. [현재 씬 조사](scene_assessment.md), [요약 JSON](../../validation/results/mca_current_scene_summary_20261123_1413.json).
- 툴킷의 `기존 Rig 구조 분석`은 이제 joint input/RIG root readiness를 한국어 요약 대화상자에 표시합니다. 씬에 joint가 없으면 기존 skeleton 준비를 안내하며 자동 생성하지 않습니다.
- 최신 검증: 외부 단위 테스트 47 PASS, Maya 2027 mayapy disposable-scene 통합 테스트 92 PASS, compileall 및 PySide6 6.8.3 offscreen launcher smoke PASS. 결과: `../../validation/results/external_tests_20261123_1418.txt`, `../../validation/results/maya_integration_20261123_1418.txt`, `../../validation/results/compileall_20261123_1418.txt`, `../../validation/results/pyside6_ui_smoke_20261123_1418.json`. Smoke는 8개 탭, 단일 창, 선택 snapshot/복원 preview 경로, scene 수정 없음 확인.
- 실제 Maya main window parenting/상호작용 및 live production scene build/restore는 NOT TESTED. MCA는 현재 read-only scene inspection만 제공하며, production scene은 수정하지 않았습니다.
- RIG-root 변경 제안은 token-boundary rig 이름, joint/rig node 또는 핵심 controls/skeleton/envelope/systems 역할 그룹으로 제한했습니다. geometry-only/setup-only container와 `upright` 같은 substring false positive를 mayapy 테스트로 차단합니다.
- Maya 대화형 main window와 live production rig 빌드/복원은 아직 NOT TESTED입니다. MCA 연결은 read-only scene 조회만 제공하며 live scene은 변경하지 않았습니다.

## 2026-11-23 14:08 UTC Driver → ENV bridge rollback 보강

- ENV bridge에서 skinCluster influence 불변성 최종 검증을 module metadata 생성 이전으로 옮겼습니다. 최종 검증에 실패하면 새 constraint만 정리되고 metadata network는 생성되지 않습니다. Undo chunk 종료 실패처럼 metadata 생성 뒤 예외가 나도 metadata와 bridge 소유 constraint를 모두 정리하며, cleanup 자체가 실패하면 node별 오류를 보고합니다.
- Maya 2027 `mayapy` 회귀 테스트 두 개로 metadata 생성 전 검증 실패와 metadata 생성 후 undo chunk 종료 실패를 주입해 bridge constraint/metadata 제거, ENV rest matrix 및 기존 skin influence 보존을 확인했습니다.
- 결과: external 47 PASS, Maya integration 89 PASS, compileall PASS. 로그는 최신 체크포인트 링크를 참조하세요. Live Maya production 씬에는 적용하지 않았습니다.

## 2026-11-23 14:15 UTC Driver → ENV dependency cycle preflight

- ENV bridge는 ENV 회전에서 Driver 및 Driver 상위 transform의 연결된 matrix 입력까지 이어지는 기존 plug dependency를 검사합니다. ENV joint가 Driver의 DAG 조상인 경우도 별도로 막습니다. 공용 Maya API 2.0 plug-level cycle helper를 `core/dg_utils.py`로 이동해 snapshot connection preflight/apply와 ENV bridge가 공유합니다.
- Maya 2027 integration tests는 ENV.rotateX → Driver.rotateX, ENV 조상 DAG, ENV.rotateY → Driver 부모 그룹.rotateY 세 feedback 사례를 만들고 preflight 거부 및 씬/기존 연결/skin influence 보존을 확인합니다. 정상 bridge 및 snapshot 연결 복원 회귀도 전체 suite에서 확인했습니다.
- Latest tests: external 47 PASS, mayapy integration 92 PASS, compileall PASS, PySide6 offscreen smoke PASS. Logs are in the 14:18 files linked above.
- MCA read-only scene recheck: 417 nodes, 75 DAG nodes, no rig joints or skinClusters; 12 retopoGuide objectSets were visible. No live scene edits.

검증 기준일: 2026-11-23. PASS는 명시된 test scope에만 해당하며 production character 전체 검증을 뜻하지 않습니다. 이 문서 아래에 있는 11월 22일 및 이전 11월 23일 측정치는 과거 실행 기록입니다.

## 2026-11-23 현재 검증 및 라이브 씬 갱신
- 선택 범위 통합 안전 복원 UI (2026-11-23 12:39 UTC): 기존 카테고리별 복원은 유지하면서 `현재 선택 범위 안전 복원` 단축 버튼을 추가했습니다. 카테고리별 사전 검사 후 막힌 범주를 제외하고, 나머지를 한 번의 상세 미리보기와 확인창으로 실행합니다. Maya 2027 fixture에서 joint restore 차단과 controller/DAG 복원 계속, 취소시 미적용을 확인했습니다. 외부 38 PASS, Maya `mayapy` 79 PASS, PySide6 offscreen UI smoke PASS, `compileall` PASS. 결과: `validation/results/external_tests_20261123_1239.txt`, `validation/results/maya_integration_20261123_1239.txt`, `validation/results/pyside6_ui_smoke_20261123_1239.json`.
- MCA Maya MCP 라이브 재조회 (2026-11-23 12:27 UTC): 장면 1,652개, `CHARACTER_RIG_GRP` subtree 697개(root 포함). `CONTROLS_GRP` 281, `SKELETON_GRP` 100, `ENVELOPE_GRP` 186, `SYSTEMS_GRP` 2, `GEOMETRY_GRP` 126, `SETUP_GRP` 1. 이름과 혼합된 그룹 내용은 추가 검토가 필요합니다. 조회는 read-only였습니다. 자세한 내용: `maya_rig_toolkit/docs/scene_assessment.md`, `validation/results/mca_live_rig_summary_20261123_1228.json`.
- Snapshot 연결 cycle 검사 수정 및 검증 (2026-11-23 12:25 UTC): pointConstraint 출력 연결 복원 시 node-level cycle 오탐으로 실패하던 문제를 Maya API `MItDependencyGraph` plug-level 의존성 검사로 교체했습니다. 정상 constraint edge 복원과 실제 플러그 순환 차단/rollback을 Maya 2027 `mayapy`에서 확인했습니다. 외부 테스트 37 PASS, Maya 통합 테스트 78 PASS, `compileall` PASS. 결과: `validation/results/external_tests_20261123_1225.txt`, `validation/results/maya_integration_20261123_1225.txt`. 상호작용 Maya GUI와 실제 작업 씬에서의 복원 클릭 검증은 하지 않았으며 production scene은 변경하지 않았습니다.

- Snapshot 연결 복원 추가: 별도 `connections` 카테고리에 기존 source/destination UUID와 plug를 저장합니다. preview/apply는 누락 endpoint/plug, reference node, 잠금 plug, 목적지 입력 충돌, 자료형 차이, upstream DG cycle을 검사하며 force connect를 사용하지 않습니다. SkinCluster deformer graph와 `_ENV`/skinned joint endpoint는 건너뜁니다. 적용 전후 `MItDependencyGraph` plug-level 의존성 순회로 실제 DG 순환을 확인하고, 감지 시 이번 작업의 연결을 disconnect하여 rollback합니다. node-level cycle 오탐은 차단 근거로 사용하지 않습니다. 노드는 생성/삭제/rename/reparent하지 않습니다.
- Latest verification (12:13 UTC): external unit tests PASS 37 / FAIL 0 (`validation/results/external_tests_20261123_1213.txt`); Maya 2027 `mayapy` integration PASS 76 / FAIL 0 (`validation/results/maya_integration_20261123_1213.stderr.txt`); `compileall` PASS; PySide6 6.8.3 offscreen UI smoke PASS. UI result confirms eight Korean tabs, one visible dialog, and `DG 연결 복원` action; scene API was stubbed and `scene_modified=false`. Interactive Maya `MQtUtil.mainWindow()` parenting and production-scene save/restore remain NOT TESTED.
- Real Maya cycleCheck test (12:15 UTC): Maya 2027 disposable fixture created a transform-plug cycle, observed a nonempty `cycleCheck(..., dag=True, list=True)` result, then injected a reverse edge during snapshot reconnect. The apply path detected the real cycle report and disconnected its attempted edge; the injected reverse edge was explicitly cleaned up by the test. Full Maya integration suite PASS 77 / FAIL 0: `validation/results/maya_integration_20261123_1216.stderr.txt`. No production scene was used. Superseded for reconnect decisions by the plug-level traversal verified at 12:25 UTC; this earlier note records the prior implementation test only.
- Latest verification (11:51 UTC): external unit tests PASS 33 / FAIL 0 (process exit 0); Maya 2027 `mayapy` integration PASS 71 / FAIL 0 (process exit 0); `compileall` PASS; PySide6 6.8.3 offscreen UI smoke PASS with eight Korean tabs, one visible dialog, and `scene_modified=false`. Actual Maya `MQtUtil.mainWindow()` parenting and live production-scene button actions remain NOT TESTED. Results: `validation/results/external_tests_20261123_1150.txt`, `validation/results/maya_integration_20261123_1151.stderr.txt`, `validation/results/compileall_20261123_1148.txt`, `validation/results/pyside6_ui_smoke_20261123_1148.json`.
- MCA Maya MCP read-only refresh at 11:48 UTC: scene total 1,647; `CHARACTER_RIG_GRP` subtree 696; all six top-level groups exist. `CONTROLS_GRP` subtree 280 contains mixed controls/computation nodes; `SKELETON_GRP` 100; `ENVELOPE_GRP` 186 with `environment` and `environment_bkup`; `SYSTEMS_GRP` 2; `GEOMETRY_GRP` 126; `SETUP_GRP` 1. Live scene stayed unchanged. Details: `docs/scene_assessment.md` and `validation/results/mca_live_rig_summary_20261123_1148.json`.

- Snapshot 복원 UX 개선: Controller/Constraint/DG에서 잠금·입력 연결·키가 있는 속성을 조용히 생략하지 않고 `skipped`로 반환합니다. 카테고리 복원 확인창은 적용 예정 항목, 건너뛴 속성, 차단 이유를 상세 목록으로 보여주고 적용 전 사용자가 확인합니다. Maya 통합 테스트는 animCurve 입력 연결을 일반 연결과 구분하는 동작도 확인합니다.
- Snapshot restore safety: preflight now blocks Maya reference nodes before any write. Both a pure unit fixture and a mayapy integration test that creates/saves/references a temporary Maya scene exercise the guard.
- Latest verification: external unit tests PASS 30 / FAIL 0 (`11:14 UTC`); Maya 2027 mayapy integration PASS 68 / FAIL 0 (`11:10 UTC`); compileall and PySide6 offscreen launcher smoke PASS (`11:14 UTC`). UI smoke verified snapshot save scope details, cancellation before package save, restore preview, cancellation without apply, and confirmation routing to a stub apply callback. Production-scene save/restore and interactive Maya main-window parenting remain NOT TESTED. Results: `validation/results/external_tests_20261123_1114.txt`, `validation/results/maya_integration_20261123_1110.txt`, `validation/results/pyside6_ui_smoke_20261123_1114.json`, `validation/results/compileall_20261123_1114.txt`.
- MCA Maya MCP read-only refresh at 10:58 UTC: scene total 1,637, `CHARACTER_RIG_GRP` subtree 686; reverse-foot branch is now inside the rig root, `ENVELOPE_GRP` contains both `environment` and `environment_bkup`, `SYSTEMS_GRP` has no DAG children, and current selection is the nested `group2` under `L_ball_IK`. The single rig-root `ikHandle` found is the arm handler; `effector7` is present without a confirmed spine handle. Detailed counts/paths: `docs/scene_assessment.md` and `validation/results/mca_live_rig_summary_20261123_1058.json`. Read-only inspection only.
- Rig structure audit now flags nested backup/copy-like branches and Maya generic transform names such as `group2`, with exact DAG paths and no rename/reparent proposals. Maya integration test checks both diagnostic categories and confirms the scene remains unchanged.
- Selection snapshot package: Outliner 선택 root+descendants 및 직접 연결된 DG utility를 joint/controller/constraint/skinCluster/DG/DAG로 분류하는 `.mrtpkg` 저장·비교·카테고리 복원을 추가했습니다. SkinCluster XML export/import는 Maya `deformerWeights`로 테스트하고, import는 기존 node/geometry/influence UUID와 polygon topology가 일치할 때로 제한합니다.
- Scene snapshot Maya integration에는 category 분류, legacy 소문자 `_ctl`, 같은 short name/rename 뒤 UUID 식별, ENV joint 차단, custom controller attr 복원, skin 웨이트 복원 테스트가 있습니다.
- `손 / 얼굴` 탭을 launcher에 연결하고 직접 선택한 wrist, finger/face guide chain, attachment, optional face feature joint로 미리보기/빌드를 실행하도록 했습니다. 8개 탭 구성 및 action mapping 검사를 갱신했습니다.
- Latest verification (2026-11-23 10:33 UTC): external unit tests PASS 26 / FAIL 0; Maya 2027 mayapy integration PASS 65 / FAIL 0; compileall PASS; PySide6 6.8.3 offscreen launcher smoke PASS (8 tabs, one visible dialog, snapshot recovery controls). Interactive Maya GUI remains NOT TESTED. Results: `validation/results/external_tests_20261123_1033.txt`, `validation/results/maya_integration_20261123_1033.txt`, `validation/results/pyside6_ui_smoke_20261123_1033.json`.
- Rest JSON and `.mrtpkg` writes are exclusive and remove their own partial output after injected serialization/archive failures. Rest pose application rollback is verified after a mid-operation Maya channel-write failure. Maya `deformerWeights` export/import path and controller restore remain covered by mayapy tests.
- IK/FK matching boundary: the oblique guide-rest pose case passes. A separately exercised arbitrary off-axis FK pose is not representable by one RP solver bend plane; matching raises during result verification and restores IK/PV placements and mode without keys. The existing negative integration test verifies rejection and rollback. Full arbitrary 3D joint orientation matching remains unsupported.
- Snapshot apply 오류 주입 테스트: 속성/transform 적용 중 실패하면 보상 복원하고, skin weight import 오류 후 기존 웨이트를 되돌리는 것을 mayapy disposable scene에서 확인했습니다. `verified`는 실제 조회한 속성/transform에만 적용합니다. Skin 웨이트 복원 버튼은 import 성공까지 처리하며, 복원 후 분류형 snapshot 비교로 결과를 확인합니다. Results: `validation/results/maya_integration_20261123_0937.txt` and `validation/results/pyside6_ui_smoke_20261123_0945.json`. DG connection change compare test also reports `connections_changed`; it never reconnects scene nodes. DAG local/world matrix 및 SkinCluster geometry·topology·influence 변화 비교 테스트도 통과했습니다. Skin 웨이트 XML 수치 비교는 `skin_weights_changed` 진단을 확인하는 통합 테스트로 포함합니다.
- MCA graph read-only recapture: 1,539 scene nodes; `CHARACTER_RIG_GRP` subtree 573 nodes, with all six role groups. Current details and scope warnings: `docs/scene_assessment.md`; machine-readable summary: `validation/results/mca_live_rig_summary_20261123_latest.json`. Live scene remained read-only.
- Additional current MCA read-only check at 10:20 UTC again reported 1,539 scene nodes. The Outliner viewport showed legacy lowercase joint/group names and the `SYSTEMS_GRP`, `GEOMETRY_GRP`, `SETUP_GRP` region. The screenshot is a viewport slice, not proof of the complete hierarchy; no live scene edits were made.
- 10:25 UTC incremental MCA check reported 1,540 nodes and confirmed a world-root `|L_leg_placement` reverse-foot branch outside `CHARACTER_RIG_GRP`, alongside a separate reverse-foot branch under `CONTROLS_GRP`. Several common short joint names resolve to 4–7 DAG paths; exact paths were recorded in `validation/results/mca_live_rig_summary_20261123_1025.json`. Live scene remains read-only.
- RIG audit now reports rig-like assemblies outside a world-level selected root as review-only warnings/info; it never suggests moving them. The Maya integration fixture confirms the warning is read-only and does not add a reparent proposal.
- IK/FK world-pose verification errors now include matrix max delta, translation distance, and rotation angle. Maya integration verifies the component report and the off-axis refusal still rolls back IK/PV placements and mode.

## 2026-11-23 복구 UX 재검증

- 기존 복구 UI에서 각 비교/적용마다 JSON 파일을 다시 찾고, 복구 대상 joint를 다시 선택해야 했던 흐름을 줄였습니다.
- 복구 기준 저장은 joint 여러 개 또는 joint가 든 그룹 선택을 지원합니다. 저장한 파일 경로는 Maya QSettings에 기억됩니다.
- 전체 비교 및 전체 복구는 선택 joint 없이 기억한 스냅샷을 대상으로 합니다. 적용 전 모든 joint의 보호 조건을 검사하며 하나라도 실패하면 일부 적용 없이 중단합니다.
- Python compileall: PASS. 외부 단위 테스트: PASS 18 / FAIL 0.
- Maya 2027.3 mayapy integration tests: PASS 42 / FAIL 0.
- Maya 2027.3 mayapy PySide6 6.8.3 offscreen launcher/recovery-flow smoke: PASS. UI 버튼 및 경로 표시만 검사했으며 실제 Maya main window와 실캐릭터 복구는 NOT TESTED.
- Scene API는 offscreen smoke에서 stub, mayapy 통합은 disposable standalone scene으로 격리했습니다. 현재 artist scene은 수정하지 않았습니다.

## 2026-11-23 live hierarchy 재검사

- 새 MCA Outliner에는 `CHARACTER_RIG_GRP`와 표준 최상위 그룹 6개가 있습니다. 기존 문서의 이전 캡처와 scene state가 달라져 최신 증거를 `docs/scene_assessment.md`에 추가했습니다.
- Controls subtree에서 소문자 `_placement/_offset/_ctl` suffix와 joint 12개, mesh 2개를 확인했습니다. `SYSTEMS_GRP` 아래 DAG 자식은 확인되지 않았고, 현재 arm IK handle은 wrist IK control의 하위 DAG입니다.
- 이를 반영해 선택 root 진단은 하위 transform/joint 이름까지 검사하고 Controls/System inventory warning을 표시합니다. Maya integration에 하위 네이밍 및 그룹 내용 검사를 추가했습니다.
- 모든 MCA 조회는 read-only였으며 기존 rig node를 rename/reparent하지 않았습니다.
- Updated non-destructive structure audit: subtree naming warnings and content checks for controls/systems. Maya fixture test confirms nested legacy suffix reporting, control joint/mesh warnings, and empty Systems DAG warning.
- Latest verification after audit changes: external tests PASS 18 / FAIL 0; Maya 2027.3 integration tests PASS 43 / FAIL 0; compileall PASS. Live Maya audit callback itself remains NOT TESTED because MCA provides read-only scene inspection but no Python execution tool.

## 기능 및 검증 범위

| Phase | 구현 | 검증 상태 |
|---|---|---|
| 1 Foundation | 네이밍/계층 validator, control builder, rest JSON capture/compare, non-destructive validator, PySide6 launcher | unit/Maya standalone 검사 PASS. PySide6 offscreen host smoke PASS. Interactive Maya main-window 표시/버튼 확인은 NOT TESTED |
| 2 Core Body | scaffold, spline spine, advanced twist, 독립 UpChest FK, neck/head/jaw/tongue/face builder | Maya 2027 fixture에서 chest 종단, twist enum, UpChest follow, face attachment 검사 PASS |
| 3 Limbs | arm/leg FK-IK-DRV, RP/SC solver, PV, reverse foot, matching, ENV rotation bridge, space switching | **PASS**: Maya 2027 mayapy 통합 테스트에서 arm RP, leg RP+SC, PV, reverse-foot handle 부모, roll/bank, matching, space switching, ENV/rest/skin 보존을 확인했습니다. **NOT TESTED**: 실제 production animation 연속성, 발 접지 보존, interactive Maya 버튼 실행은 아직 검증되지 않았습니다. 선택 기능인 Stretch/Soft IK는 구현하지 않았습니다. |
| 4 Detail | variable finger FK/curl/spread/cup/opposition, eye aim, teeth, optional eyelid/brow/cheek/nose/lip feature guides | Maya standalone fixture의 hand, eye, teeth, cycle 검사 PASS. 실 facial topology 변형은 NOT TESTED |
| 5 Production | metadata, preview/rebuild, 키 보호, rollback, reset, space switch, uniform scale scaffold, 읽기 작업 성능 benchmark | fixture에서 rollback/보호/reset/대표 scale PASS. 100–1,000-joint 읽기 작업 시간을 측정했으며 production build/animation/viewport 성능은 NOT TESTED |

## 수용 기준 상태

| 기준 | 결과 | 범위/근거 |
|---|---|---|
| UI 재실행 시 visible dialog 하나 | PARTIAL | Maya PySide6 6.8.3 offscreen 앱에서 launcher 두 번 실행, 제목/8 tabs/visible 창 하나/hand-face selectors/snapshot controls 확인 PASS. 최신 결과: validation/results/pyside6_ui_smoke.json. Interactive Maya main-window parenting은 NOT TESTED |
| 8개 한국어 탭 제목 및 callback 등록 | PASS | 외부 단위 테스트와 offscreen PySide6 smoke |
| control hierarchy / neutral channels | PASS | Maya standalone fixture |
| source ENV / skinCluster 보존 | PASS | Maya standalone bind/rest/influence 검사 |
| naming, duplicate, namespace 검사 | PASS | 외부 및 Maya 통합 테스트 |
| rest JSON save/compare/validate | PASS | 직렬화, posed/keyed capture refusal, read-only 비교 테스트 |
| 선택 범위 category snapshot + skin weights | PASS | package serialization; Maya integration category split, duplicate UUID identity, controller attrs, skin weight export/import after exact topology/influence checks |
| Hand/Face tab selection UI | PASS | 23 selection rows, tab and action mapping in offscreen PySide6/AST tests. Interactive input/build action remains NOT TESTED |
| spine chest endpoint, UpChest 독립 | PASS | Maya solver fixture; live scene effector.translate source도 chest |
| arm RP / leg RP+SC solver | PASS | Maya standalone fixture |
| PV bend plane | PARTIAL | RP solver PV 및 일반 bent-chain fixture는 통과. Oblique guide rest는 match; arbitrary off-axis animated FK pose는 단일 RP plane에서 표현 불가로 감지 후 rollback |
| IK/FK pose match | PASS 표준 Y fixture / PARTIAL 비표준 축 | fixture의 전체 결과 joint world matrix 비교. production animation은 NOT TESTED |
| space switch pop | PASS (mayapy fixture) / PARTIAL (production) | Two keyed switches at frames 10/15 preserve previous samples; production animation clips NOT TESTED |
| global uniform scale | PASS (compact + namespaced fixtures) / PARTIAL (legacy production rig) | Validates M_root_CTL or M_global_CTL uniform scale and direct scaleX links to SKELETON/ENVELOPE/SYSTEMS/GEOMETRY groups; reports missing/incorrect links without editing. Live legacy behavior NOT TESTED |
| reset/key 보호 | PASS | 편집 가능 채널 및 key 보존 테스트 |
| rebuild ENV/skin/animation 보호 | PASS | dry-run, 외부 소비자/키 차단, rollback fixture |
| read-only performance scaling | PASS (disposable mayapy benchmark) | 100/500/1,000 joints; 측정 값은 `docs/performance.md`, 장비 독립 threshold 없음 |
| 모든 Maya GUI selection/error dialog 조합 | NOT TESTED | interactive UI 검사 필요 |

## 2026-11-22 과거 실행 결과

- 외부 단위 테스트: PASS 17 / FAIL 0.
- Maya 2027.3 mayapy 통합 테스트: PASS 37 / FAIL 0.
- Python compileall: PASS.
- validation/results에 기록한 live scene JSON 2개: JSON 구문 검사 PASS.
- PySide6 offscreen launcher smoke: PASS; 결과 JSON은 validation/results/pyside6_ui_smoke_20261122.json.
- MCA read-only live graph: 940 node / 648 DAG path / 273 joint. Maya scene 변경 없음.

## 실행 명령

외부 단위 테스트: python -m unittest discover -s maya_rig_toolkit/tests -p "test_*.py" -v

Maya integration: $env:MRT_ALLOW_SCENE_RESET = "1"; & "C:\Program Files\Autodesk\Maya2027\bin\mayapy.exe" -m unittest maya_rig_toolkit.tests.maya_integration_tests -v

Maya GUI smoke test는 Maya Script Editor Python 탭에서 다음을 실행합니다:

from maya_rig_toolkit.tests.maya_gui_smoke_test import run
print(run())

Integration suite는 별도의 mayapy process에서 disposable scene을 새로 만듭니다. 사용자 production scene에서 실행하지 마십시오.

## 2026-11-23 최신 라이브 씬 기준 시점

이전 940/968/1,519 노드 기록은 과거 관측입니다. 최신 MCA graph는 1,539 scene nodes이며 `CHARACTER_RIG_GRP` subtree는 573 nodes입니다. master root/motion/COG hierarchy 및 role-group inventory는 [현재 씬 분석](scene_assessment.md) 및 `validation/results/mca_live_rig_summary_20261123_latest.json`에 기록했습니다. 씬 변경은 수행하지 않았습니다.


## 2026-11-23 11:21 UTC 재검증 및 선택 범위 갱신

- Python 외부 단위 테스트: PASS 30 / FAIL 0 (`validation/results/external_tests_20261123_1121.txt`).
- Maya 2027 `mayapy` disposable-scene 통합 테스트: PASS 68 / FAIL 0 (`validation/results/maya_integration_20261123_1121.txt`).
- `compileall`: PASS (`validation/results/compileall_20261123_1121.txt`).
- PySide6 6.8.3 offscreen UI smoke: PASS. 선택 snapshot 저장 범위 preview, 저장 취소, 복원 preview의 취소/확인 분기를 확인했고 `scene_modified`는 false입니다 (`validation/results/pyside6_ui_smoke_20261123_1121.json`).
- MCA Maya MCP read-only 재확인: scene 1,636 nodes, selection은 `L_ball_IK_ctl_placement` 하나입니다. Outliner 하위에 `L_ball_IK_ctl_offset`과 `nurbsCircle1`이 보입니다. 현재 선택 root는 character 전체 snapshot 범위가 아닙니다 (`validation/results/mca_live_selection_20261123_1118.json`).
- 실제 Maya interactive main-window UI와 production 씬에서의 snapshot 저장/복원은 NOT TESTED. MCP 검사는 read-only였고 production 씬은 변경하지 않았습니다.

## 2026-11-23 11:30 UTC 재빌드 cleanup 실패 회귀 검증

- 코드 리뷰에서 기존 소유 노드 삭제가 부분 실패하면 예외 처리에서 새 모듈까지 삭제할 수 있던 경로를 확인했습니다. cleanup을 irreversible commit point로 분리했습니다.
- 새 모듈 검증 이후 이전 소유 노드 정리가 실패하면 새 모듈은 유지합니다. 남아 있는 `MRT_BACKUP_` 노드와 실패 원인을 `cleanupWarnings`로 반환하고 launcher 경고 대화상자/로그에 표시합니다. 이 상태는 정리 완료가 아니므로 백업 노드 수동 검토가 필요합니다.
- 외부 단위 테스트 PASS 30 / FAIL 0; Maya 2027 mayapy integration PASS 69 / FAIL 0, 추가된 `test_rebuild_cleanup_failure_keeps_verified_module_and_reports_backups` 포함; compileall PASS; PySide6 offscreen UI smoke PASS (`scene_modified=false`). 결과는 `validation/results/*_20261123_1130.*`에 있습니다.
- Interactive Maya main window과 live production rig의 재빌드는 NOT TESTED.

## 2026-11-23 11:31 UTC UUID lookup 성능 개선과 재검증

- Snapshot comparison과 module rebuild의 UUID 찾기가 전체 scene node 목록을 반복 순회하던 것을 발견했습니다. Maya 2027 `cmds.ls(uuid, long=True)` 직접 조회로 바꾸고 피크스처를 추가했습니다. 공식 Maya 2027 `ls` 문서는 UUID를 오브젝트 입력으로 받는 동작을 명시합니다.
- 추가된 외부 단위 테스트는 snapshot/rebuild 둘 다 전체 씬 열거 없이 UUID를 조회하는지 확인합니다. Maya 2027 mayapy integration에서도 전체 69개 테스트가 통과했습니다.
- 외부 단위 테스트 PASS 33 / FAIL 0; mayapy PASS 69 / FAIL 0; compileall PASS; PySide6 offscreen UI smoke PASS (`scene_modified=false`). 결과: `validation/results/*_20261123_1131.*`.
- 실제 Maya interactive UI와 production scene snapshot/rebuild는 여전히 NOT TESTED입니다.

## 2026-11-23 11:31 UTC live selection 재확인

MCA Maya MCP read-only 그래프 조회는 scene 1,639 nodes와 `L_ball_IK_ctl_placement|L_ball_IK_ctl_offset|L_ball_IK_ctl_grp` 하나의 선택 root를 반환했습니다. 이 선택에서 snapshot을 저장하면 ancestor와 character 전체는 포함하지 않습니다. 11:18 UTC 관측과 상태가 달라졌으나 원인을 추정하지 않았습니다. 상세 경로: `validation/results/mca_live_selection_20261123_1131.json`.

## 2026-11-23 11:35 UTC namespace UUID 통합 확인

- Maya 2027 mayapy disposable-scene에서 현재 namespace를 root이 아닌 namespace로 바꾸고, snapshot UUID lookup과 rebuild UUID lookup가 동일한 namespaced transform을 찾는지 확인했습니다. 테스트: `test_uuid_lookups_resolve_namespaced_nodes_from_nonroot_namespace`.
- 외부 33 tests PASS; Maya 2027 integration 70 tests PASS; compileall PASS. Results: `validation/results/external_tests_20261123_1133.txt`, `validation/results/maya_integration_20261123_1133.txt`, `validation/results/compileall_20261123_1133.txt`.
- 이는 disposable Maya 씬에서 검증한 결과입니다. 실제 production scene에서의 스냅샷 복원과 GUI 행동은 아직 NOT TESTED입니다.

## 2026-11-23 11:36 UTC control-under-joint 구조 경고

- Live Outliner에서 `L_ball_IK_ctl_placement`이 `L_ankle_IK` joint 하위에 보이는 구조를 확인했습니다. 의도된 attachment일 수도 있어 이동하지 않고, RIG 구조 진단에 `control_space_under_joint` WARNING만 추가했습니다.
- Maya mayapy 회귀 테스트는 해당 placement을 joint 아래 만들고, 경고가 나오며 실제 부모 관계와 scene node 목록은 바뀌지 않는지 확인합니다.
- Live scene evidence: `validation/results/mca_live_branch_20261123_1142.json`. Outliner 스냅샷만으로 DG feedback/double transform 여부를 확정하지 않았습니다.

## 2026-11-23 11:40 UTC joint/control attachment audit 검증

- `control_space_under_joint` 경고와 읽기 전용 회귀 테스트를 추가했습니다. Maya fixture에서 placement을 joint 아래에 두면 조상 joint path와 이유를 보고하고, parent는 바꾸지 않습니다.
- 현재 live Outliner의 `L_ball_IK > L_ball_IK_ctl_placement` 구조는 의도를 확정하지 않았으므로 경고만 제공합니다. 자동 reparent나 연결 변경은 없습니다.
- 외부 테스트 33 PASS; Maya 2027 mayapy integration 71 PASS; compileall PASS; PySide6 offscreen smoke PASS (`scene_modified=false`). Results: `validation/results/external_tests_20261123_1137.txt`, `validation/results/maya_integration_20261123_1137.txt`, `validation/results/compileall_20261123_1137.txt`, `validation/results/pyside6_ui_smoke_20261123_1137.json`.
- Interactive Maya main window과 live production branch의 DG cycle/double-transform은 NOT TESTED입니다. Outliner nesting만으로 순환 여부를 판단하지 않았습니다.

## 2026-11-23 11:44 UTC live DAG path correction and regression run

- 관측 로그의 선택 joint `L_ankle_IK`와 control placement의 부모 관계를 분리해 확인했습니다. `L_ball_IK_ctl_placement`은 `L_ball_IK`의 직접 하위이고 `L_ankle_IK`와 형제 branch입니다. MCP node inspector는 `L_ball_IK.rotate`와 placement `worldMatrix`의 direct DG connection을 보고하지 않았습니다. Placement 아래 IK handle은 `L_ball_jnt`를 startJoint로 사용하고 solver는 `ikSCsolver`입니다.
- 이 연결 정보만으로 evaluation cycle/double transform 여부를 판정하지 않았습니다. 위험 후보 경고는 유지하고 자동 reparent는 하지 않습니다.
- 최신 regression run: external 33 PASS, Maya 2027 mayapy integration 71 PASS, compileall PASS. `control_space_under_joint` fixture는 live과 같은 `L_ball_IK` parent를 쓰도록 맞췄으며 Maya scene node를 수정하지 않습니다. Results: `validation/results/*_20261123_1144.txt`.
- 수정된 read-only scene artifact: `validation/results/mca_live_branch_20261123_1142.json`.

## 2026-11-23 13:52 UTC 선택형 snapshot 안내 및 RIG root 안전 게이트

- Outliner 선택형 분류 snapshot의 README 빠른 사용 절차를 추가했습니다. .mrtpkg 한 파일 안에서 joint/controller/constraint/skinCluster/DG/DAG/connections 카테고리를 분리 저장하고 필요한 카테고리만 복원할 수 있음을 설명했습니다. 삭제 노드는 재생성하지 않으며 category별 별도 파일 export는 지원하지 않는 제한도 명시했습니다.
- RIG 구조 진단은 임의 mesh/model transform에는 그룹 생성/rename/reparent 제안을 내지 않도록 보강했습니다. rig 이름은 토큰 경계로 판정해 `upright`를 오인하지 않으며, full DAG path로 descendant를 검사합니다. apply 함수는 재감사한 proposal만 허용합니다.
- External tests: 47 PASS / 0 FAIL. Maya 2027 mayapy integration: 85 PASS / 0 FAIL. compileall: PASS.
- 검증은 disposable mayapy scene에서 수행했습니다. Interactive Maya UI 및 현재 production scene 복원은 실행하지 않았습니다.

## 2026-11-23 14:02 UTC geometry-only root 진단 오탐 방지

- RIG 구조 변경 제안 대상 판별에서 단순 substring, geometry/setup 하위 역할만으로 root를 인정하지 않도록 좁혔습니다. Joint/rig node 또는 core 역할 그룹, 경계가 분명한 rig 이름이 근거일 때만 제안을 허용합니다.
- 추가 회귀 테스트: `upright` substring 및 geometry-only asset container는 제안 없음. 전체 external 47 PASS, Maya 2027 `mayapy` integration 87 PASS, compileall PASS. 실행 로그는 위 최신 체크포인트의 14:02 파일을 참조합니다.
- Live Maya Outliner/scene은 MCA read-only inspection을 유지했고 변경하지 않았습니다.

## 2026-11-23 13:54 UTC Maya scene read-only 재확인

- MCA Maya 2027 Outliner 및 전체 node graph를 read-only로 확인했습니다. 393 nodes이며 DAG에는 transform 32, mesh 39, camera 4가 포함됩니다. `CHARACTER_RIG_GRP`, joint, skinCluster, constraint, IK handle은 확인되지 않았습니다.
- 실제 Outliner는 `monkey_base`, `vanellope_reference`, `working` 모델 branch를 보여줍니다. `working` 내부에 모델/retopo mesh가 있습니다. 리그가 확인되지 않으므로 현재 scene으로 rig build/restore 동작을 검증하지 않았습니다.
- 관측 자료: `validation/results/mca_current_scene_summary_20261123_1354.json`, 자세한 판단은 `maya_rig_toolkit/docs/scene_assessment.md`.
- 씬 수정 없음.
- Outliner snapshot direct DG-node selection and current Maya scene refresh (2026-11-23 14:50 UTC): `_selection_scope` expands descendants only for DAG roots, so directly selected constraints/SkinClusters/DG utilities are treated as direct nodes. Added unit and Maya integration regressions for direct constraint and skinCluster selection. Current read-only Maya graph: 513 scene nodes; `|group|pasted__skeleton` subtree has 85 joints, 7 constraints, 1 ikEffector, and 2 transforms; no skinCluster, ikHandle, standard `CHARACTER_RIG_GRP`, or `_CTL` node was found. External tests 52 PASS; Maya 2027 mayapy integration 95 PASS; compileall PASS; PySide6 6.8.3 offscreen launcher/snapshot flow PASS. Actual interactive Maya window parenting and production-scene snapshot restore remain NOT TESTED. Results: `validation/results/external_tests_20261123_1446.txt`, `validation/results/maya_integration_20261123_1450.txt`, `validation/results/compileall_20261123_1450.txt`, `validation/results/pyside6_ui_smoke_20261123_1446.json`, `validation/results/mca_current_scene_summary_20261123_1444.json`.
# 2026-11-24 control transform input diagnostic

- Added a read-only validator warning for incoming translate/rotate connections on `*_CTL` and legacy `*_ctl` controls. It reports affected channels and source plugs; it does not label intentional constraint-driven controls as errors or alter connections.
- Verified with a disposable Maya 2027 scene: constrained `M_cog_CTL` reports its parentConstraint, and an unconnected `L_hand_CTL` does not produce the warning.
- External tests: 56 PASS. Maya 2027 `mayapy` integration: 105 PASS. Compileall: PASS.
- Refreshed MCA Maya 2027 graph inspection is read-only and confirms the rig root/control path. The live scene was not built or edited. `.ma`/`.mb` files were not touched.
- Interactive live-scene validation and animator intent for the constrained COG channels remain NOT TESTED. Evidence: `validation/results/control_channel_validator_20261124.txt`.

# 2026-11-24 snapshot selection guard

- Compare and restore now require a current Outliner selection. Empty selection no longer expands the operation to every package record.
- For a deliberate package-wide operation, select all saved roots. This keeps the user's selected-scope workflow explicit.
- External tests: 56 PASS. Maya 2027 `mayapy` integration: 105 PASS. Compileall: PASS.
- PySide6 6.8.3 offscreen UI smoke: PASS. It verifies that a no-selection restore is blocked, selecting the packaged controller exposes preview/cancel/confirm routes, and the stub scene remains unmodified. Result: `../../validation/results/pyside6_ui_smoke_20261124_0254.json`.
- Connected scene and `.ma`/`.mb` files were not modified. Actual Maya main-window parenting and live-scene button execution remain NOT TESTED.
- Evidence: `validation/results/snapshot_selection_guard_20261124.txt`.

## 2026-11-24 03:15 UTC live Maya structure refresh

- MCA Maya 2027 read-only inspection returned 1,674 scene nodes and 647 paths under `|CHARACTER_RIG_GRP`. Six standard top-level groups are present.
- Plug inspection confirmed `M_motion_CTL` drives translate/rotate on SYSTEMS, SKELETON, ENVELOPE, and GEOMETRY groups through four parentConstraints. `M_cog_CTL` translate/rotate are driven by `M_cog_CTL_parentConstraint1` targeting `BASE_CONTROL_GRP`; an independently animatable COG role is not proven.
- The existing rig keeps FK/IK joints and related controls/handles together under some control module groups. This is recorded as a valid organizational choice, not an automatic structure error. The UI's calculation-chain output selector can target an existing controls group for newly built chains; ENV remains separately targeted.
- Maya 2027 node-type query reports `parentConstraint` as animation classification; Autodesk node documentation identifies its inheritance as `kDagNode` and `kTransform` in addition to dependency/constraint types. Thus constraints may appear in the Outliner under their constrained object; ordinary utility DG nodes still should not be parented under transform groups. [Autodesk Maya 2027 parentConstraint node](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/Nodes/parentConstraint.html).
- Scene analysis document updated with these observations. Live scene remained read-only; no `.ma` or `.mb` file was opened, saved, or edited. Live animation/cycle validation remains NOT TESTED.

## 2026-11-24 03:22 UTC controls-group audit policy

- The read-only RIG audit now classifies non-skinned FK/IK joints and module IK handles under `CONTROLS_GRP` as INFO, recognizing this as a valid module organization. A skinCluster influence under `CONTROLS_GRP` remains WARNING because ENV separation must be reviewed. `SYSTEMS_GRP` with no actual handle/locator/pivot/curve transform contents is INFO even when it contains a constraint node.
- Maya 2027 `mayapy` fixtures verify these severity levels, confirm a skin influence is reported, and assert the DAG remains unchanged. Full external tests: 56 PASS. Maya integration: 106 PASS. `compileall`: PASS. Logs: [`external`](../../validation/results/external_tests_20261124_0322.txt), [`Maya integration`](../../validation/results/maya_integration_20261124_0322.txt), [`compileall`](../../validation/results/compileall_20261124_0322.txt).
- This test run used a separate standalone Maya process and temporary scene. Connected Maya and `.ma`/`.mb` files were not modified. Live audit output and production animation intent remain NOT TESTED.

