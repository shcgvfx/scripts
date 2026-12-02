# GUI 검증 기록

## 2026-11-23 13:44 UTC 현재 씬 readiness 대화상자

Launcher offscreen smoke에서 `기존 Rig 구조 분석` 버튼을 눌러 joint가 없는 씬 분석 결과 대화상자를 확인했습니다. RIG root 미발견, Joint 없음, Geometry 분류 수, 읽기 전용 안내가 표시됐습니다. 반복 실행 단일 창도 함께 검사했습니다. 결과: `validation/results/pyside6_ui_smoke_20261123_1344.json`.

- 결과: PASS. Maya `cmds`는 stub이며 live scene을 수정하지 않았습니다.
- 실제 Maya main-window parenting과 production scene 분석 실행은 NOT TESTED.

## 2026-11-23 11:14 UTC snapshot 범위 확인 UI 검사

Maya 2027 `mayapy`/PySide6 6.8.3 offscreen smoke에서 선택 root와 category counts를 보여주는 저장 확인창을 표시하고 취소했습니다. 취소 시 패키지 저장 callback이 실행되지 않는 것을 검사했습니다. 복원 미리보기의 취소와 stub 확인 경로도 함께 통과했습니다. 결과: `validation/results/pyside6_ui_smoke_20261123_1114.json`.

- 결과: PASS. 씬 API와 저장/apply callback은 stub 처리했으며 실제 Maya scene을 수정하지 않았습니다.
- Interactive Maya `MQtUtil.mainWindow()` parenting 및 실제 production snapshot save/restore는 NOT TESTED.

## 2026-11-23 10:58 UTC snapshot 복원 미리보기 UI 검사

Maya 2027 `mayapy`의 PySide6 6.8.3 offscreen smoke에서 snapshot 복원 대화상자를 띄우고 상세 노드/속성 목록과 건너뛴 키 속성 사유를 확인했습니다. 취소는 apply callback을 실행하지 않았고, 확인은 씬을 수정하지 않는 stub apply callback에 도달했습니다. 결과: `validation/results/pyside6_ui_smoke_20261123_1058.json`.

- 결과: PASS. 대화상자/취소/확인 분기와 단일 launcher 창을 검사했습니다.
- Maya scene API는 stub입니다. production scene의 실제 복원 및 interactive Maya `MQtUtil.mainWindow()` 검증은 NOT TESTED.

## 2026-11-23 10:33 UTC offscreen 재검증

IK/FK 진단 변경 뒤 launcher smoke를 다시 실행했습니다. `validation/results/pyside6_ui_smoke_20261123_1033.json` 기준 PASS, 8개 탭, 표시 창 1개입니다. Maya GUI 부모 연결 및 live rig 클릭 검증은 NOT TESTED입니다.

## 2026-11-23 10:27 UTC offscreen 재검증

구조 진단 변경 뒤 launcher를 재실행했습니다. 결과 JSON은 `validation/results/pyside6_ui_smoke_20261123_1027.json`입니다.

- 결과: PASS, 탭 8개, 표시 대화상자 1개, 씬 변경 없음.
- 실제 Maya GUI의 `MQtUtil.mainWindow()` parenting 및 live scene 버튼 동작은 NOT TESTED.

## 2026-11-23 최신 재실행

2026-11-23 10:20 UTC에 Maya 2027 `mayapy`와 PySide6 6.8.3에서 offscreen launcher smoke를 재실행했습니다. 8개 탭, 중복 실행 뒤 표시 창 1개, 선택형 snapshot 저장/열기/비교/카테고리 복원 버튼을 확인했습니다. 결과: `validation/results/pyside6_ui_smoke_current.json`.

- 결과: PASS
- 실제 Maya GUI의 `MQtUtil.mainWindow()` 연결과 production scene 조작은 NOT TESTED.

## 2026-11-23 최신 offscreen smoke

2026-11-23 10:17 UTC에 Maya 2027 `mayapy`와 PySide6 6.8.3에서 launcher smoke를 실행했습니다. 8개 탭, 반복 실행 후 표시 창 1개, snapshot 저장/열기/비교/카테고리별 복원 버튼을 확인했습니다. 결과는 `validation/results/pyside6_ui_smoke_20261123_1017.json`입니다.

- 결과: PASS
- 씬 API는 stub 처리했습니다. 실제 `MQtUtil.mainWindow()` 및 production scene 조작은 NOT TESTED.

## 스냅샷 빠른 복구 UI 업데이트

2026-11-23 06:50 UTC에 Maya 2027 `mayapy`의 Qt offscreen host와 PySide6 6.8.3으로 다시 확인했습니다. 복구 지점 저장, 파일 선택, 기억된 전체 비교/복구 버튼, remembered path label이 UI에 등록되어 있음을 검사했습니다. 결과는 `validation/results/pyside6_ui_smoke_20261123.json`입니다.

- 결과: PASS
- 복구 지점 파일 경로는 QSettings에 저장해 다음 툴킷 실행에도 유지
- 복구할 때 joint 재선택 및 파일 재탐색 없이 전체 snapshot을 대상으로 안전 검사를 수행
- 씬 API는 stub 처리했으며, 실제 Maya scene 변경이나 대화형 Maya 창 조작은 하지 않음
- Maya의 실제 `MQtUtil.mainWindow()` 연결과 복구 버튼의 실캐릭터 동작은 NOT TESTED

## 오프스크린 PySide6 검사

2026-11-22 11:59 UTC에 Maya 2027의 `mayapy`와 번들 PySide6 6.8.3으로 검사했습니다. 결과는 `validation/results/pyside6_ui_smoke_20261122.json`에 있습니다.

- 결과: PASS
- 런처를 두 번 호출했을 때 표시 대화상자: 1개
- 창 제목과 한국어 탭 8개: 확인
- PySide6 부모 래핑: 테스트용 `QWidget` 포인터로 확인
- Maya scene API: stub 처리, 씬 초기화/수정 없음

이 검사는 Maya `MQtUtil.mainWindow()`의 실제 반환값이나 실행 중인 Maya 메인 창과의 부모 연결을 확인하지 않았습니다. 테스트용 `QWidget`을 반환하도록 MCA가 아닌 로컬 smoke runner에서 `MQtUtil`을 대체했습니다. 실제 Maya Script Editor에서 다음 명령을 실행하면 메인 창 포인터, 부모 관계, 다이얼로그 재실행, 탭, 씬 노드 목록 및 selection 보존을 검사할 수 있습니다.

```python
from maya_rig_toolkit.tests.maya_gui_smoke_test import run
print(run())
```

선택적으로 PowerShell에서 `MRT_GUI_SMOKE_REPORT`를 지정하고 smoke test 파일을 실행하면 결과 JSON을 저장합니다. 현재 실제 Maya GUI에서 위 대화형 검사는 실행하지 않았으므로 결과는 NOT TESTED입니다.
# 2026-11-23 14:26 UTC — snapshot 저장 카테고리 선택

Maya 2027 `mayapy`의 PySide6 6.8.3 offscreen smoke에서 새 `Snapshot 저장 분류 선택` dialog를 열고 `기타 DAG 노드`만 선택했습니다. 다음 범위 미리보기는 DAG 노드 두 개, Joint 0개를 표시했고 취소 후 package 저장 callback은 호출되지 않았습니다. 결과: `../../validation/results/pyside6_ui_smoke_20261123_1426.json`. 실제 Maya main window parent 및 live rig package save/restore는 여전히 NOT TESTED입니다.

## 2026-11-23 14:46 UTC snapshot UI 재검증

Maya 2027 `mayapy`/PySide6 6.8.3 offscreen smoke가 통과했습니다. 한국어 탭 8개, 반복 실행 후 단일 창 유지, 저장 카테고리 선택창, 저장 범위 미리보기, 패키지 저장 전 취소, 복원 미리보기와 취소/확인 경로를 검사했습니다. Maya 씬 API와 적용 callback은 stub이므로 실제 Maya main-window 연결 및 production rig 복원은 NOT TESTED입니다. 결과: `validation/results/pyside6_ui_smoke_20261123_1446.json`.

