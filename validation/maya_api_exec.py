"""Run a Python file inside the Maya that the MCA Editor API is serving.

    python maya_api_exec.py --port 7003 --file <script.py>

Uses the same JSON-RPC listener the MCP tools use, so no port is opened by
hand. The script runs in the live session, so a file that changes the scene
changes it for the user.
"""
import argparse
import json
import socket
from pathlib import Path


def call(port, method, params=None):
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.settimeout(900)
        request = dict(jsonrpc="2.0", id=1, method=method, params=params or {})
        sock.sendall((json.dumps(request) + "\n").encode("utf-8"))
        with sock.makefile("rb") as stream:
            response = json.loads(stream.readline(16 * 1024 * 1024))
    if "error" in response:
        raise RuntimeError(response["error"])
    return response["result"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--file", required=True)
    args = parser.parse_args()
    state = call(args.port, "get_state")
    if state.get("server", {}).get("api_port") != args.port:
        raise RuntimeError("Listener does not identify as the requested MCA API")
    path = Path(args.file).resolve()
    code = ("exec(compile(open({!r}, encoding='utf-8').read(), {!r}, 'exec'))"
            .format(str(path), str(path)))
    result = call(args.port, "execute_locally", {"code": code})
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("success") or result.get("error"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
