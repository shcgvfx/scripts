"""FK finger controls with additive automation on dedicated OFFSET groups."""
from maya_rig_toolkit.core.joint_chain import base_joint_name, duplicate_joint_chain, is_envelope_joint, validate_chain
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.logging_utils import logger
from maya_rig_toolkit.core.metadata import create_module_record
from maya_rig_toolkit.core.transactions import undo_chunk
from maya_rig_toolkit.modules.control_builder import build_control

FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def preflight_hand(cmds, wrist_result, fingers):
    if not cmds.objExists(wrist_result) or cmds.nodeType(wrist_result) != "joint":
        raise ValueError("wrist result joint가 필요합니다.")
    if not isinstance(fingers, dict) or set(fingers) != set(FINGERS):
        raise ValueError("fingers mapping은 thumb/index/middle/ring/pinky 5개 key가 필요합니다.")
    chains = {}
    for finger in FINGERS:
        chain = validate_chain(cmds, fingers[finger])
        if len(chain) < 3:
            raise ValueError("%s guide chain은 관절 3개 이상이어야 합니다." % finger)
        if any(is_envelope_joint(node) or skin_clusters_for_joint(cmds, node) for node in chain):
            raise RuntimeError("스킨 영향 finger joint는 guide로 사용할 수 없습니다: " + finger)
        if any(not base_joint_name(node).startswith("L_") for node in chain):
            raise ValueError("현재 자동 생성은 L_ finger guide만 허용합니다.")
        if not any(finger in base_joint_name(node).lower() for node in chain):
            raise ValueError("%s guide chain 이름이 finger 역할과 일치하지 않습니다." % finger)
        chains[finger] = chain
    return {"wristResult": wrist_result, "fingers": chains, "sceneChanged": False}


def discover_finger_chains(cmds, wrist_result):
    """Read five named, unbranched finger chains below one wrist joint.

    This is a selection convenience for an existing hand hierarchy. It only
    reads the DAG and never renames, reparents, or edits source joints.
    """
    if not cmds.objExists(wrist_result) or cmds.nodeType(wrist_result) != "joint":
        raise ValueError("손목 결과 joint 하나를 선택하세요.")
    wrist_path = (cmds.ls(wrist_result, long=True) or [wrist_result])[0]
    descendants = cmds.listRelatives(wrist_path, allDescendents=True, type="joint",
                                    fullPath=True) or []
    if not descendants:
        raise ValueError("선택 손목 아래 joint가 없습니다.")

    by_finger = {finger: [] for finger in FINGERS}
    ambiguous = []
    for node in descendants:
        leaf = _leaf(node).casefold()
        matches = [finger for finger in FINGERS if finger in leaf]
        if len(matches) == 1:
            by_finger[matches[0]].append(node)
        elif len(matches) > 1:
            ambiguous.append(node)
    if ambiguous:
        raise ValueError("둘 이상의 finger 이름과 일치하는 joint가 있습니다: " + ", ".join(ambiguous))

    result = {}
    for finger in FINGERS:
        members = set(by_finger[finger])
        if not members:
            raise ValueError("손목 아래에서 %s finger joint를 찾지 못했습니다." % finger)
        roots = []
        for node in members:
            parent = cmds.listRelatives(node, parent=True, fullPath=True) or []
            if not parent or parent[0] not in members:
                roots.append(node)
        if len(roots) != 1:
            raise ValueError("%s finger의 시작 joint를 하나로 특정할 수 없습니다." % finger)
        ordered = [roots[0]]
        while True:
            children = cmds.listRelatives(ordered[-1], children=True, type="joint",
                                          fullPath=True) or []
            children = [child for child in children if child in members]
            if len(children) > 1:
                raise ValueError("%s finger 체인이 분기됩니다: %s" % (finger, ordered[-1]))
            if not children:
                break
            ordered.append(children[0])
        if len(ordered) != len(members):
            raise ValueError("%s finger joint가 하나의 연속된 chain을 이루지 않습니다." % finger)
        result[finger] = validate_chain(cmds, ordered)

    preflight_hand(cmds, wrist_path, result)
    return {"wristResult": wrist_path, "fingers": result, "sceneChanged": False}


def _cleanup(cmds, nodes):
    for node in reversed(nodes):
        if cmds.objExists(node):
            try:
                cmds.delete(node)
            except Exception as exc:
                logger.exception("Toolkit-owned cleanup failed for %s: %s", node, exc)


def _add_attr(cmds, node, name):
    cmds.addAttr(node, longName=name, attributeType="double", defaultValue=0.0, keyable=True)


def _multiplier(cmds, source_plug, target_plug, node_name, weight):
    node = cmds.createNode("multiplyDivide", name=node_name)
    cmds.setAttr(node + ".input2X", float(weight))
    cmds.connectAttr(source_plug, node + ".input1X", force=False)
    cmds.connectAttr(node + ".outputX", target_plug, force=False)
    return node


def build_hand(cmds, wrist_result, fingers, controls_parent="CONTROLS_GRP",
               skeleton_parent="SKELETON_GRP", systems_parent="SYSTEMS_GRP",
               module="L_hand", control_size=0.35,
               finger_axes=None, spread_signs=None):
    """Build five 3-joint FK finger modules and curl/spread/cup controls.

    Each animation control retains its own local rotation channels. Automation
    is added on its neutral OFFSET group, so individual FK and hand-level motion
    compose without writing the same plug twice.
    """
    preflight = preflight_hand(cmds, wrist_result, fingers)
    for node in (controls_parent, skeleton_parent, systems_parent):
        if not cmds.objExists(node):
            raise ValueError("Rig parent group가 없습니다: " + node)
    if control_size <= 0:
        raise ValueError("컨트롤 크기는 0보다 커야 합니다.")
    if finger_axes is None:
        finger_axes = {"curl": "X", "spread": "Y", "cup": "Z", "opposition": "Z"}
    if set(finger_axes) != {"curl", "spread", "cup", "opposition"}:
        raise ValueError("finger_axes는 curl/spread/cup/opposition 축을 모두 지정해야 합니다.")
    for key, axis in finger_axes.items():
        if axis.upper() not in ("X", "Y", "Z"):
            raise ValueError("finger_axes[%s]는 X/Y/Z여야 합니다." % key)
    if len({finger_axes[key].upper() for key in ("curl", "spread", "cup")}) != 3:
        raise ValueError("curl/spread/cup은 OFFSET 그룹에서 서로 다른 회전 축을 사용해야 합니다.")
    if finger_axes["opposition"].upper() in {finger_axes["curl"].upper(), finger_axes["spread"].upper()}:
        raise ValueError("thumb opposition 축은 curl/spread 축과 달라야 합니다.")
    if spread_signs is None:
        spread_signs = {"thumb": -1, "index": -1, "middle": 0, "ring": 1, "pinky": 1}
    if set(spread_signs) != set(FINGERS) or any(v not in (-1, 0, 1) for v in spread_signs.values()):
        raise ValueError("spread_signs는 5개 finger에 -1/0/+1 값을 지정해야 합니다.")

    names = [module + "_CONTROLS_GRP", module + "_SETTINGS_GRP", module + "_SPACE_GRP",
             "L_handSettings_CTL", "L_handSettings_PLACEMENT_GRP", "L_handSettings_OFFSET_GRP",
             "L_handSettings_SPACE_GRP", "L_hand_wristFollow_parentConstraint", module + "_MODULE_META"]
    for finger in FINGERS:
        names.extend(("L_%sFinger_DRV_CHAIN_GRP" % finger,
                      "L_%sFinger_wristFollow_parentConstraint" % finger))
        for joint in fingers[finger]:
            base = base_joint_name(joint)
            names.extend((base + "_DRV_JNT", base + "_FK_CTL", base + "_FK_PLACEMENT_GRP", base + "_FK_OFFSET_GRP",
                          base + "_DRV_orientConstraint", base + "_FK_curl_multiplyDivide"))
            if joint == fingers[finger][0]:
                names.extend((base + "_FK_spread_multiplyDivide", base + "_FK_cup_multiplyDivide"))
                if finger == "thumb": names.append(base + "_FK_opposition_multiplyDivide")
    conflicts = [name for name in names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 노드를 덮어쓰지 않습니다. 이름 충돌: " + ", ".join(conflicts))

    old_selection = cmds.ls(selection=True, long=True) or []
    created = []
    try:
        with undo_chunk(cmds, "Build L Hand Module"):
            control_group = cmds.group(empty=True, name=module + "_CONTROLS_GRP", parent=controls_parent); created.append(control_group)
            settings_group = cmds.group(empty=True, name=module + "_SETTINGS_GRP", parent=controls_parent); created.append(settings_group)
            space = cmds.group(empty=True, name=module + "_SPACE_GRP", parent=control_group); created.append(space)
            wrist_follow = cmds.parentConstraint(wrist_result, space, maintainOffset=True,
                                                 name="L_hand_wristFollow_parentConstraint")[0]
            created.append(wrist_follow)

            settings = build_control(cmds, wrist_result, size=control_size * 2.0,
                                     color_index=17, base_name="L_handSettings")
            created.extend(settings["created"])
            cmds.parent(settings["placement"], settings_group, absolute=True)
            for attr in ("curl", "spread", "cup", "thumbOpposition"):
                _add_attr(cmds, settings["control"], attr)

            output = {}
            for finger in FINGERS:
                source_chain = preflight["fingers"][finger]
                clone = duplicate_joint_chain(cmds, source_chain, "_DRV_JNT", skeleton_parent,
                                              "L_%sFinger_DRV_CHAIN_GRP" % finger)
                created.extend(clone["created"])
                follow = cmds.parentConstraint(wrist_result, clone["container"], maintainOffset=True,
                                               name="L_%sFinger_wristFollow_parentConstraint" % finger)[0]
                created.append(follow)
                controls_for_finger = []
                articulation_count = len(source_chain)
                for index, (guide, joint) in enumerate(zip(source_chain, clone["joints"])):
                    control_base = base_joint_name(guide) + "_FK"
                    control = build_control(cmds, joint, size=control_size, color_index=6,
                                            base_name=control_base)
                    created.extend(control["created"])
                    cmds.parent(control["placement"], space if index == 0 else controls_for_finger[-1],
                                absolute=True)
                    constraint = cmds.orientConstraint(control["control"], joint, maintainOffset=True,
                                                       name=base_joint_name(guide) + "_DRV_orientConstraint")[0]
                    created.append(constraint)
                    controls_for_finger.append(control["control"])
                    offset = control["offset"]
                    # Curl automation composes in OFFSET; animator FK is on CTL.
                    curl_node = _multiplier(cmds, settings["control"] + ".curl",
                                            offset + ".rotate" + finger_axes["curl"].upper(),
                                            base_joint_name(guide) + "_FK_curl_multiplyDivide",
                                            0.45 + 0.55 * index / max(1, articulation_count - 1))
                    created.append(curl_node)
                    if index == 0:
                        spread_node = _multiplier(cmds, settings["control"] + ".spread",
                                                  offset + ".rotate" + finger_axes["spread"].upper(),
                                                  base_joint_name(guide) + "_FK_spread_multiplyDivide",
                                                  spread_signs[finger])
                        created.append(spread_node)
                        if finger != "thumb":
                            cup_node = _multiplier(cmds, settings["control"] + ".cup",
                                                   offset + ".rotate" + finger_axes["cup"].upper(),
                                                   base_joint_name(guide) + "_FK_cup_multiplyDivide",
                                                   (finger in ("middle", "ring", "pinky")) * 1.0)
                            created.append(cup_node)
                        if finger == "thumb":
                            opposition = _multiplier(cmds, settings["control"] + ".thumbOpposition",
                                                     offset + ".rotate" + finger_axes["opposition"].upper(),
                                                     base_joint_name(guide) + "_FK_opposition_multiplyDivide", 1.0)
                            created.append(opposition)
                output[finger] = {"driverJoints": clone["joints"], "controls": controls_for_finger}

            metadata = create_module_record(
                cmds, module, "1.0.0", created,
                source_guides=[joint for finger in FINGERS for joint in preflight["fingers"][finger]],
                input_attachments={"wristResult": wrist_result, "fingerGuides": preflight["fingers"],
                                   "axes": finger_axes, "spreadSigns": spread_signs,
                                   "controlsParent": controls_parent, "skeletonParent": skeleton_parent,
                                   "systemsParent": systems_parent, "controlSize": control_size},
                output_attachments={"fingers": output, "settingsControl": settings["control"]},
            )
        return {"module": module, "fingers": output, "settingsControl": settings["control"],
                "metadata": metadata, "createdNodes": created, "sceneChanged": True,
                "sourceGuidesModified": False}
    except Exception:
        _cleanup(cmds, created)
        raise
    finally:
        valid_selection = [node for node in old_selection if cmds.objExists(node)]
        if valid_selection:
            cmds.select(valid_selection, replace=True)
        else:
            cmds.select(clear=True)
