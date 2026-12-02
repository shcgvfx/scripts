<!-- 설명: 코딩 에이전트의 공통 작업 기준입니다. Maya에서 실행하지 않습니다. -->

## Maya 조작 승인

- 사용자의 사전 승인 없이 Maya 내부를 조작하지 않는다. Maya UI 조작, 씬 변경, 명령·스크립트 실행 및 MCP를 통한 상태 변경을 포함하며, 연결 복구 절차에도 동일하게 적용한다.

# 작업 환경

- 컨트롤러 관련 스크립트는 `controller/`에 저장한다.
- MCP 연결·복구·재설치 관련 스크립트는 `mcp_connect/`에 저장한다.
- 검증 도구는 `validation/`, 실행 결과는 `validation/results/`에 저장한다. 특정 씬 이름이나 노드 이름을 검증 코드에 고정하지 않는다.
- 현재 사용 중인 Autodesk Maya 버전은 **Maya 2027**이다. Maya 작업 안내와 코드 작성은 기본적으로 2027 기준으로 한다.
- Maya 버전에 따라 달라질 수 있는 메뉴, UI, API, 명령 및 절차를 다룰 때는 아래 버전별 지침 중 해당 버전을 먼저 읽는다. 2024와 2027의 차이를 섞어 쓰지 않는다.
  - Maya 2024: [`AGENTS_MAYA_2024.md`](AGENTS_MAYA_2024.md)
  - Maya 2027: [`AGENTS_MAYA_2027.md`](AGENTS_MAYA_2027.md)

## MCA Maya MCP 오류 대응

- `mca-maya` MCP 연결 오류, 툴 호출 실패 또는 툴 이상이 발생하면 **복구·재설치·설정 변경보다 먼저 doctor를 실행한다.**
- 이 작업 폴더에서 실행: `python validation/mca_mcp_doctor.py`
- MCP 저장소의 Python 환경에서 직접 실행: `python -m mca_maya_mcp.doctor`
- `validation/results/mca_mcp_doctor.json`과 `.md`의 툴별 결과 및 진단 이력을 확인하고, 확인된 원인에 따라 조치한다. 파일 누락이나 시간 초과만으로 원인을 단정하거나 같은 복구 명령을 반복하지 않는다.
- 연결과 복구의 기본 대상은 Maya 2027이다. 포트 번호만으로 버전을 판단하지 말고 포트 소유 PID와 실행 파일 경로를 확인한 뒤 2027 프로세스에만 명령을 보낸다. 다른 버전 연결은 사용자가 해당 버전을 명시한 경우에만 진행한다. 복구 후 discovery PID와 실제 API 응답도 대상 프로세스와 대조한다.
- Maya 2027에 기존 명령 포트가 없다면 Maya 2027의 스크립트 실행 환경에서 `mcp_connect/restore_mca_api_in_maya.py`를 실행해 API를 복구할 수 있다. 이 스크립트는 Maya 2027인지 검사하고 씬 노드를 수정하지 않는다. 다른 인스턴스의 보안 확인을 우회하거나 대기 중인 명령을 재전송하지 않는다.
- doctor가 `DISCOVERY_MISSING`을 확인하고 실행 중인 Maya의 기존 50007 명령 포트가 확인되면, Maya 화면을 조작하지 않고 MCP 저장소의 Python 환경에서 다음 복구 명령을 한 번 실행할 수 있다: `C:/Users/tkd14/Documents/mca-maya-mcp/.venv/Scripts/python.exe -m mca_maya_mcp.recover --port 50007 --timeout 45`. 이 방법으로 Maya 2027에서 API를 복구하고 실제 `get_state` 응답을 확인한 이력이 있다. 다른 환경의 포트 상태나 원인은 별도로 진단한다.
- 복구 도구가 보안 확인을 요청하면 사용자가 확인하도록 하고 보안을 우회하지 않는다. 결과가 `UNCONFIRMED`이면 명령이 나중에 실행될 수 있으므로 반복 전송하지 말고 실행 경로를 추가 진단한다. 복구 응답의 PID·포트와 실제 API 응답을 확인한다.
- 보안 확인 대기 등 실행 경로의 원인이 불명확하면 `--stack-tool <py-spy 실행 파일 경로>`로 현재 Maya 스레드를 추가 검사한다. 보안 확인을 우회하지 않는다.
- 조치 후 doctor를 다시 실행해 각 툴의 실제 정상 응답을 확인한 뒤 복구 완료를 보고한다.
