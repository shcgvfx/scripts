# Run inside Maya 2024's Python Script Editor once.
# Starts the MCA JSON-RPC API and its main-thread dispatcher.
import maya.cmds as cmds
from PySide2.QtCore import QTimer
import mca_core.editor_api_server as mca_api_server

if not cmds.about(batch=True):
    mca_api_server.start_server()
    if '_mca_recovery_dispatch_timer' not in globals():
        _mca_recovery_dispatch_timer = QTimer()
        _mca_recovery_dispatch_timer.setInterval(50)
        _mca_recovery_dispatch_timer.timeout.connect(mca_api_server.drain_queue)
    _mca_recovery_dispatch_timer.start()
    print('MCA API recovery requested; port:', mca_api_server.get_port())
