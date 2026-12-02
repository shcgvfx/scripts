# Cycle Checker

Maya 2027 dialog for finding dependency graph cycles in the current scene.

Run `cycle_checker_dialog.py` from Maya's Python tab, or import the module and
call `show_dialog()`. Click **Scan** to check the whole graph. The DAG option
also asks Maya to include hierarchy connections. Results are grouped by the
cycle boundaries returned by Maya and show the involved plugs. Selecting a
cycle header or plug selects its nodes in the scene.

The dialog uses Maya's `cycleCheck` command. Autodesk notes that evaluation-
time-dependent cycles may require manual inspection and some instanced IK
skeletons can produce false positives. See the [Maya 2027 cycleCheck command
reference](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/cycleCheck.html).
