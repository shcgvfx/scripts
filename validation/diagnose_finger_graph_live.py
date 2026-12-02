"""Read-only finger graph discovery against the running Maya scene.

Usage: python diagnose_finger_graph_live.py FOLLOW SWITCH WRIST_JOINT
Run with the MCA MCP Python environment.
"""
import json
from pathlib import Path
import sys
from mca_maya_mcp.editor_client import run_capture_script

if len(sys.argv) != 4:
    raise SystemExit(__doc__)
builder = Path(__file__).resolve().parents[1] / 'controller/build_finger_follow_graph_dialog.py'
code = '''import json, runpy
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QCheckBox
graph = runpy.run_path({builder!r})
follows, switch, pairs = graph['discover']([{follow!r}], {switch!r}, [{wrist!r}])
result = []
for offset, control, joint in pairs:
    result.append({{'offset': offset, 'control': control, 'joint': joint}})
widgets = []
for widget in QApplication.allWidgets():
    if widget.window().windowTitle() != 'Finger Follow Graph - Preview':
        continue
    if isinstance(widget, (QLabel, QLineEdit, QTextEdit, QPlainTextEdit)):
        text = widget.text() if isinstance(widget, (QLabel, QLineEdit)) else widget.toPlainText()
        if text:
            widgets.append({{'type': type(widget).__name__, 'name': widget.objectName(), 'text': text}})
    elif isinstance(widget, (QComboBox, QCheckBox)):
        widgets.append({{'type': type(widget).__name__, 'name': widget.objectName(),
                         'value': widget.currentText() if isinstance(widget, QComboBox) else widget.isChecked()}})
_mcp_maya_results = json.dumps({{'pairs': result, 'dialog_text': widgets}})
'''.format(builder=str(builder), follow=sys.argv[1], switch=sys.argv[2], wrist=sys.argv[3])
data = json.loads(run_capture_script(code))
rows = data['pairs']
print(json.dumps({'count': len(rows), 'matched': sum(bool(r['control'] and r['joint']) for r in rows),
                  'dialog_text': data['dialog_text']}, indent=2))
