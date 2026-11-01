"""Check selection input and the option-free builder UI without building."""
import importlib.util
import json
from pathlib import Path
import maya.cmds as c
path = Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec = importlib.util.spec_from_file_location('foot_single_button_check',str(path))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
selection = c.ls(sl=True,long=True) or []
modified = c.file(q=True,modified=True)
checked = []
try:
    for index in range(0,len(ARGUMENTS),2):
        hip,toe = ARGUMENTS[index:index+2]
        c.select(hip,r=True)
        chain = module.selected_foot_chain()
        assert chain==module._chain(hip,toe)
        ui = module.show()
        assert [c.textFieldGrp(f,q=True,text=True) for f in ui['fields']]==chain
        c.select(list(reversed(chain)),r=True)
        assert module.selected_foot_chain()==chain
        ui['load_selection']()
        assert [c.textFieldGrp(f,q=True,text=True) for f in ui['fields']]==chain
        c.select(clear=True)
        ui['load_selection']()
        assert [c.textFieldGrp(f,q=True,text=True) for f in ui['fields']]==['']*5
        ui = module.show()
        assert [c.textFieldGrp(f,q=True,text=True) for f in ui['fields']]==['']*5
        checked.append(hip)
    controls = [n for n in c.lsUI(controls=True,long=True) if n.startswith('mcaBuildReverseFoot|')]
    types = [c.objectTypeUI(n) for n in controls]
    assert types.count('button')==1, types
    assert 'optionMenu' not in types
    assert len(ui['fields'])==5
finally:
    c.select(selection,r=True) if selection else c.select(clear=True)
    module.show()
    c.file(modified=modified)
result = {'passed':True,'one_create_button':True,'five_joint_inputs':True,
          'no_bank_options':True,'hip_and_chain_selection':True,'empty_selection_clears_inputs':True,'sides_checked':checked}
(Path(__file__).resolve().parent/'results/foot_builder_inputs_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
_mcp_maya_results = json.dumps(result)
