"""Run a specified Maya-side file using the existing MCA execution API."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / 'Documents/mca-maya-mcp'))
from mca_maya_mcp.editor_client import run_capture_script

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('script')
    parser.add_argument('arguments', nargs='*')
    args = parser.parse_args()
    script = Path(args.script).resolve()
    code = "__file__ = %r\nARGUMENTS = %r\n" % (str(script), args.arguments)
    code += script.read_text(encoding='utf-8')
    print(run_capture_script(code))
