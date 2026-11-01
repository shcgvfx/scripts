# MCA Maya MCP Doctor

Windows Python 3.11 이상에서 실행합니다. Maya 안에서 실행하지 않습니다.

```powershell
python validation/mca_mcp_doctor.py
```

기본으로 사용자 `.codex/config.toml`의 `mcp_servers.mca-maya` 설정을 읽습니다.
그 설정의 Python에서 MCP SDK를 로드하고 실제 stdio initialize → tools/list →
tools/call을 검사합니다. 서버의 환경 변수 값은 보고서에 저장하지 않습니다.
MCP SDK 설치나 재설치를 자동으로 수행하지 않습니다.

```powershell
python validation/mca_mcp_doctor.py --timeout 20 --output validation/results/mca_mcp_doctor.json
```

`--config`, `--server`, `--python`으로 설정 파일, 서버 이름, MCP SDK가 설치된
검사 프로세스용 Python을 지정할 수 있습니다. 기본 구성은 Python stdio 서버용입니다.

설치된 py-spy 실행 파일을 `--stack-tool 경로`로 지정하면 현재 Maya PID의
Python 스레드 스택도 수집합니다. 보안 확인창 대기는
`COMMAND_PORT_APPROVAL_PENDING`으로 기록합니다. 이 옵션은 프로세스 읽기
권한이 필요하며, 확인창을 누르거나 보안 설정을 변경하지 않습니다.

검사 범위:

- Maya 프로세스와 해당 PID의 TCP 리스너 목록
- 설정, MCP 초기화, 툴 목록
- 실제 MCP 클라이언트가 사용하는 discovery 파일과 API get_state 응답
- 알려진 읽기 전용 툴들의 실제 호출
- PNG 헤더, 검사 결과 JSON, isError 상태 확인
- 씬 조회로 얻은 노드를 이용한 inspect_maya_node 검사

알 수 없는 툴은 자동 실행하지 않습니다. 씬 노드가 없거나 조회에 실패하면
inspect_maya_node는 BLOCKED로 기록합니다. 노드 이름을 고정하지 않습니다.
각 툴은 별도 검사 프로세스에서 실행하므로 한 툴의 실패 후 다른 툴도 검사합니다.
제한 시간을 초과하면 doctor가 생성한 검사 프로세스 트리만 종료합니다.
타임아웃이 발생해도 Maya 내부에 이미 전달된 읽기 요청의 취소는 보장하지 않습니다.

출력은 `validation/results/mca_mcp_doctor.json`과 같은 이름의 `.md`입니다.
PASS / FAIL / BLOCKED / MISSING / UNTESTED를 구분합니다. 전체 정상은 종료 코드 0,
실패 또는 미검증 항목이 있으면 1입니다. 보고서는 최신 실행으로 덮어씁니다.

기존 Codex 세션 자체의 연결이나 승인 상태를 직접 검사하는 것은 아닙니다.
동일 설정으로 새 MCP 클라이언트를 실행한 결과입니다. 캡처 툴은 임시 파일을
쓸 수 있지만 보고서에는 이미지나 MCA 출력 본문을 저장하지 않습니다.
복구·씬 수정·UI 자동화·raw commandPort 실행은 하지 않습니다.

회귀 검사:

```powershell
python -m unittest discover -s validation -p test_mca_mcp_doctor.py
```
