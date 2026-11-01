"""Copy the reviewed doctor release into the explicitly selected MCP checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time

FILES = [
    'mca_maya_mcp/doctor.py', 'mca_maya_mcp/editor_client.py',
    'mca_maya_mcp/recover.py', 'mca_maya_mcp/recovery_maya.py',
    'tests/test_doctor.py', 'tests/test_recover.py', 'tests/test_discovery_diagnostics.py',
    'docs/doctor.md', 'README.md', 'pyproject.toml', '.gitignore',
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    args = parser.parse_args()
    target = args.repo.resolve(strict=True)
    if not (target / '.git').is_dir() or not (target / 'mca_maya_mcp/editor_client.py').is_file():
        raise RuntimeError('Target is not the expected MCP checkout')
    source = Path(__file__).resolve().parent / 'doctor_release'
    backup = Path(tempfile.mkdtemp(prefix='mca_doctor_backup_'))
    records = []
    for relative in FILES:
        staged = source / relative
        destination = (target / relative).resolve()
        if target not in destination.parents:
            raise RuntimeError('Refusing path outside selected checkout')
        if relative.endswith('.py'):
            compile(staged.read_text(encoding='utf-8'), relative, 'exec')
        if destination.exists():
            saved = backup / relative
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(destination, saved)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(staged, destination)
        records.append({'file': relative, 'sha256': hashlib.sha256(destination.read_bytes()).hexdigest()})
    (backup / 'manifest.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
    print('Installed', len(records), 'files into', target)
    print('Previous files backed up at', backup)


if __name__ == '__main__':
    main()
