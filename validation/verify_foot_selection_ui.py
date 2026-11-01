"""Verify fresh UI fields on each requested side and refresh the live window."""
import importlib.util
import json
from pathlib import Path
import maya.cmds as c

path = Path(__file__).resolve().parents[1] / 'controller/align_foot_rig.py'
spec = importlib.util.spec_from_file_location('foot_selection_ui_check',str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
selection = c.ls(sl=True,long=True) or []
modified = c.file(q=True,modified=True)
results = []
try:
    for index in range(0,len(ARGUMENTS),4):
        root,ankle,ball,toe = ARGUMENTS[index:index+4]
        c.select(root,r=True)
        ui = module.show()
        expected = [module.unique(n) for n in (root,ankle,ball,toe)]
        actual = [c.textFieldGrp(f,q=True,text=True) for f in ui['fields']]
        assert actual == expected, (actual,expected)
        results.append({'root':root,'fields':actual,'passed':True})
    c.select(clear=True)
    ui = module.show()
    actual = [c.textFieldGrp(f,q=True,text=True) for f in ui['fields']]
    assert actual == ['','','',''], actual
    results.append({'selection':'empty','fields':actual,'passed':True})
finally:
    c.select(selection,r=True) if selection else c.select(clear=True)
    module.show()
    c.file(modified=modified)
destination = Path(__file__).resolve().parent/'results/foot_selection_ui_verification.json'
destination.write_text(json.dumps(results,indent=2),encoding='utf-8')
_mcp_maya_results = json.dumps(results)
