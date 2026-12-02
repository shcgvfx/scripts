"""Undo chunk helper. It does not claim database-style rollback semantics."""
from contextlib import contextmanager

@contextmanager
def undo_chunk(cmds, label: str):
    cmds.undoInfo(openChunk=True, chunkName=label)
    try:
        yield
    finally:
        cmds.undoInfo(closeChunk=True)
