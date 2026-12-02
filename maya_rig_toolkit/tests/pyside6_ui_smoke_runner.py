"""Run launcher widget checks with Maya 2027's real PySide6, without a scene.

This is a GUI-host stub test, not a substitute for the interactive Maya test.
It must run with mayapy and the Qt offscreen platform.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import sys
import types


def run():
    package_root = Path(__file__).resolve().parents[2]
    if str(package_root) not in sys.path:
        sys.path.insert(0, str(package_root))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtWidgets
    from shiboken6 import getCppPointer

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    maya_main_window_stub = QtWidgets.QWidget()
    maya_main_window_stub.setObjectName("MayaMainWindowStub")
    maya_main_window_stub.show()

    maya_package = types.ModuleType("maya")
    maya_package.__path__ = []
    cmds_stub = types.ModuleType("maya.cmds")
    cmds_stub.about = lambda **kwargs: "2027"
    selected_nodes = []
    def stub_ls(item=None, **kwargs):
        if kwargs.get("selection"):
            return list(selected_nodes)
        if kwargs.get("uuid"):
            return []
        return [item] if item else []
    cmds_stub.ls = stub_ls
    cmds_stub.nodeType = lambda node: "transform"
    cmds_stub.objectType = lambda node, **kwargs: bool(kwargs.get("isAType") == "dagNode")
    cmds_stub.listRelatives = lambda *args, **kwargs: []
    omui_stub = types.ModuleType("maya.OpenMayaUI")

    class MQtUtil:
        @staticmethod
        def mainWindow():
            return getCppPointer(maya_main_window_stub)[0]

    omui_stub.MQtUtil = MQtUtil
    maya_package.cmds = cmds_stub
    maya_package.OpenMayaUI = omui_stub
    sys.modules["maya"] = maya_package
    sys.modules["maya.cmds"] = cmds_stub
    sys.modules["maya.OpenMayaUI"] = omui_stub

    settings = QtCore.QSettings("MayaRigToolkit", "ModularBipedToolkit")
    old_package_path = settings.value("sceneSnapshotPackagePath", None)
    settings.setValue("sceneSnapshotPackagePath", "ui_snapshot_preview_fixture.mrtpkg")

    from maya_rig_toolkit.launcher import show
    from maya_rig_toolkit.tests.maya_gui_smoke_test import EXPECTED_TABS

    first = show()
    app.processEvents()
    second = show(reload_modules=True)
    app.processEvents()

    tabs = second.findChild(QtWidgets.QTabWidget)
    actual_tabs = tuple(tabs.tabText(index) for index in range(tabs.count())) if tabs else ()
    controls_page = tabs.widget(0) if tabs and tabs.count() else None
    controls_buttons = [button.text() for button in (
        controls_page.findChildren(QtWidgets.QPushButton) if controls_page else [])]
    cog_controls_present = (
        "선택 Pelvis 컨트롤에 COG 연결 미리보기" in controls_buttons
        and "선택 Pelvis 컨트롤에 COG 연결" in controls_buttons
    )
    skeleton_page = tabs.widget(1) if tabs and tabs.count() > 1 else None
    hand_face_index = next((index for index in range(tabs.count())
                            if tabs.tabText(index) == "손 / 얼굴"), -1) if tabs else -1
    hand_face_page = tabs.widget(hand_face_index) if tabs and hand_face_index >= 0 else None
    recovery_index = next((index for index in range(tabs.count())
                           if tabs.tabText(index) == "포즈 복구 / 재빌드"), -1) if tabs else -1
    recovery_page = tabs.widget(recovery_index) if tabs and recovery_index >= 0 else None
    chain_selector_buttons = [
        button for button in (skeleton_page.findChildren(QtWidgets.QPushButton)
                              if skeleton_page else [])
        if button.text() in ('현재 선택 지정', '원본 저장', '대상 저장')
    ]
    chain_selector_labels = [
        label.text() for label in (skeleton_page.findChildren(QtWidgets.QLabel)
                                   if skeleton_page else [])
        if label.text().endswith(": 미지정")
    ]
    hand_face_selector_buttons = [button for button in (
        hand_face_page.findChildren(QtWidgets.QPushButton) if hand_face_page else [])
        if button.text() == "현재 선택 지정"]
    hand_face_selector_labels = [label.text() for label in (
        hand_face_page.findChildren(QtWidgets.QLabel) if hand_face_page else [])]
    hand_hierarchy_capture_present = any(button.text() == "선택 손목에서 다섯 손가락 자동 지정"
                                         for button in (hand_face_page.findChildren(QtWidgets.QPushButton)
                                                        if hand_face_page else []))
    hand_face_inputs_present = (
        len(hand_face_selector_buttons) == 23
        and any(label.startswith("손목 결과 joint:") for label in hand_face_selector_labels)
        and any(label.startswith("Thumb finger 시작 joint / guide 체인:")
                for label in hand_face_selector_labels)
        and any(label.startswith("목 guide 체인:") for label in hand_face_selector_labels)
        and any(label.startswith("Upper eyelid 가이드") for label in hand_face_selector_labels)
        and hand_hierarchy_capture_present
    )
    visible = [
        widget for widget in app.topLevelWidgets()
        if widget.objectName() == "MayaModularRiggingToolkitDialog" and widget.isVisible()
    ]
    parented_to_stub = bool(
        second.parentWidget()
        and getCppPointer(second.parentWidget())[0] == getCppPointer(maya_main_window_stub)[0]
    )
    recovery_buttons = [button.text() for button in (
        recovery_page.findChildren(QtWidgets.QPushButton) if recovery_page else [])]
    recovery_labels = [label.text() for label in (
        recovery_page.findChildren(QtWidgets.QLabel) if recovery_page else [])]
    recovery_flow_present = (
        "패키지 열기" in recovery_buttons
        and "선택 항목 분류형 snapshot 저장" in recovery_buttons
        and "분류형 snapshot 비교" in recovery_buttons
        and "현재 선택 계층을 복구 지점으로 저장" in recovery_buttons
        and "기억된 스냅샷 전체 비교" in recovery_buttons
        and "기억된 스냅샷 전체 복구" in recovery_buttons
        and "\ud604\uc7ac \uc120\ud0dd \ubc94\uc704 \uc548\uc804 \ubcf5\uc6d0" in recovery_buttons
        and any(label.startswith("Joint 복구 스냅샷:") for label in recovery_labels)
        and any(label.startswith("분류형 snapshot 패키지:") for label in recovery_labels)
    )

    import maya_rig_toolkit.ui.main_dialog as dialog_module
    dialog_module.analyze_existing_rig = lambda _cmds: {
        "joint_count": 0, "env_joint_count": 0,
        "skin_clusters": [], "ik_handles": [],
        "constraints": {"pointConstraint": [], "parentConstraint": []},
        "root_paths_by_content": {
            "geometry": ["|working"], "skeleton": [], "controls": [], "other": [],
        },
        "rig_root_candidates": [],
        "joint_input_status": {
            "status": "missing", "rigRootCandidates": [],
            "message": "joint를 준비한 뒤 선택하세요. 자동 생성하지 않습니다.",
        },
    }
    readiness_dialog = {"title": "", "text": ""}
    def capture_readiness_dialog(_parent, title, message, *_args):
        readiness_dialog.update({"title": title, "text": message})
        return QtWidgets.QMessageBox.StandardButton.Ok
    QtWidgets.QMessageBox.information = staticmethod(capture_readiness_dialog)
    action_error_dialogs = []
    QtWidgets.QMessageBox.critical = staticmethod(
        lambda _parent, title, message: action_error_dialogs.append((title, message)))
    analyze_button = next((button for button in (
        skeleton_page.findChildren(QtWidgets.QPushButton) if skeleton_page else [])
        if button.text() == "기존 Rig 구조 분석"), None)
    if analyze_button:
        analyze_button.click()
        app.processEvents()
    readiness_summary_dialog_present = bool(
        analyze_button and readiness_dialog.get("title") == "현재 씬 분석"
        and "현재 씬 준비 상태: Joint 없음" in readiness_dialog.get("text", "")
        and "RIG root: 찾지 못함" in readiness_dialog.get("text", "")
        and "읽기 전용" in readiness_dialog.get("text", "")
    )
    preview_fixture = {
        "canApply": True,
        "plan": [{"node": "|rig|M_hand_CTL", "attribute": "curl", "value": 0.5}],
        "skipped": [{"node": "|rig|M_hand_CTL", "attribute": "spread",
                     "reason": "속성에 애니메이션 키가 있습니다."}],
        "issues": [],
    }
    package_fixture = {"categories": {
        "joints": [], "controllers": [{"name": "|rig|M_hand_CTL", "uuid": None,
                                         "connectionSignature": []}],
        "constraints": [], "skinClusters": [], "dgNodes": [], "dagNodes": [],
        "connections": [],
    }}
    dialog_module.load_scene_package = lambda _path: dict(package_fixture)
    dialog_module.preview_scene_package_apply = lambda _cmds, _snapshot, _categories: dict(preview_fixture)
    dialog_module.preview_scene_package_safe_categories = lambda _cmds, _snapshot, _categories: {
        "applyCategories": ["controllers"], "blockedCategories": ["joints"],
        "unchangedCategories": [],
        "perCategory": {
            "controllers": {"plan": [{"node": "|rig|M_hand_CTL", "attribute": "curl"}], "skipped": []},
            "joints": {"issues": [{"node": "|rig|M_wrist_ENV", "reason": "ENV joint protected"}]},
        },
        "preview": {"plan": [{"node": "|rig|M_hand_CTL", "attribute": "curl"}], "issues": []},
        "canApply": True, "sceneChanged": False,
    }
    scene_apply_calls = []
    def record_scene_apply(_cmds, _snapshot, categories):
        scene_apply_calls.append(list(categories))
        return {"applied": ["|rig|M_hand_CTL.curl"], "sceneChanged": True}

    dialog_module.apply_scene_package = record_scene_apply
    preview_dialog_result = {"seen": False, "text": "", "informative": "", "details": ""}

    def dismiss_preview_dialog(button_kind):
        boxes = [widget for widget in app.topLevelWidgets()
                 if isinstance(widget, QtWidgets.QMessageBox)]
        if not boxes:
            QtCore.QTimer.singleShot(10, lambda: dismiss_preview_dialog(button_kind))
            return
        message_box = boxes[-1]
        preview_dialog_result["seen"] = True
        preview_dialog_result["text"] = message_box.text()
        preview_dialog_result["informative"] = message_box.informativeText()
        preview_dialog_result["details"] = message_box.detailedText()
        button = message_box.button(button_kind)
        if button:
            button.click()

    category_picker_result = {"seen": False, "checked": []}

    def choose_dag_only_category():
        pickers = [widget for widget in app.topLevelWidgets()
                   if isinstance(widget, QtWidgets.QDialog)
                   and widget.windowTitle() == "Snapshot 저장 분류 선택"]
        if not pickers:
            QtCore.QTimer.singleShot(10, choose_dag_only_category)
            return
        picker = pickers[-1]
        category_picker_result["seen"] = True
        checks = picker.findChildren(QtWidgets.QCheckBox)
        for check in checks:
            if check.text() != "기타 DAG 노드":
                check.setChecked(False)
        category_picker_result["checked"] = [check.text() for check in checks if check.isChecked()]
        accept = next((button for button in picker.findChildren(QtWidgets.QPushButton)
                       if button.text() == "선택 저장"), None)
        if accept:
            accept.click()

    capture_root = "|CHARACTER_RIG_GRP|CONTROLS_GRP|L_ball_IK_ctl_placement"
    capture_fixture = {
        "roots": [capture_root],
        "categories": {
            "joints": [], "controllers": [], "constraints": [], "skinClusters": [],
            "dgNodes": [], "dagNodes": [{"name": capture_root},
                                         {"name": capture_root + "|L_ball_IK_ctl_offset"}],
        },
    }
    dialog_module.capture_scene_selection = lambda _cmds, _selection: dict(capture_fixture)
    scene_save_calls = []
    dialog_module.save_scene_package = lambda *_args, **_kwargs: scene_save_calls.append(True)
    capture_button = next((button for button in (
        recovery_page.findChildren(QtWidgets.QPushButton) if recovery_page else [])
        if button.text() == "선택 항목 분류형 snapshot 저장"), None)
    if capture_button:
        preview_dialog_result["seen"] = False
        QtCore.QTimer.singleShot(0, choose_dag_only_category)
        QtCore.QTimer.singleShot(0, lambda: dismiss_preview_dialog(QtWidgets.QMessageBox.StandardButton.No))
        capture_button.click()
    snapshot_capture_scope_preview = bool(
        capture_button and preview_dialog_result["seen"]
        and capture_root in preview_dialog_result["details"]
        and "기타 DAG 노드: 2개" in preview_dialog_result["details"]
        and "조인트: 0개" in preview_dialog_result["details"]
        and "선택 카테고리 1개" in preview_dialog_result["informative"]
        and category_picker_result["seen"]
        and category_picker_result["checked"] == ["기타 DAG 노드"]
        and not scene_save_calls
    )

    advanced_group = (recovery_page.findChild(
        QtWidgets.QGroupBox, "RigToolkitAdvancedRestoreGroup") if recovery_page else None)
    advanced_details = (advanced_group.findChild(QtWidgets.QWidget,
                         "RigToolkitAdvancedRestoreDetails") if advanced_group else None)
    advanced_toggle = (advanced_group.findChild(QtWidgets.QToolButton)
                       if advanced_group else None)
    advanced_group_starts_collapsed = bool(advanced_toggle and not advanced_toggle.isChecked())
    if advanced_toggle:
        advanced_toggle.click()
        app.processEvents()
    controller_restore = next((button for button in (
        recovery_page.findChildren(QtWidgets.QPushButton) if recovery_page else [])
        if button.text() == "Controller 카테고리 복원"), None)
    if controller_restore:
        selected_nodes.clear()
        controller_restore.click()
    snapshot_empty_selection_blocked = bool(
        controller_restore and action_error_dialogs
        and "Outliner" in action_error_dialogs[-1][1]
        and not scene_apply_calls
    )
    selected_nodes[:] = ["|rig|M_hand_CTL"]
    if controller_restore:
        QtCore.QTimer.singleShot(0, lambda: dismiss_preview_dialog(QtWidgets.QMessageBox.StandardButton.No))
        controller_restore.click()
    snapshot_preview_dialog_present = bool(
        controller_restore and preview_dialog_result["seen"]
        and "M_hand_CTL.curl" in preview_dialog_result["details"]
        and "M_hand_CTL.spread" in preview_dialog_result["details"]
        and "애니메이션 키" in preview_dialog_result["details"]
        and not scene_apply_calls
    )
    snapshot_preview_cancelled_without_apply = not scene_apply_calls
    preview_dialog_result["seen"] = False
    if controller_restore:
        QtCore.QTimer.singleShot(0, lambda: dismiss_preview_dialog(QtWidgets.QMessageBox.StandardButton.Yes))
        controller_restore.click()
    snapshot_preview_accept_calls_apply = bool(
        controller_restore and preview_dialog_result["seen"]
        and scene_apply_calls == [["controllers"]]
    )
    safe_restore = next((button for button in (
        recovery_page.findChildren(QtWidgets.QPushButton) if recovery_page else [])
        if button.text() == "\ud604\uc7ac \uc120\ud0dd \ubc94\uc704 \uc548\uc804 \ubcf5\uc6d0"), None)
    scene_apply_calls[:] = []
    selected_nodes[:] = ["|rig|M_hand_CTL"]
    if safe_restore:
        preview_dialog_result["seen"] = False
        QtCore.QTimer.singleShot(0, lambda: dismiss_preview_dialog(QtWidgets.QMessageBox.StandardButton.No))
        safe_restore.click()
    safe_restore_cancelled = bool(
        safe_restore and preview_dialog_result["seen"]
        and "M_wrist_ENV" in preview_dialog_result["details"]
        and not scene_apply_calls
    )
    if safe_restore:
        preview_dialog_result["seen"] = False
        QtCore.QTimer.singleShot(0, lambda: dismiss_preview_dialog(QtWidgets.QMessageBox.StandardButton.Yes))
        safe_restore.click()
    safe_restore_confirmed = bool(
        safe_restore and preview_dialog_result["seen"]
        and scene_apply_calls == [["controllers"]]
    )
    import maya_rig_toolkit.ui.main_dialog as dialog_module
    source_path = "|CHARACTER_RIG_GRP|CONTROLS_GRP|M_testModule_GRP"
    destination_path = "|CHARACTER_RIG_GRP|SKELETON_GRP"
    migration_fixture = {
        "destination": destination_path,
        "selectedSourceCount": 1,
        "effectiveRootCount": 1,
        "automaticallyApplicable": False,
        "sceneChanged": False,
        "operations": [{
            "source": source_path, "destination": destination_path,
            "riskLevel": "review", "dagNodeCount": 4, "jointCount": 2,
            "keyedPlugs": [source_path + "|M_joint_JNT.rotateY"],
            "connections": [["M_joint_JNT.rotateX", "M_constraint.target[0].targetRotateX"]],
            "constraintNodes": ["M_module_parentConstraint"],
            "skinInfluences": [], "referencedNodes": [],
            "sourceAncestorContext": [], "destinationContext": [],
            "worldMatrixBefore": [1.0] * 16,
            "worldMatrixExpectedAfterParentAbsolute": [1.0] * 16,
        }],
    }
    migration_calls = []
    dialog_module.preview_dag_reparent = lambda _cmds, sources, destination: (
        migration_calls.append((list(sources), destination)) or dict(migration_fixture))
    skeleton_buttons = skeleton_page.findChildren(QtWidgets.QPushButton) if skeleton_page else []
    capture_source_button = next((button for button in skeleton_buttons if button.text() == '원본 저장'), None)
    capture_destination_button = next((button for button in skeleton_buttons if button.text() == '대상 저장'), None)
    migration_preview_button = next((button for button in skeleton_buttons if button.text() == '선택 DAG 이동 영향 미리보기'), None)
    if capture_source_button and capture_destination_button and migration_preview_button:
        selected_nodes[:] = [source_path]
        capture_source_button.click()
        selected_nodes[:] = [destination_path]
        capture_destination_button.click()
        preview_dialog_result["seen"] = False
        QtCore.QTimer.singleShot(0, lambda: dismiss_preview_dialog(
            QtWidgets.QMessageBox.StandardButton.Ok))
        migration_preview_button.click()
    structure_migration_preview_present = bool(
        migration_preview_button and preview_dialog_result["seen"]
        and source_path in preview_dialog_result["details"]
        and destination_path in preview_dialog_result["details"]
        and "M_module_parentConstraint" in preview_dialog_result["details"]
        and migration_calls == [([source_path], destination_path)]
    )

    result = {
        "status": "PASS" if (
            first is not second and second.isVisible()
            and second.windowTitle() == "Maya Modular Rigging Toolkit"
            and actual_tabs == EXPECTED_TABS and len(visible) == 1 and parented_to_stub
            and len(chain_selector_buttons) == 7
            and hand_face_inputs_present
            and recovery_flow_present
            and cog_controls_present
            and advanced_group_starts_collapsed
            and structure_migration_preview_present
            and readiness_summary_dialog_present
            and snapshot_capture_scope_preview
            and snapshot_empty_selection_blocked
            and snapshot_preview_dialog_present
            and snapshot_preview_accept_calls_apply
            and safe_restore_cancelled and safe_restore_confirmed
            and set(chain_selector_labels) == {
                "Driver 계층: 미지정", "ENV 계층: 미지정",
                "컨트롤 출력 그룹: 미지정", "계산 체인 출력 그룹: 미지정",
                "시스템 출력 그룹: 미지정",
                '이동 원본: 미지정', '이동 대상 그룹: 미지정',
            }
        ) else "FAIL",
        "qt_version": __import__("PySide6").QtCore.qVersion(),
        "window_title": second.windowTitle(),
        "visible_dialog_count": len(visible),
        "tabs": list(actual_tabs),
        "scene_api": "stubbed; no Maya scene initialized",
        "maya_main_window_parent": "PASS with QWidget stub; actual Maya MQtUtil remains NOT TESTED",
        "parent_widget_stub_tested": parented_to_stub,
        "selection_button_count": len(chain_selector_buttons),
        "hand_face_selection_inputs_present": hand_face_inputs_present,
        "cog_attachment_controls_present": cog_controls_present,
        "hand_face_selection_button_count": len(hand_face_selector_buttons),
        "hand_hierarchy_capture_present": hand_hierarchy_capture_present,
        "snapshot_recovery_flow_present": recovery_flow_present,
        "advanced_restore_group_found": bool(advanced_group),
        "advanced_restore_details_found": bool(advanced_details),
        "advanced_restore_group_starts_collapsed": advanced_group_starts_collapsed,
        "structure_migration_preview_present": structure_migration_preview_present,
        "readiness_summary_dialog_present": readiness_summary_dialog_present,
        "readiness_summary_dialog": readiness_dialog,
        "snapshot_capture_scope_preview": snapshot_capture_scope_preview,
        "snapshot_restore_without_selection_blocked": snapshot_empty_selection_blocked,
        "snapshot_category_picker_seen": category_picker_result["seen"],
        "snapshot_category_picker_checked": category_picker_result["checked"],
        "snapshot_capture_cancelled_without_package_save": not scene_save_calls,
        "snapshot_restore_preview_dialog": snapshot_preview_dialog_present,
        "snapshot_restore_preview_cancelled_without_scene_apply": snapshot_preview_cancelled_without_apply,
        "snapshot_restore_preview_confirmed_apply_route": snapshot_preview_accept_calls_apply,
        "safe_category_restore_cancelled_without_apply": safe_restore_cancelled,
        "safe_category_restore_confirmed_apply_route": safe_restore_confirmed,
        "snapshot_recovery_buttons": recovery_buttons,
        "initial_selection_labels": chain_selector_labels,
        "scene_modified": False,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    second.close()
    maya_main_window_stub.close()
    if old_package_path is None:
        settings.remove("sceneSnapshotPackagePath")
    else:
        settings.setValue("sceneSnapshotPackagePath", old_package_path)
    app.processEvents()
    return result


if __name__ == "__main__":
    outcome = run()
    report_path = os.environ.get("MRT_UI_SMOKE_REPORT")
    if report_path:
        report_file = Path(report_path)
        report_file.parent.mkdir(parents=True, exist_ok=True)
        report_file.write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    if outcome["status"] != "PASS":
        raise SystemExit(1)
