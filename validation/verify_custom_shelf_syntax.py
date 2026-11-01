"""Parse the saved Custom shelf in standalone Maya without running its buttons."""
from pathlib import Path
import maya.standalone

maya.standalone.initialize(name='python')
try:
    from maya import mel
    path = Path.home() / 'Documents/maya/2024/prefs/shelves/shelf_Custom.mel'
    mel.eval('source "' + path.as_posix() + '";')
    assert mel.eval('exists shelf_Custom'), 'Shelf procedure was not registered'
    backups = sorted(path.parent.glob(path.name + '.backup-*'), key=lambda p: p.stat().st_mtime)
    if backups:
        original = backups[-1].read_bytes().splitlines(keepends=True)
        repaired = path.read_bytes().splitlines(keepends=True)
        assert original[1:] == repaired[1:], 'Shelf body changed'
    print('PASS: Maya 2024 MEL parsing; shelf_Custom registered; shelf body preserved.')
finally:
    maya.standalone.uninitialize()
