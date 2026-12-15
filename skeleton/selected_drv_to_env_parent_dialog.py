"""Connect selected driver joints to matching joints under an env root.

Load the env root first, then select drivers and load them. Compare and check
individual READY rows before applying. No source constraint is required.
"""
import maya.cmds as cmds
from maya import OpenMayaUI
from PySide6 import QtCore, QtWidgets
from shiboken6 import wrapInstance


def short(node):
    return node.rsplit('|', 1)[-1]


def joints_under(node):
    """Return the node itself (when a joint) plus every descendant joint."""
    joints = cmds.listRelatives(node, allDescendents=True, fullPath=True, type='joint') or []
    if cmds.nodeType(node) == 'joint':
        joints.append((cmds.ls(node, long=True) or [node])[0])
    return list(dict.fromkeys(joints))


def compare(root, drivers, source_suffix, env_suffix):
    if not root or not cmds.objExists(root):
        raise ValueError('Load a valid env root.')
    if not source_suffix:
        raise ValueError('Driver suffix cannot be empty.')
    joints = cmds.listRelatives(root, allDescendents=True, fullPath=True, type='joint') or []
    if cmds.nodeType(root) == 'joint':
        joints.append((cmds.ls(root, long=True) or [root])[0])
    names = {}
    for node in joints:
        names.setdefault(short(node), []).append(node)
    rows = []
    for driver in drivers:
        found = cmds.ls(driver, long=True, type='joint') or []
        name = short(driver)
        matches = names.get(name[:-len(source_suffix)] + env_suffix, []) if name.endswith(source_suffix) else []
        target = matches[0] if len(matches) == 1 else ''
        status, reason = 'READY', ''
        if len(found) != 1:
            status, reason = 'SKIP', 'Driver missing or ambiguous'
        elif not name.endswith(source_suffix):
            status, reason = 'SKIP', 'Driver suffix does not match'
        elif len(matches) != 1:
            status, reason = 'SKIP', 'Env matches: {}'.format(len(matches))
        elif driver == target or driver.startswith(target + '|'):
            status, reason = 'SKIP', 'Possible hierarchy cycle'
        else:
            existing = cmds.listRelatives(target, children=True, fullPath=True, type='parentConstraint') or []
            for node in existing:
                targets = cmds.parentConstraint(node, q=True, targetList=True) or []
                targets = [(cmds.ls(n, long=True) or [n])[0] for n in targets]
                if driver in targets:
                    status, reason = 'SKIP', 'Already connected: ' + short(node)
                    break
            if status == 'READY':
                blocked = []
                if any(cmds.lockNode(target, q=True, lock=True) or []):
                    blocked.append('node locked')
                for attr in ('translate', 'rotate'):
                    for axis in ('', 'X', 'Y', 'Z'):
                        plug = target + '.' + attr + axis
                        if cmds.getAttr(plug, lock=True) or cmds.listConnections(plug, source=True, destination=False):
                            blocked.append(attr + axis)
                if blocked:
                    status, reason = 'SKIP', 'Locked or connected: ' + ', '.join(blocked)
        rows.append(dict(driver=driver, target=target, status=status, reason=reason))
    return rows


class Dialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('selectedDrvToEnvParentConstraintDialog')
        self.setWindowTitle('Selected Drivers to Env - Parent Constraint')
        self.resize(1000, 600)
        self.drivers = []
        self.rows = []
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QGridLayout()
        layout.addLayout(form)
        self.root = QtWidgets.QLineEdit()
        self.root.setReadOnly(True)
        self.source_suffix = QtWidgets.QLineEdit('_drv_jnt')
        self.env_suffix = QtWidgets.QLineEdit('_env')
        form.addWidget(QtWidgets.QLabel('Env root'), 0, 0)
        form.addWidget(self.root, 0, 1)
        button = QtWidgets.QPushButton('Load selected env')
        button.clicked.connect(self.load_root)
        form.addWidget(button, 0, 2)
        self.skeleton = QtWidgets.QLineEdit()
        self.skeleton.setReadOnly(True)
        form.addWidget(QtWidgets.QLabel('Skeleton root'), 1, 0)
        form.addWidget(self.skeleton, 1, 1)
        button = QtWidgets.QPushButton('Load selected skeleton')
        button.clicked.connect(self.load_skeleton)
        form.addWidget(button, 1, 2)
        form.addWidget(QtWidgets.QLabel('Driver suffix'), 2, 0)
        form.addWidget(self.source_suffix, 2, 1)
        form.addWidget(QtWidgets.QLabel('Env suffix'), 3, 0)
        form.addWidget(self.env_suffix, 3, 1)
        button = QtWidgets.QPushButton('Load selected drv joints')
        button.clicked.connect(self.load_drivers)
        form.addWidget(button, 4, 1)
        self.driver_label = QtWidgets.QLabel('0 joints loaded')
        form.addWidget(self.driver_label, 4, 2)
        self.offset = QtWidgets.QCheckBox('Maintain offset (preserve current pose)')
        self.offset.setChecked(True)
        layout.addWidget(self.offset)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(['Apply', 'Status', 'Driver -> Env', 'Details'])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        self.info = QtWidgets.QLabel('Load the env root and the skeleton root (or selected driver joints), then compare.')
        layout.addWidget(self.info)
        buttons = QtWidgets.QHBoxLayout()
        layout.addLayout(buttons)
        for label, callback in [('Compare', self.scan), ('Check all', self.check_all), ('Uncheck all', self.uncheck_all), ('Apply checked', self.apply), ('Close', self.close)]:
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(callback)
            buttons.addWidget(button)

    def load_root(self):
        selection = cmds.ls(selection=True, long=True) or []
        if len(selection) != 1 or cmds.nodeType(selection[0]) not in ('joint', 'transform'):
            QtWidgets.QMessageBox.warning(self, 'Selection', 'Select one env root joint or group.')
            return
        self.root.setText(selection[0])

    def load_skeleton(self):
        selection = cmds.ls(selection=True, long=True) or []
        if len(selection) != 1 or cmds.nodeType(selection[0]) not in ('joint', 'transform'):
            QtWidgets.QMessageBox.warning(self, 'Selection', 'Select one skeleton root joint or group.')
            return
        joints = joints_under(selection[0])
        if not joints:
            QtWidgets.QMessageBox.warning(self, 'Selection', 'No joints found under the selected skeleton root.')
            return
        self.skeleton.setText(selection[0])
        self.set_drivers(joints, 'skeleton hierarchy')

    def set_drivers(self, joints, mode):
        self.drivers = list(dict.fromkeys(joints))
        self.driver_label.setText('{} joints loaded ({})'.format(len(self.drivers), mode))

    def load_drivers(self):
        selection = cmds.ls(selection=True, long=True, type='joint') or []
        if not selection:
            QtWidgets.QMessageBox.warning(self, 'Selection', 'Select one or more driver joints.')
            return
        self.skeleton.setText('')
        self.set_drivers(selection, 'selected joints')

    def parameters(self):
        return (self.root.text(), tuple(self.drivers), self.source_suffix.text(), self.env_suffix.text(), self.skeleton.text())

    def scan(self):
        try:
            if not self.drivers:
                raise ValueError('Load at least one driver joint.')
            self.rows = compare(*self.parameters()[:4])
        except Exception as exc:
            self.rows = []
            self.table.setRowCount(0)
            QtWidgets.QMessageBox.warning(self, 'Compare failed', str(exc))
            return
        self.snapshot = self.parameters()
        self.table.setRowCount(len(self.rows))
        for index, row in enumerate(self.rows):
            item = QtWidgets.QTableWidgetItem()
            item.setFlags(QtCore.Qt.ItemIsEnabled | (QtCore.Qt.ItemIsUserCheckable if row['status'] == 'READY' else QtCore.Qt.NoItemFlags))
            item.setCheckState(QtCore.Qt.Unchecked)
            self.table.setItem(index, 0, item)
            names = '{} -> {}'.format(short(row['driver']), short(row['target']) if row['target'] else '-')
            details = 'Driver: {}\nEnv: {}{}'.format(row['driver'], row['target'] or '-', '\n' + row['reason'] if row['reason'] else '')
            for column, value in enumerate((row['status'], names, details), 1):
                item = QtWidgets.QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(index, column, item)
        self.table.resizeRowsToContents()
        self.info.setText('{} selected joints; {} ready. Check rows to apply.'.format(len(self.rows), sum(r['status'] == 'READY' for r in self.rows)))

    def check_all(self):
        for index, row in enumerate(self.rows):
            if row['status'] == 'READY':
                self.table.item(index, 0).setCheckState(QtCore.Qt.Checked)

    def uncheck_all(self):
        for index, row in enumerate(self.rows):
            if row['status'] == 'READY':
                self.table.item(index, 0).setCheckState(QtCore.Qt.Unchecked)

    def apply(self):
        if not self.rows or getattr(self, 'snapshot', None) != self.parameters():
            QtWidgets.QMessageBox.warning(self, 'Compare required', 'Compare after changing the root, drivers or suffixes.')
            return
        selected = [row for i, row in enumerate(self.rows) if row['status'] == 'READY' and self.table.item(i, 0).checkState() == QtCore.Qt.Checked]
        if not selected:
            QtWidgets.QMessageBox.information(self, 'No selection', 'Check one or more READY rows.')
            return
        created, skipped = [], []
        cmds.undoInfo(openChunk=True, chunkName='Selected Drivers to Env Parent Constraint')
        try:
            for row in selected:
                try:
                    current = compare(self.root.text(), [row['driver']], self.source_suffix.text(), self.env_suffix.text())[0]
                    if current['status'] != 'READY' or current['target'] != row['target']:
                        skipped.append(short(row['driver']) + ': scene changed or target occupied')
                        continue
                    created.extend(cmds.parentConstraint(row['driver'], row['target'], maintainOffset=self.offset.isChecked()) or [])
                except Exception as exc:
                    skipped.append(short(row['driver']) + ': ' + str(exc))
        finally:
            cmds.undoInfo(closeChunk=True)
        QtWidgets.QMessageBox.information(self, 'Result', 'Created: {}\nSkipped / failed: {}{}'.format(len(created), len(skipped), '\n' + '\n'.join(skipped) if skipped else ''))
        self.scan()


_dialog = None


def show():
    global _dialog
    if _dialog is not None:
        _dialog.close()
        _dialog.deleteLater()
    ptr = OpenMayaUI.MQtUtil.mainWindow()
    parent = wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None
    if parent:
        for previous in parent.findChildren(QtWidgets.QDialog, 'selectedDrvToEnvParentConstraintDialog'):
            previous.close()
            previous.deleteLater()
        # Also close windows created by earlier versions without an object name.
        for previous in parent.findChildren(QtWidgets.QDialog):
            if previous.windowTitle() == 'Selected Drivers to Env - Parent Constraint':
                previous.close()
                previous.deleteLater()
    _dialog = Dialog(parent)
    _dialog.show()
    return _dialog


if __name__ == '__main__':
    show()
