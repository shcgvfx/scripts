"""Run a Python file inside Maya with module-level variables injected.

    python validation/run_script_in_maya.py --port 7003 --file <script.py> \
        --set SCRIPTS_ROOT=C:/path/to/scripts

Uses the same JSON-RPC listener as validation/maya_api_exec.py. Injected names
are assigned before the file runs, because the executed code has no __file__
and cannot see the caller's environment.
"""
import argparse
import json
from pathlib import Path

import maya_api_exec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--file', required=True)
    parser.add_argument('--set', action='append', default=[],
                        help='name=value assigned before the file runs')
    args = parser.parse_args()
    state = maya_api_exec.call(args.port, 'get_state')
    if state.get('server', {}).get('api_port') != args.port:
        raise RuntimeError('Listener does not identify as the requested MCA API')
    path = Path(args.file).resolve()
    assignments = []
    for item in args.set:
        name, _, value = item.partition('=')
        if not name or not _:
            raise SystemExit('Invalid --set entry: ' + item)
        assignments.append('{} = {!r}'.format(name, value))
    exec_line = ('exec(compile(open({path!r}, encoding="utf-8").read(), '
                 '{path!r}, "exec"))').format(path=str(path))
    code = '\n'.join(assignments + [exec_line])
    result = maya_api_exec.call(args.port, 'execute_locally', {'code': code})
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get('success') or result.get('error'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
