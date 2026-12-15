# -*- coding: utf-8 -*-
"""Build finger control rotation graphs for matching joints in Maya.

All naming assumptions and the offset search scope are configurable from the
dialog, so rigs with other suffixes or other hierarchies can be used without
editing this file.
"""
import re

import maya.cmds as cmds

WINDOW = "FingerFollowGraphDialog"
FOLLOW = "L_finger_ctl_grp"
SWITCH = "L_arm_IK_FK_switch"
WRIST_JOINTS = ""

OFFSET_SUFFIX = "_offset"
CONTROL_SUFFIXES = "_ctl; _control"
JOINT_SUFFIX = "_drv_jnt"
IGNORE_TOKENS = "_drv; _placement; _grp"
MULTIPLIER_PREFIX = "FRotate"
OLD_GRAPH_PATTERN = r"_(?:rotate|translate)_[XYZ]_to_(?:offset_)?translate[XYZ]_md$"
NEW_NODE_PATTERN = "{control}_ctl_rotate{src}_to_joint_rotate{dst}_md"
VERSION = "configurable names v4"


def _leaf(node):
    return node.rsplit("|", 1)[-1].rsplit(":", 1)[-1]


def _split_names(value):
    return [item.strip() for item in re.split(r"[;,\n]+", value or "") if item.strip()]


def _normalize_suffix(value):
    suffix = (value or "").strip()
    if suffix and not suffix.startswith("_"):
        suffix = "_" + suffix
    return suffix


def _naming(offset_suffix=OFFSET_SUFFIX, control_suffixes=CONTROL_SUFFIXES,
            joint_suffix=JOINT_SUFFIX, ignore_tokens=IGNORE_TOKENS):
    return {
        "offset_suffix": _normalize_suffix(offset_suffix),
        "control_suffixes": [_normalize_suffix(item)
                             for item in _split_names(control_suffixes)],
        "joint_suffix": _normalize_suffix(joint_suffix),
        "ignore_tokens": [_normalize_suffix(item)
                          for item in _split_names(ignore_tokens)],
    }


def _match_suffix(leaf, suffixes):
    """Return the first suffix the leaf ends with (case-insensitive)."""
    lowered = leaf.lower()
    for suffix in suffixes:
        if suffix and lowered.endswith(suffix):
            return suffix
    return None


def _base_key(name, suffix, ignore_tokens):
    """Normalised core name: drop the role suffix and trailing ignore tokens."""
    leaf = _leaf(name).lower()
    if suffix and leaf.endswith(suffix):
        leaf = leaf[:-len(suffix)]
    changed = True
    while changed:
        changed = False
        for token in ignore_tokens:
            if token and leaf.endswith(token):
                leaf = leaf[:-len(token)]
                changed = True
    return re.sub(r"[^a-z0-9]", "", leaf)


def _resolve_many(names, label):
    result = []
    for name in names:
        matches = cmds.ls(name, long=True) or []
        if len(matches) != 1:
            raise RuntimeError("{} must resolve uniquely: {} (found {})".format(
                label, name, len(matches)))
        if matches[0] not in result:
            result.append(matches[0])
    if not result:
        raise RuntimeError("Enter at least one {}.".format(label))
    return result


def _control_for_offset(offset, naming):
    suffixes = [item for item in naming["control_suffixes"] if item]
    if not suffixes:
        return None
    descendants = cmds.listRelatives(offset, allDescendents=True,
                                     fullPath=True, type="transform") or []
    key = _base_key(offset, naming["offset_suffix"], naming["ignore_tokens"])
    candidates = []
    for node in descendants:
        matched = _match_suffix(_leaf(node), suffixes)
        if matched and _base_key(node, matched, naming["ignore_tokens"]) == key:
            candidates.append(node)
    if not candidates:
        return None
    candidates.sort(key=lambda node: node.count("|"))
    depth = candidates[0].count("|")
    nearest = [node for node in candidates if node.count("|") == depth]
    return nearest[0] if len(nearest) == 1 else None


def discover(follow_names=None, switch_name=SWITCH, wrist_names=None, naming=None,
             search_all_offsets=False):
    naming = naming or _naming()
    offset_suffix = naming["offset_suffix"]
    if not offset_suffix:
        raise RuntimeError("Enter the offset name suffix.")
    if not [item for item in naming["control_suffixes"] if item]:
        raise RuntimeError("Enter at least one control name suffix.")

    if search_all_offsets:
        follows = []
    else:
        follows = _resolve_many([FOLLOW] if follow_names is None else follow_names,
                                "FOLLOW group")
    wrists = [] if wrist_names is None else wrist_names
    switches = cmds.ls(switch_name, long=True) or []
    if len(switches) != 1:
        raise RuntimeError("SWITCH must resolve uniquely: {} (found {})".format(
            switch_name, len(switches)))
    switch = switches[0]

    if search_all_offsets:
        candidates_nodes = cmds.ls(type="transform", long=True) or []
    else:
        candidates_nodes = []
        for follow in follows:
            candidates_nodes.extend(cmds.listRelatives(
                follow, allDescendents=True, fullPath=True, type="transform") or [])
    offsets = []
    for node in candidates_nodes:
        if _leaf(node).lower().endswith(offset_suffix) and node not in offsets:
            offsets.append(node)
    if not offsets:
        raise RuntimeError(
            "No transforms ending with '{}' found {}. Tick 'Search offsets in the "
            "whole scene' if they are not under the FOLLOW group(s).".format(
                offset_suffix,
                "in the scene" if search_all_offsets else "under FOLLOW group(s)"))

    joints = cmds.ls(type="joint", long=True) or []
    if wrists:
        wrist_nodes = _resolve_many(wrists, "wrist joint")
        invalid = [node for node in wrist_nodes if cmds.nodeType(node) != "joint"]
        if invalid:
            raise RuntimeError("Wrist scope accepts joints only: " + ", ".join(invalid))
        scoped = set(wrist_nodes)
        for wrist in wrist_nodes:
            scoped.update(cmds.listRelatives(wrist, allDescendents=True,
                                             fullPath=True, type="joint") or [])
        joints = [joint for joint in joints if joint in scoped]

    joint_suffix = naming["joint_suffix"]
    if joint_suffix:
        joints = [joint for joint in joints
                  if _leaf(joint).lower().endswith(joint_suffix)]
        if not joints:
            raise RuntimeError("No joints end with suffix: " + joint_suffix)
    tokens = naming["ignore_tokens"]

    def offset_key(node):
        return _base_key(node, offset_suffix, tokens)

    def joint_key(node):
        return _base_key(node, joint_suffix, tokens)

    offset_counts = {}
    for offset in offsets:
        offset_counts[offset_key(offset)] = offset_counts.get(offset_key(offset), 0) + 1

    pairs = []
    reasons = {}
    for offset in sorted(offsets):
        control = _control_for_offset(offset, naming)
        candidates = [joint for joint in joints if joint_key(joint) == offset_key(offset)]
        if len(candidates) == 1 and offset_counts[offset_key(offset)] == 1:
            joint = candidates[0]
            pairs.append((offset, control, joint))
            reasons[offset] = ""
        else:
            pairs.append((offset, control, None))
            if offset_counts[offset_key(offset)] != 1:
                reasons[offset] = "DUPLICATE OFFSET KEY ({})".format(
                    offset_counts[offset_key(offset)])
            elif not candidates:
                reasons[offset] = "NO JOINT MATCH (joint suffix {})".format(
                    joint_suffix or "any")
            else:
                reasons[offset] = "AMBIGUOUS: {} JOINTS".format(len(candidates))
    return follows, switch, pairs, reasons


def _plug(node, attribute):
    names = cmds.ls(node, long=False) or []
    if len(names) != 1:
        raise RuntimeError("Cannot resolve unique plug {}.{}".format(node, attribute))
    return names[0] + "." + attribute


def _has_attr(node, attribute):
    names = cmds.ls(node, long=False) or []
    return len(names) == 1 and cmds.attributeQuery(attribute, node=names[0], exists=True)


def _source(plug):
    sources = cmds.listConnections(plug, source=True, destination=False, plugs=True) or []
    return sources[0] if len(sources) == 1 else None


def _upstream_source(plug):
    source = _source(plug)
    seen = set()
    while source:
        node = source.rsplit(".", 1)[0]
        if node in seen or cmds.nodeType(node) != "unitConversion":
            break
        seen.add(node)
        source = _source(node + ".input")
    return source


def _same_plug(first, second):
    if not first or not second or "." not in first or "." not in second:
        return first == second
    first_node, first_attr = first.rsplit(".", 1)
    second_node, second_attr = second.rsplit(".", 1)
    first_nodes = cmds.ls(first_node, long=True) or [first_node]
    second_nodes = cmds.ls(second_node, long=True) or [second_node]
    return first_attr == second_attr and bool(set(first_nodes) & set(second_nodes))


def _compile_pattern(pattern, label):
    if not pattern:
        return None
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise RuntimeError("Invalid {} regex: {}".format(label, exc))


def _is_old_follow_graph(source, pattern):
    if pattern is None or not source or "." not in source:
        return False
    node = source.rsplit(".", 1)[0]
    if not cmds.objExists(node) or cmds.nodeType(node) != "multiplyDivide":
        return False
    return bool(pattern.search(_leaf(node)))


def _multiplier_name(prefix, source_axis):
    return (prefix or "") + source_axis


def _node_name(pattern, control, source_axis, destination_axis):
    try:
        return pattern.format(control=_leaf(control), src=source_axis,
                              dst=destination_axis)
    except (IndexError, KeyError, ValueError):
        return "{}_ctl_rotate{}_to_joint_rotate{}_md".format(
            _leaf(control), source_axis, destination_axis)


def _is_configured(control, switch, joint, source_axis, destination_axis,
                   multiplier_attr):
    destination = _plug(joint, "rotate" + destination_axis)
    output = _upstream_source(destination)
    if not output:
        return False
    node = output.rsplit(".", 1)[0]
    if not cmds.objExists(node) or cmds.nodeType(node) != "multiplyDivide":
        return False
    factor = _plug(switch, multiplier_attr)
    return (
        cmds.getAttr(node + ".operation") == 1
        and _same_plug(output, node + ".outputX")
        and _same_plug(_upstream_source(node + ".input1X"),
                       _plug(control, "rotate" + source_axis))
        and _same_plug(_upstream_source(node + ".input2X"), factor)
    )


class Dialog:
    def __init__(self):
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        self.rows = []
        self.window = cmds.window(WINDOW, title="Finger Follow Graph - Preview [" + VERSION + "]",
                                  widthHeight=(980, 800), topLeftCorner=(100, 40))
        root = cmds.columnLayout(adjustableColumn=True, rowSpacing=6)
        cmds.text(label="ctl position matches joint; ctl.rotate × switch multiplier → jnt.rotate",
                  align="left")
        self.wrist_field = cmds.textFieldButtonGrp(
            label="Wrist joint scope (multi-select)", text=WRIST_JOINTS,
            buttonLabel="Add selected",
            buttonCommand=lambda *_: self.add_selection(self.wrist_field))
        self.follow_field = cmds.textFieldButtonGrp(
            label="FOLLOW group(s)", text=FOLLOW, buttonLabel="Add selected",
            buttonCommand=lambda *_: self.add_selection(self.follow_field))
        self.switch_field = cmds.textFieldButtonGrp(
            label="SWITCH multiplier node", text=SWITCH,
            buttonLabel="Use selected", buttonCommand=lambda *_: self.set_switch_selection())
        self.search_all_offsets = cmds.checkBox(
            label="Search offsets in the whole scene (ignore FOLLOW hierarchy)",
            value=False, changeCommand=lambda *_: self.refresh())

        cmds.text(label="Naming rules (edit when the rig uses other suffixes)",
                  align="left")
        self.offset_suffix_field = cmds.textFieldGrp(
            label="Offset name suffix", text=OFFSET_SUFFIX,
            changeCommand=lambda *_: self.refresh())
        self.control_suffix_field = cmds.textFieldGrp(
            label="Control name suffix(es)", text=CONTROL_SUFFIXES,
            changeCommand=lambda *_: self.refresh())
        self.joint_suffix_field = cmds.textFieldGrp(
            label="Joint name suffix", text=JOINT_SUFFIX,
            changeCommand=lambda *_: self.refresh())
        self.ignore_tokens_field = cmds.textFieldGrp(
            label="Ignore trailing tokens", text=IGNORE_TOKENS,
            changeCommand=lambda *_: self.refresh())
        self.multiplier_prefix_field = cmds.textFieldGrp(
            label="Multiplier attribute prefix", text=MULTIPLIER_PREFIX,
            changeCommand=lambda *_: self.source_axis_changed())
        self.old_graph_field = cmds.textFieldGrp(
            label="Old translate graph regex", text=OLD_GRAPH_PATTERN,
            changeCommand=lambda *_: self.refresh())
        self.new_node_field = cmds.textFieldGrp(
            label="New multiply node name pattern", text=NEW_NODE_PATTERN,
            changeCommand=lambda *_: self.refresh())

        cmds.rowLayout(numberOfColumns=4, adjustableColumn=2)
        cmds.text(label="CTL rotate axis:", align="left")
        self.source_axis_menu = cmds.optionMenu(changeCommand=lambda *_: self.source_axis_changed())
        for axis in "XYZ":
            cmds.menuItem(label=axis)
        cmds.optionMenu(self.source_axis_menu, edit=True, value="X")
        cmds.text(label="→ Joint rotate axis:", align="left")
        self.destination_axis_menu = cmds.optionMenu(changeCommand=lambda *_: self.refresh())
        for axis in "XYZ":
            cmds.menuItem(label=axis)
        cmds.optionMenu(self.destination_axis_menu, edit=True, value="X")
        cmds.setParent(root)

        self.multiplier_attr_field = cmds.textFieldGrp(
            label="Switch multiplier attribute (prefix + ctl rotate axis)",
            text=MULTIPLIER_PREFIX + "X", editable=False)
        self.multiplier = cmds.floatFieldGrp(
            label="Multiplier value", numberOfFields=1, value1=1.0, precision=4)
        self.match_position = cmds.checkBox(
            label="Match each ctl's world position to its jnt before building",
            value=True)
        cmds.text(label=("Rotation only changes the joint rotation. Controller translate is used "
                         "for joint-position matching, not as a rotation input."), align="left")
        cmds.scrollLayout(height=280, childResizable=True)
        self.body = cmds.columnLayout(adjustableColumn=True, rowSpacing=3)
        self.refresh()
        cmds.setParent(root)
        cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
        cmds.button(label="Refresh preview", width=180, command=lambda *_: self.refresh())
        cmds.button(label="Build graph", width=180, command=lambda *_: self.build())
        cmds.setParent(root)
        self.output = cmds.scrollField(editable=False, wordWrap=True, height=84,
                                       text="Review matched ctl/jnt pairs before building.")
        self.refresh_multiplier()
        cmds.showWindow(self.window)

    def _axis(self, field):
        return cmds.optionMenu(field, query=True, value=True)

    def _text(self, field):
        return cmds.textFieldGrp(field, query=True, text=True)

    def _read_names(self, field):
        return _split_names(cmds.textFieldButtonGrp(field, query=True, text=True))

    def _naming(self):
        return _naming(self._text(self.offset_suffix_field),
                       self._text(self.control_suffix_field),
                       self._text(self.joint_suffix_field),
                       self._text(self.ignore_tokens_field))

    def _multiplier_attr(self):
        return _multiplier_name(self._text(self.multiplier_prefix_field),
                                self._axis(self.source_axis_menu))

    def _old_pattern(self):
        return _compile_pattern(self._text(self.old_graph_field).strip(),
                                "old translate graph")

    def discover(self):
        switch_names = self._read_names(self.switch_field)
        if len(switch_names) != 1:
            raise RuntimeError("Enter exactly one SWITCH node name.")
        return discover(self._read_names(self.follow_field), switch_names[0],
                        self._read_names(self.wrist_field), self._naming(),
                        cmds.checkBox(self.search_all_offsets, query=True, value=True))

    def refresh_multiplier(self):
        attribute = self._multiplier_attr()
        cmds.textFieldGrp(self.multiplier_attr_field, edit=True, text=attribute)
        switch_names = self._read_names(self.switch_field)
        value = 1.0
        if (len(switch_names) == 1 and cmds.ls(switch_names[0], long=True)
                and _has_attr(switch_names[0], attribute)):
            value = cmds.getAttr(_plug(switch_names[0], attribute))
        cmds.floatFieldGrp(self.multiplier, edit=True, value1=value)

    def source_axis_changed(self):
        self.refresh_multiplier()
        self.refresh()

    def add_selection(self, field):
        selected = cmds.ls(selection=True, long=True) or []
        if not selected:
            cmds.scrollField(self.output, edit=True,
                             text="Select nodes, then press Add selected.")
            return
        names = self._read_names(field)
        for node in selected:
            if node not in names:
                names.append(node)
        cmds.textFieldButtonGrp(field, edit=True, text="; ".join(names))
        self.refresh()

    def set_switch_selection(self):
        selected = cmds.ls(selection=True, long=True) or []
        if len(selected) != 1:
            cmds.scrollField(self.output, edit=True,
                             text="Select exactly one multiplier node.")
            return
        cmds.textFieldButtonGrp(self.switch_field, edit=True, text=selected[0])
        self.refresh_multiplier()
        self.refresh()

    def refresh(self):
        for child in cmds.columnLayout(self.body, query=True, childArray=True) or []:
            cmds.deleteUI(child)
        self.rows = []
        try:
            _, switch, pairs, reasons = self.discover()
            self._old_pattern()
            source_axis = self._axis(self.source_axis_menu)
            destination_axis = self._axis(self.destination_axis_menu)
            multiplier_attr = self._multiplier_attr()
            cmds.textFieldGrp(self.multiplier_attr_field, edit=True, text=multiplier_attr)
            if not _has_attr(switch, multiplier_attr):
                cmds.setParent(self.body)
                cmds.text(label="Missing attribute will be created on Build: " + multiplier_attr,
                          align="left")
            used_joints = set()
            for offset, control, joint in pairs:
                duplicate = bool(joint and joint in used_joints)
                if joint:
                    used_joints.add(joint)
                if not joint:
                    status = reasons.get(offset) or "NO UNIQUE JOINT MATCH"
                elif not control:
                    status = "NO UNIQUE CTL UNDER OFFSET"
                elif duplicate:
                    status = "DUPLICATE JOINT; skipped"
                else:
                    destination = _plug(joint, "rotate" + destination_axis)
                    if _is_configured(control, switch, joint, source_axis,
                                      destination_axis, multiplier_attr):
                        status = "configured; skip"
                    elif _source(destination):
                        status = "joint rotate input exists; replace"
                    else:
                        status = "ready"
                cmds.setParent(self.body)
                cmds.text(label="{} [{}].rotate{} × {} → {}.rotate{} | {}".format(
                    _leaf(offset), _leaf(control) if control else "NO CTL", source_axis,
                    multiplier_attr, _leaf(joint) if joint else "NO JOINT",
                    destination_axis, status), align="left")
                row = {"offset": offset, "control": control, "joint": joint,
                       "unlock": None}
                if control and joint and not duplicate:
                    destination = _plug(joint, "rotate" + destination_axis)
                    locked = cmds.getAttr(destination, lock=True)
                    row["unlock"] = cmds.checkBox(
                        label="Unlock {} (currently {})".format(
                            destination, "locked" if locked else "unlocked"),
                        value=False, enable=locked)
                self.rows.append(row)
        except Exception as exc:
            cmds.setParent(self.body)
            cmds.text(label="PREVIEW ERROR: {}".format(exc), align="left")

    def build(self):
        try:
            _, switch, pairs, _ = self.discover()
            old_pattern = self._old_pattern()
            new_node_pattern = self._text(self.new_node_field) or NEW_NODE_PATTERN
            source_axis = self._axis(self.source_axis_menu)
            destination_axis = self._axis(self.destination_axis_menu)
            multiplier_attr = self._multiplier_attr()
            if not multiplier_attr:
                raise RuntimeError("Enter a multiplier attribute prefix.")
            multiplier_value = cmds.floatFieldGrp(self.multiplier, query=True, value1=True)
            preview_pairs = [(row["offset"], row["control"], row["joint"])
                             for row in self.rows]
            if pairs != preview_pairs:
                self.refresh()
                raise RuntimeError("Preview pairs changed; review the list and Build again.")

            if _has_attr(switch, multiplier_attr):
                multiplier_plug = _plug(switch, multiplier_attr)
                current = cmds.getAttr(multiplier_plug)
                if abs(current - multiplier_value) > 1e-8 and (
                        cmds.getAttr(multiplier_plug, lock=True)
                        or cmds.listConnections(multiplier_plug, source=True,
                                                destination=False)):
                    raise RuntimeError("Multiplier is locked or driven: " + multiplier_plug)
            elif (cmds.referenceQuery(switch, isNodeReferenced=True)
                  or cmds.lockNode(switch, query=True, lock=True)[0]):
                raise RuntimeError("Cannot add attribute to referenced or locked switch: "
                                   + multiplier_attr)

            valid = []
            unmatched = []
            duplicates = []
            used = set()
            for (offset, control, joint), row in zip(pairs, self.rows):
                if not joint or not control:
                    unmatched.append(offset)
                elif joint in used:
                    duplicates.append(offset)
                else:
                    used.add(joint)
                    valid.append((offset, control, joint, row))
            if not valid:
                raise RuntimeError("No uniquely matched ctl/jnt pairs are available.")

            work = [(offset, control, joint, row)
                    for offset, control, joint, row in valid
                    if not _is_configured(control, switch, joint, source_axis,
                                          destination_axis, multiplier_attr)]
            unlock = {joint: bool(row["unlock"] and
                                  cmds.checkBox(row["unlock"], query=True, value=True))
                      for _, _, joint, row in valid}
            blocked = [joint + ".rotate" + destination_axis
                       for _, _, joint, _ in work
                       if cmds.getAttr(_plug(joint, "rotate" + destination_axis), lock=True)
                       and not unlock.get(joint, False)]
            if blocked:
                raise RuntimeError("Locked joint rotate destinations need Unlock checked:\n"
                                   + "\n".join(blocked))

            match_positions = cmds.checkBox(self.match_position, query=True, value=True)
            if match_positions:
                for _, control, _, _ in valid:
                    blocked_translate = []
                    for axis in "XYZ":
                        plug = _plug(control, "translate" + axis)
                        if cmds.getAttr(plug, lock=True) or cmds.listConnections(
                                plug, source=True, destination=False):
                            blocked_translate.append(plug)
                    if blocked_translate:
                        raise RuntimeError("Cannot match ctl position; translate channels are locked/driven:\n"
                                           + "\n".join(blocked_translate))

            removed_old = []
            cmds.undoInfo(openChunk=True, chunkName="BuildFingerControlRotateGraph")
            try:
                if not _has_attr(switch, multiplier_attr):
                    switch_node = _plug(switch, "message").rsplit(".", 1)[0]
                    cmds.addAttr(switch_node, longName=multiplier_attr,
                                 attributeType="double", defaultValue=1.0)
                multiplier_plug = _plug(switch, multiplier_attr)
                cmds.setAttr(multiplier_plug, channelBox=True)
                if abs(cmds.getAttr(multiplier_plug) - multiplier_value) > 1e-8:
                    cmds.setAttr(multiplier_plug, multiplier_value)

                for _, _, joint, _ in valid:
                    for axis in "XYZ":
                        plug = _plug(joint, "translate" + axis)
                        direct = _source(plug)
                        upstream = _upstream_source(plug)
                        if not _is_old_follow_graph(upstream, old_pattern):
                            continue
                        old_node = upstream.rsplit(".", 1)[0]
                        if direct:
                            cmds.disconnectAttr(direct, plug)
                        removed_old.append(plug)
                        if not (cmds.listConnections(old_node, source=False,
                                                     destination=True, plugs=True) or []):
                            cmds.delete(old_node)

                if match_positions:
                    for _, control, joint, _ in valid:
                        cmds.matchTransform(control, joint, position=True,
                                            rotation=False, scale=False)

                for _, control, joint, row in work:
                    destination = _plug(joint, "rotate" + destination_axis)
                    if cmds.getAttr(destination, lock=True) and unlock.get(joint, False):
                        cmds.setAttr(destination, lock=False)
                    old = _source(destination)
                    if old:
                        cmds.disconnectAttr(old, destination)
                    multiply = cmds.createNode(
                        "multiplyDivide",
                        name=_node_name(new_node_pattern, control, source_axis,
                                        destination_axis))
                    cmds.connectAttr(_plug(control, "rotate" + source_axis),
                                     multiply + ".input1X")
                    cmds.connectAttr(multiplier_plug, multiply + ".input2X")
                    cmds.connectAttr(multiply + ".outputX", destination)
            except Exception:
                cmds.undoInfo(closeChunk=True)
                cmds.undo()
                raise
            else:
                cmds.undoInfo(closeChunk=True)

            cmds.scrollField(self.output, edit=True, text=(
                "ctl world position matched to jnt; ctl.rotate{} × {} → jnt.rotate{}: "
                "built/replaced {} graphs; removed {} old joint-translate graphs; "
                "skipped {} configured, {} unmatched, {} duplicate joints."
            ).format(source_axis, multiplier_attr, destination_axis, len(work),
                     len(removed_old), len(valid) - len(work), len(unmatched),
                     len(duplicates)))
        except Exception as exc:
            cmds.scrollField(self.output, edit=True, text="BUILD STOPPED\n" + str(exc))


def show_dialog():
    return Dialog()


if __name__ == "__main__":
    show_dialog()
