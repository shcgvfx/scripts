"""Interactive Maya GUI smoke test; run from the Maya Script Editor."""
import json
import os
from pathlib import Path


EXPECTED_TABS = (
    "컨트롤",
    "기존 리그 / DRV·ENV",
    "척추",
    "팔 IK / FK",
    "다리 IK / FK",
    "손 / 얼굴",
    "포즈 복구 / 재빌드",
    "검증",
)


def run():
    """Open the toolkit twice and verify one visible dialog and all tabs.

    This test does not modify the Maya scene. It intentionally leaves the
    verified toolkit dialog open for the artist.
    """
    from PySide6 import QtWidgets
    import maya.cmds as cmds
    import maya.OpenMayaUI as omui
    from shiboken6 import getCppPointer, wrapInstance

    from maya_rig_toolkit.launcher import show

    app = QtWidgets.QApplication.instance()
    if app is None or not isinstance(app, QtWidgets.QApplication):
        raise RuntimeError("Maya GUI QApplication를 찾지 못했습니다. Script Editor에서 실행하세요.")

    nodes_before = set(cmds.ls(long=True) or [])
    selection_before = cmds.ls(selection=True, long=True) or []
    show()
    app.processEvents()
    dialog = show()
    app.processEvents()

    main_window_pointer = omui.MQtUtil.mainWindow()
    if not main_window_pointer:
        raise AssertionError("Maya main window pointer is null in the interactive GUI.")
    maya_main_window = wrapInstance(int(main_window_pointer), QtWidgets.QWidget)

    if not dialog.isVisible():
        raise AssertionError("툴킷 대화상자가 표시되지 않았습니다.")
    if dialog.windowTitle() != "Maya Modular Rigging Toolkit":
        raise AssertionError("예상하지 않은 대화상자 제목: %s" % dialog.windowTitle())
    if int(getCppPointer(dialog.parentWidget())[0]) != int(getCppPointer(maya_main_window)[0]):
        raise AssertionError("The toolkit dialog is not parented to Maya's main window.")

    tabs = dialog.findChild(QtWidgets.QTabWidget)
    if tabs is None:
        raise AssertionError("탭 위젯을 찾지 못했습니다.")
    actual_tabs = tuple(tabs.tabText(index) for index in range(tabs.count()))
    if actual_tabs != EXPECTED_TABS:
        raise AssertionError("탭 구성이 다릅니다: %r" % (actual_tabs,))

    visible_dialogs = [
        widget for widget in app.topLevelWidgets()
        if widget.objectName() == "MayaModularRiggingToolkitDialog" and widget.isVisible()
    ]
    if len(visible_dialogs) != 1:
        raise AssertionError("표시 중인 툴킷 창이 하나가 아닙니다: %d" % len(visible_dialogs))
    if set(cmds.ls(long=True) or []) != nodes_before:
        raise AssertionError("대화상자 실행 중 scene node 목록이 바뀌었습니다.")
    if (cmds.ls(selection=True, long=True) or []) != selection_before:
        raise AssertionError("대화상자 실행 중 Maya selection이 바뀌었습니다.")

    return {
        "status": "PASS",
        "visible_dialog_count": len(visible_dialogs),
        "window_title": dialog.windowTitle(),
        "tabs": list(actual_tabs),
        "maya_main_window_parent": True,
        "scene_modified": False,
        "selection_preserved": True,
    }


def write_report(result, report_path):
    """Write an optional UTF-8 JSON report for an interactive smoke run."""
    path = Path(report_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    result = run()
    report_path = os.environ.get("MRT_GUI_SMOKE_REPORT")
    if report_path:
        write_report(result, report_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
