# 아키텍처 및 프로덕션 준비도 검토

## 2026-11-24 02:36 UTC 구조 변경 안전 경계

- 기존 RIG 분석은 읽기 전용 진단과 이름 제안만 반환합니다. UI에서 제안 실행 버튼을 제거하고 legacy apply API도 명시적으로 거부해 기존 node의 rename/reparent 및 기존 root 밑 그룹 추가를 막았습니다.
- 신규 scaffold는 충돌 없는 이름일 때 별도 `CHARACTER_RIG_GRP` 구조를 생성합니다. 기존 노드나 계층을 adopt/move하지 않는 경로로 분리되어 있습니다.
- Maya 2027 disposable `mayapy`에서 구조 변경 차단 테스트와 전체 103개 integration test, 외부 단위 테스트 56개 및 `compileall`을 통과했습니다. Interactive Maya UI에서 기존 artist scene 버튼 동작은 NOT TESTED입니다.

## 2026-11-23 최신 검증

- 12:13 UTC snapshot restore 확장: `.mrtpkg`에 `connections` category를 추가하고, 기존 endpoint의 exact plug 연결만 별도 미리보기/복원합니다. 목적지 conflict, locked/reference node, plug/type mismatch와 upstream dependency cycle은 사전 차단합니다. SkinCluster deformer graph와 ENV/skinned joint edge는 건너뜁니다. 적용 뒤 Maya `cycleCheck`가 새 DG/DAG cycle을 반환하면 이 작업에서 연결한 edge만 보상 disconnect합니다. 새 node/constraint 생성, 기존 입력 강제 교체, 전체 graph rebuild는 하지 않습니다.
- 12:13 UTC 검증: 외부 37 PASS, Maya 2027 mayapy integration 76 PASS, compileall PASS, PySide6 offscreen smoke PASS (8 Korean tabs, one dialog, `DG 연결 복원` action). Maya fixture는 `.mrtpkg` save/load 뒤 exact plug 재연결, missing edge compare, 목적지 충돌/순환 사전 차단, SkinCluster graph 건너뛰기, cycleCheck 결과가 바뀐 경우 rollback을 확인합니다. Interactive Maya main-window parenting과 production scene에서의 실제 package restore는 NOT TESTED입니다. Results: `validation/results/external_tests_20261123_1213.txt`, `validation/results/maya_integration_20261123_1213.stderr.txt`, `validation/results/pyside6_ui_smoke_20261123_1213.json`.
- 12:15–12:16 UTC 실제 cycleCheck fixture: Maya 2027 mayapy에서 transform plugs 두 개를 서로 연결해 cycleCheck가 nonempty plug list를 반환하는지 확인했습니다. Snapshot apply 중 역방향 연결을 주입해 새 cycle을 유발하면 apply가 검출하고 자기 연결을 rollback하는 fixture도 통과했습니다. Full integration suite PASS 77: `validation/results/maya_integration_20261123_1216.stderr.txt`. Production scene은 사용하지 않았습니다.

- 11:10 UTC 재검증: 외부 단위 테스트 29 PASS, Maya 2027 mayapy 통합 테스트 68 PASS, compileall PASS, PySide6 offscreen smoke PASS. Snapshot restore reference guard는 실제 temporary Maya reference scene에서도 확인했습니다. 기록은 `docs/coverage_status.md`와 `validation/results/*_20261123_1110.*`입니다.
- Snapshot 복원은 이제 Maya reference 소속 노드를 쓰기 전에 차단하고, 미리보기 issue로 이유를 돌려줍니다. Production reference rig를 실제 UI에서 복원하는 동작은 별도 NOT TESTED입니다.
- 11:05 UTC 재검증: 외부 단위 테스트 28 PASS, Maya 2027 mayapy 통합 테스트 67 PASS, compileall PASS, PySide6 offscreen launcher smoke PASS. snapshot 미리보기 상세 표시, 취소, stub apply 확인 경로까지 검사했습니다. 상세 결과는 `docs/coverage_status.md`의 최신 기록과 `validation/results/*_20261123_1105.*`를 참조하세요.
- 구조 audit은 nested backup/copy branch와 `group2` 같은 기본 생성명을 경고하며 자동 rename/reparent 제안을 만들지 않습니다. MCA 10:58 UTC 읽기 전용 graph에서 확인한 `environment_bkup`, selected `group2`, root group별 inventory는 `docs/scene_assessment.md`에 기록했습니다.
- Interactive Maya main-window parenting 및 실제 production scene에서의 복원/빌드 버튼은 NOT TESTED입니다. MCP scene inspection은 read-only입니다.
- 10:33 UTC 재실행: 외부 단위 테스트 26 PASS, Maya 2027 mayapy 통합 테스트 65 PASS, compileall PASS, PySide6 6.8.3 offscreen launcher smoke PASS.
- 결과: `validation/results/external_tests_20261123_1033.txt`, `validation/results/maya_integration_20261123_1033.txt`, `validation/results/pyside6_ui_smoke_20261123_1033.json`.
- Rest JSON와 `.mrtpkg` 저장은 덮어쓰기를 거부하며, 저장 오류 때 이번 작업이 만든 부분 파일을 제거합니다. Maya 통합 테스트는 Rest pose 적용 중 쓰기 오류 뒤 joint 채널 복구를 확인합니다.
- 분류형 snapshot은 Outliner 선택 범위에서 카테고리별 데이터와 skin 웨이트를 저장/비교합니다. constraint/DG 연결 그래프 자체를 재생성하지 않으므로 삭제된 노드·연결의 완전 복구 도구는 아닙니다.
- 임의 off-axis FK 포즈의 RP IK 변환은 실패를 검출하고 원상복구합니다. 이는 완전한 임의 3D 포즈 매칭 성공을 뜻하지 않습니다.
- Interactive Maya GUI와 live production scene에서의 복원은 NOT TESTED. Live scene MCP 접근은 read-only 검사에 한정했습니다.

## 2026-11-23 10:20 UTC live 씬 재확인

MCA Maya 2027 scene graph 응답은 전체 1,539 nodes를 보고했습니다. 같은 시각 Outliner 캡처의 보이는 구간에는 `SYSTEMS_GRP`, `GEOMETRY_GRP`, 빈 `SETUP_GRP`, 별도 `bkup`, `L_hip_jnt` 계열과 소문자/비표준 이름의 leg pivot/control 항목이 함께 보였습니다. 캡처가 Outliner 전체를 펼친 상태가 아니므로 보이지 않는 하위 계층을 추론하지 않습니다. 라이브 씬은 읽기 전용으로 유지했습니다.

이번 재실행 결과는 외부 26, Maya 2027 mayapy 63 PASS입니다. 실제 Maya GUI 창/버튼 또는 live character build 검증은 여전히 NOT TESTED입니다.

10:25 UTC MCA incremental query는 1,540 scene nodes를 보고했습니다. `|L_leg_placement` reverse-foot branch가 `CHARACTER_RIG_GRP` 밖에 있고, rig 내부에도 별도 reverse-foot control branch가 보입니다. 이름만으로 두 branch를 합치거나 이동하면 안 됩니다. 반복 short names가 여러 full DAG path로 풀리는 사례도 확인해 validator/툴은 full path 또는 UUID로 처리해야 함을 확인했습니다. 상세: `docs/scene_assessment.md`, `validation/results/mca_live_rig_summary_20261123_1025.json`.

구조 audit는 이제 world-level rig root 바깥의 rig-like assemblies도 경고합니다. Maya disposable fixture에서 경고 node path, read-only 결과, 자동 reparent 제안이 없는 것을 확인했습니다.

IK/FK 검증 오류는 이제 transform matrix max delta와 translation/rotation 성분 차이를 함께 보고합니다. off-axis fixture는 translation이 거의 일치해도 rotation matrix 차이로 전환이 거부되는 사례이며, 거부 뒤 mode와 IK/PV placement 원복을 계속 검사합니다. 임의 축 twist를 완전 보존하는 IK matching 기능을 추가한 것은 아닙니다.

## 2026-11-23 재검토 보충

이후 보충: 현재 Maya MCP graph는 1,519 scene nodes 및 `CHARACTER_RIG_GRP` subtree 577 nodes를 반환했습니다. `|bkup`과 rig root에 동명 node가 함께 있어 full DAG path/UUID 없이 inspector가 ambiguous하게 실패하는 실제 사례를 확인했습니다. L/R skeleton/ENV 모두 존재하고, 오른쪽 생성 module은 UI에 노출하지 않습니다. 상세 group inventory는 `docs/scene_assessment.md`와 `validation/results/mca_live_rig_summary_20261123.json`에 반영했습니다.

복구 탭에는 선택 범위 분류형 `.mrtpkg` snapshot을 추가했습니다. skinCluster 웨이트는 exact geometry topology 및 influence UUID 체크 후 기존 cluster에 import하는 Maya standalone 테스트가 있습니다. Face tab도 UI callback을 연결해 required hand/face guide를 선택으로 지정하도록 보강했습니다. Launcher 요구 탭 수는 이제 8개입니다.

최신 검증: 외부 테스트 21개 PASS, Maya 2027 mayapy integration 54개 PASS, compileall PASS, PySide6 offscreen smoke PASS. 8개 탭과 snapshot/hand-face 입력 UI가 확인됐습니다. Interactive Maya main-window parenting 및 live scene button build는 NOT TESTED. DG connection 비교는 연결 변경을 보고하며 실제 연결 변경은 하지 않습니다.

현재 MCA scene에는 `CHARACTER_RIG_GRP`와 표준 top-level 그룹 여섯 개가 확인됩니다. 이전 전체 hierarchy 조사에서는 nested controls의 소문자 suffix, `CONTROLS_GRP` 안 joint/mesh, `SYSTEMS_GRP`의 빈 DAG 계층, `L_arm_IK_Handler`가 wrist IK control 자식인 점 등 역할상 수동 검토 항목이 있었습니다. 10:20 Outliner는 root 하위 일부만 표시하므로 이전 solver 세부사항을 이번 캡처만으로 재확정하지 않습니다.

RIG structure audit는 이제 선택한 root subtree 전체의 transform/joint 네이밍과 그룹별 DAG 내용 경고를 검사합니다. 적용 제안은 변경 전제 조건을 재검증하고 개별 승인한 rename/create/빈 그룹 이동만 수행합니다. Maya live scene은 계속 read-only로 유지했습니다.

이전 검증 기록은 외부 단위 테스트 21개 PASS, Maya 2027 mayapy integration 49개 PASS, PySide6 6.8.3 offscreen launcher smoke PASS입니다. MCA Maya MCP는 scene read-only inspector라 live root에서 UI callback 실행은 NOT TESTED입니다. 최신 결과는 위 2026-11-23 재검토 섹션을 참조하세요.

검토 기준일: 2026-11-22

## 판정

모듈 구성과 Maya 2027 standalone fixture에서의 동작은 검증했습니다. 기존 live Maya 씬은 MCA로 읽기 전용 검사했으며, 레거시 계층을 직접 변경하지 않는 설계 원칙과 일치합니다. Interactive Maya GUI의 창 생명주기와 실캐릭터 애니메이션 검증은 미완료이므로 production 승인으로 간주하지 않습니다.

## 구현 구조

- core에는 네이밍, 계층, joint, matrix, constraint, metadata, logging, undo/rollback 유틸리티가 있습니다.
- modules에는 hierarchy/control/rest/validator/spine/UpChest/arm/leg/reverse-foot/hand/face/space/match/reset/rebuild 기능이 독립적으로 있습니다.
- ui는 한국어 탭으로 구성된 중앙 PySide6 대화상자이며, 생성 전 Preview, 상태/로그, 오류 처리를 제공합니다.
- 모듈은 사전 입력 검사, 충돌 거부, undo chunk, 소유 노드 정리, rebuild dry-run을 사용합니다. ENV 및 skinCluster는 직접 재생성하거나 orientation 변경하지 않습니다.
- 기존 이름과 계층을 유지하고 신규 모듈 이름만 표준 규약을 적용합니다.

## Live scene에서 적용한 안전 조건

11월 22일 조사와 11월 23일 이전 graph의 수치는 과거 관측입니다. 10:20 UTC 전체 graph는 1,539 nodes를 반환했습니다. Rig subtree의 상세 분류는 마지막 전체 inventory 산출물(`validation/results/mca_live_rig_summary_20261123_latest.json`)에 기록되어 있으며, 10:20 캡처는 Outliner 일부만 보여 세부 수치를 갱신하지 않습니다.

이 구조를 기준으로 기존 character의 joint rename/reparent, ENV orientation 변경, skinCluster 변경, animation key 삭제를 자동 수행하지 않습니다. 새 limb/spine 모듈은 guide와 attachment를 명시적으로 지정한 뒤 preview하고 빌드합니다.

## 실행 검증

- 외부 단위 테스트: PASS 21 / FAIL 0.
- Maya 2027 mayapy 통합 테스트: PASS 49 / FAIL 0.
- compileall 및 live inventory/diagnostics JSON 구문 검사: PASS.
- Maya 2027 PySide6 6.8.3 offscreen host smoke: PASS. 런처를 두 번 생성해 제목, 탭 8개, 표시 대화상자 1개를 확인했습니다. cmds와 MQtUtil main-window parent는 stub/null이었습니다.
- 실행 결과는 validation/results/pyside6_ui_smoke.json에 저장했습니다. 8개 tab 및 23개의 hand/face selector button을 포함합니다.
- Interactive Maya main-window parenting, 창 표시, 실사용 클릭: NOT TESTED. 별도 GUI smoke 절차를 docs/installation.md에 둡니다.
- Maya GUI smoke test는 실행 스크립트와 절차를 추가했으나 interactive Maya에서 실행하지 않았습니다: NOT TESTED.
- 실캐릭터 animation clip, 복잡한 Joint Orient 조합, 장시간 공간 전환 pop 및 production 성능은 NOT TESTED 또는 PARTIAL입니다.

## 남은 위험과 다음 검증

1. interactive Maya Script Editor에서 tests/maya_gui_smoke_test.py를 실행하고 단일 창, 탭, selection/node 보존을 확인합니다.
2. 복제된 작업 scene에서만 각 builder를 guide에 적용한 뒤 실제 변형 및 animation clip을 점검합니다.
3. leg solver가 없는 현재 scene에서는 기존 pivot과 guide 입력을 명시적으로 매핑하고 dry-run 결과를 검토한 다음 새 leg module을 생성합니다.
4. 임의 rest 방향, 비표준 jointOrient, production scale, 긴 animation 구간의 space-switch를 추가 검증합니다.

사용자 수정 상태였던 controller 스크립트는 변경하지 않았습니다.


## 2026-11-23 최신 live 씬 및 검증 갱신

MCA Maya MCP read-only 검사에서 현재 scene graph 1,539개 노드와 `CHARACTER_RIG_GRP` 하위 573개 노드를 확인했습니다. 6개 표준 role group은 모두 있지만, `CONTROLS_GRP` 하위에 joint 19개, mesh 2개, IK handle/effector 및 constraint가 섞여 있고 `SYSTEMS_GRP`에는 DAG 자식이 없습니다. 그룹별 세부 정보는 `docs/scene_assessment.md` 및 `validation/results/mca_live_rig_summary_20261123_latest.json`을 확인하세요. 기존 씬은 수정하지 않았습니다.

최신 로컬 검증 (2026-11-23 10:17 UTC): 외부 단위 테스트 26 PASS, Maya 2027 mayapy 통합 테스트 62 PASS, compileall PASS, PySide6 6.8.3 offscreen launcher smoke PASS. 기록: `validation/results/maya_integration_20261123_1016.txt`, `validation/results/pyside6_ui_smoke_20261123_1017.json`. 대화형 Maya main-window parent와 실제 production rig에서의 버튼 실행은 NOT TESTED입니다.

분류형 `.mrtpkg`는 선택 범위의 joint/controller/constraint/skinCluster/DG/DAG 데이터를 저장·비교하고 제한된 기존 노드 복원을 지원합니다. 연결 그래프 전체를 재구성하거나 삭제된 노드를 복원하지 않으므로 완전한 씬 백업을 대체하지 않습니다.

스케일 validator는 `M_global_CTL` 또는 compact scaffold의 `M_root_CTL`을 진단하고, nonuniform scale, master scale 출력 연결 및 namespace를 검사합니다. 이는 builder가 만든 규약을 검사하는 것이며, legacy live rig의 global scale 상속이나 double-transform을 입증하지는 않습니다.

임의 off-axis FK 자세는 단일 RP IK bend plane으로 정확히 표현되지 않을 수 있습니다. 매칭은 결과 행렬을 확인해 불일치 시 모드를 원복하고 오류를 반환하며, 현재 test fixture는 거부 및 원상복구를 확인합니다. 완전한 임의 3D IK/FK 매칭은 아직 지원되지 않습니다.
