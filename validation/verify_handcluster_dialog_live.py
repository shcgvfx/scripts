"""Reopen the hand dialog in running Maya and verify both root source controls."""
import importlib.util
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
client_path = BASE / "mcp_connect/node_editor_update/mca_maya_mcp/editor_client.py"
spec = importlib.util.spec_from_file_location("editor_client", str(client_path))
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)
code = '''
import runpy
import json
import maya.cmds as cmds
namespace = runpy.run_path(SOURCE, run_name="__main__")
window = namespace["WINDOW"]
for finger in namespace["FINGERS"]:
    control = window + finger.capitalize() + "BendAngle"
    assert cmds.floatFieldGrp(control, q=True, value1=True) == 5.0
mode = window + "RootMode"
cluster = window + "CenterCluster"
joint = window + "ExistingRoot"
assert cmds.radioButtonGrp(mode, q=True, labelArray2=True) == ["Center Root Cluster", "Existing Hand Root JNT"]
assert cmds.textFieldButtonGrp(cluster, q=True, enable=True)
assert not cmds.textFieldButtonGrp(joint, q=True, enable=True)
cmds.radioButtonGrp(mode, e=True, select=2)
namespace["sync_root_source"]()
assert not cmds.textFieldButtonGrp(cluster, q=True, enable=True)
assert cmds.textFieldButtonGrp(joint, q=True, enable=True)
cmds.radioButtonGrp(mode, e=True, select=1)
namespace["sync_root_source"]()
_mcp_maya_results = json.dumps({"status": "passed", "title": cmds.window(window, q=True, title=True),
    "checks": ["dialog opened in live Maya", "both root choices exist", "root field enable state follows choice",
               "five independent bend angle fields default to 5 degrees"]})
'''.replace("SOURCE", repr(str(BASE / "skeleton/handcluster_dialog.py")))
if __name__ == "__main__":
    result = client.run_capture_script(code)
    print(result)
    (BASE / "validation/results/handcluster_dialog_live.json").write_text(result, encoding="utf-8")
