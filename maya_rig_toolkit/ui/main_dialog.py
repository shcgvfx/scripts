"""Maya 2027 selection-driven Korean toolkit dialog."""
import json
import os
import sys
from datetime import datetime

from maya_rig_toolkit.core.joint_chain import base_joint_name, selected_joint_chain, selected_joint_hierarchy
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.modules.arm_builder import build_arm, preflight_arm
from maya_rig_toolkit.modules.control_builder import build_from_selection
from maya_rig_toolkit.modules.cog_builder import build_cog_attachment, preflight_cog_attachment
from maya_rig_toolkit.modules.env_bridge import build_env_bridge, preflight_env_bridge
from maya_rig_toolkit.modules.hierarchy_builder import build_hierarchy, preview_hierarchy
from maya_rig_toolkit.modules.hand_builder import build_hand, discover_finger_chains, preflight_hand
from maya_rig_toolkit.modules.face_builder import build_face, preflight_face, FACE_FEATURES
from maya_rig_toolkit.modules.ik_fk_match import match_fk_to_ik, match_ik_to_fk
from maya_rig_toolkit.modules.leg_builder import build_leg, preflight_leg
from maya_rig_toolkit.modules.module_rebuild import preview_rebuild, rebuild_module
from maya_rig_toolkit.modules.rest_manager import (
    apply_snapshot, capture_snapshot, compare_snapshot, load_snapshot,
    preview_snapshot_apply, save_snapshot, validate_rest,
)
from maya_rig_toolkit.modules.scene_snapshot import (
    capture_selection as capture_scene_selection, save_package as save_scene_package,
    load_package as load_scene_package, compare_package as compare_scene_package,
    preview_apply as preview_scene_package_apply, apply_package as apply_scene_package,
    scope_package_to_selection as scope_scene_package_to_selection,
    preview_safe_categories as preview_scene_package_safe_categories,
    filter_package_categories as filter_scene_package_categories,
)
from maya_rig_toolkit.modules.rig_reset import reset_controls
from maya_rig_toolkit.modules.rig_structure_manager import audit_rig_structure
from maya_rig_toolkit.modules.structure_migration import preview_dag_reparent
from maya_rig_toolkit.modules.rig_validator import analyze_existing_rig, validate_scene
from maya_rig_toolkit.modules.spine_builder import build_spine, preflight_spine
from maya_rig_toolkit.modules.upchest_builder import build_upchest_fk, validate_upchest_input
from maya_rig_toolkit.ui.report_formatters import format_existing_rig_summary


def _maya_parent():
    import maya.OpenMayaUI as omui
    from shiboken6 import wrapInstance
    from PySide6 import QtWidgets
    pointer = omui.MQtUtil.mainWindow()
    return wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None


def _choose_snapshot_categories(parent, QtWidgets):
    """Ask which captured Outliner categories should be included in a package."""
    labels = (
        ("joints", "Joint / 조인트"),
        ("controllers", "Controller / 컨트롤러"),
        ("constraints", "Constraint / 제약"),
        ("skinClusters", "SkinCluster 웨이트"),
        ("dgNodes", "DG 유틸리티 노드"),
        ("dagNodes", "기타 DAG 노드"),
        ("connections", "DG 연결 정보"),
    )
    picker = QtWidgets.QDialog(parent)
    picker.setWindowTitle("Snapshot 저장 분류 선택")
    layout = QtWidgets.QVBoxLayout(picker)
    layout.addWidget(QtWidgets.QLabel(
        "선택한 Outliner 계층에서 패키지에 기록할 정보를 고르세요.\n"
        "체크한 카테고리만 저장되며 기존 씬은 변경하지 않습니다."))
    checks = {}
    for key, label in labels:
        check = QtWidgets.QCheckBox(label)
        check.setChecked(True)
        checks[key] = check
        layout.addWidget(check)
    buttons = QtWidgets.QDialogButtonBox(picker)
    accept_button = buttons.addButton("선택 저장", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
    cancel_button = buttons.addButton("취소", QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
    accept_button.clicked.connect(picker.accept)
    cancel_button.clicked.connect(picker.reject)
    layout.addWidget(buttons)
    if picker.exec() != QtWidgets.QDialog.DialogCode.Accepted:
        return None
    selected = [key for key, _label in labels if checks[key].isChecked()]
    if not selected:
        raise ValueError("저장할 카테고리를 하나 이상 선택하세요.")
    return selected


def show():
    from PySide6 import QtCore, QtWidgets
    import maya.cmds as cmds

    app = QtWidgets.QApplication.instance()
    if app is None or not isinstance(app, QtWidgets.QApplication):
        raise RuntimeError("Maya UI 세션의 PySide6 QApplication에서 실행하세요.")
    for widget in app.topLevelWidgets():
        if widget.objectName() == "MayaModularRiggingToolkitDialog":
            widget.close()
            widget.deleteLater()

    dialog = QtWidgets.QDialog(_maya_parent())
    dialog.setObjectName("MayaModularRiggingToolkitDialog")
    dialog.setWindowTitle("Maya Modular Rigging Toolkit")
    dialog.setMinimumSize(760, 620)
    root = QtWidgets.QVBoxLayout(dialog)
    selection_label = QtWidgets.QLabel("선택: 갱신 필요")
    selection_label.setWordWrap(True)
    root.addWidget(selection_label)
    tabs = QtWidgets.QTabWidget()
    root.addWidget(tabs)
    status = QtWidgets.QLabel("Maya %s · Python %s · Qt %s" %
                              (cmds.about(version=True), sys.version.split()[0], QtCore.qVersion()))
    log = QtWidgets.QPlainTextEdit()
    log.setReadOnly(True)
    log.setMaximumBlockCount(2000)
    root.addWidget(status)
    root.addWidget(QtWidgets.QLabel("선택·미리보기는 씬을 바꾸지 않습니다. 빌드/복원은 확인 후에만 실행됩니다."))
    root.addWidget(log)

    selection_fields = {}
    captured = {"driver": None, "envelope": None}
    structure_migration = {"sources": [], "destination": None}
    hand_guides = {"wrist": None, "fingers": {}}
    face_guides = {"neck": None, "head": None, "jaw": None, "tongue": None,
                   "headAttachment": None, "neckAttachment": None,
                   "eyes": {}, "features": {}, "teeth": {}}
    output_parents = {"controls": None, "skeleton": None, "systems": None}
    settings = QtCore.QSettings("MayaRigToolkit", "ModularBipedToolkit")
    recovery_snapshot = {"path": settings.value("recoverySnapshotPath", "", type=str)}
    scene_package = {"path": settings.value("sceneSnapshotPackagePath", "", type=str)}

    def refresh_selection():
        selected = cmds.ls(selection=True, long=True) or []
        selection_label.setText("선택: " + (", ".join(selected) if selected else "없음"))
        return {"selection": selected, "sceneChanged": False}

    def selected_chain(count):
        selection = cmds.ls(selection=True, long=True) or []
        if len(selection) != count or any(cmds.nodeType(node) != "joint" for node in selection):
            raise ValueError("joint %d개를 직접 선택하세요. 현재 선택은 %d개입니다." %
                             (count, len(selection)))
        return selected_joint_chain(cmds)

    def capture_hierarchy(role):
        joints = selected_joint_hierarchy(cmds)
        captured[role] = joints
        label = selection_fields.get(role)
        if label:
            roots = [node.rsplit("|", 1)[-1] for node in joints
                     if not any(node.startswith(other + "|") for other in joints)]
            label.setText("%s 계층: %d joints · root %s" %
                          ("Driver" if role == "driver" else "ENV", len(joints), ", ".join(roots)))
        return {"role": role, "jointCount": len(joints), "joints": joints, "sceneChanged": False}

    def capture_structure_sources():
        selection = cmds.ls(selection=True, long=True) or []
        if not selection:
            raise ValueError("Select one or more source groups or joints in the Outliner.")
        invalid = [node for node in selection if cmds.nodeType(node) not in ("transform", "joint")]
        if invalid:
            raise ValueError("Source selection contains non-transform/non-joint nodes: " + ", ".join(invalid))
        structure_migration["sources"] = list(selection)
        label = selection_fields.get("structure_sources")
        if label:
            label.setText("Source nodes: %d" % len(selection))
        return {"sourceNodes": list(selection), "sceneChanged": False}

    def capture_structure_destination():
        selection = cmds.ls(selection=True, long=True) or []
        if len(selection) != 1 or cmds.nodeType(selection[0]) != "transform":
            raise ValueError("Select exactly one destination transform group.")
        structure_migration["destination"] = selection[0]
        label = selection_fields.get("structure_destination")
        if label:
            label.setText("Destination group: " + selection[0])
        return {"destination": selection[0], "sceneChanged": False}

    def preview_structure_migration_ui():
        if not structure_migration["sources"]:
            raise ValueError('이동 원본 노드를 먼저 선택 저장하세요.')
        if not structure_migration["destination"]:
            raise ValueError('이동 대상 transform 그룹을 먼저 선택 저장하세요.')
        report = preview_dag_reparent(
            cmds, structure_migration["sources"], structure_migration["destination"])
        risk_labels = {"low": '저위험', "review": '재검토', "blocked": '차단'}
        lines = []
        for operation in report["operations"]:
            lines.append("[%s] %s -> %s" % (
                risk_labels.get(operation["riskLevel"], operation["riskLevel"]),
                operation["source"], operation["destination"]))
            lines.append('DAG 노드 %d개 / joint %d개 / 키 %d개 / DG 연결 %d개 / constraint %d개 / skin influence %d개 / reference %d개' % (
                operation["dagNodeCount"], operation["jointCount"],
                len(operation["keyedPlugs"]), len(operation["connections"]),
                len(operation["constraintNodes"]), len(operation["skinInfluences"]),
                len(operation["referencedNodes"])))
            lines.append('월드 행렬 유지 기준: parent -absolute (실제 적용 결과는 여기서 검증하지 않았습니다).')
        message = QtWidgets.QMessageBox(dialog)
        message.setIcon(QtWidgets.QMessageBox.Icon.Information)
        message.setWindowTitle('DAG 이동 영향 미리보기')
        message.setText('선택한 노드의 영향을 확인했습니다. 이 미리보기는 실제 이동을 실행하지 않습니다.')
        message.setInformativeText("\n".join(lines))
        message.setDetailedText(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        message.setStandardButtons(QtWidgets.QMessageBox.StandardButton.Ok)
        message.exec()
        return report
    def capture_output_parent(role):
        selection = cmds.ls(selection=True, long=True) or []
        if len(selection) != 1 or cmds.nodeType(selection[0]) != "transform":
            raise ValueError("기존 출력용 transform 그룹 하나를 선택하세요. 기존 그룹의 계층은 변경하지 않습니다.")
        output_parents[role] = selection[0]
        label = selection_fields.get(role + "_parent")
        if label:
            label.setText("%s 출력: %s" % (role, selection[0]))
        return {"role": role, "parent": selection[0], "sceneChanged": False}

    def output_groups():
        values = []
        for key, fallback in (("controls", "CONTROLS_GRP"),
                              ("skeleton", "SKELETON_GRP"),
                              ("systems", "SYSTEMS_GRP")):
            node = output_parents[key] or (fallback if cmds.objExists(fallback) else None)
            if not node or not cmds.objExists(node) or cmds.nodeType(node) != "transform":
                raise ValueError("기존 %s 출력 그룹을 선택 지정하세요. 새 계층을 자동 생성하지 않습니다." % key)
            values.append(node)
        return tuple(values)

    def capture_selected_joint(key, label_key=None):
        selection = cmds.ls(selection=True, long=True) or []
        if len(selection) != 1 or cmds.nodeType(selection[0]) != "joint":
            raise ValueError("joint 하나만 선택한 뒤 지정 버튼을 누르세요.")
        stored = selection[0]
        if key == "hand_wrist":
            hand_guides["wrist"] = stored
        elif key.startswith("face_"):
            role = key[len("face_"):]
            if role.startswith("eye_"):
                face_guides["eyes"][role[-1]] = stored
            elif role.startswith("tooth_"):
                face_guides["teeth"][role.split("_", 1)[1]] = stored
            else:
                face_guides[role] = stored
        label = selection_fields.get(label_key or key)
        if label:
            label.setText((label.text().split(":", 1)[0]) + ": " + stored.rsplit("|", 1)[-1])
        return {"role": key, "joint": stored, "sceneChanged": False}

    def capture_selected_chain(key, label_key=None):
        chain = selected_joint_chain(cmds)
        label = selection_fields.get(label_key or key)
        if label:
            label.setText(label.text().split(":", 1)[0] + ": %d joints · %s → %s" %
                          (len(chain), chain[0].rsplit("|", 1)[-1], chain[-1].rsplit("|", 1)[-1]))
        if key.startswith("hand_"):
            hand_guides["fingers"][key.split("_", 1)[1]] = chain
        elif key == "face_neck":
            face_guides["neck"] = chain
        elif key == "face_tongue":
            face_guides["tongue"] = chain
        elif key.startswith("face_feature_"):
            feature = key.rsplit("_", 1)[-1]
            # Feature guides may be anatomically separate joints rather than one chain.
            face_guides["features"][feature] = chain
        return {"role": key, "chain": chain, "sceneChanged": False}

    def capture_hand_hierarchy():
        selection = cmds.ls(selection=True, long=True) or []
        if len(selection) != 1 or cmds.nodeType(selection[0]) != "joint":
            raise ValueError("다섯 finger chain이 연결된 wrist result joint 하나를 선택하세요.")
        report = discover_finger_chains(cmds, selection[0])
        hand_guides["wrist"] = report["wristResult"]
        hand_guides["fingers"] = report["fingers"]
        wrist_label = selection_fields.get("hand_wrist")
        if wrist_label:
            wrist_label.setText(wrist_label.text().split(":", 1)[0] + ": " +
                                report["wristResult"].rsplit("|", 1)[-1])
        for finger, chain in report["fingers"].items():
            label = selection_fields.get("hand_" + finger)
            if label:
                label.setText(label.text().split(":", 1)[0] + ": %d joints · %s → %s" %
                               (len(chain), chain[0].rsplit("|", 1)[-1],
                                chain[-1].rsplit("|", 1)[-1]))
        return {"role": "hand", "wrist": report["wristResult"],
                "fingers": report["fingers"], "sceneChanged": False}

    def capture_face_feature(key, label_key=None):
        selection = cmds.ls(selection=True, long=True) or []
        if not selection or any(cmds.nodeType(node) != "joint" for node in selection):
            raise ValueError("기능 가이드 joint를 하나 이상 선택하세요.")
        feature = key.rsplit("_", 1)[-1]
        face_guides["features"][feature] = selection
        label = selection_fields.get(label_key or key)
        if label:
            label.setText(label.text().split(":", 1)[0] + ": %d joints" % len(selection))
        return {"role": key, "joints": selection, "sceneChanged": False}

    def hand_config():
        if not hand_guides["wrist"] or set(hand_guides["fingers"]) != {"thumb", "index", "middle", "ring", "pinky"}:
            raise ValueError("손목 결과 joint와 Thumb/Index/Middle/Ring/Pinky 체인을 모두 지정하세요.")
        controls, skeleton, systems = output_groups()
        return hand_guides["wrist"], dict(hand_guides["fingers"]), controls, skeleton, systems

    def preview_hand_ui():
        wrist, fingers, controls, skeleton, systems = hand_config()
        result = preflight_hand(cmds, wrist, fingers)
        result.update({"controlsParent": controls, "skeletonParent": skeleton,
                       "systemsParent": systems, "sceneChanged": False})
        return result

    def build_hand_ui():
        preview = preview_hand_ui()
        if not confirm("손 FK 모듈 빌드", "선택한 손목/손가락 가이드에서 새 계산 체인과 FK 컨트롤을 만듭니다. 기존 joint는 수정하지 않습니다. 계속할까요?"):
            return {"cancelled": True, "preview": preview}
        wrist, fingers, controls, skeleton, systems = hand_config()
        return build_hand(cmds, wrist, fingers, controls, skeleton, systems)

    def face_config():
        required = ("neck", "head", "jaw", "tongue", "headAttachment", "neckAttachment")
        missing = [key for key in required if not face_guides.get(key)]
        if missing:
            raise ValueError("Face 가이드/attachment를 지정하세요: " + ", ".join(missing))
        controls, skeleton, systems = output_groups()
        return controls, skeleton, systems

    def preview_face_ui():
        controls, skeleton, systems = face_config()
        result = preflight_face(cmds, face_guides["neck"], face_guides["head"],
                                face_guides["jaw"], face_guides["tongue"],
                                face_guides["headAttachment"], face_guides["neckAttachment"],
                                eyes=face_guides["eyes"], face_guides=face_guides["features"],
                                teeth_guides=face_guides["teeth"])
        result.update({"controlsParent": controls, "skeletonParent": skeleton,
                       "systemsParent": systems, "sceneChanged": False})
        return result

    def build_face_ui():
        preview = preview_face_ui()
        if not confirm("목 / 얼굴 모듈 빌드", "선택한 guide에서 새 face driver와 controls를 만듭니다. 기존 skeleton/ENV/skin은 수정하지 않습니다. 계속할까요?"):
            return {"cancelled": True, "preview": preview}
        controls, skeleton, systems = face_config()
        return build_face(cmds, face_guides["neck"], face_guides["head"],
                          face_guides["jaw"], face_guides["tongue"],
                          face_guides["headAttachment"], face_guides["neckAttachment"],
                          controls_parent=controls, skeleton_parent=skeleton,
                          systems_parent=systems, eyes=face_guides["eyes"],
                          face_guides=face_guides["features"], teeth_guides=face_guides["teeth"])

    def preview_scaffold():
        return preview_hierarchy(cmds)

    def analyze_existing_rig_ui():
        report = analyze_existing_rig(cmds)
        QtWidgets.QMessageBox.information(
            dialog, "현재 씬 분석", format_existing_rig_summary(report)
        )
        return report

    def audit_structure_ui():
        selected = cmds.ls(selection=True, long=True) or []
        root_node = selected[0] if len(selected) == 1 else None
        return audit_rig_structure(cmds, root_node)

    def build_scaffold():
        preview = preview_hierarchy(cmds)
        if not preview["canBuild"]:
            raise RuntimeError("기존 이름과 충돌해 새 RIG 계층을 만들 수 없습니다: " +
                               ", ".join(preview["conflicts"]))
        if not confirm("신규 RIG GRP 계층 생성",
                       "새 CHARACTER_RIG_GRP와 하위 그룹, M_root/M_motion/M_cog 컨트롤을 생성합니다. "
                       "기존 노드는 이동하거나 수정하지 않습니다. 계속할까요?"):
            return {"cancelled": True, "sceneChanged": False, "preview": preview}
        return build_hierarchy(cmds)

    def confirm(title, message):
        return QtWidgets.QMessageBox.question(
            dialog, title, message,
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
        ) == QtWidgets.QMessageBox.StandardButton.Yes

    def reset_selected_controls():
        controls = cmds.ls(selection=True, type="transform", long=True) or []
        controls = [node for node in controls
                    if node.rsplit("|", 1)[-1].rsplit(":", 1)[-1].endswith("_CTL")]
        if not controls:
            raise ValueError("초기화할 _CTL 컨트롤을 선택하세요.")
        if not confirm("컨트롤 기본값 복원", "선택 컨트롤의 잠금/연결/키가 없는 채널만 기본값으로 되돌립니다. 실행할까요?"):
            return {"cancelled": True, "sceneChanged": False}
        return reset_controls(cmds, controls)

    def selected_pelvis_control():
        selected = cmds.ls(selection=True, long=True, type="transform") or []
        if len(selected) != 1:
            raise ValueError("Outliner에서 M_pelvis_CTL 하나를 선택하세요.")
        return selected[0]

    def preview_cog_ui():
        return preflight_cog_attachment(cmds, selected_pelvis_control())

    def build_cog_ui():
        preview = preview_cog_ui()
        if preview["alreadyConnected"]:
            return dict(preview, verified=True)
        summary = ("M_cog_CTL: {cogControl}\nPelvis placement: {pelvisPlacement}\n"
                   "추가할 노드: {constraint}\n\n"
                   "M_cog placement를 pelvis 위치로 맞추고, 기존 pelvis placement에 "
                   "maintain-offset parentConstraint를 추가합니다.\n"
                   "이 작업은 기존 pelvis 컨트롤 계층에 연결을 추가합니다. "
                   "joint, ENV, skinCluster는 수정하지 않습니다. 진행할까요?").format(**preview)
        if not confirm("COG와 Pelvis 컨트롤 연결", summary):
            return {"cancelled": True, "sceneChanged": False, "preview": preview}
        return build_cog_attachment(cmds, selected_pelvis_control())

    def arm_config(guides):
        controls, _skeleton, _systems = output_groups()
        upchest_candidates = cmds.ls("M_upChest_DRV_JNT", long=True, type="joint") or []
        if not upchest_candidates:
            upchest_candidates = cmds.ls("M_upChest_JNT", long=True, type="joint") or []
        attachment = upchest_candidates[0] if len(upchest_candidates) == 1 else None
        root = (cmds.ls("M_root_CTL", long=True, type="transform") or [controls])[0]
        spaces = {"world": controls, "root": root, "upChest": attachment or root}
        return attachment, spaces

    def preview_arm_ui():
        guides = selected_chain(3)
        attachment, spaces = arm_config(guides)
        return preflight_arm(cmds, *guides, start_attachment=attachment, space_targets=spaces)

    def build_arm_ui():
        guides = selected_chain(3)
        attachment, spaces = arm_config(guides)
        preview = preflight_arm(cmds, *guides, start_attachment=attachment, space_targets=spaces)
        if not confirm("팔 FK / IK / DRV 추가", "선택 guide를 보존하고 새 계산 체인/컨트롤을 추가합니다. 계속할까요?\n%s" % preview):
            return {"cancelled": True, "preview": preview}
        controls, skeleton, systems = output_groups()
        return build_arm(cmds, guides, controls, skeleton, systems,
                         start_attachment=attachment, space_targets=spaces)

    def leg_config(guides):
        controls, _skeleton, _systems = output_groups()
        hip, _knee, ankle, ball, toe = guides
        positions = {node: cmds.xform(node, query=True, worldSpace=True, translation=True)
                     for node in (hip, ankle, ball, toe)}
        a, b, c = positions[ankle], positions[ball], positions[toe]
        dx, dz = c[0] - a[0], c[2] - a[2]
        distance = (dx * dx + dz * dz) ** 0.5
        if distance < 1e-5:
            raise ValueError("ankle-to-toe의 수평 방향을 계산할 수 없습니다. 발 관절 위치를 확인하세요.")
        forward = (dx / distance, dz / distance)
        lateral = (-forward[1], forward[0])
        width = max(distance * 0.15, 0.1)
        pivot_positions = {
            "heel": [a[0] - forward[0] * distance * 0.45, a[1], a[2] - forward[1] * distance * 0.45],
            "outBank": [b[0] - lateral[0] * width, b[1], b[2] - lateral[1] * width],
            "inBank": [b[0] + lateral[0] * width, b[1], b[2] + lateral[1] * width],
            "toe": list(c), "ball": list(b), "ankle": list(a),
        }
        root = (cmds.ls("M_root_CTL", long=True, type="transform") or [controls])[0]
        pelvis = (cmds.ls("M_pelvis_CTL", long=True, type="transform") or [root])[0]
        spaces = {"world": controls, "root": root, "pelvis": pelvis}
        return pivot_positions, {"inside": 1, "outside": -1}, spaces

    def preview_leg_ui():
        guides = selected_chain(5)
        pivots, signs, spaces = leg_config(guides)
        return preflight_leg(cmds, *guides, pivot_positions=pivots,
                             bank_signs=signs, space_targets=spaces)

    def build_leg_ui():
        guides = selected_chain(5)
        pivots, signs, spaces = leg_config(guides)
        preview = preflight_leg(cmds, *guides, pivot_positions=pivots,
                                bank_signs=signs, space_targets=spaces)
        if not confirm("다리 FK / IK / DRV 추가", "선택 관절 위치에서 foot pivot을 산출했습니다. 기존 joint는 이동하지 않습니다. 계속할까요?\n%s" % preview):
            return {"cancelled": True, "preview": preview}
        controls, skeleton, systems = output_groups()
        return build_leg(cmds, guides, controls, skeleton, systems,
                         pivot_positions=pivots, bank_signs=signs, space_targets=spaces)

    def selected_result_chain():
        joints = selected_chain(len(cmds.ls(selection=True, type="joint", long=True) or []))
        if len(joints) not in (3, 5) or any("_DRV_JNT" not in node for node in joints):
            raise ValueError("팔/다리 결과 DRV joint 3개 또는 5개를 계층 순서로 선택하세요.")
        return joints

    def match_fk_ui():
        joints = selected_result_chain()
        bases = [base_joint_name(node) for node in joints]
        placements = [base + "_FK_PLACEMENT_GRP" for base in bases]
        side = bases[0][:2]
        kind = "arm" if len(joints) == 3 else "leg"
        settings = side + "_" + kind + "Settings_CTL"
        if not all(cmds.objExists(node) for node in placements + [settings]):
            raise ValueError("대응 FK Placement 또는 settings control이 없습니다.")
        return match_fk_to_ik(cmds, joints, placements, settings, verify_joints=joints)

    def match_ik_ui():
        joints = selected_result_chain()
        bases = [base_joint_name(node) for node in joints]
        side = bases[0][:2]
        arm = len(joints) == 3
        ik_base = side + ("_arm_IK" if arm else "_leg_IK")
        pv_base = side + ("_elbow_PV" if arm else "_knee_PV")
        settings = side + ("_armSettings_CTL" if arm else "_legSettings_CTL")
        ik_placement, pv_placement = ik_base + "_PLACEMENT_GRP", pv_base + "_PLACEMENT_GRP"
        ik_control = ik_base + "_CTL"
        solver_joints = [base + "_IK_JNT" for base in bases[:3]]
        required = [ik_placement, pv_placement, settings, ik_control] + solver_joints
        if not all(cmds.objExists(node) for node in required):
            raise ValueError("대응 IK/PV Placement, settings 또는 solver joint가 없습니다.")
        return match_ik_to_fk(cmds, *joints[:3], ik_placement, pv_placement, settings,
                              verify_joints=joints, ik_control=ik_control,
                              solver_joints=solver_joints)

    def build_spine_ui():
        guides = selected_chain(5)
        preview = preflight_spine(cmds, guides)
        if not confirm("척추 계산 체인 추가", "기존 pelvis control이 필요합니다. source joint와 ENV는 변경하지 않습니다. 계속할까요?\n%s" % preview):
            return {"cancelled": True, "preview": preview}
        controls, skeleton, systems = output_groups()
        pelvis_control = cmds.ls("M_pelvis_CTL", long=True, type="transform") or []
        if not pelvis_control:
            raise ValueError("pelvis는 직접 만든 뒤 M_pelvis_CTL 이름으로 지정하세요.")
        return build_spine(cmds, guides, controls_parent=controls,
                           skeleton_parent=skeleton, systems_parent=systems,
                           controls={"pelvis": pelvis_control[0]})

    def preview_spine_ui():
        return preflight_spine(cmds, selected_chain(5))

    def upchest_inputs():
        joints = selected_chain(2)
        return joints[0], joints[1]

    def preview_upchest_ui():
        chest, upchest = upchest_inputs()
        return validate_upchest_input(cmds, chest, upchest)

    def build_upchest_ui():
        chest, upchest = upchest_inputs()
        preview = validate_upchest_input(cmds, chest, upchest)
        if not confirm("UpChest FK 추가", "선택한 chest result와 UpChest guide로 새 FK driver를 만듭니다. 계속할까요?"):
            return {"cancelled": True, "preview": preview}
        controls, skeleton, systems = output_groups()
        return build_upchest_fk(cmds, chest, upchest, controls_parent=controls,
                                skeleton_parent=skeleton, systems_parent=systems)

    def build_env_bridge_ui():
        drivers, envelopes = captured["driver"], captured["envelope"]
        if not drivers or not envelopes:
            raise ValueError("기존 Driver 계층과 ENV 계층을 각각 선택 지정하세요.")
        preview = preflight_env_bridge(cmds, drivers, envelopes)
        if not confirm("ENV 회전 연결", "미리보기가 통과했습니다. 선택한 ENV rotate에 새 연결을 추가합니다. 계속할까요?"):
            return {"cancelled": True, "preview": preview}
        return build_env_bridge(cmds, drivers, envelopes)

    def preview_env_bridge_ui():
        drivers, envelopes = captured["driver"], captured["envelope"]
        if not drivers or not envelopes:
            raise ValueError("기존 Driver 계층과 ENV 계층을 각각 선택 지정하세요.")
        return preflight_env_bridge(cmds, drivers, envelopes)

    def set_recovery_snapshot(path):
        path = os.path.abspath(path)
        load_snapshot(path)  # Validate before storing a persistent path.
        recovery_snapshot["path"] = path
        settings.setValue("recoverySnapshotPath", path)
        label = selection_fields.get("snapshot")
        if label:
            label.setText("복구 스냅샷: " + path)
        return path

    def select_recovery_snapshot():
        initial = recovery_snapshot["path"] or os.path.expanduser("~")
        path = QtWidgets.QFileDialog.getOpenFileName(
            dialog, "복구 스냅샷 선택", initial, "JSON (*.json)")[0]
        if not path:
            return {"cancelled": True, "sceneChanged": False}
        return {"snapshot": set_recovery_snapshot(path), "sceneChanged": False}

    def recovery_snapshot_data():
        path = recovery_snapshot["path"]
        if not path or not os.path.isfile(path):
            raise ValueError("복구 스냅샷이 지정되지 않았습니다. 먼저 '스냅샷 파일 선택' 또는 '복구 지점 저장'을 실행하세요.")
        return path, load_snapshot(path)

    def capture_pose():
        joints = selected_joint_hierarchy(cmds)
        snapshot = capture_snapshot(cmds, joints, allow_pose=True)
        snapshot["captureType"] = "pose"
        filename = "skeleton_recovery_%s.json" % datetime.now().strftime("%Y%m%d_%H%M%S")
        initial = os.path.join(os.path.dirname(recovery_snapshot["path"]), filename) \
            if recovery_snapshot["path"] else os.path.join(os.path.expanduser("~"), filename)
        path = QtWidgets.QFileDialog.getSaveFileName(
            dialog, "복구 지점 저장", initial, "JSON (*.json)")[0]
        if not path:
            return {"cancelled": True, "sceneChanged": False}
        path = path if path.lower().endswith(".json") else path + ".json"
        saved = save_snapshot(snapshot, path)
        set_recovery_snapshot(saved)
        return {"snapshot": saved, "jointCount": len(joints),
                "captureType": snapshot["captureType"], "sceneChanged": False}

    def compare_pose():
        path, snapshot = recovery_snapshot_data()
        issues = compare_snapshot(cmds, snapshot)
        return {"snapshot": path, "jointCount": len(snapshot["joints"]),
                "differences": issues, "differenceCount": len(issues), "sceneChanged": False}

    def apply_pose_ui():
        path, snapshot = recovery_snapshot_data()
        joints = [record.get("name") for record in snapshot["joints"]]
        if not joints or any(not joint for joint in joints):
            raise ValueError("스냅샷에 유효한 joint 경로가 없습니다.")
        preview = preview_snapshot_apply(cmds, snapshot, joints)
        if not preview["canApply"]:
            details = "\n".join("{node}: {reason}".format(**item)
                                 for item in preview["issues"])
            raise RuntimeError("복구를 시작하지 않았습니다. 스냅샷 전체가 안전 검사를 통과하지 못했습니다.\n" + details)
        changed = [item for item in preview["changes"] if item["changed"]]
        if not changed:
            return {"snapshot": path, "restored": 0, "message": "이미 저장된 포즈와 같습니다.",
                    "sceneChanged": False}
        names = [item["joint"].rsplit("|", 1)[-1] for item in changed]
        message = ("복구 지점: {path}\n대상 joint: {count}개\n\n"
                   "translate/rotate만 변경합니다. ENV/skin, jointOrient, 키는 변경하지 않습니다.\n\n"
                   "바뀌는 joint:\n{names}\n\n이대로 복구할까요?").format(
                       path=path, count=len(changed), names="\n".join(names[:30]))
        if len(names) > 30:
            message += "\n... 외 %d개" % (len(names) - 30)
        if not confirm("전체 포즈 복구 확인", message):
            return {"cancelled": True, "preview": preview}
        result = apply_snapshot(cmds, snapshot, joints)
        result["snapshot"] = path
        return result

    def capture_env(role):
        return capture_hierarchy(role)

    def preview_rebuild_ui():
        nodes = cmds.ls(selection=True, long=True, type="network") or []
        if len(nodes) != 1:
            raise ValueError("재빌드 metadata network 하나를 선택하세요.")
        return preview_rebuild(cmds, nodes[0])

    def rebuild_ui():
        preview = preview_rebuild_ui()
        if not preview["canRebuild"]:
            return preview
        if not confirm("선택 모듈 재빌드", "미리보기를 통과한 toolkit 소유 노드만 교체합니다. 계속할까요?"):
            return {"cancelled": True, "preview": preview}
        node = (cmds.ls(selection=True, long=True, type="network") or [None])[0]
        return rebuild_module(cmds, node, dry_run=False)

    def validate_snapshot():
        path, snapshot = recovery_snapshot_data()
        result = validate_rest(cmds, snapshot)
        result["snapshot"] = path
        return result

    def capture_scene_package_ui():
        selection = cmds.ls(selection=True, long=True) or []
        snapshot = capture_scene_selection(cmds, selection)
        selected_categories = _choose_snapshot_categories(dialog, QtWidgets)
        if selected_categories is None:
            return {"cancelled": True, "sceneChanged": False}
        snapshot = filter_scene_package_categories(snapshot, selected_categories)
        counts = {key: len(value) for key, value in snapshot["categories"].items()}
        message_box = QtWidgets.QMessageBox(dialog)
        message_box.setIcon(QtWidgets.QMessageBox.Icon.Question)
        message_box.setWindowTitle("Snapshot 저장 범위 확인")
        message_box.setText("현재 선택 범위를 분류형 snapshot으로 저장할까요?")
        message_box.setInformativeText(
            "선택 root %d개 · 선택 카테고리 %d개 · 기록 항목 %d개\n"
            "상세 목록에서 저장 범위를 확인하세요." %
            (len(snapshot.get("roots", [])), len(selected_categories), sum(counts.values())))
        message_box.setDetailedText(rest_tab.format_scene_snapshot_capture_preview(snapshot))
        message_box.setStandardButtons(
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No)
        message_box.setDefaultButton(QtWidgets.QMessageBox.StandardButton.No)
        message_box.button(QtWidgets.QMessageBox.StandardButton.Yes).setText("이 범위 저장")
        message_box.button(QtWidgets.QMessageBox.StandardButton.No).setText("취소")
        if message_box.exec() != QtWidgets.QMessageBox.StandardButton.Yes:
            return {"cancelled": True, "sceneChanged": False, "preview": snapshot}
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            dialog, "선택 항목 snapshot 저장", "", "Rig Snapshot Package (*.mrtpkg)")
        if not path:
            return {"cancelled": True, "sceneChanged": False}
        saved = save_scene_package(cmds, snapshot, path)
        scene_package["path"] = saved
        settings.setValue("sceneSnapshotPackagePath", saved)
        return {"package": saved, "roots": snapshot["roots"],
                "counts": counts,
                "sceneChanged": False}

    def select_scene_package_ui():
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            dialog, "Rig Snapshot Package 열기", scene_package["path"],
            "Rig Snapshot Package (*.mrtpkg)")
        if not path:
            return {"cancelled": True, "sceneChanged": False}
        snapshot = load_scene_package(path)
        scene_package["path"] = path
        settings.setValue("sceneSnapshotPackagePath", path)
        if "scene_package" in selection_fields:
            selection_fields["scene_package"].setText("Snapshot: " + path)
        return {"package": path, "counts": {key: len(value) for key, value in snapshot["categories"].items()},
                "sceneChanged": False}

    def scene_package_scope_label(scoped_snapshot, selected):
        if not selected:
            return "전체 패키지"
        scope_data = scoped_snapshot.get("selectionScope") or {}
        roots = scope_data.get("roots", []) if isinstance(scope_data, dict) else []
        shown = [root.rsplit("|", 1)[-1] for root in roots[:5]]
        suffix = ", ..." if len(roots) > 5 else ""
        return "선택 root %d개: %s%s" % (len(roots), ", ".join(shown), suffix)

    def compare_scene_package_ui():
        if not scene_package["path"]:
            raise ValueError("분류형 snapshot이 없습니다. 먼저 .mrtpkg 패키지를 저장하거나 여세요.")
        snapshot = load_scene_package(scene_package["path"])
        selected = cmds.ls(selection=True, long=True) or []
        snapshot = scope_scene_package_to_selection(cmds, snapshot, selected)
        selected_categories = [category for category, records in snapshot["categories"].items() if records]
        if not selected_categories:
            return {"package": scene_package["path"], "categories": [], "differences": [],
                    "message": "현재 선택 범위에 저장된 snapshot 항목이 없습니다.", "sceneChanged": False}
        return {"package": scene_package["path"], "categories": selected_categories,
                "scope": scene_package_scope_label(snapshot, selected),
                "differences": compare_scene_package(cmds, snapshot, selected_categories),
                "sceneChanged": False}

    def restore_scene_package_safe_ui():
        if not scene_package["path"]:
            raise ValueError("분류형 snapshot이 없습니다. 먼저 .mrtpkg 패키지를 선택하세요.")
        snapshot = load_scene_package(scene_package["path"])
        selected = cmds.ls(selection=True, long=True) or []
        scoped = scope_scene_package_to_selection(cmds, snapshot, selected)
        categories = [category for category, records in scoped.get("categories", {}).items()
                      if records]
        scope = scene_package_scope_label(scoped, selected)
        result = preview_scene_package_safe_categories(cmds, scoped, categories)
        result.update({"package": scene_package["path"], "scope": scope,
                       "selectedRoots": selected, "sceneChanged": False})
        detail = rest_tab.format_safe_restore_preview(result, scope)
        if not result["canApply"]:
            message_box = QtWidgets.QMessageBox(dialog)
            message_box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
            message_box.setWindowTitle("안전 복원 미리보기")
            message_box.setText("복원할 수 있는 안전한 항목이 없습니다.")
            message_box.setDetailedText(detail)
            message_box.setStandardButtons(QtWidgets.QMessageBox.StandardButton.Ok)
            message_box.exec()
            return result
        message_box = QtWidgets.QMessageBox(dialog)
        message_box.setIcon(QtWidgets.QMessageBox.Icon.Warning
                            if result["blockedCategories"]
                            else QtWidgets.QMessageBox.Icon.Question)
        message_box.setWindowTitle("선택 범위 안전 복원 미리보기")
        message_box.setText("미리보기를 확인하고 적용 카테고리를 승인하세요.")
        message_box.setInformativeText(
            "적용 카테고리 %d개 · 안전 검사 제외 %d개" %
            (len(result["applyCategories"]), len(result["blockedCategories"])))
        message_box.setDetailedText(detail)
        message_box.setStandardButtons(
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No)
        message_box.setDefaultButton(QtWidgets.QMessageBox.StandardButton.No)
        message_box.button(QtWidgets.QMessageBox.StandardButton.Yes).setText("표시된 안전 항목 복원")
        message_box.button(QtWidgets.QMessageBox.StandardButton.No).setText("취소")
        if message_box.exec() != QtWidgets.QMessageBox.StandardButton.Yes:
            return {**result, "cancelled": True}
        applied = apply_scene_package(cmds, scoped, result["applyCategories"])
        applied.update({"package": scene_package["path"], "scope": scope,
                        "appliedCategories": result["applyCategories"],
                        "blockedCategories": result["blockedCategories"],
                        "unchangedCategories": result["unchangedCategories"]})
        return applied

    def _scene_package_category_preview(category):
        if not scene_package["path"]:
            raise ValueError("분류형 snapshot이 없습니다. 먼저 .mrtpkg 패키지를 저장하거나 여세요.")
        snapshot = load_scene_package(scene_package["path"])
        selected = cmds.ls(selection=True, long=True) or []
        scoped = scope_scene_package_to_selection(cmds, snapshot, selected)
        scope = scene_package_scope_label(scoped, selected)
        if selected and not scoped.get("categories", {}).get(category):
            preview = {"plan": [], "issues": [{"node": selected[0],
                        "reason": "선택 범위에서 해당 카테고리의 snapshot 항목을 찾지 못했습니다."}],
                       "canApply": False, "sceneChanged": False}
        else:
            preview = preview_scene_package_apply(cmds, scoped, [category])
        return snapshot, selected, scoped, {
            "package": scene_package["path"], "category": category, "scope": scope, **preview}

    def preview_scene_category(category):
        _, _, _, preview = _scene_package_category_preview(category)
        return preview

    def apply_scene_category(category):
        snapshot, selected, scoped, preview = _scene_package_category_preview(category)
        scope_label = "현재 선택 범위" if selected else "전체 패키지"
        detail = rest_tab.format_snapshot_preview(preview, category, scope_label)
        if not preview["canApply"]:
            message_box = QtWidgets.QMessageBox(dialog)
            message_box.setIcon(QtWidgets.QMessageBox.Icon.Warning)
            message_box.setWindowTitle("복원 미리보기")
            message_box.setText("안전 검사에서 복원을 막았습니다. 씬은 변경하지 않았습니다.")
            message_box.setInformativeText(
                "적용 예정 %d개 · 건너뜀 %d개 · 차단 사유 %d개\n상세 내용을 펼쳐 확인하세요." %
                (len(preview.get("plan", [])), len(preview.get("skipped", [])),
                 len(preview.get("issues", []))))
            message_box.setDetailedText(detail)
            message_box.setStandardButtons(QtWidgets.QMessageBox.StandardButton.Ok)
            message_box.exec()
            return preview
        message_box = QtWidgets.QMessageBox(dialog)
        message_box.setIcon(QtWidgets.QMessageBox.Icon.Information)
        message_box.setWindowTitle("복원 미리보기")
        message_box.setText("기존 노드에 snapshot 값을 적용할까요?")
        message_box.setInformativeText(
            "적용 예정 %d개 · 건너뜀 %d개\n상세 목록에서 노드와 건너뛴 이유를 확인하세요." %
            (len(preview.get("plan", [])), len(preview.get("skipped", []))))
        message_box.setDetailedText(detail)
        message_box.setStandardButtons(
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No)
        message_box.setDefaultButton(QtWidgets.QMessageBox.StandardButton.No)
        message_box.button(QtWidgets.QMessageBox.StandardButton.Yes).setText("표시 항목 복원")
        message_box.button(QtWidgets.QMessageBox.StandardButton.No).setText("취소")
        if message_box.exec() != QtWidgets.QMessageBox.StandardButton.Yes:
            return {"cancelled": True, "preview": preview}
        result = apply_scene_package(cmds, scoped, [category])
        result["package"] = scene_package["path"]
        result["scope"] = preview["scope"]
        result["skipped"] = preview.get("skipped", [])
        return result

    def run_action(function):
        try:
            result = function()
            status.setText("완료 · 로그에서 결과를 확인하세요")
            log.appendPlainText(json.dumps(result, ensure_ascii=False, indent=2, default=str))
            logger.info("%s", result)
            if isinstance(result, dict) and result.get("cleanupComplete") is False:
                status.setText("이전 모듈 백업 정리 확인 필요")
                warning = json.dumps(result.get("cleanupWarnings", []), ensure_ascii=False, indent=2)
                QtWidgets.QMessageBox.warning(
                    dialog, "재빌드 후 정리 확인", warning)
        except Exception as exc:
            status.setText("오류 발생")
            log.appendPlainText("오류: %s: %s" % (type(exc).__name__, exc))
            QtWidgets.QMessageBox.critical(dialog, "실행 오류", str(exc))
            logger.exception("Toolkit action failed")

    def page(title, description, buttons, selectors=None, advanced_buttons=None):
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(widget)
        label = QtWidgets.QLabel(description)
        label.setWordWrap(True)
        layout.addWidget(label)
        for selector in selectors or ():
            key, selector_title, function, tooltip = selector[:4]
            button_text = selector[4] if len(selector) > 4 else "현재 선택 지정"
            row = QtWidgets.QHBoxLayout()
            initial_text = (recovery_snapshot["path"] if key == "snapshot" else
                            scene_package["path"] if key == "scene_package" else "") or "미지정"
            value = QtWidgets.QLabel(selector_title + ": " + initial_text)
            value.setWordWrap(True)
            button = QtWidgets.QPushButton(button_text)
            button.setToolTip(tooltip)
            button.clicked.connect(lambda checked=False, fn=function: run_action(fn))
            row.addWidget(value, 1)
            row.addWidget(button)
            layout.addLayout(row)
            selection_fields[key] = value
        for text, function, tooltip in buttons:
            button = QtWidgets.QPushButton(text)
            button.setToolTip(tooltip)
            button.clicked.connect(lambda checked=False, fn=function: run_action(fn))
            layout.addWidget(button)
        if advanced_buttons:
            advanced_group = QtWidgets.QGroupBox('고급 복구: 카테고리별 복원 / 모듈 Rebuild')
            advanced_group.setObjectName("RigToolkitAdvancedRestoreGroup")
            advanced_layout = QtWidgets.QVBoxLayout(advanced_group)
            toggle = QtWidgets.QToolButton()
            toggle.setText('세부 복구 작업 펼치기')
            toggle.setCheckable(True)
            toggle.setChecked(False)
            toggle.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            toggle.setArrowType(QtCore.Qt.ArrowType.RightArrow)
            advanced_layout.addWidget(toggle)
            details = QtWidgets.QWidget()
            details.setObjectName("RigToolkitAdvancedRestoreDetails")
            details_layout = QtWidgets.QVBoxLayout(details)
            for text, function, tooltip in advanced_buttons:
                button = QtWidgets.QPushButton(text)
                button.setToolTip(tooltip)
                button.clicked.connect(lambda checked=False, fn=function: run_action(fn))
                details_layout.addWidget(button)
            details.setVisible(False)
            toggle.toggled.connect(details.setVisible)
            toggle.toggled.connect(lambda checked: toggle.setArrowType(
                QtCore.Qt.ArrowType.DownArrow if checked else QtCore.Qt.ArrowType.RightArrow))
            advanced_layout.addWidget(details)
            layout.addWidget(advanced_group)
        layout.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        tabs.addTab(scroll, title)

    from maya_rig_toolkit.ui import control_tab, skeleton_tab, spine_tab, arm_tab, leg_tab, face_tab, rest_tab, validation_tab
    actions = {
        "refresh_selection": refresh_selection,
        "build_controls": lambda: build_from_selection(cmds),
        "preview_cog": preview_cog_ui,
        "build_cog": build_cog_ui,
        "reset_controls": reset_selected_controls,
        "analyze_rig": analyze_existing_rig_ui,
        "audit_rig_structure": audit_structure_ui,
        "capture_structure_sources": capture_structure_sources,
        "capture_structure_destination": capture_structure_destination,
        "preview_structure_migration": preview_structure_migration_ui,
        "preview_hierarchy": preview_scaffold,
        "build_scaffold": build_scaffold,
        "preview_env_bridge": preview_env_bridge_ui,
        "build_env_bridge": build_env_bridge_ui,
        "capture_driver_chain": lambda: capture_env("driver"),
        "capture_env_chain": lambda: capture_env("envelope"),
        "capture_controls_parent": lambda: capture_output_parent("controls"),
        "capture_skeleton_parent": lambda: capture_output_parent("skeleton"),
        "capture_systems_parent": lambda: capture_output_parent("systems"),
        "preview_spine": preview_spine_ui,
        "build_spine": build_spine_ui,
        "preview_upchest": preview_upchest_ui,
        "build_upchest": build_upchest_ui,
        "preview_arm": preview_arm_ui,
        "build_arm": build_arm_ui,
        "capture_hand_wrist": lambda: capture_selected_joint("hand_wrist"),
        "capture_hand_hierarchy": capture_hand_hierarchy,
        "capture_hand_thumb": lambda: capture_selected_chain("hand_thumb"),
        "capture_hand_index": lambda: capture_selected_chain("hand_index"),
        "capture_hand_middle": lambda: capture_selected_chain("hand_middle"),
        "capture_hand_ring": lambda: capture_selected_chain("hand_ring"),
        "capture_hand_pinky": lambda: capture_selected_chain("hand_pinky"),
        "preview_hand": preview_hand_ui,
        "build_hand": build_hand_ui,
        "capture_face_neck": lambda: capture_selected_chain("face_neck"),
        "capture_face_head": lambda: capture_selected_joint("face_head"),
        "capture_face_jaw": lambda: capture_selected_joint("face_jaw"),
        "capture_face_tongue": lambda: capture_selected_chain("face_tongue"),
        "capture_face_head_attachment": lambda: capture_selected_joint("face_headAttachment"),
        "capture_face_neck_attachment": lambda: capture_selected_joint("face_neckAttachment"),
        "capture_face_eye_L": lambda: capture_selected_joint("face_eye_L"),
        "capture_face_tooth_upper": lambda: capture_selected_joint("face_tooth_upper"),
        "capture_face_tooth_lower": lambda: capture_selected_joint("face_tooth_lower"),
        "capture_face_feature_upperEyelid": lambda: capture_face_feature("face_feature_upperEyelid"),
        "capture_face_feature_lowerEyelid": lambda: capture_face_feature("face_feature_lowerEyelid"),
        "capture_face_feature_eyebrow": lambda: capture_face_feature("face_feature_eyebrow"),
        "capture_face_feature_cheek": lambda: capture_face_feature("face_feature_cheek"),
        "capture_face_feature_nose": lambda: capture_face_feature("face_feature_nose"),
        "capture_face_feature_upperLip": lambda: capture_face_feature("face_feature_upperLip"),
        "capture_face_feature_lowerLip": lambda: capture_face_feature("face_feature_lowerLip"),
        "capture_face_feature_lipCorner": lambda: capture_face_feature("face_feature_lipCorner"),
        "preview_face": preview_face_ui,
        "build_face": build_face_ui,
        "match_fk": match_fk_ui,
        "match_ik": match_ik_ui,
        "preview_leg": preview_leg_ui,
        "build_leg": build_leg_ui,
        "capture_rest": capture_pose,
        "select_snapshot": select_recovery_snapshot,
        "compare_rest": compare_pose,
        "apply_rest": apply_pose_ui,
        "validate_rest": validate_snapshot,
        "capture_scene_package": capture_scene_package_ui,
        "select_scene_package": select_scene_package_ui,
        "compare_scene_package": compare_scene_package_ui,
        "restore_scene_package_safe": restore_scene_package_safe_ui,
        "preview_snapshot_joints": lambda: preview_scene_category("joints"),
        "preview_snapshot_controls": lambda: preview_scene_category("controllers"),
        "preview_snapshot_constraints": lambda: preview_scene_category("constraints"),
        "preview_snapshot_dg": lambda: preview_scene_category("dgNodes"),
        "preview_snapshot_skin": lambda: preview_scene_category("skinClusters"),
        "preview_snapshot_dag": lambda: preview_scene_category("dagNodes"),
        "preview_snapshot_connections": lambda: preview_scene_category("connections"),
        "apply_snapshot_joints": lambda: apply_scene_category("joints"),
        "apply_snapshot_controls": lambda: apply_scene_category("controllers"),
        "apply_snapshot_constraints": lambda: apply_scene_category("constraints"),
        "apply_snapshot_dg": lambda: apply_scene_category("dgNodes"),
        "apply_snapshot_skin": lambda: apply_scene_category("skinClusters"),
        "apply_snapshot_dag": lambda: apply_scene_category("dagNodes"),
        "apply_snapshot_connections": lambda: apply_scene_category("connections"),
        "preview_rebuild": preview_rebuild_ui,
        "rebuild_module": rebuild_ui,
        "validate_scene": lambda: validate_scene(cmds),
    }
    for module in (control_tab, skeleton_tab, spine_tab, arm_tab, leg_tab, face_tab, rest_tab, validation_tab):
        module.register(page, actions)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog
