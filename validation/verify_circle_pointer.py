"""Validate the real preset geometry in an isolated Maya standalone scene."""
from pathlib import Path
import runpy
import maya.standalone
maya.standalone.initialize(name='python')
from maya import cmds

preset = Path(__file__).resolve().parents[1] / 'controller/curveRecreator_py3/CirclePointer.py'
created = runpy.run_path(str(preset))['controller']
shapes = cmds.listRelatives(created, shapes=True, fullPath=True) or []
assert len(shapes) == 2
assert all(cmds.nodeType(shape) == 'nurbsCurve' for shape in shapes)
assert cmds.ls(selection=True) == [created]
bounds = cmds.exactWorldBoundingBox(created)
assert abs(bounds[4]) < 1e-6 and abs(bounds[1]) < 1e-6
assert bounds[5] >= 1.65 - 1e-6
assert len(cmds.ls(type='transform')) == 5  # Four default cameras plus controller.
print('PASS: one controller, two curve shapes, XZ plane, +Z arrow, no leftover transform')
maya.standalone.uninitialize()
