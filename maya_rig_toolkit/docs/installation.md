# 설치 및 실행

## 대상 런타임

설치된 Maya standalone 런타임을 직접 조회했습니다: Maya 2027, Python 3.13.9, PySide6 6.8.3, Qt 6.8.3, shiboken6 6.8.3. 패키지는 PySide2 fallback을 포함하지 않습니다.

## 설치 위치

`maya_rig_toolkit/` 디렉터리를 Maya 2027이 검색하는 Python `scripts` 경로에 둡니다. 현재 사용자 작업 경로에서는 아래가 해당 위치입니다.

```text
C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts
```

이 폴더가 Maya의 `sys.path`에 없다면 Maya Script Editor에서 경로를 추가합니다.

```python
import sys
toolkit_root = r"C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts"
if toolkit_root not in sys.path:
    sys.path.insert(0, toolkit_root)
```

## Script Editor 실행 명령

Python 탭에서 다음을 실행합니다.

```python
import maya_rig_toolkit.launcher as rig_toolkit
rig_toolkit.show()
```

툴킷 폴더에 있는 `maya_rig_toolkit/execute.py`가 단일 실행 파일입니다. Maya Script Editor에서 해당 파일을 열어 실행하면 파일 위치를 기준으로 패키지 경로를 추가하고 개발용 모듈 reload와 함께 창을 엽니다. MCA Editor처럼 코드 본문만 `exec`하는 방식은 `__file__`이 없을 수 있으므로, 위 설치 단계에서 패키지 상위 디렉터리가 Maya `sys.path`에 들어 있어야 합니다. 현재 설치 루트가 경로에 있는지 확인하려면 Script Editor에서 `import maya_rig_toolkit; print(maya_rig_toolkit.__file__)`를 실행하세요.

런처를 반복 실행하면 기존 툴킷 창을 닫고 새 창을 띄웁니다. Maya 명령 및 씬 변경은 메인 스레드에서 동기 실행합니다.

## Maya GUI 스모크 테스트

현재 scene과 selection을 보존하면서 창을 두 번 실행하고, 표시 중인 대화상자 수와 8개 탭 제목을 확인합니다. Maya GUI의 Script Editor Python 탭에서 실행합니다. 검사가 끝나면 툴킷 창은 열린 상태로 둡니다.

```python
from maya_rig_toolkit.tests.maya_gui_smoke_test import run
print(run())
```

이 검사는 interactive Maya GUI가 필요합니다. `mayapy`나 batch 세션에서 실행한 결과는 GUI 표시 검증으로 간주하지 않습니다.

## PySide6 대화상자 호스트 스모크 테스트

Maya 2027의 mayapy에 포함된 PySide6로 offscreen QApplication을 만들고 런처를 두 번 표시합니다. 대화상자 제목, 한국어 탭 8개, 표시 창 하나를 확인합니다. Maya cmds는 stub이며 Maya main window parent 연결은 검사하지 않습니다.

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:MRT_UI_SMOKE_REPORT = "validation/results/pyside6_ui_smoke.json"
& "C:\Program Files\Autodesk\Maya2027\bin\mayapy.exe" maya_rig_toolkit/tests/pyside6_ui_smoke_runner.py
```

이 검사는 실제 Maya GUI 표시 검증을 대체하지 않습니다.

## 테스트 실행

일반 Python에서 Maya와 독립적인 단위 테스트를 실행합니다.

```powershell
python -m unittest discover -s maya_rig_toolkit/tests -p "test_*.py" -v
```

Maya 2027 설치의 `mayapy.exe`에서 disposable scene을 사용하는 통합 테스트를 실행합니다. 이 명령은 새 Maya Python 프로세스 안에서만 새 씬을 만듭니다.

```powershell
$env:MRT_ALLOW_SCENE_RESET = "1"
& "C:\Program Files\Autodesk\Maya2027\bin\mayapy.exe" -m unittest maya_rig_toolkit.tests.maya_integration_tests -v
```

일반 Maya Script Editor에서는 통합 테스트를 실행하지 마십시오. 테스트 setup이 현재 scene을 새 씬으로 초기화합니다.

## 검증 범위

`mayapy` 통과는 해당 Maya 설치의 standalone `maya.cmds` 동작을 확인했다는 뜻입니다. PySide6 GUI 표시, 창 반복 실행, 클릭 동작, 고밀도 production rig의 성능은 GUI에서 별도 확인해야 합니다. 확인하지 않은 항목은 성공으로 보고하지 않습니다.

Phase 5 읽기 작업 성능 측정은 [성능 측정 안내](performance.md)를 따릅니다. benchmark는 batch 전용 disposable scene을 만들며 사용자 씬에서 실행하지 않습니다.
