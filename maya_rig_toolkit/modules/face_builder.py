"""Neck/head/jaw/tongue FK, eye aim, and optional facial guide controls."""
from maya_rig_toolkit.core.joint_chain import (
    base_joint_name, duplicate_joint_chain, duplicate_single_joint, is_envelope_joint, validate_chain,
)
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.core.metadata import create_module_record
from maya_rig_toolkit.core.transactions import undo_chunk
from maya_rig_toolkit.modules.control_builder import build_control

FACE_FEATURES = ("upperEyelid", "lowerEyelid", "eyebrow", "cheek", "nose",
                 "upperLip", "lowerLip", "lipCorner")


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def _validate_guide(cmds, joint, allow_right=False):
    if not cmds.objExists(joint) or cmds.nodeType(joint) != "joint":
        raise ValueError("face guide joint가 없습니다: " + joint)
    leaf = _leaf(joint)
    if is_envelope_joint(joint) or skin_clusters_for_joint(cmds, joint):
        raise RuntimeError("skin-bound ENV guide는 직접 사용하지 않습니다: " + joint)
    base = base_joint_name(joint)
    if base.startswith("R_") and not allow_right:
        raise ValueError("R_ face 생성은 allow_right=True로 명시해야 합니다.")


def preflight_face(cmds, neck_guides, head_guide, jaw_guide, tongue_guides,
                   head_attachment, neck_attachment, eyes=None, face_guides=None,
                   teeth_guides=None, allow_right=False):
    neck = validate_chain(cmds, neck_guides)
    tongue = validate_chain(cmds, tongue_guides, expected_count=4)
    all_guides = list(neck) + [head_guide, jaw_guide] + list(tongue)
    for guide in all_guides:
        _validate_guide(cmds, guide, allow_right)
    if not cmds.objExists(head_attachment) or cmds.nodeType(head_attachment) != "joint":
        raise ValueError("head attachment 결과 joint가 필요합니다.")
    if not cmds.objExists(neck_attachment) or cmds.nodeType(neck_attachment) != "joint":
        raise ValueError("neck base attachment 결과 joint가 필요합니다.")
    chain = neck + [head_guide]
    for parent, child in zip(chain, chain[1:]):
        actual = cmds.listRelatives(child, parent=True, fullPath=True) or []
        if not actual or actual[0] != (cmds.ls(parent, long=True) or [parent])[0]:
            raise ValueError("neck/head guide가 연속 체인이 아닙니다: %s → %s" % (parent, child))
    features = face_guides or {}
    unknown = set(features) - set(FACE_FEATURES)
    if unknown:
        raise ValueError("지원하지 않는 facial feature key: " + ", ".join(sorted(unknown)))
    for guides in features.values():
        for guide in guides:
            _validate_guide(cmds, guide, allow_right)
    eye_guides = eyes or {}
    for side, guide in eye_guides.items():
        if side not in ("L", "R") or (side == "R" and not allow_right):
            raise ValueError("eye side는 L이어야 하며 R은 allow_right=True가 필요합니다.")
        _validate_guide(cmds, guide, allow_right)
    teeth = teeth_guides or {}
    if set(teeth) - {"upper", "lower"}:
        raise ValueError("teeth_guides는 upper/lower key만 허용합니다.")
    for guide in teeth.values():
        _validate_guide(cmds, guide, allow_right)
    unique = all_guides + [j for values in features.values() for j in values] + list(eye_guides.values()) + list(teeth.values())
    if len(unique) != len(set(unique)):
        raise ValueError("한 guide joint를 여러 face module 역할에 중복 지정했습니다.")
    return {"neckGuides": neck, "headGuide": head_guide, "jawGuide": jaw_guide,
            "tongueGuides": tongue, "eyes": eye_guides, "faceGuides": features,
            "teethGuides": teeth, "headAttachment": head_attachment,
            "neckAttachment": neck_attachment}


def _cleanup(cmds, nodes):
    for node in reversed(nodes):
        if cmds.objExists(node):
            try:
                cmds.delete(node)
            except Exception as exc:
                logger.exception("Toolkit-owned cleanup failed for %s: %s", node, exc)


def _world_axis(matrix, axis):
    vector = tuple(float(value) for value in axis)
    world = [vector[0] * matrix[0] + vector[1] * matrix[4] + vector[2] * matrix[8],
             vector[0] * matrix[1] + vector[1] * matrix[5] + vector[2] * matrix[9],
             vector[0] * matrix[2] + vector[1] * matrix[6] + vector[2] * matrix[10]]
    length = sum(value * value for value in world) ** 0.5
    if length < 1e-8:
        raise ValueError("Eye aim 축을 world-space로 변환할 수 없습니다.")
    return [value / length for value in world]


def build_face(cmds, neck_guides, head_guide, jaw_guide, tongue_guides,
               head_attachment, neck_attachment, controls_parent="CONTROLS_GRP",
               skeleton_parent="SKELETON_GRP", systems_parent="SYSTEMS_GRP",
               module="M_face", control_size=0.5, eyes=None, face_guides=None,
               teeth_guides=None, eye_aim_vector=(0.0, 0.0, 1.0),
               eye_up_vector=(0.0, 1.0, 0.0), eye_aim_distance=100.0,
               allow_right=False):
    """Build independent face computation joints and animator-facing controls.

    Facial feature guides are optional per available anatomy. New controls and
    driver joints are created only for explicitly supplied guides. No ENV joint,
    skinCluster, geometry, or existing guide parenting is changed.
    """
    inputs = preflight_face(cmds, neck_guides, head_guide, jaw_guide, tongue_guides,
                            head_attachment, neck_attachment, eyes, face_guides,
                            teeth_guides, allow_right)
    for node in (controls_parent, skeleton_parent, systems_parent):
        if not cmds.objExists(node):
            raise ValueError("Rig parent group가 없습니다: " + node)
    if control_size <= 0 or eye_aim_distance <= 0:
        raise ValueError("control_size와 eye_aim_distance는 0보다 커야 합니다.")
    if abs(sum(eye_aim_vector[i] * eye_up_vector[i] for i in range(3))) > 0.999:
        raise ValueError("Eye aim vector와 up vector가 평행합니다.")

    names = [module + "_CONTROLS_GRP", module + "_DRIVERS_GRP", module + "_FACE_SPACE_GRP",
             module + "_NECK_SPACE_GRP", module + "_JAW_SPACE_GRP", module + "_TONGUE_SPACE_GRP",
             module + "_MODULE_META", "M_neck_DRV_CHAIN_GRP", "M_jaw_DRV_CHAIN_GRP",
             "M_tongue_DRV_CHAIN_GRP", "M_face_follow_parentConstraint", "M_neck_follow_parentConstraint",
             "M_neckDriver_follow_parentConstraint", "M_jaw_follow_parentConstraint",
             "M_jawDriver_follow_parentConstraint", "M_jaw_DRV_orientConstraint",
             "M_tongue_follow_parentConstraint", "M_tongueDriver_follow_parentConstraint"]
    guides_to_name = list(inputs["neckGuides"]) + [head_guide, jaw_guide] + list(inputs["tongueGuides"])
    for guide in guides_to_name:
        base = base_joint_name(guide)
        names.extend((base + "_DRV_JNT", base + "_FK_CTL", base + "_FK_PLACEMENT_GRP",
                      base + "_FK_OFFSET_GRP", base + "_FK_orientConstraint"))
    for side, guide in inputs["eyes"].items():
        base = base_joint_name(guide)
        names.extend((base + "_DRV_JNT", side + "_eyeAim_CTL", side + "_eyeAim_PLACEMENT_GRP",
                      side + "_eyeAim_OFFSET_GRP", side + "_eyeAim_SPACE_GRP",
                      side + "_eye_aimConstraint", base + "_eye_follow_parentConstraint",
                      base + "_EYE_DRV_GRP"))
    for key, guides in inputs["faceGuides"].items():
        for guide in guides:
            base = base_joint_name(guide)
            names.extend((base + "_DRV_JNT", base + "_CTL", base + "_PLACEMENT_GRP",
                          base + "_OFFSET_GRP", base + "_orientConstraint",
                          base + "_face_follow_parentConstraint", base + "_FACE_DRV_GRP"))
    for key, guide in inputs["teethGuides"].items():
        base = base_joint_name(guide)
        names.extend((base + "_DRV_JNT", base + "_follow_parentConstraint", base + "_TEETH_DRV_GRP"))
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(conflicts))

    old_selection = cmds.ls(selection=True, long=True) or []
    created = []
    try:
        with undo_chunk(cmds, "Build Face Module"):
            controls_group = cmds.group(empty=True, name=module + "_CONTROLS_GRP", parent=controls_parent); created.append(controls_group)
            drivers_group = cmds.group(empty=True, name=module + "_DRIVERS_GRP", parent=skeleton_parent); created.append(drivers_group)
            face_space = cmds.group(empty=True, name=module + "_FACE_SPACE_GRP", parent=controls_group); created.append(face_space)
            face_follow = cmds.parentConstraint(head_attachment, face_space, maintainOffset=True,
                                                name="M_face_follow_parentConstraint")[0]
            created.append(face_follow)

            neck_space = cmds.group(empty=True, name=module + "_NECK_SPACE_GRP", parent=controls_group); created.append(neck_space)
            neck_follow = cmds.parentConstraint(neck_attachment, neck_space, maintainOffset=True,
                                                name="M_neck_follow_parentConstraint")[0]
            created.append(neck_follow)
            neck_chain_guides = inputs["neckGuides"] + [head_guide]
            neck = duplicate_joint_chain(cmds, neck_chain_guides, "_DRV_JNT", drivers_group,
                                         "M_neck_DRV_CHAIN_GRP")
            created.extend(neck["created"])
            neck_container_follow = cmds.parentConstraint(neck_attachment, neck["container"], maintainOffset=True,
                                                          name="M_neckDriver_follow_parentConstraint")[0]
            created.append(neck_container_follow)
            neck_controls = []
            for index, (guide, joint) in enumerate(zip(neck_chain_guides, neck["joints"])):
                base = base_joint_name(guide) + "_FK"
                control = build_control(cmds, joint, size=control_size, color_index=17, base_name=base)
                created.extend(control["created"])
                cmds.parent(control["placement"], neck_space if index == 0 else neck_controls[-1], absolute=True)
                constraint = cmds.orientConstraint(control["control"], joint, maintainOffset=True,
                                                   name=base + "_orientConstraint")[0]
                created.append(constraint)
                neck_controls.append(control["control"])
            head_driver = neck["joints"][-1]

            jaw_space = cmds.group(empty=True, name=module + "_JAW_SPACE_GRP", parent=controls_group); created.append(jaw_space)
            jaw_space_follow = cmds.parentConstraint(head_attachment, jaw_space, maintainOffset=True,
                                                     name="M_jaw_follow_parentConstraint")[0]
            created.append(jaw_space_follow)
            jaw_clone = duplicate_single_joint(cmds, jaw_guide, "_DRV_JNT", drivers_group,
                                               "M_jaw_DRV_CHAIN_GRP")
            created.extend(jaw_clone["created"])
            jaw_follow = cmds.parentConstraint(head_attachment, jaw_clone["container"], maintainOffset=True,
                                               name="M_jawDriver_follow_parentConstraint")[0]
            created.append(jaw_follow)
            jaw_control = build_control(cmds, jaw_clone["joint"], size=control_size,
                                        color_index=17, base_name="M_jaw_FK")
            created.extend(jaw_control["created"])
            cmds.parent(jaw_control["placement"], jaw_space, absolute=True)
            jaw_constraint = cmds.orientConstraint(jaw_control["control"], jaw_clone["joint"],
                                                   maintainOffset=True, name="M_jaw_DRV_orientConstraint")[0]
            created.append(jaw_constraint)

            tongue_space = cmds.group(empty=True, name=module + "_TONGUE_SPACE_GRP", parent=controls_group); created.append(tongue_space)
            tongue_space_follow = cmds.parentConstraint(jaw_clone["joint"], tongue_space, maintainOffset=True,
                                                         name="M_tongue_follow_parentConstraint")[0]
            created.append(tongue_space_follow)
            tongue = duplicate_joint_chain(cmds, inputs["tongueGuides"], "_DRV_JNT", drivers_group,
                                           "M_tongue_DRV_CHAIN_GRP")
            created.extend(tongue["created"])
            tongue_follow = cmds.parentConstraint(jaw_clone["joint"], tongue["container"], maintainOffset=True,
                                                  name="M_tongueDriver_follow_parentConstraint")[0]
            created.append(tongue_follow)
            tongue_controls = []
            for index, (guide, joint) in enumerate(zip(inputs["tongueGuides"], tongue["joints"])):
                base = base_joint_name(guide) + "_FK"
                control = build_control(cmds, joint, size=control_size * 0.6, color_index=17, base_name=base)
                created.extend(control["created"])
                cmds.parent(control["placement"], tongue_space if index == 0 else tongue_controls[-1], absolute=True)
                constraint = cmds.orientConstraint(control["control"], joint, maintainOffset=True,
                                                   name=base + "_orientConstraint")[0]
                created.append(constraint)
                tongue_controls.append(control["control"])

            face_drivers = {}
            for feature, guides in inputs["faceGuides"].items():
                feature_outputs = []
                for guide in guides:
                    base = base_joint_name(guide)
                    clone = duplicate_single_joint(cmds, guide, "_DRV_JNT", drivers_group,
                                                   base + "_FACE_DRV_GRP")
                    created.extend(clone["created"])
                    follow = cmds.parentConstraint(head_attachment, clone["container"], maintainOffset=True,
                                                   name=base + "_face_follow_parentConstraint")[0]
                    created.append(follow)
                    control = build_control(cmds, clone["joint"], size=control_size * 0.7,
                                            color_index=17, base_name=base)
                    created.extend(control["created"])
                    cmds.parent(control["placement"], face_space, absolute=True)
                    constraint = cmds.orientConstraint(control["control"], clone["joint"],
                                                       maintainOffset=True, name=base + "_orientConstraint")[0]
                    created.append(constraint)
                    feature_outputs.append({"driverJoint": clone["joint"], "control": control["control"]})
                face_drivers[feature] = feature_outputs

            eyes_output = {}
            for side, guide in inputs["eyes"].items():
                base = base_joint_name(guide)
                clone = duplicate_single_joint(cmds, guide, "_DRV_JNT", drivers_group,
                                               base + "_EYE_DRV_GRP")
                created.extend(clone["created"])
                follow = cmds.parentConstraint(head_attachment, clone["container"], maintainOffset=True,
                                               name=base + "_eye_follow_parentConstraint")[0]
                created.append(follow)
                target = build_control(cmds, clone["joint"], size=control_size, shape="cube",
                                       color_index=17, base_name=side + "_eyeAim", with_space=True)
                created.extend(target["created"])
                cmds.parent(target["space"], face_space, absolute=True)
                matrix = cmds.xform(clone["joint"], query=True, worldSpace=True, matrix=True)
                direction = _world_axis(matrix, eye_aim_vector)
                position = cmds.xform(clone["joint"], query=True, worldSpace=True, translation=True)
                target_position = [position[i] + direction[i] * eye_aim_distance for i in range(3)]
                cmds.xform(target["placement"], worldSpace=True, translation=target_position)
                aim = cmds.aimConstraint(target["control"], clone["joint"], aimVector=eye_aim_vector,
                                         upVector=eye_up_vector, worldUpType="objectrotation",
                                         worldUpVector=eye_up_vector, worldUpObject=head_attachment,
                                         maintainOffset=False, name=side + "_eye_aimConstraint")[0]
                created.append(aim)
                eyes_output[side] = {"driverJoint": clone["joint"], "targetControl": target["control"],
                                     "aimConstraint": aim}

            teeth_output = {}
            for key, guide in inputs["teethGuides"].items():
                base = base_joint_name(guide)
                clone = duplicate_single_joint(cmds, guide, "_DRV_JNT", drivers_group,
                                               base + "_TEETH_DRV_GRP")
                created.extend(clone["created"])
                driver = jaw_clone["joint"] if key == "lower" else head_attachment
                constraint = cmds.parentConstraint(driver, clone["joint"], maintainOffset=True,
                                                   name=base + "_follow_parentConstraint")[0]
                created.append(constraint)
                teeth_output[key] = clone["joint"]

            metadata = create_module_record(
                cmds, module, "1.0.0", created,
                source_guides=(neck_chain_guides + [jaw_guide] + inputs["tongueGuides"] +
                               [j for values in inputs["faceGuides"].values() for j in values] +
                               list(inputs["eyes"].values()) + list(inputs["teethGuides"].values())),
                input_attachments={"headAttachment": head_attachment, "neckAttachment": neck_attachment,
                                   "guides": inputs, "controlsParent": controls_parent,
                                   "skeletonParent": skeleton_parent, "systemsParent": systems_parent,
                                   "controlSize": control_size, "eyeAimVector": list(eye_aim_vector),
                                   "eyeUpVector": list(eye_up_vector),
                                   "eyeAimDistance": eye_aim_distance, "allowRight": allow_right},
                output_attachments={"neckHeadDrivers": neck["joints"], "jawDriver": jaw_clone["joint"],
                                    "tongueDrivers": tongue["joints"], "faceDrivers": face_drivers,
                                    "eyes": eyes_output, "teeth": teeth_output},
            )
        return {"module": module, "neckHeadDrivers": neck["joints"], "neckHeadControls": neck_controls,
                "jawDriver": jaw_clone["joint"], "jawControl": jaw_control["control"],
                "tongueDrivers": tongue["joints"], "tongueControls": tongue_controls,
                "faceDrivers": face_drivers, "eyes": eyes_output, "teeth": teeth_output,
                "metadata": metadata, "createdNodes": created,
                "sceneChanged": True, "envModified": False}
    except Exception:
        _cleanup(cmds, created)
        raise
    finally:
        valid_selection = [node for node in old_selection if cmds.objExists(node)]
        if valid_selection:
            cmds.select(valid_selection, replace=True)
        else:
            cmds.select(clear=True)
