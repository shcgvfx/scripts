"""Reproduce UI startup in the running Maya through its existing Python port."""
from pathlib import Path
import socket
import time
import json

result = Path(__file__).resolve().parent / 'results' / 'curve_recreator_startup.json'
result.parent.mkdir(exist_ok=True)
payload = '''import json, traceback, importlib, sys
from maya import cmds
data = {'path': sys.path, 'batch': cmds.about(batch=True)}
try:
    import curveRecreator
    data['before'] = getattr(curveRecreator, '__file__', None)
    importlib.reload(curveRecreator)
    data['module'] = curveRecreator.__file__
    window = curveRecreator.StartUI()
    data['visible'] = window.isVisible() if window else None
except Exception:
    data['error'] = traceback.format_exc()
with open(%r, 'w', encoding='utf-8') as stream:
    json.dump(data, stream, ensure_ascii=False, indent=2)
''' % str(result)
python_command = 'import maya.utils; maya.utils.executeDeferred(' + repr(payload) + ')'
command = 'python(' + json.dumps(python_command) + ');\n'
with socket.create_connection(('127.0.0.1', 7001), timeout=5) as connection:
    connection.settimeout(3)
    connection.sendall(command.encode('utf-8'))
    try:
        print(repr(connection.recv(4096)))
    except socket.timeout:
        pass
for attempt in range(20):
    if result.exists():
        print(result.read_text(encoding='utf-8'))
        break
    time.sleep(.25)
