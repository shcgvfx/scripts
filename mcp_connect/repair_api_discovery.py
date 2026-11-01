"""Repair MCA API discovery using a verified JSON-RPC listener, without UI.

Run with external Python: python repair_api_discovery.py --port 7004 --apply
The installed server is backed up before the ownership fix is written.
No scene, selection, or editor buffer is changed.
"""
import argparse
import json
from pathlib import Path
import socket


def call(port, method, params=None):
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.settimeout(15)
        request = dict(jsonrpc="2.0", id=1, method=method, params=params or {})
        sock.sendall((json.dumps(request) + "\n").encode("utf-8"))
        with sock.makefile("rb") as stream:
            response = json.loads(stream.readline(4 * 1024 * 1024))
    if "error" in response:
        raise RuntimeError(response["error"])
    return response["result"]


RUNTIME_FIX = '''import json, os, time
from pathlib import Path
import maya.cmds as cmds
import mca_core.editor_api_server as server

source = Path(server.__file__)
text = source.read_text(encoding="utf-8")
old_remove = ''' + repr('''        if os.path.isfile(_DISCOVERY_FILE):
            os.remove(_DISCOVERY_FILE)''') + '''
new_remove = ''' + repr('''        if os.path.isfile(_DISCOVERY_FILE):
            with open(_DISCOVERY_FILE, "r", encoding="utf-8") as stream:
                owner = json.load(stream)
            if owner.get("pid") != os.getpid():
                return
            os.remove(_DISCOVERY_FILE)''') + '''
old_start = ''' + repr('''        if _running:
            logger.debug("Server already running on port %s", _bound_port)
            return''') + '''
new_start = ''' + repr('''        if _running:
            if _bound_port and not os.path.isfile(_DISCOVERY_FILE):
                _write_discovery_file(_bound_port)
            logger.debug("Server already running on port %s", _bound_port)
            return''') + '''
updated = text
for old, new in ((old_remove, new_remove), (old_start, new_start)):
    if new in updated:
        continue
    if updated.count(old) != 1:
        raise RuntimeError("Unexpected server source; no changes written")
    updated = updated.replace(old, new, 1)
compile(updated, str(source), "exec")
if updated != text:
    backup = source.with_name(source.name + ".backup-" + time.strftime("%Y%m%d-%H%M%S"))
    if backup.exists():
        raise RuntimeError("Backup already exists")
    backup.write_bytes(source.read_bytes())
    source.write_text(updated, encoding="utf-8")
    print("Backup:", str(backup))

# Replace just the shutdown helper in this live module; do not reload its
# asyncio state or disturb existing requests and Qt dispatch timers.
namespace = {}
start = updated.index("def _remove_discovery_file():")
end = updated.index("\\ndef ", start + 1)
exec(compile(updated[start:end], str(source), "exec"), server.__dict__, namespace)
server._remove_discovery_file = namespace["_remove_discovery_file"]
if not server.is_running() or not server.get_port():
    raise RuntimeError("Server is not listening")
server._write_discovery_file(server.get_port())
print(json.dumps({"pid": os.getpid(), "port": server.get_port(),
                  "scene": cmds.file(query=True, sceneName=True),
                  "discovery": server._DISCOVERY_FILE}))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    state = call(args.port, "get_state")
    if state.get("server", {}).get("api_port") != args.port:
        raise RuntimeError("Listener does not identify as the requested MCA API")
    print("Verified MCA API:", args.port, state.get("dcc"))
    if not args.apply:
        return
    result = call(args.port, "execute_locally", {"code": RUNTIME_FIX})
    print(json.dumps(result, ensure_ascii=True, indent=2))
    if not result.get("success") or result.get("error"):
        raise RuntimeError("Repair failed")
    discovery = Path.home() / "Documents/mca_preferences/MCAEditor/api_port.json"
    data = json.loads(discovery.read_text(encoding="utf-8"))
    if data["port"] != args.port:
        raise RuntimeError("Discovery verification failed")
    print("PASS: discovery restored and live API responds", call(args.port, "get_state")["server"])


if __name__ == "__main__":
    main()
