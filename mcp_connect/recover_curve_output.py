"""Use the existing Maya Python port and verify deferred API recovery on disk."""
import base64
import json
from pathlib import Path
import socket
import struct
import time

root = Path(__file__).resolve().parents[1]
result = root / 'validation/results/curve_output_recovery.json'
result.parent.mkdir(exist_ok=True)
payload = '''import json, traceback
data = {}
try:
    import mca_core.editor_api_server as server
    from PySide2.QtCore import QTimer
    server.start_server()
    if not hasattr(server, '_curve_recovery_timer'):
        server._curve_recovery_timer = QTimer()
        server._curve_recovery_timer.setInterval(50)
        server._curve_recovery_timer.timeout.connect(server.drain_queue)
    server._curve_recovery_timer.start()
    if server.get_port():
        server._write_discovery_file(server.get_port())
    data = {'port': server.get_port(), 'source': server.__file__}
except Exception:
    data['error'] = traceback.format_exc()
with open(%r, 'w', encoding='utf-8') as stream:
    json.dump(data, stream)
''' % str(result)
queued = 'import maya.utils; maya.utils.executeDeferred(' + repr(payload) + ')'
encoded = base64.b64encode(queued.encode('utf-8')).decode('ascii')
wire = ('import base64; exec(compile(base64.b64decode(' + repr(encoded) + '), "<mca_recovery>", "exec"))\n').encode()
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
    connection.settimeout(3)
    connection.connect(('127.0.0.1', 7002))
    connection.sendall(wire)
    time.sleep(.1)
for attempt in range(24):
    if result.exists():
        print(result.read_text(encoding='utf-8'))
        break
    time.sleep(.25)
else:
    raise RuntimeError('Existing Maya port accepted data but the deferred recovery never ran.')
