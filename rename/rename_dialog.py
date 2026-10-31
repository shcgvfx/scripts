# -*- coding: utf-8 -*-
"""Maya 2024: run this file in the Python Script Editor to open the dialog."""

import re
import maya.cmds as cmds


WINDOW = "mcaPrefixSuffixRenameDialog"


def add_to_selected(prefix="", suffix=""):
    """Add text to selected nodes only; return (renamed, failures)."""
    if not prefix and not suffix:
        cmds.warning("Enter a prefix or suffix.")
        return [], []
    for value in (prefix, suffix):
        if value and not re.fullmatch(r"[A-Za-z0-9_]+", value):
            cmds.warning("Use only letters A-Z, numbers and underscores.")
            return [], []

    nodes = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    if not nodes:
        cmds.warning("Select objects in the Outliner first.")
        return [], []

    # UUIDs keep parent/child selections valid as ancestor paths change.
    targets = []
    seen = set()
    for node in nodes:
        uid = cmds.ls(node, uuid=True)[0]
        if uid not in seen:
            seen.add(uid)
            targets.append(uid)

    renamed, failures = [], []
    cmds.undoInfo(openChunk=True, chunkName="Add Prefix Suffix")
    try:
        for uid in targets:
            paths = cmds.ls(uid, long=True) or []
            if not paths:
                failures.append((uid, "Node no longer exists."))
                continue
            node = paths[0]
            leaf = node.rsplit("|", 1)[-1]
            namespace, separator, base = leaf.rpartition(":")
            if not separator:
                base = leaf
            new_base = prefix + base + suffix
            if not re.match(r"^[A-Za-z_]", new_base):
                failures.append((node, "Name must start with a letter or underscore."))
                continue
            # Absolute namespace prevents moving nodes into the current namespace.
            requested = ":" + (namespace + ":" if separator else "") + new_base
            try:
                if cmds.referenceQuery(node, isNodeReferenced=True):
                    raise RuntimeError("Referenced nodes are skipped.")
                if cmds.lockNode(node, query=True, lock=True)[0]:
                    raise RuntimeError("Locked nodes are skipped.")
                actual = cmds.rename(node, requested, ignoreShape=True)
                renamed.append((node, actual))
            except RuntimeError as exc:
                failures.append((node, str(exc)))
    finally:
        cmds.undoInfo(closeChunk=True)

    for node, reason in failures:
        cmds.warning("{}: {}".format(node, reason))
    return renamed, failures


def show_dialog():
    """Open one reusable, modeless window; selection is read on Apply."""
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    window = cmds.window(WINDOW, title="Rename - Add Prefix / Suffix",
                         widthHeight=(420, 205), sizeable=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=10,
                      columnAttach=("both", 12))
    cmds.text(label="Select objects in the Outliner, then click Add.", align="left")
    prefix = cmds.textFieldGrp(label="Prefix", text="", columnWidth2=(65, 305))
    suffix = cmds.textFieldGrp(label="Suffix", text="", columnWidth2=(65, 305))
    cmds.text(label="Example: L_ + arm + _JNT  ->  L_arm_JNT", align="left")
    status = cmds.text(label="Ready. Ctrl+Z undoes one application.", align="left")

    def apply(*_):
        renamed, failures = add_to_selected(
            cmds.textFieldGrp(prefix, query=True, text=True),
            cmds.textFieldGrp(suffix, query=True, text=True))
        cmds.text(status, edit=True, label="Renamed: {}   Skipped: {}".format(
            len(renamed), len(failures)))

    cmds.button(label="Add Prefix / Suffix", height=34, command=apply)
    cmds.showWindow(window)
    return window


if __name__ == "__main__":
    show_dialog()
