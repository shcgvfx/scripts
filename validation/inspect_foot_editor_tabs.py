"""Read editor tab identity and foot-script markers, without exposing content."""
import json
from mca_core import editor_api
panel = editor_api._panel
_mcp_maya_results = json.dumps([{'name':name,'path':path,
    'foot_alignment_code':'def align_foot_rig(' in editor.toPlainText(),
    'has_selection_loader':'def selection_inputs(' in editor.toPlainText()}
    for editor,name,path in panel._group_container.all_editors()] if panel else [])
