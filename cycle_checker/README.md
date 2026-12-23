# Cycle Checker for Maya 2027

Run [cycle_checker_dialog.py](cycle_checker_dialog.py) in the Python tab of
Maya's Script Editor, or import the module and call `show_dialog()`.

## Scan a rig

1. Leave **Include DAG** enabled to check parent-child dependencies.
2. Click **Scan** to update both tabs. Select a row to select the associated
   nodes in Maya. Ambiguous names are skipped.
3. Rescan after changing the rig or opening another scene.

| Tab | What it shows |
| --- | --- |
| **Candidates** | Reports from Maya's `cycleCheck`. A report may be a fragment of a longer path. Enable **Show single-plug reports** before scanning to see those entries grouped by node. |
| **Dependency Cycles (N)** | Closed paths through connected attributes and their declared dependencies. The scanner finds one shortest return path per wire and merges duplicates that start at different points. |

**Dependency Cycles (0)** means the scan found no closed path in the graph
it could reconstruct. **Partial** means some nodes were skipped. Check the
status line for the count. Before a scan or after a scan error the tab has
no count.

## What Include DAG changes

With the option off, the scanner uses dependency graph (DG) reports and
checks connections and attribute dependencies among reported nodes.
With it on, the scanner also requests hierarchy-aware reports, includes
ancestors and models transform matrix inheritance. This affects both tabs.

For example, a child may inherit its parent's transform while its world
matrix drives the parent's translation through a decomposeMatrix node.
Checking the inherited transform can reveal the return path.

## Check a pose or animation

Optionally click **Start listening**, pose the rig or play the animation,
then click **Stop and show warnings**. Matching English cycle warnings
appear in **Candidates**. Listening does not run playback or change the
scan count. Silence alone cannot rule out a cycle.

Static dependencies may include inactive branches. Message connections
are excluded. Instancing, array elements, compound attributes, dynamic
dependencies and nodes missing from the reports can affect results.
A closed path does not prove that it executed in the current pose.
See Autodesk's [Maya 2027 cycleCheck reference](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/cycleCheck.html).

## Offline tests

From the repository root, run `python validation/verify_cycle_checker_offline.py`.
The tests use mock Maya commands and synthetic graphs. Pass a JSON report
from [the read-only audit](../validation/inspect_cycles_readonly.py) as an
optional argument to replay report grouping without opening Maya.
