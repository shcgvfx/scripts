"""Attach computation driver rotations to existing skin-bound ENV joints safely."""
from __future__ import annotations

from maya_rig_toolkit.core.dg_utils import would_create_cycle
from maya_rig_toolkit.core.joint_chain import base_joint_name, is_envelope_joint, leaf_name
from maya_rig_toolkit.core.joint_utils import skin_clusters_for_joint
from maya_rig_toolkit.core.metadata import create_module_record
from maya_rig_toolkit.core.transactions import undo_chunk


def _matrix(cmds, node):
    return [float(value) for value in cmds.xform(node, query=True, worldSpace=True, matrix=True)]


def _length(cmds, parent, child):
    values = cmds.getAttr(child + ".translate")[0]
    return sum(float(value) ** 2 for value in values) ** 0.5


def _joint_key(node):
    try:
        return base_joint_name(node).casefold()
    except ValueError:
        return leaf_name(node).casefold()


def _resolve_joint_set(cmds, nodes, label):
    """Resolve captured hierarchies to unique joint paths, ignoring groups/DG nodes."""
    resolved = []
    for node in nodes:
        paths = cmds.ls(node, long=True) or []
        if len(paths) != 1 or cmds.nodeType(paths[0]) != "joint":
            raise ValueError("%s selection contains a missing or non-joint node: %s" % (label, node))
        resolved.append(paths[0])
    if len(set(resolved)) != len(resolved):
        raise ValueError("%s selection contains duplicate joints." % label)
    return resolved


def _nearest_joint_parent(cmds, node, selected):
    parent = cmds.listRelatives(node, parent=True, fullPath=True) or []
    while parent:
        if parent[0] in selected and cmds.nodeType(parent[0]) == "joint":
            return parent[0]
        parent = cmds.listRelatives(parent[0], parent=True, fullPath=True) or []
    return None


def _connected_matrix_inputs(cmds, node):
    """Find connected transform inputs that contribute to a joint world matrix."""
    result = []
    current = node
    transform_attributes = (
        "translateX", "translateY", "translateZ",
        "rotateX", "rotateY", "rotateZ",
        "rotateAxisX", "rotateAxisY", "rotateAxisZ",
        "scaleX", "scaleY", "scaleZ", "offsetParentMatrix",
    )
    joint_attributes = ("jointOrientX", "jointOrientY", "jointOrientZ")
    while current:
        attributes = transform_attributes + (joint_attributes if cmds.nodeType(current) == "joint" else ())
        for attribute in attributes:
            plug = current + "." + attribute
            if not cmds.objExists(plug):
                continue
            if cmds.listConnections(plug, source=True, destination=False, plugs=True):
                result.append(plug)
        current = (cmds.listRelatives(current, parent=True, fullPath=True) or [None])[0]
    return result


def preflight_env_bridge(cmds, driver_chain, envelope_chain, *, require_skin_influences=True,
                         length_tolerance=1e-4):
    """Validate the rotation-only bridge without changing scene state."""
    drivers = _resolve_joint_set(cmds, driver_chain, "Driver")
    envelopes = _resolve_joint_set(cmds, envelope_chain, "ENV")
    driver_by_key = {_joint_key(node): node for node in drivers}
    env_by_key = {_joint_key(node): node for node in envelopes}
    if len(driver_by_key) != len(drivers) or len(env_by_key) != len(envelopes):
        raise ValueError("Joint names are ambiguous; Driver and ENV cannot be paired safely.")
    if set(driver_by_key) != set(env_by_key):
        missing_driver = sorted(set(env_by_key) - set(driver_by_key))
        missing_env = sorted(set(driver_by_key) - set(env_by_key))
        raise ValueError("Driver/ENV joint sets differ. Missing Driver=%s, missing ENV=%s" %
                         (missing_driver, missing_env))
    pairs = [(driver_by_key[key], env_by_key[key]) for key in sorted(driver_by_key)]
    driver_set, env_set = set(drivers), set(envelopes)
    for driver, envelope in pairs:
        if not is_envelope_joint(envelope) and _joint_key(envelope) != "root":
            raise ValueError("ENV selection contains a joint without the _ENV suffix: " + envelope)
        driver_parent = _nearest_joint_parent(cmds, driver, driver_set)
        env_parent = _nearest_joint_parent(cmds, envelope, env_set)
        if (driver_parent is None) != (env_parent is None):
            raise ValueError("Driver/ENV parent structures differ: %s / %s" % (driver, envelope))
        if driver_parent and _joint_key(driver_parent) != _joint_key(env_parent):
            raise ValueError("Driver/ENV parent joints differ: %s / %s" % (driver, envelope))
        if driver_parent:
            driver_length = _length(cmds, driver_parent, driver)
            env_length = _length(cmds, env_parent, envelope)
            if abs(driver_length - env_length) > length_tolerance:
                raise ValueError("Bone lengths differ: %s (driver %.6f / ENV %.6f)" %
                                 (envelope, driver_length, env_length))
        if require_skin_influences and not skin_clusters_for_joint(cmds, envelope):
            raise RuntimeError("ENV joint가 skinCluster influence가 아닙니다: " + envelope)
        if cmds.getAttr(envelope + ".rotate", lock=True):
            raise RuntimeError("ENV rotate 채널이 잠겨 있습니다: " + envelope)
        incoming = cmds.listConnections(envelope + ".rotate", source=True,
                                        destination=False, plugs=True) or []
        if incoming:
            raise RuntimeError("ENV rotate에 이미 입력이 연결되어 있습니다: %s (%s)" %
                               (envelope, ", ".join(incoming)))
        try:
            if cmds.referenceQuery(envelope, isNodeReferenced=True):
                raise RuntimeError("참조된 ENV joint는 직접 수정할 수 없습니다: " + envelope)
        except RuntimeError as exc:
            if "참조된 ENV" in str(exc):
                raise
        parent = (cmds.listRelatives(driver, parent=True, fullPath=True) or [None])[0]
        while parent:
            if parent == envelope:
                raise RuntimeError(
                    "ENV joint가 Driver의 DAG 조상이라 연결 시 순환이 생깁니다: %s → %s" %
                    (envelope, driver))
            parent = (cmds.listRelatives(parent, parent=True, fullPath=True) or [None])[0]
        source_plugs = _connected_matrix_inputs(cmds, driver)
        for source_plug in source_plugs:
            for env_axis in "XYZ":
                destination_plug = envelope + ".rotate" + env_axis
                if would_create_cycle(source_plug, destination_plug):
                    raise RuntimeError(
                        "Driver → ENV 연결이 기존 DG/DAG 의존성 순환을 만듭니다: %s → %s" %
                        (source_plug, destination_plug))
    drivers = [pair[0] for pair in pairs]
    envelopes = [pair[1] for pair in pairs]
    constraint_names = [node.strip("|").replace("|", "_").replace(":", "_") +
                        "_bridge_orientConstraint" for node in envelopes]
    conflicts = [name for name in constraint_names if cmds.objExists(name)]
    if conflicts:
        raise RuntimeError("기존 constraint 이름과 충돌합니다: " + ", ".join(conflicts))
    return {"drivers": drivers, "envelopes": envelopes,
            "skinClusters": {node: skin_clusters_for_joint(cmds, node) for node in envelopes},
            "constraintNames": constraint_names, "sceneChanged": False, "canBuild": True}


def build_env_bridge(cmds, driver_chain, envelope_chain, *, module="L_arm_ENV_BRIDGE",
                     require_skin_influences=True, length_tolerance=1e-4):
    """Constrain ENV rotations only; never alter ENV translation, JO, or weights."""
    check = preflight_env_bridge(cmds, driver_chain, envelope_chain,
                                 require_skin_influences=require_skin_influences,
                                 length_tolerance=length_tolerance)
    existing_meta = module + "_MODULE_META"
    if cmds.objExists(existing_meta):
        raise RuntimeError("기존 ENV bridge metadata가 있습니다: " + existing_meta)
    before = {node: _matrix(cmds, node) for node in check["envelopes"]}
    skins_before = {node: skin_clusters_for_joint(cmds, node) for node in check["envelopes"]}
    created = []
    metadata = None
    try:
        with undo_chunk(cmds, "Build ENV Driver Bridge"):
            for driver, envelope, name in zip(check["drivers"], check["envelopes"],
                                               check["constraintNames"]):
                constraint = cmds.orientConstraint(driver, envelope, maintainOffset=True, name=name)[0]
                created.append(constraint)
                after = _matrix(cmds, envelope)
                if max(abs(a - b) for a, b in zip(before[envelope], after)) > 1e-5:
                    raise RuntimeError("ENV rest world matrix가 변했습니다. bridge를 중단합니다: " + envelope)
            for node in check["envelopes"]:
                if skin_clusters_for_joint(cmds, node) != skins_before[node]:
                    raise RuntimeError("ENV skinCluster 연결이 변경되었습니다: " + node)
            metadata = create_module_record(
                cmds, module, "1.0.0", created,
                source_guides=list(check["drivers"]),
                input_attachments={"driverChain": list(check["drivers"]),
                                   "envelopeChain": list(check["envelopes"]),
                                   "requireSkinInfluences": bool(require_skin_influences),
                                   "lengthTolerance": float(length_tolerance)},
                output_attachments={"envelopeJoints": list(check["envelopes"]),
                                    "constraints": list(created)},
            )
        return {"module": module, "metadata": metadata, "constraints": list(created),
                "driverChain": list(check["drivers"]), "envelopeChain": list(check["envelopes"]),
                "sceneChanged": True, "envTranslationModified": False,
                "envJointOrientModified": False, "skinWeightsModified": False,
                "restMatricesPreserved": True}
    except Exception as exc:
        cleanup_errors = []
        for node in ([metadata] if metadata else []) + list(reversed(created)):
            if not node or not cmds.objExists(node):
                continue
            try:
                cmds.delete(node)
            except Exception as cleanup_exc:
                cleanup_errors.append("%s: %s" % (node, cleanup_exc))
        if cleanup_errors:
            raise RuntimeError("ENV bridge 실패: %s\nToolkit 소유 노드 정리 실패: %s" %
                               (exc, "; ".join(cleanup_errors))) from exc
        raise
