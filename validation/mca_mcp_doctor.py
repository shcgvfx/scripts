"""Compatibility launcher for the maintained MCP repository doctor."""
from pathlib import Path
import os
import sys

_repo = Path(os.environ.get('MCA_MCP_REPO', str(Path.home() / 'Documents/mca-maya-mcp')))
if not (_repo / 'mca_maya_mcp/doctor.py').is_file():
    raise RuntimeError('MCP doctor is not installed at ' + str(_repo) + '; set MCA_MCP_REPO to the checkout.')
sys.path.insert(0, str(_repo))
from mca_maya_mcp.doctor import *

if __name__ == '__main__':
    if not any(a == '--output' or a.startswith('--output=') for a in sys.argv[1:]):
        sys.argv.extend(['--output', str(Path(__file__).resolve().parent / 'results/mca_mcp_doctor.json')])
    raise SystemExit(main())
