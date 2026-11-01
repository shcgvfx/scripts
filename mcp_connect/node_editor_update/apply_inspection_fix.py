"""Install only the verified runtime, preserving its previous version."""
import hashlib
import shutil
from datetime import datetime
from pathlib import Path

stage = Path(__file__).resolve().parent
target = Path('C:/Users/tkd14/Documents/mca-maya-mcp/mca_maya_mcp/node_inspect_runtime.py')
expected = 'ca09409a019ae7b2149d68e29dca649b4b89ef257fc06c672d203e3162d60f6d'
if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
    raise RuntimeError('Installed runtime changed; refusing to overwrite concurrent edits')
source = stage / 'mca_maya_mcp/node_inspect_runtime.py'
compile(source.read_text(encoding='utf-8'), str(source), 'exec')
backup = target.with_name('node_inspect_runtime.py.backup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
shutil.copy2(target, backup)
shutil.copy2(source, target)
assert target.read_bytes() == source.read_bytes()
print('Updated:', target)
print('Backup:', backup)
