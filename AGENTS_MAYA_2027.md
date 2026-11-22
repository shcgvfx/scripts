<!-- Maya 2027 전용 참고 지침. 공통 작업 기준은 AGENTS.md를 따른다. -->

# Autodesk Maya 2027 참고 문서

현재 사용 중인 Autodesk Maya 버전은 **Maya 2027**이다. Maya 관련 메뉴, UI, API, 코드 및 작업 절차는 2027 기준으로 확인하고 안내한다.

Maya 2027은 Python 3.13.9 및 Qt 6.8.3 / PySide6 6.8.3을 사용한다. Maya 2024와 함께 지원하는 Qt 코드는 PySide6을 먼저 가져오고 실패하면 PySide2를 가져온다.

- 사용자 문서: https://help.autodesk.com/view/MAYAUL/2027/ENU/
- 개발자 문서(API/SDK): https://help.autodesk.com/view/MAYADEV/2027/ENU/
- Python API 2.0 및 `maya.cmds` 문서는 위 2027 개발자 문서에서 대상 버전 문서를 찾아 확인한다.

2027의 기능이나 동작을 설명할 때 2024 등 다른 버전 문서의 UI/API 내용을 2027에 그대로 적용하지 않는다. 공식 2027 문서에서 확인할 수 없는 사항은 미확인으로 구분한다.
