"""Install the reviewed files only, preserving originals and detecting concurrent edits."""
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

stage = Path(__file__).resolve().parent
repo = Path('C:/Users/tkd14/Documents/mca-maya-mcp').resolve()
manifest = json.loads((stage / 'original_hashes.json').read_text(encoding='utf-8'))
for relative, expected in manifest.items():
    target = repo / relative
    actual = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
    if actual != expected:
        raise RuntimeError('Original changed since preparation: ' + relative)
    if not (stage / relative).is_file():
        raise RuntimeError('Missing staged file: ' + relative)
backup = repo / ('node-editor-backup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir()
shutil.copy2(stage / 'original_hashes.json', backup / 'original_hashes.json')
for relative, expected in manifest.items():
    if expected is not None:
        saved = backup / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / relative, saved)
for relative in manifest:
    shutil.copy2(stage / relative, repo / relative)
    print('Updated:', relative)
print('Originals preserved:', backup)
