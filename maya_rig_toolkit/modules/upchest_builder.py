"""Independent UpChest FK attachment; it is never part of the spline chain."""
from maya_rig_toolkit.core.joint_chain import base_joint_name, is_envelope_joint
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.core.metadata import create_module_record
from maya_rig_toolkit.core.transactions import undo_chunk
from maya_rig_toolkit.modules.control_builder import build_control


def validate_upchest_input(cmds, chest_joint, upchest_joint):
    if not cmds.objExists(chest_joint) or not cmds.objExists(upchest_joint):
        raise ValueError("chest 결과 joint와 upChest guide joint가 필요합니다.")
    if cmds.nodeType(chest_joint) != "joint" or cmds.nodeType(upchest_joint) != "joint":
        raise TypeError("입력은 joint여야 합니다.")
    if base_joint_name(upchest_joint).lower().find("upchest") < 0:
        raise ValueError("upChest guide 이름에 upChest 토큰이 없습니다.")
    if base_joint_name(upchest_joint).startswith("R_"):
        raise ValueError("R_ 모듈 자동 생성은 아직 지원하지 않습니다.")
    if is_envelope_joint(upchest_joint) or skin_clusters_for_joint(cmds, upchest_joint):
        raise RuntimeError("스킨 영향 ENV joint를 직접 구동하지 않습니다. 비스킨 upChest guide를 지정하세요.")
    descendants = cmds.listRelatives(chest_joint, allDescendents=True, fullPath=True) or []
    if upchest_joint in descendants:
        return {"status": "valid", "note": "upChest guide는 chest 아래에 있습니다. 결과 드라이버는 별도 체인으로 생성합니다."}
    return {"status": "review", "note": "입력 guide가 chest 결과 계층과 다른 경로에 있습니다. world-space rest offset을 유지합니다."}


def _cleanup(cmds, nodes):
    for node in reversed(nodes):
        if cmds.objExists(node):
            try:
                cmds.delete(node)
            except Exception as exc:
                logger.exception("Toolkit-owned cleanup failed for %s: %s", node, exc)


def build_upchest_fk(cmds, chest_result, upchest_guide, controls_parent="CONTROLS_GRP",
                     skeleton_parent="SKELETON_GRP", systems_parent="SYSTEMS_GRP",
                     module="M_upChest", control_size=1.0):
    """Create an independent M_upChest control/driver that follows chest output."""
    validate_upchest_input(cmds, chest_result, upchest_guide)
    for parent in (controls_parent, skeleton_parent, systems_parent):
        if not cmds.objExists(parent):
            raise ValueError("Rig parent group가 없습니다: " + parent)
    if control_size <= 0:
        raise ValueError("컨트롤 크기는 0보다 커야 합니다.")
    names = ["M_upChest_SPACE_GRP", "M_upChest_PLACEMENT_GRP", "M_upChest_OFFSET_GRP",
             "M_upChest_CTL", "M_upChest_DRV_CHAIN_GRP", "M_upChest_DRV_JNT",
             "M_upChest_follow_parentConstraint", "M_upChest_driverFollow_parentConstraint",
             "M_upChest_orientConstraint", "M_upChest_MODULE_META"]
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(conflicts))

    old_selection = cmds.ls(selection=True, long=True) or []
    created = []
    try:
        with undo_chunk(cmds, "Build UpChest FK Module"):
            source_parent = (cmds.listRelatives(upchest_guide, parent=True, fullPath=True) or [None])[0]
            parent_matrix = (cmds.xform(source_parent, query=True, worldSpace=True, matrix=True)
                             if source_parent else [1.0, 0.0, 0.0, 0.0,
                                                    0.0, 1.0, 0.0, 0.0,
                                                    0.0, 0.0, 1.0, 0.0,
                                                    0.0, 0.0, 0.0, 1.0])
            driver_group = cmds.group(empty=True, name="M_upChest_DRV_CHAIN_GRP", parent=skeleton_parent); created.append(driver_group)
            cmds.xform(driver_group, worldSpace=True, matrix=parent_matrix)
            driver = cmds.duplicate(upchest_guide, parentOnly=True, name="M_upChest_DRV_JNT")[0]; created.append(driver)
            driver = cmds.parent(driver, driver_group, relative=True)[0]
            driver_follow = cmds.parentConstraint(chest_result, driver_group, maintainOffset=True,
                                                  name="M_upChest_driverFollow_parentConstraint")[0]
            created.append(driver_follow)

            control = build_control(cmds, driver, size=control_size, color_index=17,
                                    with_space=True, base_name="M_upChest")
            created.extend(control["created"])
            cmds.parent(control["space"], controls_parent, absolute=True)
            follow = cmds.parentConstraint(chest_result, control["space"], maintainOffset=True,
                                           name="M_upChest_follow_parentConstraint")[0]
            created.append(follow)
            orient = cmds.orientConstraint(control["control"], driver, maintainOffset=True,
                                           name="M_upChest_orientConstraint")[0]
            created.append(orient)
            metadata = create_module_record(
                cmds, module, "1.0.0", created,
                source_guides=[upchest_guide],
                input_attachments={"chestResult": chest_result, "upChestGuide": upchest_guide,
                                   "upChestGuideParent": source_parent,
                                   "controlsParent": controls_parent, "skeletonParent": skeleton_parent,
                                   "systemsParent": systems_parent, "controlSize": control_size},
                output_attachments={"driverJoint": driver, "control": control["control"],
                                    "driverGroup": driver_group},
            )
        return {"driverJoint": driver, "control": control["control"],
                "space": control["space"], "metadata": metadata,
                "createdNodes": created, "sceneChanged": True,
                "splineIncludesUpChest": False}
    except Exception:
        _cleanup(cmds, created)
        raise
    finally:
        valid_selection = [node for node in old_selection if cmds.objExists(node)]
        if valid_selection:
            cmds.select(valid_selection, replace=True)
        else:
            cmds.select(clear=True)
