"""Offline check for constraint/parent_constraint_pairs.py (no Maya needed).

Run from the scripts folder:  python validation/check_parent_constraint_pairs_offline.py
"""
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(os.path.dirname(HERE), 'constraint', 'parent_constraint_pairs.py')


def _stub_modules(calls):
    """Install minimal maya / PySide6 stubs and record parentConstraint calls."""
    cmds = types.ModuleType('maya.cmds')

    def parentConstraint(driver, target, maintainOffset=True):
        calls.append((driver, target, maintainOffset))
        return ['{}_parentConstraint1'.format(target.rsplit('|', 1)[-1])]

    cmds.parentConstraint = parentConstraint
    cmds.undoInfo = lambda **kwargs: calls.append(('undoInfo', kwargs))
    def ls(**kwargs):
        if kwargs.get('selection') and kwargs.get('orderedSelection'):
            raise RuntimeError('Only one of -sl/-hl/-lv flags may be specified')
        calls.append(('ls', sorted(kwargs)))
        return []

    cmds.ls = ls
    maya = types.ModuleType('maya')
    maya.cmds = cmds
    omui = types.ModuleType('maya.OpenMayaUI')
    omui.MQtUtil = types.SimpleNamespace(mainWindow=lambda: 0)
    maya.OpenMayaUI = omui

    pyside = types.ModuleType('PySide6')
    widgets = types.ModuleType('PySide6.QtWidgets')
    class _Any(object):
        """Callable that also answers any attribute access (signals, methods)."""

        def __call__(self, *args, **kwargs):
            return _Any()

        def __getattr__(self, name):
            return _Any()

    class _Stub(object):
        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, name):
            return _Any()

    for name in ('QDialog', 'QListWidget', 'QLabel', 'QPushButton', 'QWidget',
                 'QVBoxLayout', 'QHBoxLayout', 'QAbstractItemView'):
        setattr(widgets, name, type(name, (_Stub,), {}))
    widgets.QAbstractItemView.NoSelection = 0
    pyside.QtWidgets = widgets
    shiboken = types.ModuleType('shiboken6')
    shiboken.wrapInstance = lambda pointer, cls: None

    sys.modules.update({'maya': maya, 'maya.cmds': cmds, 'maya.OpenMayaUI': omui,
                        'PySide6': pyside, 'PySide6.QtWidgets': widgets, 'shiboken6': shiboken})


def main():
    calls = []
    _stub_modules(calls)
    spec = importlib.util.spec_from_file_location('parent_constraint_pairs', TARGET)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    failures = []

    pairs = module.pair_lists(['|A', '|B', '|C'], ['|a', '|b', '|c'])
    if pairs != [('|A', '|a'), ('|B', '|b'), ('|C', '|c')]:
        failures.append('pair_lists order mismatch: {!r}'.format(pairs))

    for drivers, targets in (([], ['|a']), (['|A'], []), (['|A', '|B'], ['|a']),
                             (['|A'], ['|A'])):
        try:
            module.pair_lists(drivers, targets)
        except module.PairError:
            pass
        else:
            failures.append('PairError not raised for {!r} / {!r}'.format(drivers, targets))

    calls.clear()
    created = module.apply_pairs(pairs)
    made = [c for c in calls if c[0] != 'undoInfo']
    if made != [('|A', '|a', True), ('|B', '|b', True), ('|C', '|c', True)]:
        failures.append('apply_pairs calls: {!r}'.format(made))
    if len(created) != 3:
        failures.append('apply_pairs result: {!r}'.format(created))
    if calls[0] != ('undoInfo', {'openChunk': True, 'chunkName': 'parentConstraintPairs'}) \
            or calls[-1] != ('undoInfo', {'closeChunk': True}):
        failures.append('undo chunk not opened/closed once: {!r}'.format(calls))

    calls.clear()
    module.ordered_selection()
    if calls != [('ls', ['long', 'orderedSelection'])]:
        failures.append('ordered_selection flags: {!r}'.format(calls))

    result = {'target': TARGET, 'passed': not failures, 'failures': failures}
    out = os.path.join(HERE, 'results', 'check_parent_constraint_pairs_offline.json')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    import json
    with open(out, 'w', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == '__main__':
    sys.exit(main())
