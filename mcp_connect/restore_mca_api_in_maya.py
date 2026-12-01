"""Run in Maya 2024 or 2027 Python to restore MCA's existing localhost API.

Does not change the scene, selection, editor tabs, or installed files.
"""
import json
import os
from pathlib import Path

import maya.cmds as cmds
try:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
except ImportError:
    from PySide2.QtCore import QTimer
    from PySide2.QtWidgets import QApplication
import mca_core.editor_api_server as server


def restore():
    if cmds.about(batch=True):
        raise RuntimeError('Run this script in the interactive Maya session.')
    version = str(cmds.about(version=True)).split('.')[0]
    if version != '2027':
        raise RuntimeError('Recovery targets Maya 2027; current version: ' + version)
    from mca_core.editor_api import get_api
    if get_api() is None:
        from mca_maya.maya_window import show_mca_editor
        show_mca_editor()
    if get_api() is None:
        raise RuntimeError('MCA Editor did not register its API; inspect Maya output.')
    server.start_server()
    timer = getattr(server, '_mca_restore_timer', None)
    if timer is None:
        timer = QTimer(QApplication.instance())
        timer.setInterval(50)
        timer.timeout.connect(server.drain_queue)
        server._mca_restore_timer = timer
    timer.start()

    def verify():
        port = server.get_port()
        if not server.is_running() or not port:
            cmds.warning('MCA API did not start; inspect Maya Python output.')
            return
        server._write_discovery_file(port)
        result = {'pid': os.getpid(), 'port': port,
                  'discovery': server._DISCOVERY_FILE,
                  'dispatcher_active': timer.isActive()}
        target = Path(__file__).resolve().parents[1] / 'validation/results/mca_api_restore.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2), encoding='utf-8')
        print('MCA API restored: ' + json.dumps(result))

    QTimer.singleShot(1000, verify)


restore()
