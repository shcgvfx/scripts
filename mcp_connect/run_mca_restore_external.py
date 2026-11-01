"""Send the prepared recovery script to existing Maya ports; verify on disk."""
import json
from pathlib import Path
import socket
import struct
import time
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port', type=int, choices=[50007, 7001, 7002])
parser.add_argument('--wait', type=float, default=15)
args = parser.parse_args()

root = Path(__file__).resolve().parents[1]
script = root / 'mcp_connect/restore_mca_api_in_maya.py'
result = root / 'validation/results/mca_api_restore.json'
previous = result.stat().st_mtime_ns if result.exists() else None
payload = 'import runpy; runpy.run_path(' + repr(str(script)) + ')'
python_command = 'import maya.utils; maya.utils.executeDeferred(' + repr(payload) + ')'
ports = [args.port] if args.port else [7002, 7001]
for port in ports:
    command = python_command if port == 7002 else 'python(' + json.dumps(python_command) + ');'
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=2) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
            sock.settimeout(min(args.wait, 5))
            sock.sendall((command + '\n').encode('utf-8'))
            print('Port', port, 'response:', repr(sock.recv(4096)))
    except OSError as exc:
        print('Port', port, type(exc).__name__, str(exc))
    deadline = time.monotonic() + args.wait
    while time.monotonic() < deadline:
        if result.exists() and result.stat().st_mtime_ns != previous:
            print('VERIFIED:', result.read_text(encoding='utf-8'))
            raise SystemExit(0)
        time.sleep(.1)
print('FAILED: neither existing command port produced a new recovery result.')
raise SystemExit(1)
