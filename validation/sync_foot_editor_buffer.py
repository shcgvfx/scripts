"""Synchronize only the requested controller's open MCA tabs with its disk file."""
import hashlib
import json
from pathlib import Path
from mca_core import editor_api

target = Path(ARGUMENTS[0]).resolve()
text = target.read_text(encoding='utf-8')
panel = editor_api._panel
results = []
if panel and not any(path and Path(path).resolve()==target for editor,name,path in panel._group_container.all_editors()):
    opened = editor_api.get_api().open_file(str(target))
    if not opened.get('success'):
        raise RuntimeError(str(opened))
for editor,name,path in panel._group_container.all_editors() if panel else []:
    if path and Path(path).resolve()==target:
        old = editor.toPlainText()
        if old!=text:
            backup = Path(__file__).resolve().parent/'results/align_foot_editor_buffer_before_sync.py.txt'
            backup.write_text(old,encoding='utf-8')
            editor.setPlainText(text)
            panel._write_file(editor,str(target))
        results.append({'path':str(target),'buffer_matches_disk':editor.toPlainText()==target.read_text(encoding='utf-8')})
_mcp_maya_results = json.dumps({'tabs':results,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
