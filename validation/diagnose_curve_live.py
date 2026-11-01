"""Run in interactive Maya; record and reproduce the visible tool's creation call."""
import json
import sys
import traceback
from pathlib import Path
from maya import cmds
from PySide2.QtWidgets import QApplication, QTreeWidget

result = Path.home() / 'Documents/mca_preferences/MCAEditor/scripts/validation/results/curve_live_creation.json'
data = {'maya_version': cmds.about(version=True), 'batch': cmds.about(batch=True)}
try:
    data['modules'] = {name: getattr(module, '__file__', None) for name, module in list(sys.modules.items())
                       if 'curverecreator' in name.lower()}
    candidates = []
    for widget in QApplication.allWidgets():
        if hasattr(widget, 'createSelectedPreset') and widget.isVisible():
            candidates.append(widget)
    data['visible_tools'] = len(candidates)
    if not candidates:
        raise RuntimeError('No visible tool with the new creation method. Close the tool and reopen it using the Custom shelf button.')
    ui = candidates[-1]
    tree = ui.findChild(QTreeWidget, 'presetsTreeWidget')
    data['preset_count'] = tree.topLevelItemCount()
    item = tree.currentItem()
    if item is None and tree.topLevelItemCount():
        item = tree.topLevelItem(0)
        tree.setCurrentItem(item)
    data['preset'] = item.text(0) if item else None
    before = set(cmds.ls(type='nurbsCurve', long=True) or [])
    ui.createSelectedPreset(item)
    after = set(cmds.ls(type='nurbsCurve', long=True) or [])
    data['created_shapes'] = sorted(after - before)
    data['selection'] = cmds.ls(selection=True, long=True)
    if not data['created_shapes']:
        raise RuntimeError('Creation call returned without adding any curve shapes.')
    cmds.viewFit()
    data['success'] = True
except Exception:
    data['success'] = False
    data['error'] = traceback.format_exc()
finally:
    result.parent.mkdir(parents=True, exist_ok=True)
    result.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(data, ensure_ascii=False, indent=2))
    print('Diagnostic saved:', result)
