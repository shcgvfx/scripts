# -*- coding: utf-8 -*-
"""Maya 2027 dependency-graph cycle checker dialog.

Run this file in Maya's Python tab, or import it and call show_dialog().
"""
import re
import maya.cmds as cmds


WINDOW = "CycleCheckerDialog"
SEPARATOR = "__CYCLE_CHECKER_CYCLE_BOUNDARY_7F31__"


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


def _key(plugs):
    # Ignore the starting point, but preserve traversal direction and indices.
    path = tuple(plugs)
    # Maya can also return partial paths. Never rotate those.
    if len(path) < 2 or path[0] != path[-1]:
        return path
    path = path[:-1]
    first = min(path)
    return min(path[i:] + path[:i] for i, p in enumerate(path) if p == first) + (first,)


def compare_cycles(include_dag=True):
    dg = {_key(g): g for g in scan_cycles(False)}
    combined = {_key(g): g for g in scan_cycles(True)} if include_dag else {}
    for key, group in dg.items():
        yield ("DG + DAG scan" if key in combined else "DG scan"), group
    for key, group in combined.items():
        if key not in dg:
            yield "DAG scan only", group


def _paths(node):
    return sorted(set(cmds.ls(node, long=True, allPaths=True) or []))


def classify_reports(groups):
    paths, singles = [], {}
    for source, plugs in groups:
        if len(plugs) == 1:
            singles.setdefault((source, plugs[0].split(".", 1)[0]), []).append(plugs[0])
        else:
            paths.append((source, plugs))
    return paths, singles


_WARNING = re.compile(r"""\bCycle on ['"]([^'"]+\.[^'"]+)['"] may not evaluate as expected""", re.I)


class WarningMonitor:
    def __init__(self):
        self.callback = None
        self.plugs = {}

    def start(self):
        from maya.api import OpenMaya as om
        if self.callback is not None:
            return
        if not cmds.cycleCheck(query=True, evaluation=True):
            raise RuntimeError("Evaluation cycle checking is disabled in Maya.")

        def capture(message, kind, *_):
            if kind == om.MCommandMessage.kWarning:
                for plug in _WARNING.findall(message):
                    self.plugs[plug] = None

        self.plugs.clear()
        self.callback = om.MCommandMessage.addCommandOutputCallback(capture)

    def stop(self, *_):
        if self.callback is not None:
            from maya.api import OpenMaya as om
            om.MMessage.removeCallback(self.callback)
            self.callback = None


def closed_paths(graph, wires):
    """Find one shortest return per real connection, ignoring isolated DAG edges."""
    from collections import deque
    loops = {}
    for src, dst in sorted(wires):
        queue = deque([dst])
        prev = {dst: None}
        while queue and src not in prev:
            cur = queue.popleft()
            for nxt in sorted(graph.get(cur, ())):
                if nxt not in prev:
                    prev[nxt] = cur
                    queue.append(nxt)
        if src in prev:
            path = [src]
            while path[-1] != dst:
                path.append(prev[path[-1]])
            path = [src] + path[::-1]
            loops[_key(path)] = path
    return list(loops.values())


def dependency_cycles(reports, dag):
    from collections import defaultdict
    from maya.api import OpenMaya as om
    graph = defaultdict(set)
    wires, nodes, skipped = set(), set(), set()
    for name in {p.split(".", 1)[0] for _, group in reports for p in group}:
        paths = _paths(name)
        if len(paths) != 1:
            skipped.add(name)
            continue
        node = paths[0]
        nodes.add(node)
        while dag and "|" in node:
            node = node.rsplit("|", 1)[0]
            if node:
                nodes.add(node)

    def resolve(obj):
        if obj.hasFn(om.MFn.kDagNode):
            fn = om.MFnDagNode(obj)
            if fn.isInstanced(True):
                return None
            return fn.fullPathName()
        return om.MFnDependencyNode(obj).name()

    def attr(plug):
        return plug.partialName(includeNonMandatoryIndices=True, includeInstancedIndices=True,
                                useFullAttributePath=True, useLongNames=True)

    functions = {}
    inputs, outputs = defaultdict(dict), defaultdict(dict)
    for node in sorted(nodes):
        try:
            sel = om.MSelectionList()
            sel.add(node)
            obj = sel.getDependNode(0)
            if resolve(obj) != node:
                skipped.add(node)
                continue
            fn = om.MFnDependencyNode(obj)
            functions[node] = fn
            for dst in fn.getConnections():
                if not dst.isDestination or dst.attribute().hasFn(om.MFn.kMessageAttribute):
                    continue
                for src in dst.connectedTo(True, False):
                    owner = resolve(src.node())
                    if owner not in nodes or src.attribute().hasFn(om.MFn.kMessageAttribute):
                        continue
                    a, b = attr(src), attr(dst)
                    x, y = owner+"."+a, node+"."+b
                    graph[x].add(y)
                    wires.add((x, y))
                    inputs[node][b] = dst.attribute()
                    outputs[owner][a] = src.attribute()
            if dag and node.startswith("|") and obj.hasFn(om.MFn.kTransform):
                prefix = node + "."
                parent = node.rsplit("|", 1)[0]
                world = prefix+"worldMatrix[0]"
                graph[prefix+"matrix"].add(world)
                graph[world].add(prefix+"worldInverseMatrix[0]")
                graph[prefix+"offsetParentMatrix"].add(prefix+"parentMatrix[0]")
                graph[prefix+"parentMatrix[0]"].update([world, prefix+"parentInverseMatrix[0]"])
                if parent and cmds.getAttr(prefix+"inheritsTransform"):
                    graph[parent+".worldMatrix[0]"].add(prefix+"parentMatrix[0]")
                outputs[node]["matrix"] = fn.attribute("matrix")
        except (RuntimeError, ValueError, TypeError):
            skipped.add(node)

    for node, plugs in inputs.items():
        for name, obj in plugs.items():
            try:
                affected = functions[node].getAffectedAttributes(obj)
                for out, output in outputs[node].items():
                    if output in affected:
                        graph[node+"."+name].add(node+"."+out)
            except (RuntimeError, ValueError, TypeError):
                skipped.add(node)
    return closed_paths(graph, wires), skipped


def show_dialog():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)

    monitor = WarningMonitor()
    window = cmds.window(WINDOW, title="Cycle Checker", sizeable=True,
                         widthHeight=(640, 510), closeCommand=monitor.stop)
    cmds.scriptJob(uiDeleted=[window, monitor.stop], runOnce=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=7, columnAttach=("both", 10))
    dag = cmds.checkBox(label="Include DAG hierarchy connections (compare OFF / ON)", value=True)
    details = cmds.checkBox(label="Show single-plug reports grouped by node on next scan", value=False)
    cmds.text(label="Scan updates both tabs. Start listening is optional.")
    status = cmds.text(label="Click Scan to inspect the current scene.", align="left")
    tabs = cmds.tabLayout()
    first = cmds.columnLayout(adjustableColumn=True)
    results = cmds.textScrollList(numberOfRows=17, allowMultiSelection=True)
    cmds.setParent("..")
    second = cmds.columnLayout(adjustableColumn=True)
    cmds.text(label="These paths form loops. Some may be inactive in the current pose.")
    verified = cmds.textScrollList(numberOfRows=17, allowMultiSelection=True)
    cmds.setParent("..")
    cmds.tabLayout(tabs, edit=True, tabLabel=((first, "Candidates"), (second, "Dependency Cycles")))
    cmds.setParent("..")
    loop_rows = []
    rows = []
    static_count = 0

    def clear():
        cmds.tabLayout(tabs, edit=True, tabLabel=(second, "Dependency Cycles"))
        loop_rows.clear()
        cmds.textScrollList(verified, edit=True, removeAll=True)
        rows.clear()
        cmds.textScrollList(results, edit=True, removeAll=True)

    def add(label, plugs):
        cmds.textScrollList(results, edit=True, append=label)
        rows.append(plugs)

    def scan(*_):
        nonlocal static_count
        if monitor.callback is not None:
            return
        clear()
        static_count = 0
        try:
            include = cmds.checkBox(dag, query=True, value=True)
            reports = list(compare_cycles(include))
            groups, singles = classify_reports(reports)
            loops, skipped = dependency_cycles(reports, include)
            for number, loop in enumerate(loops, 1):
                loop_rows.append(loop)
                cmds.textScrollList(verified, edit=True, append=f"Cycle {number} ({len(loop)-1} steps)")
                for item in loop:
                    loop_rows.append([item])
                    cmds.textScrollList(verified, edit=True, append="    " + item)
            paths = {}
            for index, (source, plugs) in enumerate(groups, 1):
                for plug in plugs:
                    node = plug.split(".", 1)[0]
                    if node not in paths:
                        paths[node] = _paths(node)
                ambiguous = any(len(paths[p.split(".", 1)[0]]) != 1 for p in plugs)
                note = " | Check instance / name" if ambiguous else ""
                kind = "Closed path" if plugs[0] == plugs[-1] else "Unverified fragment"
                add(f"{kind} {index} | {source}{note}", plugs)
                for plug in plugs:
                    add("    " + plug, [plug])
            if cmds.checkBox(details, query=True, value=True):
                for (source, node), plugs in singles.items():
                    add(f"Single plugs | {source} | {node} ({len(plugs)})", plugs)
                    for plug in plugs:
                        add("    " + plug, [plug])
            static_count = len(rows)
            count = sum(map(len, singles.values()))
            suffix = " - Partial" if skipped else ""
            cmds.tabLayout(tabs, edit=True, tabLabel=(second, f"Dependency Cycles ({len(loops)}){suffix}"))
            cmds.text(status, edit=True, label=f"{len(groups)} multi-plug reports, {count} single plugs. Cycles: {len(loops)}. Skipped nodes: {len(skipped)}.")
        except Exception as exc:
            clear()
            cmds.text(status, edit=True, label=f"Scan failed: {exc}")

    def listen(*_):
        try:
            if monitor.callback is None:
                monitor.start()
                while len(rows) > static_count:
                    cmds.textScrollList(results, edit=True, removeIndexedItem=len(rows))
                    rows.pop()
                cmds.button(scan_button, edit=True, enable=False)
                cmds.button(listen_button, edit=True, label="Stop and show warnings")
                label = "Listening for English cycle warnings. Play or pose the rig now."
            else:
                monitor.stop()
                cmds.button(scan_button, edit=True, enable=True)
                cmds.button(listen_button, edit=True, label="Start listening")
                for plug in sorted(monitor.plugs):
                    add("Cycle warning | " + plug, [plug])
                cmds.tabLayout(tabs, edit=True, selectTab=first)
                if monitor.plugs:
                    cmds.textScrollList(results, edit=True, showIndexedItem=static_count + 1)
                label = f"{len(monitor.plugs)} warned plugs. No warning does not rule out a cycle."
            cmds.text(status, edit=True, label=label)
        except Exception as exc:
            cmds.text(status, edit=True, label=f"Monitor error: {exc}")

    def select_cycle(control, data):
        indices = cmds.textScrollList(control, query=True, selectIndexedItem=True) or []
        names = dict.fromkeys(p.split(".", 1)[0] for i in indices for p in data[i-1])
        nodes = []
        for name in names:
            matches = _paths(name)
            if len(matches) != 1:
                cmds.warning(f"Skipping ambiguous or missing node: {name}")
                continue
            nodes.append(matches[0])
        if nodes:
            cmds.select(nodes, replace=True, noExpand=True)

    cmds.textScrollList(results, edit=True, selectCommand=lambda *_: select_cycle(results, rows))
    cmds.textScrollList(verified, edit=True, selectCommand=lambda *_: select_cycle(verified, loop_rows))
    cmds.rowLayout(numberOfColumns=3, adjustableColumn=1, columnWidth3=(300, 210, 100))
    scan_button = cmds.button(label="Scan", height=30, command=scan)
    listen_button = cmds.button(label="Start listening", height=30, command=listen)
    cmds.button(label="Close", height=30, command=lambda *_: cmds.deleteUI(window))
    cmds.setParent("..")
    cmds.showWindow(window)
    return window


if __name__ == "__main__":
    show_dialog()
