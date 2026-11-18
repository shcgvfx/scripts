"""Export the ngSkinTools2 layer data for the current target to validation/results."""
import os
from ngSkinTools2 import api
from ngSkinTools2.api.session import session
from maya import cmds

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results_dir = os.path.join(project_root, "validation", "results")
path = os.path.join(results_dir, "ngskintools_export.json")
target = session.state.selectedSkinCluster
print("UI selectedSkinCluster:", repr(target), type(target).__name__)
print("UI layersAvailable:", session.state.layersAvailable)

# In case the ngSkinTools UI session has no target, resolve the selected mesh to its skinCluster.
if not target or not isinstance(target, str):
    selection = cmds.ls(selection=True, long=True) or []
    for item in selection:
        history = cmds.listHistory(item, pruneDagObjects=True) or []
        clusters = cmds.ls(history, type="skinCluster") or []
        if clusters:
            target = clusters[0]
            break
if not target:
    raise RuntimeError("No ngSkinTools target/selected mesh skinCluster was found")
if api.target_info.get_related_skin_cluster(target) is None:
    raise RuntimeError("Target is not a skinned mesh/skinCluster: {!r}".format(target))
os.makedirs(results_dir, exist_ok=True)
api.export_json(target, file=path)
if not os.path.isfile(path) or os.path.getsize(path) == 0:
    raise RuntimeError("Export did not create a non-empty file: {}".format(path))
print("ngSkinTools JSON export OK:", target, path, os.path.getsize(path), "bytes")
