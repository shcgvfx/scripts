# 설명: 실행 중인 Maya에 MCA Editor API 서버 시작 명령을 보냅니다.
# 준비: Maya의 127.0.0.1:7002 Python commandPort 및 mca_core 모듈이 필요합니다.
# 사용: Windows Python에서 python reconnect_mca_api.py를 실행합니다. 포트는 직접 열지 않습니다.
# 연결과 수신 제한은 5초입니다. 접속 거부 시 Maya 및 포트 설정을 확인하세요.
# 서버 시작은 지연 실행됩니다. 소켓 응답만으로 성공을 확정하지 말고 Maya 출력도 확인하세요.
# MCP 패키지 설치나 Codex 설정 변경은 하지 않습니다.

import socket

command = (
    'import maya.utils; '
    'maya.utils.executeDeferred("import mca_core.editor_api_server as api_server; '
    'api_server.start_server()")\n'
)
with socket.create_connection(('127.0.0.1', 7002), timeout=5) as connection:
    connection.settimeout(5)
    connection.sendall(command.encode('utf-8'))
    print(repr(connection.recv(4096)))
