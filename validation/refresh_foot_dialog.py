"""Reload a caller-specified local controller and show its current dialog."""
import importlib.util
import json
from pathlib import Path
path = Path(ARGUMENTS[0]).resolve()
spec = importlib.util.spec_from_file_location('mca_refreshed_foot_dialog',str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.show()
_mcp_maya_results = json.dumps({'refreshed':str(path)})
