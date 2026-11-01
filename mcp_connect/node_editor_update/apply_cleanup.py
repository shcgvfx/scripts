"""Apply verified cleanup and archive backups outside the MCP repository."""
import hashlib
import shutil
from datetime import datetime
from pathlib import Path

stage = Path(__file__).resolve().parent
repo = Path('C:/Users/tkd14/Documents/mca-maya-mcp').resolve()
expected = {
    'mca_maya_mcp/server.py': 'ef967a1bb71d50fdf6351813e1d67a605202a6d4ae4ad02b34411ea730779767',
    'mca_maya_mcp/node_inspect_runtime.py': '9181997455fc29fae23c0fc5ca37e0477469eaf3c0973fe0e598687e82302428',
    'pyproject.toml': '8c50a296f88372d5a3b20fbe3de693261417d407f8f3065cb581668dc17f7aca',
}
for name, digest in expected.items():
    if hashlib.sha256((repo / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError('Concurrent edit: ' + name)
archive_root = (stage.parent / 'backups').resolve()
archive = archive_root / ('inspection-cleanup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
archive.mkdir(parents=True)
for name in expected:
    saved = archive / 'before-cleanup' / name
    saved.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(repo / name, saved)
    shutil.copy2(stage / name, repo / name)
for name in ('node-editor-backup-20261030-160130-050553',
             'mca_maya_mcp/node_inspect_runtime.py.backup-20261030-162000-629602'):
    source = (repo / name).resolve()
    destination = (archive / source.name).resolve()
    if not source.is_relative_to(repo) or source == repo:
        raise RuntimeError('Invalid backup source: ' + str(source))
    if not destination.is_relative_to(archive_root):
        raise RuntimeError('Invalid backup destination: ' + str(destination))
    if source.exists():
        shutil.move(str(source), str(destination))
print('Updated:', ', '.join(expected))
print('Backups archived:', archive)
