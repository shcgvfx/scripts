# -*- coding: utf-8 -*-
"""Run in Maya 2024 or 2027 to inspect every discovered finger-follow connection."""
import json

import maya.cmds as cmds


def verify(axis="Z"):
    axis = str(axis).upper()
    if axis not in ("X", "Y", "Z"):
        raise ValueError("axis must be X, Y, or Z")
    from controller import build_finger_follow_graph_dialog as graph
    follow, switch, pairs = graph.discover()
    results = []
    for offset, joint in pairs:
        row = {"offset": offset, "joint": joint, "axis": axis, "ok": False, "errors": []}
        if not joint:
            row["errors"].append("No unique matching joint")
            results.append(row)
            continue
        configured = graph._is_configured(offset, switch, joint, axis)
        direct = cmds.listConnections(joint + ".rotate" + axis,
                                      source=True, destination=False, plugs=True) or []
        row["configured"] = configured
        row["incoming"] = direct
        if not configured:
            row["errors"].append("rotate{} graph is absent or mismatched".format(axis))
        row["ok"] = not row["errors"]
        results.append(row)
    factors = {"F_Translate_X": cmds.getAttr(switch + ".F_Translate_X"),
               "FRotateZ": cmds.getAttr(switch + ".FRotateZ")}
    warnings = [name + " is zero; its contribution will not rotate the joint"
                for name, value in factors.items() if abs(value) < 1e-12]
    report = {"status": "passed" if results and all(r["ok"] for r in results) else "failed",
              "axis": axis, "follow": follow, "switch": switch, "multipliers": factors,
              "warnings": warnings, "count": len(results), "results": results}
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    verify()
