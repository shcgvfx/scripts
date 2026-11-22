# -*- coding: utf-8 -*-
"""Maya 2024/2027: preview, unlock selected plugs, and build a finger-follow graph.

Finds *_offset transforms below l_wrist_ctlFollow and matches them to joints
by normalized leaf name. Each offset channel is multiplied by a switch value;
Both scaled offset channels are summed into the selected joint rotation axis.
The default destination is rotateZ.
"""
import re

import maya.cmds as cmds

WINDOW = "mcaFingerFollowGraphDialog"
FOLLOW = "L_wrist_env_ctrl"
SWITCH = "l_arm_IK_FK_switch"


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def _key(name):
    name = _leaf(name).lower()
    name = re.sub(r"(?:_?offset|_?grp|_?ctl|_?control|_?jnt|_?joint)$", "", name)
    return re.sub(r"[^a-z0-9]", "", name)


def discover():
    follow = cmds.ls(FOLLOW, long=True) or []
    switch = cmds.ls(SWITCH, long=True) or []
    if len(follow) != 1 or len(switch) != 1:
        raise RuntimeError("Expected unique nodes: {} and {}".format(FOLLOW, SWITCH))
    offsets = cmds.listRelatives(follow[0], allDescendents=True, fullPath=True, type="transform") or []
    offsets = [n for n in offsets if "offset" in _leaf(n).lower()]
    joints = cmds.ls(type="joint", long=True) or []
    pairs = []
    for offset in sorted(offsets):
        key = _key(offset)
        candidates = [j for j in joints if _key(j) == key]
        # Some rigs name the joint after the offset's parent/controller.
        if not candidates:
            parent = cmds.listRelatives(offset, parent=True, fullPath=True) or []
            if parent:
                parent_key = _key(parent[0])
                candidates = [j for j in joints if _key(j) == parent_key]
        pairs.append((offset, candidates[0] if len(candidates) == 1 else None))
    if not pairs:
        raise RuntimeError("No offset transforms found under " + follow[0])
    return follow[0], switch[0], pairs


def _source(destination):
    found = cmds.listConnections(destination, source=True, destination=False, plugs=True) or []
    return found[0] if len(found) == 1 else None


def _plug(node, attribute):
    """Build an attribute plug from Maya's unique non-full DAG name."""
    names = cmds.ls(node, long=False) or []
    if len(names) != 1:
        raise RuntimeError("Cannot resolve a unique Maya node for plug: " + node + "." + attribute)
    return names[0] + "." + attribute


def _has_attr(node, attribute):
    names = cmds.ls(node, long=False) or []
    return len(names) == 1 and cmds.attributeQuery(attribute, node=names[0], exists=True)


def _axis_limits(joint, axis):
    """Return the selected joint rotation range and its enabled min/max flags."""
    return (cmds.transformLimits(joint, query=True, **{"rotation" + axis: True}),
            cmds.transformLimits(joint, query=True, **{"enableRotation" + axis: True}))


def _translate_direction(joint, axis):
    """Keep translation-driven rotation inside a one-sided joint limit."""
    limits, enabled = _axis_limits(joint, axis)
    minimum, maximum = limits
    negative_allowed = not enabled[0] or minimum < -1e-8
    positive_allowed = not enabled[1] or maximum > 1e-8
    if negative_allowed and not positive_allowed:
        return -1.0
    return 1.0


def _mapped_translate_limits(joint, axis, multiplier, enabled_override=None):
    """Map a joint rotation range onto offset.translateX through the graph scale."""
    joint_limits, joint_enabled = _axis_limits(joint, axis)
    if enabled_override is not None:
        joint_enabled = enabled_override
    scale = float(multiplier) * _translate_direction(joint, axis)
    if abs(scale) < 1e-8:
        return None
    low, high = joint_limits
    if scale > 0.0:
        return ((low / scale, high / scale), tuple(joint_enabled), scale)
    return ((high / scale, low / scale),
            (bool(joint_enabled[1]), bool(joint_enabled[0])), scale)


def _same_plug(first, second):
    if not first or not second or "." not in first or "." not in second:
        return first == second
    first_node, first_attr = first.rsplit(".", 1)
    second_node, second_attr = second.rsplit(".", 1)
    first_matches = cmds.ls(first_node, long=True) or [first_node]
    second_matches = cmds.ls(second_node, long=True) or [second_node]
    return first_attr == second_attr and bool(set(first_matches) & set(second_matches))


def _upstream_source(destination):
    """Unwrap Maya unitConversion nodes inserted between numeric units."""
    source = _source(destination)
    seen = set()
    while source:
        node = source.rsplit(".", 1)[0]
        if node in seen or cmds.nodeType(node) != "unitConversion":
            break
        seen.add(node)
        source = _source(node + ".input")
    return source


def _is_configured(offset, switch, joint, axis):
    """Whether both scaled offset channels drive the chosen joint rotate axis."""
    driven_source = _upstream_source(_plug(joint, "rotate" + axis))
    if not driven_source:
        return False
    summation = driven_source.rsplit(".", 1)[0]
    if not cmds.objExists(summation) or cmds.nodeType(summation) != "plusMinusAverage":
        return False
    tx_output = _source(summation + ".input1D[0]")
    rz_output = _source(summation + ".input1D[1]")
    if not tx_output or not rz_output:
        return False
    tx_direction = tx_output.rsplit(".", 1)[0]
    rz_node = rz_output.rsplit(".", 1)[0]
    if cmds.nodeType(tx_direction) != "multiplyDivide" or cmds.nodeType(rz_node) != "multiplyDivide":
        return False
    tx_source = _source(tx_direction + ".input1X")
    if not tx_source:
        return False
    tx_node = tx_source.rsplit(".", 1)[0]
    if cmds.nodeType(tx_node) != "multiplyDivide":
        return False
    if (cmds.getAttr(summation + ".operation") != 1
            or cmds.getAttr(tx_node + ".operation") != 1
            or cmds.getAttr(tx_direction + ".operation") != 1
            or cmds.getAttr(rz_node + ".operation") != 1):
        return False
    return (
        _same_plug(driven_source, summation + ".output1D")
        and _same_plug(tx_output, tx_direction + ".outputX")
        and _same_plug(tx_source, tx_node + ".outputX")
        and abs(cmds.getAttr(tx_direction + ".input2X") - _translate_direction(joint, axis)) < 1e-8
        and not _source(tx_direction + ".input2X")
        and _same_plug(rz_output, rz_node + ".outputY")
        and _same_plug(_source(tx_node + ".input1X"), _plug(offset, "translateX"))
        and _same_plug(_source(tx_node + ".input2X"), _plug(switch, "F_Translate_X"))
        and _same_plug(_upstream_source(rz_node + ".input1Y"), _plug(offset, "rotateZ"))
        and _same_plug(_source(rz_node + ".input2Y"), _plug(switch, "FRotateZ")))


class Dialog:
    def __init__(self):
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        self.rows = []
        self.window = cmds.window(WINDOW, title="Finger Follow Graph - Preview",
                                  widthHeight=(800, 540), topLeftCorner=(100, 100))
        root = cmds.columnLayout(adjustableColumn=True, rowSpacing=6)
        cmds.text(label="Both scaled offset channels are added and sent to one selected joint rotation axis.", align="left")
        cmds.rowLayout(numberOfColumns=3, adjustableColumn=2)
        cmds.text(label="Destination rotation axis:", align="left")
        self.axis_menu = cmds.optionMenu(changeCommand=lambda *_: self.refresh())
        for axis in ("Z", "X", "Y"):
            cmds.menuItem(label=axis)
        cmds.optionMenu(self.axis_menu, edit=True, value="Z")
        self.lock_others = cmds.checkBox(label="Lock the other two rotate axes after connecting", value=False)
        cmds.setParent(root)
        cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
        self.translate_factor = cmds.floatFieldGrp(
            label="F_Translate_X multiplier", numberOfFields=1, value1=1.0, precision=4)
        self.rotate_factor = cmds.floatFieldGrp(
            label="FRotateZ multiplier", numberOfFields=1, value1=1.0, precision=4)
        cmds.setParent(root)
        self.match_controller_limits = cmds.checkBox(
            label="Match each offset.translateX limit to its finger joint rotation limit",
            value=False, changeCommand=lambda *_: self.refresh())
        cmds.text(label="Default is rotateZ. Only the selected destination axis can be unlocked here.", align="left")
        cmds.scrollLayout(height=350, childResizable=True)
        self.body = cmds.columnLayout(adjustableColumn=True, rowSpacing=3)
        self.factors_loaded = False
        self.refresh()
        cmds.setParent(root)
        cmds.rowLayout(numberOfColumns=2)
        cmds.button(label="Refresh preview", width=180, command=lambda *_: self.refresh())
        cmds.button(label="Build graph", width=180, command=lambda *_: self.build())
        cmds.setParent(root)
        self.output = cmds.scrollField(editable=False, wordWrap=True, height=85, text="Review pairs and unlock selections above.")
        cmds.showWindow(self.window)
        cmds.window(self.window, edit=True, topLeftCorner=(100, 100))

    def refresh(self):
        for child in cmds.columnLayout(self.body, q=True, childArray=True) or []:
            cmds.deleteUI(child)
        self.rows = []
        try:
            follow, switch, pairs = discover()
            self.nodes = (follow, switch)
            axis = cmds.optionMenu(self.axis_menu, query=True, value=True)
            if not self.factors_loaded:
                for name, field in (("F_Translate_X", self.translate_factor),
                                    ("FRotateZ", self.rotate_factor)):
                    value = (cmds.getAttr(_plug(switch, name))
                             if _has_attr(switch, name) else 1.0)
                    cmds.floatFieldGrp(field, edit=True, value1=value)
                self.factors_loaded = True
            cmds.setParent(self.body)
            missing_factors = [name for name in ("F_Translate_X", "FRotateZ")
                               if not _has_attr(switch, name)]
            factor_note = ("Missing switch attributes will be created on Build: " + ", ".join(missing_factors)
                           if missing_factors else "Zero multiplier disables its contribution.")
            cmds.text(label=factor_note + " Duplicate joint targets after the first are skipped.", align="left")
            match_limits = cmds.checkBox(self.match_controller_limits, query=True, value=True)
            controller_multiplier = cmds.floatFieldGrp(
                self.translate_factor, query=True, value1=True)
            used_targets = set()
            for offset, joint in pairs:
                cmds.setParent(self.body)
                if not joint:
                    status = "NO UNIQUE JOINT MATCH"
                    duplicate = False
                else:
                    duplicate = joint in used_targets
                    used_targets.add(joint)
                    destination = _plug(joint, "rotate" + axis)
                    limits, enabled = _axis_limits(joint, axis)
                    direction = _translate_direction(joint, axis)
                    if duplicate:
                        status = "DUPLICATE TARGET; skipped"
                    elif _is_configured(offset, switch, joint, axis):
                        status = "rotate{} matches; skip".format(axis)
                    elif _source(destination):
                        status = "rotate{} has another input; replace".format(axis)
                    else:
                        status = "rotate{} ready".format(axis)
                    if not duplicate:
                        status += " | TX direction {:+.0f}".format(direction)
                        if all(enabled) and abs(limits[1] - limits[0]) < 1e-8:
                            status += " | rotation range is fixed; cannot move"
                        if match_limits:
                            mapped = _mapped_translate_limits(joint, axis, controller_multiplier)
                            if mapped is None:
                                status += " | controller TX limit unavailable: multiplier is zero"
                            else:
                                status += " | controller TX range {:.1f} to {:.1f}".format(*mapped[0])
                cmds.text(label="{}  →  {}  |  {}".format(_leaf(offset), _leaf(joint) if joint else "?", status), align="left")
                row = {"offset": offset, "joint": joint, "unlock": None,
                       "disable_limits": None, "duplicate": duplicate}
                if joint and not duplicate:
                    locked = cmds.getAttr(destination, lock=True)
                    row["unlock"] = cmds.checkBox(
                        label="Unlock selected destination {} (currently {})".format(
                            destination, "locked" if locked else "unlocked"),
                        value=False, enable=locked)
                    if any(enabled):
                        row["disable_limits"] = cmds.checkBox(
                            label="Disable rotate{} limits ({:.1f}° to {:.1f}°)".format(
                                axis, limits[0], limits[1]), value=False)
                    elif abs(limits[1] - limits[0]) < 1e-8:
                        cmds.text(label="WARNING: rotate{} range is fixed at {:.1f}°".format(
                            axis, limits[0]), align="left")
                self.rows.append(row)
        except Exception as exc:
            cmds.setParent(self.body)
            cmds.text(label="PREVIEW ERROR after {} rows: {}".format(len(self.rows), exc), align="left")

    def build(self):
        try:
            # Re-discover immediately so a stale preview cannot alter a changed scene.
            _, switch, pairs = discover()
            axis = cmds.optionMenu(self.axis_menu, query=True, value=True)
            if len(pairs) != len(self.rows):
                preview_count = len(self.rows)
                self.refresh()
                raise RuntimeError("Preview had {} rows but the scene has {} offsets. Preview refreshed; press Build again.".format(
                    preview_count, len(pairs)))
            factor_updates = (
                ("F_Translate_X", cmds.floatFieldGrp(self.translate_factor, query=True, value1=True)),
                ("FRotateZ", cmds.floatFieldGrp(self.rotate_factor, query=True, value1=True)),
            )
            for name, value in factor_updates:
                if _has_attr(switch, name):
                    plug = _plug(switch, name)
                    current = cmds.getAttr(plug)
                    if abs(current - value) > 1e-8 and (cmds.getAttr(plug, lock=True)
                            or cmds.listConnections(plug, source=True, destination=False)):
                        raise RuntimeError("Multiplier is locked or driven: " + plug)
                elif (cmds.referenceQuery(switch, isNodeReferenced=True)
                      or cmds.lockNode(switch, query=True, lock=True)[0]):
                    raise RuntimeError("Cannot add missing multiplier to referenced or locked switch: " + name)
            valid_pairs = []
            skipped_unmatched = []
            skipped_duplicates = []
            used_targets = set()
            for (offset, joint), row in zip(pairs, self.rows):
                if not joint:
                    skipped_unmatched.append(offset)
                    continue
                if joint in used_targets:
                    skipped_duplicates.append(offset)
                    continue
                used_targets.add(joint)
                valid_pairs.append((offset, joint, row))
            if not valid_pairs:
                raise RuntimeError("No uniquely matched offset-to-joint pairs are available.")
            work = [(offset, joint, row) for offset, joint, row in valid_pairs
                    if not _is_configured(offset, switch, joint, axis)]
            unlock_selected = {
                joint: bool(row["unlock"] and cmds.checkBox(row["unlock"], query=True, value=True))
                for _, joint, row in valid_pairs
            }
            limits_selected = {
                joint: bool(row["disable_limits"] and
                            cmds.checkBox(row["disable_limits"], query=True, value=True))
                for _, joint, row in valid_pairs
            }
            match_controller_limits = cmds.checkBox(
                self.match_controller_limits, query=True, value=True)
            blocked = ["locked destination " + joint + ".rotate" + axis
                       for _, joint, _ in work if cmds.getAttr(_plug(joint, "rotate" + axis), lock=True)
                       and not unlock_selected.get(joint, False)]
            if blocked:
                raise RuntimeError("Cannot build:\n" + "\n".join(blocked))
            replaced = [joint + ".rotate" + axis for _, joint, _ in work
                        if _source(_plug(joint, "rotate" + axis))]
            fixed_limits = [joint + ".rotate" + axis
                            for _, joint, _ in valid_pairs
                            if all(_axis_limits(joint, axis)[1])
                            and abs(_axis_limits(joint, axis)[0][1] - _axis_limits(joint, axis)[0][0]) < 1e-8
                            and not limits_selected.get(joint)]
            controller_limit_plan = []
            skipped_controller_limits = []
            if match_controller_limits:
                multiplier = dict(factor_updates)["F_Translate_X"]
                for offset, joint, _ in valid_pairs:
                    current_enable = _axis_limits(joint, axis)[1]
                    effective_enable = ((False, False) if limits_selected.get(joint)
                                        else current_enable)
                    mapped = _mapped_translate_limits(
                        joint, axis, multiplier, enabled_override=effective_enable)
                    if mapped is None:
                        skipped_controller_limits.append(_plug(offset, "translateX"))
                        continue
                    if (cmds.referenceQuery(offset, isNodeReferenced=True)
                            or cmds.lockNode(offset, query=True, lock=True)[0]):
                        raise RuntimeError("Cannot apply controller limits to referenced or locked offset: " + offset)
                    controller_limit_plan.append((offset, joint, mapped))
            cmds.undoInfo(openChunk=True, chunkName="BuildFingerFollowGraph")
            try:
                for _, joint, _ in valid_pairs:
                    if limits_selected.get(joint):
                        cmds.transformLimits(joint, edit=True,
                                             **{"enableRotation" + axis: (False, False)})
                for offset, _, mapped in controller_limit_plan:
                    limits, enabled, _ = mapped
                    cmds.transformLimits(offset, edit=True,
                                         translationX=limits,
                                         enableTranslationX=enabled)
                for name, value in factor_updates:
                    if not _has_attr(switch, name):
                        switch_node = _plug(switch, "message").rsplit(".", 1)[0]
                        cmds.addAttr(switch_node, longName=name, attributeType="double", defaultValue=1.0)
                    plug = _plug(switch, name)
                    cmds.setAttr(plug, channelBox=True)
                    if abs(cmds.getAttr(plug) - value) > 1e-8:
                        cmds.setAttr(plug, value)
                for offset, joint, row in work:
                    destination = _plug(joint, "rotate" + axis)
                    if cmds.getAttr(destination, lock=True) and unlock_selected.get(joint, False):
                        cmds.setAttr(destination, lock=False)
                    old_source = _source(destination)
                    if old_source:
                        cmds.disconnectAttr(old_source, destination)
                    stem = re.sub(r"[^A-Za-z0-9_]", "_", _leaf(offset))
                    tx = cmds.createNode("multiplyDivide", name=stem + "_translateX_md")
                    tx_direction = cmds.createNode("multiplyDivide", name=stem + "_translateX_direction_md")
                    rz = cmds.createNode("multiplyDivide", name=stem + "_rotateZ_md")
                    summation = cmds.createNode("plusMinusAverage", name=stem + "_rotate_sum")
                    cmds.connectAttr(_plug(offset, "translateX"), tx + ".input1X")
                    cmds.connectAttr(_plug(switch, "F_Translate_X"), tx + ".input2X")
                    cmds.connectAttr(tx + ".outputX", tx_direction + ".input1X")
                    cmds.setAttr(tx_direction + ".input2X", _translate_direction(joint, axis))
                    cmds.connectAttr(_plug(offset, "rotateZ"), rz + ".input1Y")
                    cmds.connectAttr(_plug(switch, "FRotateZ"), rz + ".input2Y")
                    cmds.connectAttr(tx_direction + ".outputX", summation + ".input1D[0]")
                    cmds.connectAttr(rz + ".outputY", summation + ".input1D[1]")
                    cmds.connectAttr(summation + ".output1D", destination)
                if cmds.checkBox(self.lock_others, query=True, value=True):
                    for _, joint, _ in valid_pairs:
                        for other_axis in ("X", "Y", "Z"):
                            if other_axis != axis:
                                cmds.setAttr(_plug(joint, "rotate" + other_axis), lock=True)
            except Exception:
                cmds.undoInfo(closeChunk=True)
                cmds.undo()
                raise
            else:
                cmds.undoInfo(closeChunk=True)
            skipped = len(valid_pairs) - len(work)
            cmds.scrollField(self.output, e=True, text="rotate{}: built/replaced {} graphs; skipped {} correct graphs, {} unmatched, {} duplicate targets. Replaced: {}. Other axes {}. Undo once to revert.".format(
                axis, len(work), skipped, len(skipped_unmatched), len(skipped_duplicates),
                ", ".join(replaced) if replaced else "none",
                "locked" if cmds.checkBox(self.lock_others, query=True, value=True) else "left unchanged"))
            if fixed_limits:
                cmds.scrollField(self.output, edit=True, text=cmds.scrollField(self.output, query=True, text=True)
                    + "\nNo motion: fixed rotation limits remain on " + ", ".join(fixed_limits))
            if controller_limit_plan:
                cmds.scrollField(self.output, edit=True, text=cmds.scrollField(self.output, query=True, text=True)
                    + "\nApplied matching translateX limits to {} controller offsets.".format(
                        len(controller_limit_plan)))
            if skipped_controller_limits:
                cmds.scrollField(self.output, edit=True, text=cmds.scrollField(self.output, query=True, text=True)
                    + "\nSkipped controller limits because F_Translate_X is zero: "
                    + ", ".join(skipped_controller_limits))
        except Exception as exc:
            cmds.scrollField(self.output, e=True, text="BUILD STOPPED\n" + str(exc))


def show_dialog():
    return Dialog()


if __name__ == "__main__":
    show_dialog()
