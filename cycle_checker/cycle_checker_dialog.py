# -*- coding: utf-8 -*-
"""Maya 2027 dependency-graph cycle checker dialog.

Run this file in Maya's Python tab, or import it and call show_dialog().
"""
import maya.cmds as cmds


WINDOW = "mcaCycleCheckerDialog"
SEPARATOR = "__MCA_CYCLE_CHECKER_CYCLE_BOUNDARY_7F31__"


def scan_cycles(include_dag=True):
    """Return cycle groups as lists of plugs reported by Maya."""
    result = cmds.cycleCheck(all=True, list=True, listSeparator=SEPARATOR,
                             dag=bool(include_dag)) or []
    groups, current = [], []
    for item in result:
        if item == SEPARATOR:
            if current:
                groups.append(current)
                current = []
        else:
            current.append(str(item))
    if current:
        groups.append(current)
    return groups


def _nodes_for_plugs(plugs):
    nodes = []
    for plug in plugs:
        node = plug.split(".", 1)[0]
        matches = cmds.ls(node, long=True) or []
        if matches:
            resolved = matches[0]
            if resolved not in nodes:
                nodes.append(resolved)
    return nodes


def show_dialog():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)

    window = cmds.window(WINDOW, title="Cycle Checker", sizeable=True,
                         widthHeight=(540, 430), minimizeButton=True,
                         maximizeButton=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=7, columnAttach=("both", 10))
    cmds.text(label="Scan the scene dependency graph for cycles.", align="left")
    dag_option = cmds.checkBox(label="Include DAG hierarchy connections", value=True)
    status = cmds.text(label="Click Scan to inspect the current scene.", align="left")
    results = cmds.textScrollList(numberOfRows=18, allowMultiSelection=True)
    rows = []

    def scan(*_):
        rows[:] = []
        cmds.textScrollList(results, edit=True, removeAll=True)
        cmds.text(status, edit=True, label="Scanning scene...")
        cmds.refresh()
        try:
            groups = scan_cycles(cmds.checkBox(dag_option, query=True, value=True))
            for index, plugs in enumerate(groups, 1):
                nodes = _nodes_for_plugs(plugs)
                rows.append(nodes)
                cmds.textScrollList(results, edit=True,
                                    append="Cycle {} ({} plugs, {} nodes)".format(
                                        index, len(plugs), len(nodes)))
                for plug in plugs:
                    cmds.textScrollList(results, edit=True, append="    " + plug)
            if groups:
                cmds.text(status, edit=True, label="Found {} cycle group(s). Select a row to highlight its nodes.".format(len(groups)))
            else:
                cmds.text(status, edit=True, label="No cycles reported by Maya.")
        except Exception as exc:
            cmds.text(status, edit=True, label="Cycle scan failed: {}".format(exc))

    def select_cycle(*_):
        selected = cmds.textScrollList(results, query=True, selectItem=True) or []
        nodes = []
        for label in selected:
            if label.startswith("Cycle "):
                try:
                    index = int(label.split()[1]) - 1
                    if 0 <= index < len(rows):
                        nodes.extend(rows[index])
                except (ValueError, IndexError):
                    pass
            else:
                node = label.strip().split(".", 1)[0]
                nodes.extend(_nodes_for_plugs([node]))
        nodes = list(dict.fromkeys(nodes))
        if nodes:
            cmds.select(nodes, replace=True, noExpand=True)

    # Replace initial callback now that both controls and row data exist.
    cmds.textScrollList(results, edit=True, selectCommand=select_cycle)
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=1, columnWidth2=(350, 150))
    cmds.button(label="Scan", height=30, command=scan)
    cmds.button(label="Close", height=30, command=lambda *_: cmds.deleteUI(WINDOW))
    cmds.setParent("..")
    cmds.showWindow(window)
    return window


if __name__ == "__main__":
    show_dialog()
