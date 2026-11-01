"""Recover MCA API through Maya's MEL port; record deferred diagnostics."""
import json
import pathlib
import socket
import time

root = pathlib.Path(__file__).resolve().parent
result = root / 'mca_reconnect_result.json'
payload = '''import json, traceback
try:
    import mca_core.editor_api_server as server
    server.start_server()
    data = {'module': server.__file__, 'running': server._running, 'port': server._bound_port}
except Exception:
    data = {'error': traceback.format_exc()}
with open(%r, 'w') as stream:
    json.dump(data, stream)
''' % str(result)
python_command = 'import maya.utils; maya.utils.executeDeferred(' + repr(payload) + ')'
mel_command = 'python(' + json.dumps(python_command) + ');\n'
with socket.create_connection(('127.0.0.1', 7001), timeout=5) as connection:
    connection.settimeout(2)
    connection.sendall(mel_command.encode('ascii'))
    try:
        print('Socket response:', repr(connection.recv(4096)))
    except OSError as exc:
        print('Socket response unavailable:', exc)
for _ in range(20):
    if result.exists():
        print(result.read_text())
        break
    time.sleep(0.25)
else:
    print('Deferred diagnostic did not run within 5 seconds.')
