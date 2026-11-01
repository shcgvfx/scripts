"""Synchronize this script's editor tab, open its dialog, and inspect UI in live Maya."""
import importlib.util
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("client", str(BASE / "mcp_connect/node_editor_update/mca_maya_mcp/editor_client.py"))
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)
source = BASE / "skeleton/joint_chain_bend_dialog.py"
content = source.read_text(encoding="utf-8")
for method, params in (("open_file", {"filepath": str(source)}), ("set_text", {"text": content}), ("save_file", {})):
    result = client.call(method, params)
    if not result.get("success"):
        raise RuntimeError(result)
assert source.read_text(encoding="utf-8") == client.call("get_text", {}) == content
code = '''
import runpy
import json
import maya.cmds as cmds
before = set(cmds.ls(long=True))
selection = cmds.ls(selection=True, long=True) or []
namespace = runpy.run_path(SOURCE, run_name="__main__")
window = namespace["WINDOW"]
assert cmds.window(window, exists=True)
assert cmds.floatFieldGrp(window + "DefaultAngle", q=True, value1=True) == 3.0
assert cmds.optionMenuGrp(window + "DefaultAxis", q=True, value=True) == "Z (Bend)"
assert before == set(cmds.ls(long=True))
assert selection == (cmds.ls(selection=True, long=True) or [])
_mcp_maya_results = json.dumps({"status": "passed", "title": cmds.window(window, q=True, title=True),
    "checks": ["disk/editor content matches", "dialog opened", "default angle is 3 degrees", "default axis is Z",
               "scene nodes and selection unchanged"]})
'''.replace("SOURCE", repr(str(source)))
if __name__ == "__main__":
    result = client.run_capture_script(code)
    print(result)
    (BASE / "validation/results/joint_chain_bend_live.json").write_text(result, encoding="utf-8")
