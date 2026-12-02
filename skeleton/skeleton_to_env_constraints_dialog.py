"""Compare skeleton constraints and connect matching env joints in Maya 2027.

Run this file, load both hierarchy roots, then press Compare. Only checked,
READY rows are applied. Source suffix and env suffix are editable.
"""
import maya.cmds as cmds
from PySide6 import QtCore, QtWidgets
from maya import OpenMayaUI
from shiboken6 import wrapInstance


TYPES = {
    "parentConstraint": ("translate", "rotate"),
    "pointConstraint": ("translate",),
    "orientConstraint": ("rotate",),
    "scaleConstraint": ("scale",),
}
ALL_TYPES = tuple(TYPES) + ("aimConstraint", "geometryConstraint", "normalConstraint", "tangentConstraint", "poleVectorConstraint")


def _short(node):
    return node.rsplit("|", 1)[-1]


def _joints(root):
    nodes = cmds.listRelatives(root, allDescendents=True, fullPath=True, type="joint") or []
    if cmds.nodeType(root) == "joint":
        nodes.append(root)
    return sorted(set(nodes))


def _constraints(joint):
    # A constraint may drive channels through Maya blend nodes; constraints
    # parented directly under a joint are also listed for visibility.
    result = set(cmds.listRelatives(joint, children=True, fullPath=True, type="constraint") or [])
    for attr in ("translate", "rotate", "scale"):
        for suffix in ("", "X", "Y", "Z"):
            result.update(cmds.listConnections(joint + "." + attr + suffix, source=True,
                                               destination=False, type="constraint") or [])
    return sorted(set((cmds.ls(n, long=True) or [n])[0] for n in result))


def _targets(constraint, kind):
    try:
        targets = getattr(cmds, kind)(constraint, query=True, targetList=True) or []
        return [(cmds.ls(n, long=True) or [n])[0] for n in targets]
    except (RuntimeError, TypeError):
        return []


def _blocked(joint, kind):
    blocked = []
    if any(cmds.lockNode(joint, query=True, lock=True) or []):
        return ["node locked"]
    for attr in TYPES[kind]:
        for suffix in ("", "X", "Y", "Z"):
            plug = joint + "." + attr + suffix
            if cmds.getAttr(plug, lock=True) or cmds.listConnections(plug, source=True, destination=False):
                blocked.append(attr + suffix)
    return blocked


def compare(source_root, env_root, source_suffix, env_suffix, selected_sources=None):
    if not source_suffix:
        raise ValueError("Source suffix cannot be empty.")
    if (selected_sources is None and not cmds.objExists(source_root)) or not cmds.objExists(env_root):
        raise ValueError("Load valid skeleton and env roots.")
    if selected_sources is not None:
        sources = []
        for node in selected_sources:
            matches = cmds.ls(node, long=True, type="joint") or []
            if len(matches) != 1:
                raise ValueError("Selected joint no longer exists or is ambiguous: " + node)
            sources.append(matches[0])
    else:
        sources = _joints(source_root)
    envs = _joints(env_root)
    env_by_name = {}
    for joint in envs:
        env_by_name.setdefault(_short(joint), []).append(joint)
    rows = []
    for source in sources:
        constraints = _constraints(source)
        if not constraints:
            continue
        name = _short(source)
        matches = env_by_name.get(name[:-len(source_suffix)] + env_suffix, []) if name.endswith(source_suffix) else []
        for con in constraints:
            kind = cmds.nodeType(con)
            if kind not in ALL_TYPES:
                continue
            env = matches[0] if len(matches) == 1 else ""
            status, reason = "READY", ""
            if not name.endswith(source_suffix):
                status, reason = "SKIP", "Source suffix does not match"
            elif len(matches) != 1:
                status, reason = "SKIP", "Env matches: {}".format(len(matches))
            elif kind not in TYPES:
                status, reason = "SKIP", "Unsupported constraint type"
            else:
                existing = _constraints(env)
                same = [c for c in existing if cmds.nodeType(c) == kind and source in _targets(c, kind)]
                if same:
                    status, reason = "SKIP", "Already connected: " + ", ".join(map(_short, same))
                elif env == source or source.startswith(env + "|"):
                    status, reason = "SKIP", "Possible hierarchy cycle"
                else:
                    blocked = _blocked(env, kind)
                    if blocked:
                        status, reason = "SKIP", "Locked or connected: " + ", ".join(blocked)
            rows.append(dict(source=source, env=env, kind=kind, constraint=con,
                             status=status, reason=reason))
    # Multiple source constraints of the same type do not imply multiple env constraints.
    seen = set()
    for row in rows:
        key = (row['source'], row['env'], row['kind'])
        if key in seen and row['status'] == 'READY':
            row['status'], row['reason'] = 'SKIP', 'Duplicate proposed connection'
        seen.add(key)
    return rows


class Dialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Skeleton to Env Constraints")
        self.resize(1100, 620)
        self.rows = []
        self.selected_sources = None
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QGridLayout()
        layout.addLayout(form)
        self.source = QtWidgets.QLineEdit()
        self.env = QtWidgets.QLineEdit()
        for row, (label, field) in enumerate((("Skeleton root", self.source), ("Env root", self.env))):
            form.addWidget(QtWidgets.QLabel(label), row, 0)
            form.addWidget(field, row, 1)
            button = QtWidgets.QPushButton("Load selected")
            button.clicked.connect(lambda checked=False, f=field: self.load_selection(f))
            form.addWidget(button, row, 2)
        self.source_suffix = QtWidgets.QLineEdit("_drv_jnt")
        self.env_suffix = QtWidgets.QLineEdit("_env")
        form.addWidget(QtWidgets.QLabel("Skeleton suffix"), 2, 0)
        form.addWidget(self.source_suffix, 2, 1)
        form.addWidget(QtWidgets.QLabel("Env suffix"), 3, 0)
        form.addWidget(self.env_suffix, 3, 1)
        selected_button = QtWidgets.QPushButton("Load selected drv joints only")
        selected_button.clicked.connect(self.load_selected_sources)
        form.addWidget(selected_button, 4, 1)
        self.selection_label = QtWidgets.QLabel("Mode: skeleton hierarchy")
        form.addWidget(self.selection_label, 4, 2)
        self.offset = QtWidgets.QCheckBox("Maintain offset (preserve current pose)")
        self.offset.setChecked(True)
        layout.addWidget(self.offset)
        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Apply", "Status", "Skeleton joint", "Env joint", "Type", "Reason / source constraint"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table)
        self.info = QtWidgets.QLabel("Load hierarchy roots and compare. Only checked READY rows can be applied.")
        layout.addWidget(self.info)
        buttons = QtWidgets.QHBoxLayout()
        layout.addLayout(buttons)
        for title, callback in (("Compare", self.scan), ("Apply checked", self.apply), ("Close", self.close)):
            button = QtWidgets.QPushButton(title)
            button.clicked.connect(callback)
            buttons.addWidget(button)

    def load_selection(self, field):
        selected = cmds.ls(selection=True, long=True) or []
        if len(selected) != 1 or cmds.nodeType(selected[0]) not in ("transform", "joint"):
            QtWidgets.QMessageBox.warning(self, "Selection", "Select one transform or joint root.")
            return
        field.setText(selected[0])
        if field is self.source:
            self.selected_sources = None
            self.source.setReadOnly(False)
            self.selection_label.setText("Mode: skeleton hierarchy")

    def load_selected_sources(self):
        selected = cmds.ls(selection=True, long=True, type="joint") or []
        if not selected:
            QtWidgets.QMessageBox.warning(self, "Selection", "Select one or more drv joints.")
            return
        self.selected_sources = list(dict.fromkeys(selected))
        self.source.setText("; ".join(self.selected_sources))
        self.source.setReadOnly(True)
        self.selection_label.setText("Mode: {} selected joints only".format(len(self.selected_sources)))

    def parameters(self):
        return (self.source.text().strip(), self.env.text().strip(),
                self.source_suffix.text(), self.env_suffix.text(),
                tuple(self.selected_sources) if self.selected_sources is not None else None)

    def scan(self):
        try:
            self.rows = compare(*self.parameters())
        except Exception as exc:
            self.rows = []
            self.table.setRowCount(0)
            QtWidgets.QMessageBox.warning(self, "Compare failed", str(exc))
            return
        self.table.setRowCount(len(self.rows))
        for index, row in enumerate(self.rows):
            check = QtWidgets.QTableWidgetItem()
            check.setFlags(QtCore.Qt.ItemIsEnabled | (QtCore.Qt.ItemIsUserCheckable if row['status'] == 'READY' else QtCore.Qt.NoItemFlags))
            check.setCheckState(QtCore.Qt.Unchecked)
            self.table.setItem(index, 0, check)
            values = [row['status'], row['source'], row['env'] or '-', row['kind'], row['reason'] or row['constraint']]
            for col, value in enumerate(values, 1):
                item = QtWidgets.QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(index, col, item)
        self.info.setText("{} rows; {} ready. Check rows to apply.".format(len(self.rows), sum(r['status'] == 'READY' for r in self.rows)))
        self.snapshot = self.parameters()

    def apply(self):
        if not self.rows or getattr(self, 'snapshot', None) != self.parameters():
            QtWidgets.QMessageBox.warning(self, "Compare required", "Compare again after changing roots or suffixes.")
            return
        chosen = [r for i, r in enumerate(self.rows) if r['status'] == 'READY' and self.table.item(i, 0).checkState() == QtCore.Qt.Checked]
        if not chosen:
            QtWidgets.QMessageBox.information(self, "No selection", "Check one or more READY rows.")
            return
        fresh = {(r['source'], r['env'], r['kind'], r['constraint']): r for r in compare(*self.parameters())}
        created, skipped = [], []
        cmds.undoInfo(openChunk=True, chunkName="Skeleton to Env Constraints")
        try:
            for row in chosen:
                key = (row['source'], row['env'], row['kind'], row['constraint'])
                current = fresh.get(key)
                if not current or current['status'] != 'READY' or _blocked(row['env'], row['kind']):
                    skipped.append(_short(row['env']) + ": scene changed or channel occupied")
                    continue
                try:
                    result = getattr(cmds, row['kind'])(row['source'], row['env'], maintainOffset=self.offset.isChecked())
                    created.extend(result or [])
                except Exception as exc:
                    skipped.append(_short(row['env']) + ": " + str(exc))
        finally:
            cmds.undoInfo(closeChunk=True)
        QtWidgets.QMessageBox.information(self, "Result", "Created: {}\nSkipped / failed: {}{}".format(len(created), len(skipped), "\n" + "\n".join(skipped) if skipped else ""))
        self.scan()


_dialog = None


def show():
    global _dialog
    if _dialog is not None:
        _dialog.close()
        _dialog.deleteLater()
    ptr = OpenMayaUI.MQtUtil.mainWindow()
    parent = wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None
    _dialog = Dialog(parent)
    _dialog.show()
    return _dialog


if __name__ == "__main__":
    show()
