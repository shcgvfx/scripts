"""Offline regression checks. No Maya process required."""
import runpy
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

maya = MagicMock()
cmds = maya.cmds
om = maya.api.OpenMaya
script = Path(__file__).resolve().parents[1] / "cycle_checker" / "cycle_checker_dialog.py"
with patch.dict(sys.modules, {"maya": maya, "maya.cmds": cmds, "maya.api": maya.api}):
    mod = runpy.run_path(str(script))
    sep = mod["SEPARATOR"]
    a, b, c = ("mock%d.out" % i for i in range(3))
    cmds.cycleCheck.side_effect = [[a,b,a,sep,c,b], [b,a,b,sep,b,c]]
    groups = list(mod["compare_cycles"]())
    assert [s for s, _ in groups] == ["DG + DAG scan", "DG scan", "DAG scan only"]
    assert [x.kwargs["dag"] for x in cmds.cycleCheck.call_args_list] == [False, True]
    cmds.cycleCheck.side_effect = [None]
    assert not list(mod["compare_cycles"](False))
    cmds.cycleCheck.side_effect = None
    cmds.cycleCheck.return_value = False
    monitor = mod["WarningMonitor"]()
    try:
        monitor.start()
    except RuntimeError:
        pass
    else:
        raise AssertionError("Disabled checks must be reported")
    cmds.cycleCheck.return_value = True
    mod["show_dialog"]()
    close = cmds.scriptJob.call_args.kwargs["uiDeleted"][1]
    listen = next(x.kwargs["command"] for x in cmds.button.call_args_list
                  if x.kwargs.get("label") == "Start listening")
    listen()
    capture = om.MCommandMessage.addCommandOutputCallback.call_args.args[0]
    msg = f"Cycle on '{a}' may not evaluate as expected."
    capture(msg, om.MCommandMessage.kInfo)
    capture("Unrelated", om.MCommandMessage.kWarning)
    assert not close.__self__.plugs
    for _ in range(2):
        capture(msg, om.MCommandMessage.kWarning)
    assert list(close.__self__.plugs) == [a]
    listen()
    listen()
    assert not close.__self__.plugs
    close()
    close()
    assert om.MMessage.removeCallback.call_count == 2
print("Offline cycle checker checks passed")
if len(sys.argv) == 2:
    import json
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    def flatten(groups):
        return [item for group in groups for item in [*group, sep]]
    cmds.cycleCheck.side_effect = [flatten(data[key]) for key in ("False", "True")]
    reports = list(mod["compare_cycles"]())
    paths, singles = mod["classify_reports"](reports)
    assert all(len(p)>1 for _,p in paths)
    assert len(paths)+sum(map(len,singles.values())) == len(reports)
    print(len(reports), len(paths), sum(map(len,singles.values())), len(singles))


labels = cmds.tabLayout.call_args_list[1].kwargs["tabLabel"]
assert [x[1] for x in labels] == ["Candidates", "Dependency Cycles"]
find = mod["closed_paths"]
from collections import defaultdict
graph = defaultdict(set)
parent, child, result, drive = "p.worldMatrix", "c.worldMatrix", "d.output", "p.translate"
wires = {(child, result), (result, drive)}
for x,y in wires:
    graph[x].add(y)
graph[parent].add(child)
assert not find(graph, wires)
graph[drive].add(parent)
loops = find(graph, wires)
assert len(loops)==1 and loops[0][0]==loops[0][-1] and set(loops[0])==set(graph)
graph[parent].clear()
assert not find(graph, wires)
assert not find(graph, set())
print("Tab and directed cycle tests passed")

scan = next(x.kwargs["command"] for x in cmds.button.call_args_list if x.kwargs.get("label") == "Scan")
with patch.dict(scan.__globals__, {"compare_cycles": lambda _: []}):
    for result, expected in [(([], set()), "Dependency Cycles (0)"),
                             ((loops, set()), "Dependency Cycles (1)"),
                             (([], {"unknown"}), "Dependency Cycles (0) - Partial")]:
        scan.__globals__["dependency_cycles"] = lambda *_: result
        scan()
        assert cmds.tabLayout.call_args.kwargs["tabLabel"][1] == expected
print("Tab count checks passed")
