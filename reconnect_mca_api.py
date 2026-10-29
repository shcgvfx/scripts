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
