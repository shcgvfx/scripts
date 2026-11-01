<!-- 설명: 코딩 에이전트의 작업 기준입니다. 작업 전에 읽고 적용하며 Maya에서 실행하지 않습니다. -->

# 작업 환경

- 컨트롤러 관련 스크립트는 `controller/`에 저장한다.
- MCP 연결·복구·재설치 관련 스크립트는 `mcp_connect/`에 저장한다.
- 검증 도구는 `validation/`, 실행 결과는 `validation/results/`에 저장한다. 특정 씬 이름이나 노드 이름을 검증 코드에 고정하지 않는다.

- 사용자의 Autodesk Maya 버전은 **Maya 2024**이다.
- Maya 관련 메뉴, UI 및 작업 절차는 Maya 2024 기준으로 확인하고 안내한다.

## MCA Maya MCP 오류 대응

- `mca-maya` MCP 연결 오류, 툴 호출 실패 또는 툴 이상이 발생하면 **복구·재설치·설정 변경보다 먼저 doctor를 실행한다.**
- 이 작업 폴더에서 실행: `python validation/mca_mcp_doctor.py`
- MCP 저장소의 Python 환경에서 직접 실행: `python -m mca_maya_mcp.doctor`
- `validation/results/mca_mcp_doctor.json`과 `.md`의 툴별 결과 및 진단 이력을 확인하고, 확인된 원인에 따라 조치한다. 파일 누락이나 시간 초과만으로 원인을 단정하거나 같은 복구 명령을 반복하지 않는다.
- 보안 확인 대기 등 실행 경로의 원인이 불명확하면 `--stack-tool <py-spy 실행 파일 경로>`로 현재 Maya 스레드를 추가 검사한다. 보안 확인을 우회하지 않는다.
- 조치 후 doctor를 다시 실행해 각 툴의 실제 정상 응답을 확인한 뒤 복구 완료를 보고한다.

## Maya 공식 문서 참고

- Maya 작업 안내와 코드 작성 시 Autodesk Maya 2024 공식 문서를 우선 참고한다. 다른 버전의 UI를 2024에 있는 것으로 가정하지 않는다.
- 사용자 문서: https://help.autodesk.com/view/MAYAUL/2024/ENU/
- 개발자 문서(API/SDK): https://help.autodesk.com/view/MAYADEV/2024/ENU/
- Python API 2.0 레퍼런스: https://help.autodesk.com/cloudhelp/2024/ENU/MAYA-API-REF/py_ref/index.html
- Python 명령어 문서(maya.cmds): https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/index.html
- 로컬 축 수동 편집: https://help.autodesk.com/cloudhelp/2024/ENU/Maya-CharacterAnimation/files/GUID-FE43EB66-30EB-4148-9324-34390A4A0D3E.htm
- pymel : https://help.autodesk.com/cloudhelp/2023/CHS/Maya-Tech-Docs/PyMel/
