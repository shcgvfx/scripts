"""Execute every installed preset in separate disposable Maya standalone scenes."""
from pathlib import Path
import runpy
import maya.standalone
maya.standalone.initialize(name='python')
from maya import cmds

presets = Path.home() / 'Documents/maya/scripts/curveRecreator/Curves'
for preset in sorted(presets.glob('*.py')):
    cmds.file(new=True, force=True)
    runpy.run_path(str(preset))
    selected = cmds.ls(selection=True) or []
    assert selected, preset.name
    shapes = cmds.listRelatives(selected, allDescendents=True, type='nurbsCurve') or []
    assert shapes, preset.name
    print('PASS', preset.stem, len(shapes), 'curve shapes')
maya.standalone.uninitialize()
