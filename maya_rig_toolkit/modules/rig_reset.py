"""Safe control reset that preserves locked and connected animation channels."""

from maya_rig_toolkit.core.transactions import undo_chunk

TRANSFORM_DEFAULTS = {
    "translateX": 0.0, "translateY": 0.0, "translateZ": 0.0,
    "rotateX": 0.0, "rotateY": 0.0, "rotateZ": 0.0,
    "scaleX": 1.0, "scaleY": 1.0, "scaleZ": 1.0,
    "visibility": 1,
}


def _is_connected(cmds, plug):
    return bool(cmds.listConnections(plug, source=True, destination=False, plugs=True) or [])


def reset_channels(cmds, node, defaults):
    """Reset caller-specified plugs only when present, unlocked and unconnected."""
    if not cmds.objExists(node):
        raise ValueError("대상 노드가 없습니다: " + node)
    changed, skipped = [], []
    with undo_chunk(cmds, "Reset Rig Channels"):
        for attr, value in defaults.items():
            plug = node + "." + attr
            if (not cmds.objExists(plug) or cmds.getAttr(plug, lock=True)
                    or _is_connected(cmds, plug)):
                skipped.append(plug)
                continue
            cmds.setAttr(plug, value)
            changed.append(plug)
    return {"changed": changed, "skipped": skipped, "keysDeleted": False}


def reset_control(cmds, control, include_custom=True):
    """Reset a single animator control to channel defaults without deleting keys.

    Keyed/connected channels are skipped so a reset cannot silently replace an
    animation curve value. User-defined numeric keyable attributes are reset
    only when Maya provides an explicit attribute default.
    """
    if not cmds.objExists(control) or cmds.nodeType(control) != "transform":
        raise ValueError("컨트롤 transform이 없습니다: " + control)
    leaf = control.rsplit("|", 1)[-1].rsplit(":", 1)[-1]
    if not leaf.endswith("_CTL"):
        raise ValueError("_CTL suffix 컨트롤만 reset할 수 있습니다: " + control)
    defaults = dict(TRANSFORM_DEFAULTS)
    if include_custom:
        for attr in cmds.listAttr(control, userDefined=True, keyable=True) or []:
            if attr in defaults:
                continue
            try:
                values = cmds.attributeQuery(attr, node=control, listDefault=True) or []
                if not values:
                    continue
                value = values[0]
                attr_type = cmds.getAttr("%s.%s" % (control, attr), type=True)
                if attr_type in ("double", "float", "long", "short", "byte", "bool", "enum"):
                    defaults[attr] = value
            except (RuntimeError, TypeError, ValueError):
                continue
    return reset_channels(cmds, control, defaults)


def reset_controls(cmds, controls, include_custom=True):
    if not controls:
        raise ValueError("reset할 컨트롤을 선택하세요.")
    results = []
    for control in controls:
        results.append({"control": control,
                        **reset_control(cmds, control, include_custom=include_custom)})
    return {"controls": results, "keysDeleted": False}
