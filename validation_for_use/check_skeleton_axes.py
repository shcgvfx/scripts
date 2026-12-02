# -*- coding: utf-8 -*-
"""Read-only current-frame joint channel inspection for Maya 2027.

Execute in Maya's Python Script Editor, select one or more hierarchy roots,
and press Check Selection. The optional focus button changes selection/view.
"""
import math
import json
import os

import maya.cmds as cmds

WINDOW = "mcaCheckSkeletonAxes"
ATTRIBUTES = ("translate", "rotate", "rotateAxis", "jointOrient")
REQUIRED_ATTRIBUTES = ("translate", "rotate", "jointOrient")
_dialog = None
EXCLUSIONS_FILE = r"C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts/validation_for_use/skeleton_axis_exclusions.json"

def parse_exclusions(text):
    return list(dict.fromkeys(x.strip().casefold() for x in text.replace("\n", ",").split(",") if x.strip()))

def load_exclusions():
    if not os.path.exists(EXCLUSIONS_FILE):
        return []
    with open(EXCLUSIONS_FILE, encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict) or not isinstance(data.get("patterns"), list) or not all(isinstance(x, str) for x in data["patterns"]):
        raise ValueError("Invalid exclusions file")
    return parse_exclusions(",".join(data["patterns"]))

def save_exclusions(patterns):
    with open(EXCLUSIONS_FILE, "w", encoding="utf-8") as stream:
        json.dump({"patterns": patterns}, stream, ensure_ascii=False, indent=2)


def classify(values, tolerance):
    """Return axes exceeding tolerance; invalid numbers cannot pass."""
    if len(values) != 3 or not all(math.isfinite(v) for v in values):
        raise ValueError("Expected three finite values")
    return tuple(axis for axis, value in zip("XYZ", values) if abs(value) > tolerance)


def inspect_selection(translation_tolerance=1e-5, angle_tolerance=1e-4, include_rows=False):
    if not all(math.isfinite(v) and v >= 0 for v in (translation_tolerance, angle_tolerance)):
        raise ValueError("Tolerances must be finite and non-negative")
    roots = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    if not roots:
        raise ValueError("Select at least one ENV hierarchy root or joint.")
    joints = set()
    for root in roots:
        if cmds.nodeType(root) == "joint":
            joints.add(root)
        joints.update(cmds.listRelatives(root, allDescendents=True, fullPath=True, type="joint") or [])
    if not joints:
        raise ValueError("No joints found under the selected roots.")
    lines = ["Current frame: {} | linear: {} | angle: {}".format(
        cmds.currentTime(query=True), cmds.currentUnit(query=True, linear=True),
        cmds.currentUnit(query=True, angle=True)),
        "Tolerance: translate={} / angles={}".format(translation_tolerance, angle_tolerance),
        "Rule: translate, rotate and jointOrient each allow zero or one non-zero axis. rotateAxis is informational.",
        "Different rotateAxis/jointOrient axes are reported separately, not judged.", ""]
    rows = []
    flagged = 0
    errors = 0
    for joint in sorted(joints):
        entries, axes_by_attr, issues = [], {}, []
        for attr in ATTRIBUTES:
            try:
                values = tuple(cmds.getAttr(joint + "." + attr)[0])
                tolerance = translation_tolerance if attr == "translate" else angle_tolerance
                axes = classify(values, tolerance)
                axes_by_attr[attr] = axes
                failed = attr in REQUIRED_ATTRIBUTES and len(axes) > 1
                status = "INFO" if attr not in REQUIRED_ATTRIBUTES else "REVIEW" if failed else "OK"
                if failed:
                    issues.append(attr)
                entries.append("  {:12} {:8} axes={:4} values=({})".format(
                    attr, status, "".join(axes) or "-", ", ".join(
                        "0" if abs(v) <= tolerance else "{:.8g}".format(v) for v in values)))
            except Exception as exc:
                errors += 1
                if attr in REQUIRED_ATTRIBUTES:
                    issues.append(attr)
                entries.append("  {:12} ERROR    {}".format(attr, exc))
        if issues:
            flagged += 1
        a, b = axes_by_attr.get("rotateAxis"), axes_by_attr.get("jointOrient")
        if a is None or b is None:
            relation = "unavailable"
        elif len(a) != 1 or len(b) != 1:
            relation = "not comparable (both need exactly one axis)"
        else:
            relation = "same axis" if a == b else "different axes"
        lines.extend(["{}{}".format("[REVIEW] " if issues else "[OK] ", joint)] + entries +
                     ["  rotateAxis / jointOrient: " + relation, ""])
        rows.append(dict(joint=joint, issues=issues, entries=entries, relation=relation))
    lines.insert(0, "Joints: {} | review: {} | attribute errors: {}".format(len(joints), flagged, errors))
    report = "\n".join(lines)
    return (report, rows) if include_rows else report


def show_dialog():
    global _dialog
    from PySide6 import QtCore, QtGui, QtWidgets
    from maya import OpenMayaUI
    from shiboken6 import wrapInstance

    ptr = OpenMayaUI.MQtUtil.mainWindow()
    parent = wrapInstance(int(ptr), QtWidgets.QWidget) if ptr else None
    if parent:
        for old in parent.findChildren(QtWidgets.QDialog, WINDOW):
            old.close()
            old.deleteLater()

    window = QtWidgets.QDialog(parent)
    window.setObjectName(WINDOW)
    window.setWindowTitle("Skeleton Axis Check")
    window.resize(900, 650)
    layout = QtWidgets.QVBoxLayout(window)
    layout.addWidget(QtWidgets.QLabel("Select ENV root(s) in Maya, then click Check Selection."))
    controls = QtWidgets.QHBoxLayout()
    translation = QtWidgets.QDoubleSpinBox()
    angle = QtWidgets.QDoubleSpinBox()
    for spin in (translation, angle):
        spin.setDecimals(8)
        spin.setRange(0, 1000000)
    translation.setValue(1e-5)
    angle.setValue(1e-4)
    for label, spin in (("Translate tolerance", translation), ("Angle tolerance", angle)):
        controls.addWidget(QtWidgets.QLabel(label))
        controls.addWidget(spin)
    check_button = QtWidgets.QPushButton("Check Selection")
    controls.addWidget(check_button)
    layout.addLayout(controls)
    exclusion_controls = QtWidgets.QHBoxLayout()
    exclusion_controls.addWidget(QtWidgets.QLabel("Exclude names (comma separated)"))
    exclusion_input = QtWidgets.QLineEdit()
    exclusion_input.setPlaceholderText("pelvis, ankle, hip, scapula")
    exclusion_controls.addWidget(exclusion_input, 1)
    save_button = QtWidgets.QPushButton("Save Exclusions")
    exclusion_controls.addWidget(save_button)
    layout.addLayout(exclusion_controls)
    summary = QtWidgets.QLabel("No inspection yet.")
    layout.addWidget(summary)
    try:
        exclusion_input.setText(", ".join(load_exclusions()))
    except (OSError, ValueError) as exc:
        summary.setText("Could not load exclusions: {}".format(exc))
    table = QtWidgets.QTableWidget(0, 3)
    table.setHorizontalHeaderLabels(["Joint", "Status", "Review attributes"])
    table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
    table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
    layout.addWidget(table, 3)
    details = QtWidgets.QPlainTextEdit()
    details.setReadOnly(True)
    layout.addWidget(details, 2)
    navigation = QtWidgets.QHBoxLayout()
    previous = QtWidgets.QPushButton("Previous Review")
    next_button = QtWidgets.QPushButton("Next Review")
    focus = QtWidgets.QPushButton("Select and Frame Joint")
    exclude_button = QtWidgets.QPushButton("Exclude Selected Joint")
    for button in (previous, next_button, focus, exclude_button):
        navigation.addWidget(button)
    layout.addLayout(navigation)
    rows = []

    def update_details():
        index = table.currentRow()
        if 0 <= index < len(rows):
            row = rows[index]
            details.setPlainText("{}\n\n{}\n\nrotateAxis / jointOrient: {}".format(
                row['joint'], "\n".join(row['entries']), row['relation']))
        else:
            details.clear()

    def render(found, error_summary, selected_joint=None):
        patterns = parse_exclusions(exclusion_input.text())
        for row in found:
            name = row['joint'].rsplit('|', 1)[-1].casefold()
            row['excluded'] = [pattern for pattern in patterns if pattern in name]
        rows[:] = sorted(found, key=lambda row: (2 if row['excluded'] else 0 if row['issues'] else 1, row['joint']))
        table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            status = "EXCLUDED" if row['excluded'] else "REVIEW" if row['issues'] else "OK"
            reason = "Matched: " + ", ".join(row['excluded']) if row['excluded'] else ", ".join(row['issues']) or "-"
            values = (row['joint'], status, reason)
            for column, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(value)
                item.setToolTip(row['joint'])
                if row['issues'] and not row['excluded']:
                    item.setForeground(QtGui.QColor("#ff6262"))
                table.setItem(index, column, item)
        summary.setText("Joints: {} | review: {} | excluded: {} | {}".format(
            len(rows), sum(bool(row['issues']) and not row['excluded'] for row in rows),
            sum(bool(row['excluded']) for row in rows), error_summary))
        if rows:
            index = next((i for i, row in enumerate(rows) if row['joint'] == selected_joint), 0)
            table.selectRow(index)

    def check():
        try:
            report, found = inspect_selection(translation.value(), angle.value(), include_rows=True)
        except Exception as exc:
            rows.clear()
            table.setRowCount(0)
            details.clear()
            summary.setText("Inspection failed: {}".format(exc))
            return
        render(found, report.splitlines()[0].split(" | ")[-1])
        patterns = parse_exclusions(exclusion_input.text())
        print(report + "\nRaw report above is before exclusions. Exclude patterns: " + (", ".join(patterns) or "none"))

    def move(direction):
        candidates = [i for i, row in enumerate(rows) if row['issues'] and not row['excluded']]
        if not candidates:
            summary.setText("No joints require review.")
            return
        current = table.currentRow()
        if direction > 0:
            index = next((i for i in candidates if i > current), candidates[0])
        else:
            index = next((i for i in reversed(candidates) if i < current), candidates[-1])
        table.selectRow(index)
        table.scrollToItem(table.item(index, 0))

    def focus_joint():
        index = table.currentRow()
        if not 0 <= index < len(rows):
            return
        try:
            cmds.select(rows[index]['joint'], replace=True)
            cmds.viewFit()
        except RuntimeError as exc:
            summary.setText("Select / frame failed: {}".format(exc))

    check_button.clicked.connect(check)
    def save():
        try:
            save_exclusions(parse_exclusions(exclusion_input.text()))
            summary.setText("Exclusions saved. Click Check Selection to apply.")
        except (OSError, ValueError) as exc:
            summary.setText("Could not save exclusions: {}".format(exc))
    def exclude_selected():
        index = table.currentRow()
        if not 0 <= index < len(rows):
            summary.setText("Select a joint in the results first.")
            return
        joint = rows[index]['joint']
        pattern = joint.rsplit('|', 1)[-1].casefold()
        patterns = parse_exclusions(exclusion_input.text())
        if pattern not in patterns:
            patterns.append(pattern)
        try:
            save_exclusions(patterns)
        except (OSError, ValueError) as exc:
            summary.setText("Could not save exclusions: {}".format(exc))
            return
        exclusion_input.setText(", ".join(patterns))
        errors = summary.text().split(" | ")[-1]
        render(list(rows), errors, joint)
    save_button.clicked.connect(save)
    exclude_button.clicked.connect(exclude_selected)
    table.itemSelectionChanged.connect(update_details)
    previous.clicked.connect(lambda: move(-1))
    next_button.clicked.connect(lambda: move(1))
    focus.clicked.connect(focus_joint)
    window.show()
    _dialog = window
    return window


if __name__ == "__main__":
    show_dialog()
