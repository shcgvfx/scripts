"""Pairwise parent constraint tool for Maya 2027.

Select the drivers in order, store them, then select the targets in the same
order and apply. Pairs are matched 1:1 by selection order (A-A, B-B, C-C) and
every constraint is created with maintain offset on.

In Maya's Python Script Editor:
    import sys
    sys.path.append(r'FULL_PATH/scripts')
    from constraint import parent_constraint_pairs
    parent_constraint_pairs.show()
"""
import maya.cmds as cmds
from maya import OpenMayaUI
from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class PairError(ValueError):
    """Raised when the stored drivers and the current targets cannot be paired."""


def ordered_selection():
    """Selected transform-like nodes in selection order, as long paths."""
    # orderedSelection cannot be combined with selection: Maya rejects the pair
    # with "Only one of -sl/-hl/-lv flags may be specified".
    return cmds.ls(orderedSelection=True, long=True) or []


def pair_lists(drivers, targets):
    """Match drivers and targets 1:1 by order.

    Returns a list of (driver, target) tuples. Raises PairError when the two
    lists cannot be paired without guessing which item belongs to which.
    """
    drivers = list(drivers)
    targets = list(targets)
    if not drivers:
        raise PairError('No drivers stored. Select the drivers and press Load Drivers first.')
    if not targets:
        raise PairError('No targets selected. Select the targets in the same order as the drivers.')
    if len(drivers) != len(targets):
        raise PairError('Count mismatch: {} driver(s) vs {} target(s).'.format(len(drivers), len(targets)))
    pairs = []
    for driver, target in zip(drivers, targets):
        if driver == target:
            raise PairError('Driver and target are the same node: {}'.format(driver))
        pairs.append((driver, target))
    return pairs


def apply_pairs(pairs, maintain_offset=True):
    """Create one parent constraint per pair and return the created nodes.

    The whole batch runs inside a single undo chunk, so one Ctrl+Z removes it.
    """
    created = []
    cmds.undoInfo(openChunk=True, chunkName='parentConstraintPairs')
    try:
        for driver, target in pairs:
            constraint = cmds.parentConstraint(driver, target, maintainOffset=maintain_offset)
            created.append(constraint[0] if isinstance(constraint, (list, tuple)) else constraint)
    finally:
        cmds.undoInfo(closeChunk=True)
    return created


def apply_from_selection(drivers, maintain_offset=True):
    """Pair the stored drivers with the current selection and apply."""
    pairs = pair_lists(drivers, ordered_selection())
    return apply_pairs(pairs, maintain_offset=maintain_offset)


def _maya_main_window():
    pointer = OpenMayaUI.MQtUtil.mainWindow()
    return wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None


class ParentConstraintPairsDialog(QtWidgets.QDialog):
    """Two-step dialog: load drivers, then select targets and apply."""

    def __init__(self, parent=None):
        super(ParentConstraintPairsDialog, self).__init__(parent or _maya_main_window())
        self.setWindowTitle('Parent Constraint Pairs')
        self.setObjectName('parentConstraintPairsDialog')
        self.drivers = []

        self.driver_list = QtWidgets.QListWidget()
        self.driver_list.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.status = QtWidgets.QLabel('Select the drivers in order, then press Load Drivers.')
        self.status.setWordWrap(True)

        load_button = QtWidgets.QPushButton('Load Drivers')
        load_button.clicked.connect(self.load_drivers)
        apply_button = QtWidgets.QPushButton('Apply to Selected Targets')
        apply_button.clicked.connect(self.apply)
        clear_button = QtWidgets.QPushButton('Clear')
        clear_button.clicked.connect(self.clear)

        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(load_button)
        buttons.addWidget(apply_button)
        buttons.addWidget(clear_button)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel('Drivers (selection order):'))
        layout.addWidget(self.driver_list)
        layout.addLayout(buttons)
        layout.addWidget(self.status)

    def load_drivers(self):
        selection = ordered_selection()
        if not selection:
            self.status.setText('Nothing selected. Select the drivers in order first.')
            return
        self.drivers = selection
        self.driver_list.clear()
        for index, node in enumerate(self.drivers, start=1):
            self.driver_list.addItem('{}. {}'.format(index, node.rsplit('|', 1)[-1]))
        self.status.setText('{} driver(s) stored. Now select the targets in the same order '
                            'and press Apply.'.format(len(self.drivers)))

    def apply(self):
        try:
            created = apply_from_selection(self.drivers)
        except (PairError, RuntimeError) as exc:
            self.status.setText(str(exc))
            return
        self.status.setText('Created {} parent constraint(s) with maintain offset.'.format(len(created)))

    def clear(self):
        self.drivers = []
        self.driver_list.clear()
        self.status.setText('Select the drivers in order, then press Load Drivers.')


_dialog = None


def show():
    """Open (or raise) the dialog."""
    global _dialog
    if _dialog is None:
        _dialog = ParentConstraintPairsDialog()
    _dialog.show()
    _dialog.raise_()
    _dialog.activateWindow()
    return _dialog
show()