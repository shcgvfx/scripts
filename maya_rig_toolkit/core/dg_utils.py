"""Dependency graph inspection helpers shared by rig modules."""
from __future__ import annotations


def would_create_cycle(source_plug: str, destination_plug: str) -> bool:
    """Check whether connecting source to destination would make a plug cycle.

    Traversal is plug-level and follows world-space dependents. This avoids
    node-level false positives caused by ordinary constraint parent-inverse
    connections while still detecting a real downstream path.
    """
    import maya.api.OpenMaya as om

    selection = om.MSelectionList()
    selection.add(source_plug)
    source = selection.getPlug(0)
    selection.clear()
    selection.add(destination_plug)
    destination = selection.getPlug(0)
    iterator = om.MItDependencyGraph(
        destination,
        om.MFn.kInvalid,
        om.MItDependencyGraph.kDownstream,
        om.MItDependencyGraph.kDepthFirst,
        om.MItDependencyGraph.kPlugLevel,
        om.MItDependencyGraph.kDependsOn,
    )
    iterator.traversingOverWorldSpaceDependents = True
    while not iterator.isDone():
        if iterator.currentPlug() == source:
            return True
        iterator.next()
    return False
