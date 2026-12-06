# -*- coding: utf-8 -*-
"""Run in Maya Python Script Editor: exec(open(r'C:\path\maya_to_glb.py', encoding='utf-8').read())
Requires Blender installed and Maya FBX plugin. Select mesh/rig roots, or clear selection to export scene.
"""
import os
import glob
import shutil
import tempfile
import subprocess
import maya.cmds as cmds
import maya.mel as mel

# Optional: set the full Blender executable path here.
BLENDER_EXE = ''
EXPORT_ANIMATION = True

BLENDER_SCRIPT = '''
import bpy, sys
fbx, glb, animate = sys.argv[sys.argv.index('--')+1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)
bpy.ops.export_scene.gltf(filepath=glb, export_format='GLB', export_animations=(animate=='1'))
'''

def find_blender():
    candidates = [BLENDER_EXE, shutil.which('blender')]
    for base in (os.environ.get('ProgramFiles', ''), os.environ.get('ProgramW6432', '')):
        if base:
            candidates.extend(sorted(glob.glob(os.path.join(base, 'Blender Foundation', 'Blender*', 'blender.exe')), reverse=True))
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    result = cmds.fileDialog2(fileMode=1, caption='Select blender.exe', fileFilter='Executable (*.exe)')
    return result[0] if result else None

def export_glb():
    blender = find_blender()
    if not blender:
        return
    output = cmds.fileDialog2(fileMode=0, caption='Save GLB', fileFilter='GLB (*.glb)')
    if not output:
        return
    output = os.path.abspath(output[0])
    if not output.lower().endswith('.glb'):
        output += '.glb'
    selection = cmds.ls(selection=True, long=True)
    if not cmds.pluginInfo('fbxmaya', query=True, loaded=True):
        cmds.loadPlugin('fbxmaya')
    try:
        with tempfile.TemporaryDirectory(prefix='maya_glb_') as tmp:
            fbx = os.path.join(tmp, 'scene.fbx').replace('\\', '/')
            script = os.path.join(tmp, 'convert.py')
            mel.eval('FBXResetExport;')
            mel.eval('FBXExportSkins -v true;')
            mel.eval('FBXExportShapes -v true;')
            mel.eval('FBXExportSmoothingGroups -v true;')
            mel.eval('FBXExportEmbeddedTextures -v true;')
            mel.eval('FBXExportInputConnections -v true;')
            mel.eval('FBXExportBakeComplexAnimation -v %s;' % ('true' if EXPORT_ANIMATION else 'false'))
            if EXPORT_ANIMATION:
                mel.eval('FBXExportBakeComplexStart -v %d;' % int(cmds.playbackOptions(q=True, minTime=True)))
                mel.eval('FBXExportBakeComplexEnd -v %d;' % int(cmds.playbackOptions(q=True, maxTime=True)))
                mel.eval('FBXExportBakeComplexStep -v 1;')
            mel.eval('FBXExport -f "%s"%s;' % (fbx, ' -s' if selection else ''))
            with open(script, 'w', encoding='utf-8') as f:
                f.write(BLENDER_SCRIPT)
            result = subprocess.run([blender, '--background', '--python-exit-code', '1', '--python', script, '--', fbx, output, '1' if EXPORT_ANIMATION else '0'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
            print(result.stdout)
            if result.returncode or not os.path.isfile(output):
                raise RuntimeError('Blender GLB export failed. See Script Editor output.')
        print('GLB saved: ' + output)
        cmds.confirmDialog(title='GLB Export', message='Saved:\n' + output, button=['OK'])
    except Exception as exc:
        cmds.warning(str(exc))
        raise

export_glb()
