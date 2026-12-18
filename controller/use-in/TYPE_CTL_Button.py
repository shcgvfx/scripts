# -*- coding: utf-8 -*-
"""Text controller buttons for numeric attributes.

TYPE_CTL_Button makes a controller whose shape is a short text and connects
it like a button: selecting it in the viewport runs its action.  The text is
one or more characters, so a button can read F, FK, IK, RESET or BOOKMARK.

Two button kinds are supported.

* attr  - one text per value.  Clicking sets the attribute to that value.
          One text can drive one attribute with one value, or two texts
          can drive the two values of one 0/1 attribute.
* other - any kind another module registers with register_handler(), for
          example the fkik buttons of controller/fkik_chain_builder_v2.py
          and the reset and bookmark buttons of
          controller/reset_bookmark_buttons.py.

Nothing here executes stored code.  Every button keeps its action in a
string attribute on the button controller, so buttons survive save and
reload and are rebound by activate().

A button acts only while the controller it sits under has
TYPE_CTL_button_work switched on.  A click never raises and never opens a
dialog: a button that cannot do its job writes one warning to the output
and does nothing else.
"""
import json
import math
import os
import re
import sys
import traceback

import maya.cmds as cmds
try:
    from maya import OpenMayaUI
except ImportError:  # batch mode has no UI module
    OpenMayaUI = None
from PySide6 import QtWidgets
from shiboken6 import wrapInstance

ACTION_ATTRIBUTE = 'typeCtlAction'
RIG_ATTRIBUTE = 'seamlessRig'
BUTTON_SHOW_ATTRIBUTE = 'TYPE_CTL_button_show'
BUTTON_WORK_ATTRIBUTE = 'TYPE_CTL_button_work'
FONT = 'Arial'
TEXT_PATTERN = re.compile(r'^[A-Za-z0-9]{1,12}$')
NUMERIC_TYPES = ('double', 'float', 'int', 'long', 'short', 'byte', 'bool', 'enum')
COLORS = {'DEFAULT': 17, 'FK': 6, 'IK': 13, 'RESET': 17, 'BOOKMARK': 18}

USER_SETUP_BEGIN = '# BEGIN_TYPE_CTL_AUTO_ACTIVATE'
USER_SETUP_END = '# END_TYPE_CTL_AUTO_ACTIVATE'


# ---------------------------------------------------------------------------
# Node helpers
# ---------------------------------------------------------------------------
def leaf(node):
    return node.rsplit('|', 1)[-1].rsplit(':', 1)[-1]


def report_error(parent, title, exc):
    """Show an error together with the failing line of the traceback.

    The whole traceback goes to the output; the dialog carries the message
    and the place that failed, so a long traceback never fills the screen.
    """
    detail = traceback.format_exc()
    try:
        cmds.warning(detail)
    except Exception:
        pass
    frames = [line.strip() for line in detail.splitlines()
              if line.strip().startswith('File "')]
    QtWidgets.QMessageBox.warning(parent, title, '{}\n\n{}'.format(
        exc, frames[-1] if frames else ''))


def resolve_transform(node, what='transform'):
    matches = cmds.ls(node, long=True, type='transform') or []
    if len(matches) != 1:
        raise ValueError('Expected one {} for {!r}; found {}.'.format(what, node, len(matches)))
    return matches[0]


def created_path(node, what='created transform'):
    return resolve_transform(node, what)


def _node(identifier):
    matches = cmds.ls(identifier, long=True) or []
    if len(matches) != 1:
        raise ValueError('Cannot resolve node: ' + str(identifier))
    return matches[0]


IDENTITY = [1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0]
TRANSFORM_ATTRIBUTES = ('tx', 'ty', 'tz', 'rx', 'ry', 'rz', 'sx', 'sy', 'sz')


def matrix_product(a, b):
    """Return a*b for two 16 float row-major Maya matrices."""
    if len(a) != 16 or len(b) != 16:
        raise ValueError('Expected two 4x4 matrices.')
    return [sum(a[4 * r + k] * b[4 * k + c] for k in range(4))
            for r in range(4) for c in range(4)]


def translation_matrix(position):
    """Return a 4x4 matrix that only translates by position."""
    return [1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            float(position[0]), float(position[1]), float(position[2]), 1.0]


def world_matrix(node):
    """Return the world matrix of node, with a clear error when it is gone."""
    resolved = cmds.ls(node, long=True) or []
    if len(resolved) != 1:
        raise ValueError('Cannot find {!r} to read its world matrix.'.format(node))
    return cmds.xform(resolved[0], query=True, worldSpace=True, matrix=True)


def set_world_matrix(node, matrix):
    """Move node so that its world matrix equals matrix."""
    resolved = cmds.ls(node, long=True) or []
    if len(resolved) != 1:
        raise ValueError('Cannot find {!r} to place it.'.format(node))
    cmds.xform(resolved[0], worldSpace=True, matrix=matrix)
    return resolved[0]


# ---------------------------------------------------------------------------
# Letter shapes
# ---------------------------------------------------------------------------
def letter_local_matrix(height, bbox):
    """Matrix that centres the text bounding box and scales it to height."""
    xmin, ymin, _zmin, xmax, ymax, _zmax = bbox
    span = max(float(ymax) - float(ymin), 1e-6)
    scale = float(height) / span
    centre_x = (float(xmin) + float(xmax)) * 0.5
    centre_y = (float(ymin) + float(ymax)) * 0.5
    return [scale, 0.0, 0.0, 0.0,
            0.0, scale, 0.0, 0.0,
            0.0, 0.0, scale, 0.0,
            -centre_x * scale, -centre_y * scale, 0.0, 1.0]


def dag_parent(node):
    """Full path of the parent of node, or None."""
    return (cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]


def dag_depth(node, top):
    """Number of steps from node up to top."""
    steps = 0
    current = node
    while current and current != top and steps < 64:
        current = dag_parent(current)
        steps += 1
    return steps


def flatten_curves(top):
    """Lift every curve under top until the curves sit directly under it.

    textCurves builds a chain of transforms per letter.  Freezing a transform
    bakes it into its own curves and resets it, which moves any curve that
    still sits below it, so the deepest level is frozen and lifted first.
    """
    top = cmds.ls(top, long=True)[0]
    for _ in range(64):
        shapes = cmds.listRelatives(top, allDescendents=True, fullPath=True,
                                    type='nurbsCurve') or []
        parents = {dag_parent(shape) for shape in shapes}
        parents.discard(top)
        parents.discard(None)
        if not parents:
            break
        deepest = max(dag_depth(parent, top) for parent in parents)
        level = [parent for parent in parents if dag_depth(parent, top) == deepest]
        for parent in sorted(level):
            cmds.makeIdentity(parent, apply=True, translate=True, rotate=True,
                              scale=True)
        for shape in shapes:
            parent = dag_parent(shape)
            if parent in level:
                grandparent = dag_parent(parent)
                if grandparent:
                    cmds.parent(shape, grandparent, shape=True, relative=True)
    return cmds.listRelatives(top, shapes=True, fullPath=True,
                              type='nurbsCurve') or []


def remove_empty_transforms(top):
    """Delete the text transforms that no longer hold a curve."""
    top = cmds.ls(top, long=True)[0]
    for node in (cmds.listRelatives(top, allDescendents=True, fullPath=True,
                                    type='transform') or []):
        if not cmds.objExists(node):
            continue
        if cmds.listRelatives(node, allDescendents=True, fullPath=True,
                              type='nurbsCurve'):
            continue
        cmds.delete(node)


def attach_letter_shape(target, text, height, color=COLORS['DEFAULT'], font=FONT):
    """Give target the curves of a text, sized to height and centred on target.

    The curves end up directly under the button, so one word is one
    controller.  The per character transforms that textCurves builds are
    baked into the curves and removed.
    """
    if not TEXT_PATTERN.match(str(text)):
        raise ValueError('Text must be 1 to 12 letters or digits: {!r}'.format(text))
    if not math.isfinite(float(height)) or float(height) <= 0:
        raise ValueError('Text height must be a positive finite value.')
    target = resolve_transform(target, 'text target')
    created = cmds.textCurves(text=text, font=font, constructionHistory=False) or []
    if not created:
        raise ValueError('Maya created no text curves for {!r}.'.format(text))
    holder = created_path(cmds.createNode('transform', name=leaf(target) + '_text#'))
    for node in created:
        cmds.parent(node, holder, absolute=True)
    shapes = cmds.listRelatives(holder, allDescendents=True, fullPath=True,
                                type='nurbsCurve') or []
    if not shapes:
        cmds.delete(holder)
        raise ValueError('Maya created no curve shapes for {!r}.'.format(text))
    local = letter_local_matrix(height, cmds.exactWorldBoundingBox(holder))
    set_world_matrix(holder, matrix_product(local, world_matrix(target)))
    expected_box = cmds.exactWorldBoundingBox(holder)
    tolerance = max(float(height) * 1e-3, 1e-5)

    attached = []
    try:
        for node in created:
            cmds.parent(node, target, absolute=True)
        if cmds.objExists(holder):
            cmds.delete(holder)
        attached = flatten_curves(target)
        if len(attached) != len(shapes):
            raise ValueError('Only {} of the {} text curves of {} reached the button.'.format(
                len(attached), len(shapes), leaf(target)))
        remove_empty_transforms(target)
        for node in attached:
            cmds.setAttr(node + '.overrideEnabled', 1)
            cmds.setAttr(node + '.overrideColor', int(color))
        actual_box = cmds.exactWorldBoundingBox(target)
        if any(abs(now - wanted) > tolerance
               for now, wanted in zip(actual_box, expected_box)):
            raise ValueError('The text of {} did not land where it was built.'.format(
                leaf(target)))
    except Exception:
        if cmds.objExists(holder):
            cmds.delete(holder)
        raise
    return attached


def lock_transform(node):
    """Stop a button controller from being moved, rotated or scaled."""
    for attr in ('tx', 'ty', 'tz', 'rx', 'ry', 'rz', 'sx', 'sy', 'sz'):
        plug = node + '.' + attr
        if cmds.objExists(plug):
            cmds.setAttr(plug, lock=True, keyable=False, channelBox=False)


def unlock_transform(node):
    """Unlock the transform attributes of a button controller."""
    for attr in TRANSFORM_ATTRIBUTES:
        plug = node + '.' + attr
        if cmds.objExists(plug):
            cmds.setAttr(plug, lock=False)


def make_button_ctl(name, parent, matrix, text, height, color=COLORS['DEFAULT']):
    """Create a text shaped button controller at a world matrix.

    A button that cannot be finished is removed again, so a failed build never
    leaves a half made controller in the scene.
    """
    control = created_path(cmds.createNode('transform', name=name, parent=parent))
    try:
        set_world_matrix(control, IDENTITY)
        attach_letter_shape(control, text, height, color=color)
        place_button_ctl(control, matrix)
    except Exception:
        if cmds.objExists(control):
            cmds.delete(control)
        raise
    return control


def place_button_ctl(control, matrix):
    """Move a built button controller to a world matrix and lock it again."""
    control = resolve_transform(control, 'button controller')
    unlock_transform(control)
    set_world_matrix(control, matrix)
    lock_transform(control)
    return control


def attach_button_parent(control, parent):
    """Make sure a button controller sits directly under parent."""
    control = resolve_transform(control, 'button controller')
    parent = resolve_transform(parent, 'button parent')
    current = cmds.listRelatives(control, parent=True, fullPath=True) or []
    if current == [parent]:
        return control
    wanted = leaf(control)
    unlock_transform(control)
    cmds.parent(control, parent, absolute=True)
    matches = [node for node in (cmds.listRelatives(parent, children=True, fullPath=True) or [])
               if leaf(node) == wanted]
    if not matches:
        raise ValueError('Could not put {} under {}.'.format(wanted, leaf(parent)))
    control = resolve_transform(matches[0], 'button controller')
    lock_transform(control)
    return control


def measure_buttons(controls):
    """Return [(control, width, height)] measured with the shapes unrotated.

    Every button is moved to the world origin first, so the measured box is
    the size of its own text and not a box of a rotated shape.
    """
    measured = []
    for control in controls:
        control = resolve_transform(control, 'button controller')
        unlock_transform(control)
        set_world_matrix(control, IDENTITY)
        bounds = cmds.exactWorldBoundingBox(control)
        measured.append((control,
                         max(float(bounds[3]) - float(bounds[0]), 0.0),
                         max(float(bounds[4]) - float(bounds[1]), 0.0)))
    return measured


def layout_buttons(controls, matrix, gap=None, vertical=False):
    """Lay button controllers out in one row so their text never overlaps.

    Each button is measured and then moved so the whole row is centred on
    matrix.  Buttons are spaced by their own width plus gap, so a word like
    FK never runs into the word beside it.  With vertical the row runs along
    the local Y axis instead of X.
    """
    measured = measure_buttons(controls)
    if not measured:
        return []
    tallest = max(height for _, _, height in measured)
    if gap is None:
        gap = max(tallest, 0.01) * 0.25
    spans = [height if vertical else width for _, width, height in measured]
    total = sum(spans) + gap * (len(measured) - 1)
    cursor = -total * 0.5
    placed = []
    for (control, _width, _height), span in zip(measured, spans):
        centre = cursor + span * 0.5
        cursor += span + gap
        offset = (0.0, centre, 0.0) if vertical else (centre, 0.0, 0.0)
        placed.append(place_button_ctl(
            control, matrix_product(translation_matrix(offset), matrix)))
    return placed


# ---------------------------------------------------------------------------
# Button actions
# ---------------------------------------------------------------------------
def set_action(control, payload):
    plug = control + '.' + ACTION_ATTRIBUTE
    if not cmds.objExists(plug):
        cmds.addAttr(control, longName=ACTION_ATTRIBUTE, dataType='string')
    cmds.setAttr(plug, json.dumps(payload, ensure_ascii=False), type='string')
    # A new button means a new controller to activate, so the scene gets its
    # own activation attribute right away instead of at the next manual run.
    try:
        refresh_scene_activation()
    except Exception:
        pass


def read_action(control):
    plug = control + '.' + ACTION_ATTRIBUTE
    if not cmds.objExists(plug):
        return None
    raw = cmds.getAttr(plug) or ''
    if not raw:
        return None
    return json.loads(raw)


def handlers():
    """The button handler table shared by every copy of this module.

    An editor that runs this file with exec() and a module that imports it are
    two different objects, so a handler registered by one copy used to be
    invisible to the other and whichever copy ran last decided what a click
    could do.  The table lives on cmds instead, which every copy sees.
    """
    table = getattr(cmds, '_type_ctl_handlers', None)
    if not isinstance(table, dict):
        table = {}
        cmds._type_ctl_handlers = table
    return table


def register_handler(kind, handler):
    """Bind a button kind to a callable(payload, selected_before_click)."""
    handlers()[kind] = handler


def attribute_range(node, attr):
    """Return (minimum, maximum) for a numeric attribute, or (None, None)."""
    plug = node + '.' + attr
    if cmds.getAttr(plug, type=True) == 'bool':
        return 0.0, 1.0
    for flag in ('range', 'softRange'):
        try:
            value = cmds.attributeQuery(attr, node=node, **{flag: True})
        except RuntimeError:
            continue
        if value and len(value) == 2 and value[0] is not None and value[1] is not None:
            return float(value[0]), float(value[1])
    return None, None


def _attr_handler(payload, selected_before_click):
    node = _node(payload['node'])
    plug = node + '.' + payload['attr']
    if not cmds.objExists(plug):
        raise ValueError('Attribute no longer exists: ' + plug)
    if not cmds.getAttr(plug, settable=True):
        raise ValueError('Attribute is not settable: ' + plug)
    if cmds.getAttr(plug, type=True) == 'bool':
        cmds.setAttr(plug, bool(payload['value']))
    else:
        cmds.setAttr(plug, float(payload['value']))


register_handler('attr', _attr_handler)


def gate_control(control):
    """The controller that switches a button on and off.

    It is the nearest ancestor of the button that carries the work attribute,
    so a button always belongs to the controller it sits under and no separate
    root has to be chosen.
    """
    current = control
    for _ in range(64):
        if not current:
            return None
        if cmds.objExists(current + '.' + BUTTON_WORK_ATTRIBUTE):
            return current
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None
    return None


def work_enabled(control):
    """True when the controller of a button has switched it on."""
    gate = gate_control(control)
    if gate is None:
        return False
    return bool(cmds.getAttr(gate + '.' + BUTTON_WORK_ATTRIBUTE))


def warn_action(control, exc, label=None):
    """Write one warning about a button action that could not run."""
    try:
        name = label or (leaf(control) if control else 'a click')
        cmds.warning('TYPE CTL Button: {} did nothing: {}'.format(name, exc))
    except Exception:
        pass


def run_action(control, selected_before_click=None):
    """Run the action stored on a button controller.

    A button acts only while the controller it sits under has
    TYPE_CTL_button_work switched on.  A click never raises and never opens
    a dialog: a button that cannot do its job writes one warning to the
    output and does nothing else.
    """
    try:
        payload = read_action(control)
        if payload is None:
            return
        if not work_enabled(control):
            return
        handler = handlers().get(payload.get('kind'))
        if handler is None:
            raise ValueError('No handler for button kind: ' + str(payload.get('kind')))
        # A handler may need the button that was clicked, for example to repair
        # a saved action whose target no longer resolves.
        previous_button = getattr(cmds, '_type_ctl_current_button', None)
        cmds._type_ctl_current_button = control
        try:
            handler(payload, selected_before_click)
        finally:
            cmds._type_ctl_current_button = previous_button
    except Exception as exc:
        warn_action(control, exc)


# ---------------------------------------------------------------------------
# Click dispatcher
# ---------------------------------------------------------------------------
def button_of(node):
    """Walk up from a selected node until a button controller is found.

    The text of a button hangs under the button as a small hierarchy, so a
    click can land on a curve or on one of the transforms above it.
    """
    current = node
    for _ in range(64):
        if not current:
            return None
        if cmds.attributeQuery(ACTION_ATTRIBUTE, node=current, exists=True):
            return current
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None
    return None


class CtlClickDispatcher:
    """Run a button action when its controller is selected."""

    def __init__(self):
        self.actions = {}
        self.job = None
        self.busy = False
        self.previous_selection = []

    def register(self, control):
        paths = cmds.ls(control, long=True, type='transform') or []
        if len(paths) != 1:
            raise ValueError('Expected one button transform: ' + str(control))
        identifiers = cmds.ls(paths[0], uuid=True) or []
        if len(identifiers) != 1:
            raise ValueError('Cannot identify button: ' + paths[0])
        self.actions[identifiers[0]] = paths[0]

    def clear(self):
        self.actions = {}

    def start(self):
        if self.job is None or not cmds.scriptJob(exists=self.job):
            self.previous_selection = cmds.ls(selection=True, long=True, objectsOnly=True) or []
            self.job = cmds.scriptJob(event=['SelectionChanged', self._selection_changed])

    def stop(self):
        if self.job is not None and cmds.scriptJob(exists=self.job):
            cmds.scriptJob(kill=self.job)
        self.job = None

    def _selection_changed(self):
        """Handle a click; a failure here never reaches Maya as an error."""
        if self.busy:
            return
        try:
            self._run_click(list(self.previous_selection))
        except Exception as exc:
            warn_action('', exc)

    def _run_click(self, selected_before):
        selected = cmds.ls(selection=True, long=True, objectsOnly=True) or []
        if len(selected) != 1:
            self.previous_selection = selected
            return
        button = button_of(selected[0])
        if not button:
            self.previous_selection = selected
            return
        identifiers = cmds.ls(button, uuid=True) or []
        if len(identifiers) != 1 or identifiers[0] not in self.actions:
            self.previous_selection = selected
            return
        self.busy = True
        try:
            cmds.select(button, deselect=True)
            run_action(button, selected_before)
        finally:
            self.busy = False


def button_controls():
    """Every transform in the scene that carries a button action."""
    found = []
    for plug in cmds.ls('*.' + ACTION_ATTRIBUTE, long=True, recursive=True) or []:
        control = plug.rsplit('.', 1)[0]
        if control not in found:
            found.append(control)
    return found


def activate():
    """Rebind every letter button of the current scene; safe to call again.

    The dispatcher of an earlier run of this script is stopped first, so a
    session that still holds an old copy of the module always clicks with
    the code of this file.
    """
    previous = getattr(cmds, '_type_ctl_dispatcher', None)
    if previous is not None:
        try:
            previous.stop()
        except Exception:
            pass
    old_job = getattr(cmds, '_type_ctl_dispatcher_job', None)
    if old_job is not None:
        try:
            if cmds.scriptJob(exists=old_job):
                cmds.scriptJob(kill=old_job)
        except Exception:
            pass
    dispatcher = CtlClickDispatcher()
    for control in button_controls():
        try:
            dispatcher.register(control)
        except ValueError:
            continue
    dispatcher.start()
    cmds._type_ctl_dispatcher = dispatcher
    cmds._type_ctl_dispatcher_job = dispatcher.job
    return dispatcher


# ---------------------------------------------------------------------------
# Button switch attributes
# ---------------------------------------------------------------------------
def setup_button_attributes(control):
    """Add the button show and button work attributes to a controller.

    The work attribute starts at 0, so a new button does nothing until it is
    switched on from this controller.
    """
    control = resolve_transform(control, 'button controller')
    for name, default in ((BUTTON_SHOW_ATTRIBUTE, 1.0), (BUTTON_WORK_ATTRIBUTE, 0.0)):
        plug = control + '.' + name
        if not cmds.objExists(plug):
            cmds.addAttr(control, longName=name, attributeType='double', minValue=0,
                         maxValue=1, defaultValue=default, keyable=True)
            cmds.setAttr(plug, default)
    return control


def set_button_work(control, enabled=True):
    """Switch the buttons of a controller on or off."""
    control = setup_button_attributes(control)
    cmds.setAttr(control + '.' + BUTTON_WORK_ATTRIBUTE, 1.0 if enabled else 0.0)
    return control


def connect_buttons_to_control(control, controls=None):
    """Drive button visibility from the show attribute of a controller.

    Without controls every button of the scene is connected; with a list only
    those buttons are, so one rig never takes over another.
    """
    control = setup_button_attributes(control)
    show = control + '.' + BUTTON_SHOW_ATTRIBUTE
    connected = []
    for button in (button_controls() if controls is None else list(controls)):
        plug = button + '.visibility'
        for source in cmds.listConnections(plug, source=True, destination=False,
                                           plugs=True) or []:
            cmds.disconnectAttr(source, plug)
        cmds.connectAttr(show, plug, force=True)
        connected.append(button)
    return connected


def group_buttons(controls, parent, name=None):
    """Put button controllers into one group under parent.

    The buttons stay where they are in the world; only their parent changes,
    so a controller keeps its buttons together in one place.
    """
    parent = resolve_transform(parent, 'button parent')
    group = created_path(cmds.createNode('transform',
                                         name=name or leaf(parent) + '_btn_grp',
                                         parent=parent))
    moved = [attach_button_parent(control, group) for control in controls]
    lock_transform(group)
    return group, moved


def rig_roots():
    """Every node that stores seamless rig metadata."""
    roots = []
    for plug in cmds.ls('*.' + RIG_ATTRIBUTE, long=True, recursive=True) or []:
        root = plug.rsplit('.', 1)[0]
        if root not in roots:
            roots.append(root)
    return roots


def find_rig_root(node):
    """Return the rig root that owns node: nearest ancestor, else the only root."""
    current = resolve_transform(node, 'controller')
    while current:
        if cmds.attributeQuery(RIG_ATTRIBUTE, node=current, exists=True):
            return current
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None
    roots = rig_roots()
    if len(roots) == 1:
        return roots[0]
    raise ValueError('This controller is not inside a rig with saved metadata.')


def numeric_attributes(node):
    """Every numeric or boolean attribute that can drive a button."""
    node = resolve_transform(node, 'controller')
    found = []
    for attr in cmds.listAttr(node, userDefined=True) or []:
        plug = node + '.' + attr
        try:
            kind = cmds.getAttr(plug, type=True)
        except RuntimeError:
            continue
        if kind in NUMERIC_TYPES:
            found.append(attr)
    return found


def validate_value(node, attr, value):
    """Check that value fits the attribute and return it as a float."""
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('Value must be a finite number.')
    low, high = attribute_range(node, attr)
    if low is not None and value < low - 1e-9:
        raise ValueError('{} is below the minimum {} of {}.'.format(value, low, attr))
    if high is not None and value > high + 1e-9:
        raise ValueError('{} is above the maximum {} of {}.'.format(value, high, attr))
    return value


# ---------------------------------------------------------------------------
# Dialog
# ---------------------------------------------------------------------------
def maya_main_window():
    if OpenMayaUI is None:
        return None
    pointer = OpenMayaUI.MQtUtil.mainWindow()
    return wrapInstance(int(pointer), QtWidgets.QWidget) if pointer else None


class Dialog(QtWidgets.QDialog):
    """Build letter controller buttons for a numeric attribute."""

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setWindowTitle('TYPE CTL Button')
        self.target = None
        self.target_id = None
        self._build()

    def _build(self):
        layout = QtWidgets.QVBoxLayout(self)

        select_row = QtWidgets.QHBoxLayout()
        self.select_button = QtWidgets.QPushButton('CTL Select')
        self.target_label = QtWidgets.QLabel('(none)')
        select_row.addWidget(self.select_button)
        select_row.addWidget(self.target_label, 1)
        layout.addLayout(select_row)

        root_row = QtWidgets.QHBoxLayout()
        self.root_button = QtWidgets.QPushButton('Root Select')
        self.root_store_button = QtWidgets.QPushButton('Store code')
        self.root_label = QtWidgets.QLabel('')
        root_row.addWidget(self.root_button)
        root_row.addWidget(self.root_store_button)
        root_row.addWidget(self.root_label, 1)
        layout.addLayout(root_row)

        attr_row = QtWidgets.QHBoxLayout()
        self.attribute_combo = QtWidgets.QComboBox()
        self.load_button = QtWidgets.QPushButton('Attribute Load')
        self.attribute_info = QtWidgets.QLabel('')
        attr_row.addWidget(self.attribute_combo, 1)
        attr_row.addWidget(self.load_button)
        layout.addLayout(attr_row)
        layout.addWidget(self.attribute_info)

        mode_box = QtWidgets.QGroupBox('Mode')
        mode_layout = QtWidgets.QVBoxLayout(mode_box)
        self.mode_single = QtWidgets.QRadioButton('One text = one button = one value')
        self.mode_pair = QtWidgets.QRadioButton('Two texts = one attribute (0 / 1)')
        self.mode_single.setChecked(True)
        for button in (self.mode_single, self.mode_pair):
            mode_layout.addWidget(button)
        layout.addWidget(mode_box)

        form = QtWidgets.QFormLayout()
        self.text_a = QtWidgets.QLineEdit('FK')
        self.text_b = QtWidgets.QLineEdit('IK')
        self.value_a = QtWidgets.QLineEdit('0')
        self.value_b = QtWidgets.QLineEdit('1')
        self.color_spin = QtWidgets.QSpinBox()
        self.color_spin.setRange(0, 31)
        self.color_spin.setValue(COLORS['DEFAULT'])
        self.size_spin = QtWidgets.QDoubleSpinBox()
        self.size_spin.setRange(0.01, 100.0)
        self.size_spin.setValue(1.0)
        self.offset_x = QtWidgets.QDoubleSpinBox()
        self.offset_y = QtWidgets.QDoubleSpinBox()
        self.offset_z = QtWidgets.QDoubleSpinBox()
        for spin in (self.offset_x, self.offset_y, self.offset_z):
            spin.setRange(-1000.0, 1000.0)
            spin.setValue(0.0)
        form.addRow('Text A', self.text_a)
        form.addRow('Text B', self.text_b)
        form.addRow('Value A', self.value_a)
        form.addRow('Value B', self.value_b)
        form.addRow('Colour', self.color_spin)
        form.addRow('Size', self.size_spin)
        form.addRow('Offset X', self.offset_x)
        form.addRow('Offset Y', self.offset_y)
        form.addRow('Offset Z', self.offset_z)
        layout.addLayout(form)

        self.create_button = QtWidgets.QPushButton('Create')
        layout.addWidget(self.create_button)

        switch_box = QtWidgets.QGroupBox('Button switch')
        switch_layout = QtWidgets.QVBoxLayout(switch_box)
        switch_work = QtWidgets.QHBoxLayout()
        self.on_button = QtWidgets.QPushButton('Buttons on')
        self.off_button = QtWidgets.QPushButton('Buttons off')
        switch_work.addWidget(self.on_button)
        switch_work.addWidget(self.off_button)
        switch_layout.addLayout(switch_work)
        self.connect_button = QtWidgets.QPushButton('Connect visibility')
        switch_layout.addWidget(self.connect_button)
        self.switch_info = QtWidgets.QLabel('')
        switch_layout.addWidget(self.switch_info)
        layout.addWidget(switch_box)

        self.select_button.clicked.connect(self._select_target)
        self.root_button.clicked.connect(self._select_root)
        self.root_store_button.clicked.connect(self._store_code)
        self.load_button.clicked.connect(self._load_attribute)
        self.create_button.clicked.connect(self._create)
        self.on_button.clicked.connect(lambda checked=False: self._set_work(True))
        self.off_button.clicked.connect(lambda checked=False: self._set_work(False))
        self.connect_button.clicked.connect(self._connect_visibility)
        for button in (self.mode_single, self.mode_pair):
            button.toggled.connect(self._sync_mode)
        self._sync_mode()
        self._sync_switch()
        self._sync_root()

    def _sync_root(self):
        """Show which M_root_CTL receives the stored activation code."""
        selected = selected_roots()
        roots = selected or root_controls()
        if not roots:
            self.root_label.setText('(no M_root_CTL)')
        elif selected:
            self.root_label.setText('selected: ' +
                                    ', '.join(leaf(node) for node in selected))
        else:
            self.root_label.setText('all roots: ' +
                                    ', '.join(leaf(node) for node in roots))

    def _select_root(self):
        """Select every M_root_CTL, so the code goes where the user points."""
        roots = root_controls()
        if not roots:
            QtWidgets.QMessageBox.warning(self, 'TYPE CTL Button',
                                          'This scene has no M_root_CTL.')
            return
        cmds.select(roots, replace=True)
        self._sync_root()

    def _store_code(self):
        """Store the activation code on the selected M_root_CTL."""
        try:
            stored = install_scene_activation()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'TYPE CTL Button', str(exc))
            return
        self.root_label.setText('stored {} attribute(s)'.format(len(stored)))

    def _sync_mode(self):
        pair = self.mode_pair.isChecked()
        self.text_b.setEnabled(pair)
        self.value_b.setEnabled(pair)

    def _select_target(self):
        selection = cmds.ls(selection=True, long=True, type='transform') or []
        if len(selection) != 1:
            QtWidgets.QMessageBox.warning(self, 'TYPE CTL Button',
                                          'Select exactly one controller first.')
            return
        self.target_id = (cmds.ls(selection[0], uuid=True) or [None])[0]
        self.target = selection[0]
        self.target_label.setText(leaf(self.target))
        self.attribute_combo.clear()
        self.attribute_combo.addItems(numeric_attributes(self.target))
        self.attribute_info.setText('')
        self._sync_switch()

    def _refresh_target(self):
        """Re-resolve the chosen controller; it may have been renamed or undone.

        The controller is looked up by its uuid first, so a rename or a
        reparent keeps the dialog working.  None comes back when the
        controller is gone, and the caller asks for it again instead of
        raising.
        """
        found = []
        if self.target_id:
            found = cmds.ls(self.target_id, long=True, type='transform') or []
        if not found and self.target:
            found = cmds.ls(self.target, long=True, type='transform') or []
        self.target = found[0] if len(found) == 1 else None
        return self.target

    def _need_target(self):
        """True when the controller is still there, else a message asking again."""
        if self._refresh_target():
            return True
        QtWidgets.QMessageBox.warning(
            self, 'TYPE CTL Button',
            'The controller is no longer in the scene. Select it again.')
        return False

    def _load_attribute(self):
        if not self._need_target():
            return
        attr = self.attribute_combo.currentText()
        if not attr:
            QtWidgets.QMessageBox.warning(self, 'TYPE CTL Button',
                                          'The controller has no numeric attribute.')
            return
        plug = self.target + '.' + attr
        low, high = attribute_range(self.target, attr)
        kind = cmds.getAttr(plug, type=True)
        self.attribute_info.setText('type {}  range {}  value {}'.format(
            kind, 'unbounded' if low is None else '{} .. {}'.format(low, high),
            cmds.getAttr(plug)))

    def _set_work(self, enabled):
        if not self._need_target():
            return
        try:
            set_button_work(self.target, enabled)
        except Exception as exc:
            report_error(self, 'TYPE CTL Button', exc)
            return
        self._sync_switch()

    def _connect_visibility(self):
        if not self._need_target():
            return
        try:
            connect_buttons_to_control(self.target)
        except Exception as exc:
            report_error(self, 'TYPE CTL Button', exc)

    def _sync_switch(self):
        """Show whether the buttons of the selected controller are on."""
        if not self.target:
            self.switch_info.setText('')
            return
        plug = self.target + '.' + BUTTON_WORK_ATTRIBUTE
        if not cmds.objExists(plug):
            self.switch_info.setText('The buttons of this controller are off.')
            return
        self.switch_info.setText('The buttons of this controller are {}.'.format(
            'on' if cmds.getAttr(plug) else 'off'))

    def _button_matrix(self):
        """World matrix of the selected controller, offset in its own axes."""
        offset = (self.offset_x.value(), self.offset_y.value(), self.offset_z.value())
        return matrix_product(translation_matrix(offset), world_matrix(self.target))

    def _create(self):
        if not self._need_target():
            return
        try:
            created = self._create_buttons()
        except Exception as exc:
            report_error(self, 'TYPE CTL Button', exc)
            return
        activate()
        self._sync_switch()
        QtWidgets.QMessageBox.information(
            self, 'TYPE CTL Button',
            'Created {} button(s) in a group under {}.\nThey stay off until '
            'Buttons on is pressed for this controller.'.format(
                len(created), leaf(self.target)))

    def _create_buttons(self):
        text_a = self.text_a.text().strip()
        text_b = self.text_b.text().strip()
        for text in (text_a, text_b):
            if text and not TEXT_PATTERN.match(text):
                raise ValueError('Text must be 1 to 12 letters or digits: '
                                 + repr(text))
        matrix = self._button_matrix()
        height = self.size_spin.value()
        color = self.color_spin.value()
        base = leaf(self.target)
        created = []
        group = None
        try:
            self._build_controls(created, matrix, height, color, base, text_a, text_b)
            group, created = group_buttons(created, self.target, base + '_btn_grp')
            layout_buttons(created, matrix)
            setup_button_attributes(self.target)
        except Exception:
            if group and cmds.objExists(group):
                cmds.delete(group)
            for name in {leaf(control) for control in created}:
                for node in (cmds.ls(name, long=True) or []):
                    if cmds.nodeType(node) == 'transform':
                        cmds.delete(node)
            raise
        return created

    def _build_controls(self, created, matrix, height, color, base, text_a, text_b):
        attr = self.attribute_combo.currentText()
        if not attr:
            raise ValueError('Load a numeric attribute first.')
        node_id = (cmds.ls(self.target, uuid=True) or [None])[0]
        if not node_id:
            raise ValueError('Cannot identify the controller.')
        if self.mode_single.isChecked():
            value = validate_value(self.target, attr, self.value_a.text())
            control = make_button_ctl(base + '_' + attr + '_btn', self.target,
                                      matrix, text_a, height, color)
            set_action(control, {'kind': 'attr', 'node': node_id, 'attr': attr,
                                 'value': value})
            created.append(control)
        else:
            for text, raw in ((text_a, self.value_a.text()),
                              (text_b, self.value_b.text())):
                value = validate_value(self.target, attr, raw)
                control = make_button_ctl(
                    '{}_{}_{}_btn'.format(base, attr, str(value).replace('.', '_')),
                    self.target, matrix, text, height, color)
                set_action(control, {'kind': 'attr', 'node': node_id, 'attr': attr,
                                     'value': value})
                created.append(control)


# ---------------------------------------------------------------------------
# Automatic activation across scenes and Maya restarts
# ---------------------------------------------------------------------------
def module_folder():
    """Return the folder of this file.

    Only this file's own location is used.  Nothing here searches for a
    controller or scripts folder, because the scene carries the code it needs
    and never has to find a folder on another machine.
    """
    candidates = [globals().get('__file__')]
    try:
        candidates.append(module_folder.__code__.co_filename)
    except AttributeError:
        pass
    module = sys.modules.get(__name__)
    if module is not None:
        candidates.append(getattr(module, '__file__', None))
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.dirname(os.path.abspath(candidate)).replace('\\', '/')
    raise ValueError('Cannot locate this file on disk; run it from its own '
                     'folder so the module sources can be read.')


def ensure_import_path():
    """Put this folder and the controller folder above it on sys.path.

    Buttons built by this module are rebound by importing it again, and the
    modules it works with (for example seamless_fkik_builder.py) sit one
    folder up, so both folders have to be importable after a restart.
    """
    try:
        folder = module_folder()
    except Exception:
        return []
    added = []
    for candidate in (folder, os.path.dirname(folder)):
        if candidate and candidate not in sys.path:
            sys.path.insert(0, candidate)
            added.append(candidate)
    return added


def _deferred_activate(*args):
    try:
        import maya.utils as utils
        utils.executeDeferred(activate)
    except Exception:
        pass


def install_auto_activate():
    """Add permanent script jobs that rebind the buttons whenever a scene loads."""
    for job in getattr(cmds, '_type_ctl_jobs', None) or []:
        try:
            if cmds.scriptJob(exists=job):
                cmds.scriptJob(kill=job, force=True)
        except Exception:
            pass
    jobs = []
    for event in ('SceneOpened', 'PostSceneRead', 'NewSceneOpened'):
        try:
            jobs.append(cmds.scriptJob(event=[event, _deferred_activate],
                                       permanent=True))
        except Exception:
            continue
    cmds._type_ctl_jobs = jobs
    _deferred_activate()
    return jobs


def user_setup_block(module_path=None):
    """Return the startup block that installs the scene script jobs."""
    module_path = module_path or module_folder()
    return '\n'.join([
        USER_SETUP_BEGIN,
        'import os as _type_ctl_os',
        'import sys as _type_ctl_sys',
        "_type_ctl_path = r'" + module_path + "'",
        'for _type_ctl_folder in (_type_ctl_path,',
        '                         _type_ctl_os.path.dirname(_type_ctl_path)):',
        '    if _type_ctl_folder and _type_ctl_folder not in _type_ctl_sys.path:',
        '        _type_ctl_sys.path.insert(0, _type_ctl_folder)',
        'try:',
        '    import maya.utils as _type_ctl_utils',
        '    import TYPE_CTL_Button as _type_ctl_module',
        '    _type_ctl_utils.executeDeferred(_type_ctl_module.install_auto_activate)',
        'except Exception as _type_ctl_error:',
        "    print('TYPE_CTL_Button auto activation failed:', _type_ctl_error)",
        USER_SETUP_END,
        '',
    ])


def install_user_setup(path=None):
    """Append or refresh the auto activation block in Maya's userSetup.py."""
    path = path or os.path.join(cmds.internalVar(userScriptDir=True), 'userSetup.py')
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            text = handle.read()
    except FileNotFoundError:
        text = ''
    newline = '\r\n' if '\r\n' in text else '\n'
    block = user_setup_block().replace('\n', newline)
    start = text.find(USER_SETUP_BEGIN)
    end = text.find(USER_SETUP_END)
    if start != -1 and end != -1 and end > start:
        text = text[:start] + block + text[end + len(USER_SETUP_END):].lstrip('\r\n')
    elif text and not text.endswith(('\n', '\r')):
        text += newline + block
    else:
        text += block
    with open(path, 'w', encoding='utf-8', newline='') as handle:
        handle.write(text)
    return path


# ---------------------------------------------------------------------------
# Scene embedded activation
# ---------------------------------------------------------------------------
ACTIVATION_PREFIX = 'typeCtlActivate_'
SOURCE_ATTRIBUTE = 'typeCtlActivateSources'
TRIGGER_NODE = 'typeCtlButtonActivation'
EMBEDDED_MODULES = ('TYPE_CTL_Button', 'global_reset_bookmark_buttons')


def activate_controls(controls):
    """Register only these buttons and keep the dispatcher of other controllers.

    A scene can hold several controllers with their own buttons.  Registering
    one controller must not stop the dispatcher the others already use, so an
    existing live dispatcher is reused and the new buttons are added to it.
    """
    previous = getattr(cmds, '_type_ctl_dispatcher', None)
    job = getattr(previous, 'job', None)
    if previous is not None and job is not None and cmds.scriptJob(exists=job):
        dispatcher = previous
    else:
        dispatcher = CtlClickDispatcher()
        cmds._type_ctl_dispatcher = dispatcher
    for control in controls:
        try:
            dispatcher.register(control)
        except ValueError:
            continue
    dispatcher.start()
    cmds._type_ctl_dispatcher_job = dispatcher.job
    return dispatcher


def buttons_under(controller):
    """Every button controller that sits under controller."""
    controller = resolve_transform(controller, 'controller')
    found = []
    for control in button_controls():
        if control == controller or control.startswith(controller + '|'):
            found.append(control)
    return found


def gate_controls():
    """Every controller that switches buttons on and holds buttons below it."""
    found = []
    for control in button_controls():
        gate = gate_control(control)
        if gate and gate not in found:
            found.append(gate)
    return found


def root_controls():
    """Every M_root_CTL of the scene."""
    found = []
    for node in cmds.ls('*M_root_CTL*', long=True, type='transform') or []:
        if leaf(node).lower() == 'm_root_ctl' and node not in found:
            found.append(node)
    return found


def selected_roots():
    """The M_root_CTL nodes the user has selected in the outliner or viewport."""
    found = []
    for node in cmds.ls(selection=True, long=True, type='transform') or []:
        if leaf(node).lower() == 'm_root_ctl' and node not in found:
            found.append(node)
    return found


def target_roots(root=None):
    """Where the code goes: the given node, else the selection, else every root."""
    if root:
        return [root]
    selected = selected_roots()
    if selected:
        return selected
    return root_controls()


def activation_attribute(control):
    """The attribute name that follows the name of the controller."""
    return ACTIVATION_PREFIX + re.sub(r'[^A-Za-z0-9_]', '_', leaf(control))


def activation_function_name(control):
    """The name of the function the stored source defines for this controller."""
    return 'activate_' + re.sub(r'[^A-Za-z0-9_]', '_', leaf(control))


EXPECTED_SOURCE_MARKERS = {
    'TYPE_CTL_Button': 'def install_scene_activation',
    'global_reset_bookmark_buttons': 'def seamless_apply_pose',
}


def embedded_module_sources():
    """Return {module name: source} for every module the buttons need.

    The source is read from the file the loaded module came from, so no folder
    layout is assumed.  A module that is not loaded yet is imported by name.
    """
    sources = {}
    for name in EMBEDDED_MODULES:
        module = sys.modules.get(name)
        if module is None:
            try:
                module = __import__(name)
            except ImportError as error:
                raise ValueError(name + ' is not importable; run this file '
                                 'from the folder that holds it.') from error
        path = getattr(module, '__file__', None)
        if not path or not os.path.isfile(path):
            raise ValueError('Cannot read the source of ' + name + '.')
        with open(path, 'r', encoding='utf-8') as handle:
            sources[name] = handle.read()
    return sources


def verify_module_sources(sources):
    """Refuse to store a copy of a module that is out of date.

    Maya keeps the first module it loaded under a name, so an old file on the
    machine can win over the current one.  Storing that copy would hand the
    scene a version that cannot run, so it is caught here instead.
    """
    for name, marker in EXPECTED_SOURCE_MARKERS.items():
        text = sources.get(name) or ''
        if marker not in text:
            module = sys.modules.get(name)
            raise ValueError(
                'The loaded copy of {} is out of date ({}). Remove that old '
                'file or restart Maya, then run this file again.'.format(
                    name, getattr(module, '__file__', 'unknown file')))
    return True

ACTIVATION_SOURCE_TEMPLATE = r'''# Stored on the rig root; defines one activation function for one controller.
CONTROL_UUID = '__CONTROL_UUID__'
SOURCE_ATTRIBUTE = 'typeCtlActivateSources'
EMBEDDED_MODULES = ('TYPE_CTL_Button', 'global_reset_bookmark_buttons')


def _qt_alias():
    """Bridge PySide2 to the PySide6 names the embedded modules import."""
    import sys
    try:
        import PySide6  # noqa: F401
        return
    except ImportError:
        pass
    try:
        import PySide2
        import shiboken2
    except ImportError:
        return
    sys.modules.setdefault('PySide6', PySide2)
    sys.modules.setdefault('shiboken6', shiboken2)
    for part in ('QtWidgets', 'QtCore', 'QtGui'):
        try:
            import importlib
            sys.modules.setdefault('PySide6.' + part,
                                   importlib.import_module('PySide2.' + part))
        except ImportError:
            continue


def _unpack(node):
    """Write the embedded module sources to a temp folder and return it."""
    import json
    import os
    import tempfile
    import maya.cmds as cmds
    plug = node + '.' + SOURCE_ATTRIBUTE
    table = json.loads(cmds.getAttr(plug) or '{}')
    if not table:
        raise ValueError('The scene stores no module sources on ' + node)
    folder = os.path.join(tempfile.gettempdir(), 'type_ctl_embedded')
    if not os.path.isdir(folder):
        os.makedirs(folder)
    for name in EMBEDDED_MODULES:
        if name not in table:
            raise ValueError('The stored sources have no ' + name + '.py')
        path = os.path.join(folder, name + '.py')
        text = table[name]
        try:
            with open(path, 'r', encoding='utf-8') as handle:
                if handle.read() == text:
                    continue
        except (OSError, ValueError):
            pass
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
    return folder


def _load(name, folder):
    """Import the embedded copy, so the scene clicks with its own code."""
    import importlib.util
    import os
    import sys
    path = os.path.join(folder, name + '.py')
    module = sys.modules.get(name)
    if module is not None and getattr(module, '__file__', '') == path:
        return module
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def __FUNCTION_NAME__():
    """Rebind the buttons of this controller from the code stored in the scene."""
    import os
    import sys
    import maya.cmds as cmds
    node = __node__
    matches = cmds.ls(CONTROL_UUID, long=True, type='transform') or []
    if not matches:
        return False
    control = matches[0]
    _qt_alias()
    folder = _unpack(node)
    for candidate in (folder, os.path.dirname(folder)):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)
    modules = {}
    for name in EMBEDDED_MODULES:
        modules[name] = _load(name, folder)
    buttons = modules['TYPE_CTL_Button']
    globals_module = modules.get('global_reset_bookmark_buttons')
    if globals_module is not None:
        try:
            globals_module.register_button_handler()
            globals_module.install_handler_guard()
        except Exception:
            pass
    buttons.activate_controls(buttons.buttons_under(control))
    return True
'''


TRIGGER_SOURCE = r'''# Runs the activation code stored on the rig root when the scene opens.
import maya.cmds as cmds
import maya.utils as utils

PREFIX = 'typeCtlActivate_'
SOURCE_ATTRIBUTE = 'typeCtlActivateSources'


def _stored_plugs():
    # Maya cannot list an attribute with a trailing wildcard, so the roots
    # are found by their source attribute and their attributes are listed.
    found = []
    for source in cmds.ls('*.' + SOURCE_ATTRIBUTE, long=True, recursive=True) or []:
        node = source.rsplit('.', 1)[0]
        for attr in cmds.listAttr(node, userDefined=True) or []:
            if attr.startswith(PREFIX) and attr != SOURCE_ATTRIBUTE:
                plug = node + '.' + attr
                if plug not in found:
                    found.append(plug)
    return found


def _type_ctl_run_stored_activations():
    for plug in _stored_plugs():
        node, attr = plug.rsplit('.', 1)
        try:
            code = cmds.getAttr(plug) or ''
        except Exception:
            continue
        if not code.strip():
            continue
        space = {'__name__': 'typeCtlSceneActivation', '__file__': plug, '__node__': node}
        try:
            exec(compile(code, plug, 'exec'), space)
            function = space.get('activate_' + attr[len(PREFIX):])
            if callable(function):
                function()
        except Exception as error:
            print('TYPE CTL activation on {} failed: {}'.format(plug, error))


try:
    utils.executeDeferred(_type_ctl_run_stored_activations)
except Exception as error:
    print('TYPE CTL activation trigger failed:', error)
'''


RECOVER_ATTRIBUTE = 'typeCtlRecover'


RECOVERY_SOURCE = r'''# Manual recovery stored in the scene; needs no file and no other tool.
# Paste recovery_command() into the script editor when script nodes are blocked.
import importlib.util
import json
import os
import sys
import tempfile

import maya.cmds as cmds

SOURCE_ATTRIBUTE = 'typeCtlActivateSources'
EMBEDDED_MODULES = ('TYPE_CTL_Button', 'global_reset_bookmark_buttons')


def _qt_alias():
    try:
        import PySide6  # noqa: F401
        return
    except ImportError:
        pass
    try:
        import PySide2
        import shiboken2
    except ImportError:
        return
    sys.modules.setdefault('PySide6', PySide2)
    sys.modules.setdefault('shiboken6', shiboken2)
    for part in ('QtWidgets', 'QtCore', 'QtGui'):
        try:
            import importlib
            sys.modules.setdefault('PySide6.' + part,
                                   importlib.import_module('PySide2.' + part))
        except ImportError:
            continue


def _unpack(node):
    table = json.loads(cmds.getAttr(node + '.' + SOURCE_ATTRIBUTE) or '{}')
    if not table:
        raise ValueError('The scene stores no module sources on ' + node)
    folder = os.path.join(tempfile.gettempdir(), 'type_ctl_embedded')
    if not os.path.isdir(folder):
        os.makedirs(folder)
    for name in EMBEDDED_MODULES:
        if name not in table:
            raise ValueError('The stored sources have no ' + name + '.py')
        path = os.path.join(folder, name + '.py')
        try:
            with open(path, 'r', encoding='utf-8') as handle:
                if handle.read() == table[name]:
                    continue
        except (OSError, ValueError):
            pass
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(table[name])
    return folder


def _load(name, folder):
    path = os.path.join(folder, name + '.py')
    module = sys.modules.get(name)
    if module is not None and getattr(module, '__file__', '') == path:
        return module
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def recover():
    """Rebind every button of the scene from the code stored in the scene."""
    _qt_alias()
    done = []
    for plug in cmds.ls('*.' + SOURCE_ATTRIBUTE, long=True, recursive=True) or []:
        node = plug.rsplit('.', 1)[0]
        folder = _unpack(node)
        for candidate in (folder, os.path.dirname(folder)):
            if candidate not in sys.path:
                sys.path.insert(0, candidate)
        modules = {}
        for name in EMBEDDED_MODULES:
            modules[name] = _load(name, folder)
        buttons = modules['TYPE_CTL_Button']
        globals_module = modules.get('global_reset_bookmark_buttons')
        if globals_module is not None:
            try:
                globals_module.register_button_handler()
                globals_module.install_handler_guard()
            except Exception:
                pass
        for control in buttons.gate_controls():
            buttons.activate_controls(buttons.buttons_under(control))
            if control not in done:
                done.append(control)
    print('TYPE CTL recovery: {} controllers activated'.format(len(done)))
    return done


recover()
'''


def recovery_command():
    """The lines a receiver pastes when script nodes are blocked."""
    return ("import maya.cmds as cmds\n"
            "exec(cmds.getAttr(cmds.ls('*." + RECOVER_ATTRIBUTE +
            "', long=True)[0]))")


def activation_source(control):
    """Return the source stored for one controller; it defines its function."""
    identifiers = cmds.ls(control, uuid=True) or []
    if len(identifiers) != 1:
        raise ValueError('Cannot identify controller: ' + str(control))
    return (ACTIVATION_SOURCE_TEMPLATE
            .replace('__CONTROL_UUID__', identifiers[0])
            .replace('__FUNCTION_NAME__', activation_function_name(control)))


def stored_activation_plugs():
    """Every stored activation attribute of the scene.

    Maya cannot list an attribute with a trailing wildcard, so the roots are
    found by their source attribute and their attributes are listed.
    """
    found = []
    for source in cmds.ls('*.' + SOURCE_ATTRIBUTE, long=True, recursive=True) or []:
        node = source.rsplit('.', 1)[0]
        for attr in cmds.listAttr(node, userDefined=True) or []:
            if attr.startswith(ACTIVATION_PREFIX) and attr != SOURCE_ATTRIBUTE:
                plug = node + '.' + attr
                if plug not in found:
                    found.append(plug)
    return found


def run_stored_activation():
    """Run every stored activation function of the scene right now."""
    ran = []
    for plug in stored_activation_plugs():
        node, attr = plug.rsplit('.', 1)
        code = cmds.getAttr(plug) or ''
        if not code.strip():
            continue
        space = {'__name__': 'typeCtlSceneActivation', '__file__': plug, '__node__': node}
        exec(compile(code, plug, 'exec'), space)
        function = space.get('activate_' + attr[len(ACTIVATION_PREFIX):])
        if callable(function) and function():
            ran.append(plug)
    return ran


def install_activation_trigger():
    """Create or refresh the script node that runs the stored code on open."""
    if cmds.objExists(TRIGGER_NODE):
        cmds.delete(TRIGGER_NODE)
    node = cmds.scriptNode(name=TRIGGER_NODE, scriptType=2, sourceType='python',
                           beforeScript='', afterScript=TRIGGER_SOURCE)
    try:
        cmds.setAttr(node + '.scriptType', 2)
    except Exception:
        pass
    return node


def install_scene_activation(root=None, controls=None):
    """Store one activation attribute per controller on M_root_CTL and run it.

    Every controller that holds buttons gets its own attribute, named after
    the controller, so each one is activated on its own when the scene opens.
    """
    controls = controls or gate_controls()
    if not controls:
        raise ValueError('This scene has no controller that holds buttons.')
    roots = target_roots(root)
    if not roots:
        raise ValueError('This scene has no M_root_CTL to store the code on.')
    sources = embedded_module_sources()
    verify_module_sources(sources)
    payload = json.dumps(sources, ensure_ascii=False)
    stored = []
    for root_node in roots:
        for control in controls:
            attr = activation_attribute(control)
            if not cmds.attributeQuery(attr, node=root_node, exists=True):
                cmds.addAttr(root_node, longName=attr, dataType='string')
            cmds.setAttr(root_node + '.' + attr, activation_source(control),
                         type='string')
            stored.append(root_node + '.' + attr)
        if not cmds.attributeQuery(SOURCE_ATTRIBUTE, node=root_node, exists=True):
            cmds.addAttr(root_node, longName=SOURCE_ATTRIBUTE, dataType='string')
        cmds.setAttr(root_node + '.' + SOURCE_ATTRIBUTE, payload, type='string')
        if not cmds.attributeQuery(RECOVER_ATTRIBUTE, node=root_node, exists=True):
            cmds.addAttr(root_node, longName=RECOVER_ATTRIBUTE, dataType='string')
        cmds.setAttr(root_node + '.' + RECOVER_ATTRIBUTE, RECOVERY_SOURCE,
                     type='string')
    install_activation_trigger()
    run_stored_activation()
    return stored


def refresh_scene_activation(root=None):
    """Give every controller that holds buttons its own stored activation.

    Only what is missing is written, so building a button never rewrites the
    sources of a scene that already carries them.  The selected M_root_CTL is
    used when there is one.
    """
    roots = target_roots(root)
    if not roots:
        return []
    added = []
    payload = None
    for control in gate_controls():
        attr = activation_attribute(control)
        for root_node in roots:
            if cmds.attributeQuery(attr, node=root_node, exists=True):
                continue
            if payload is None:
                sources = embedded_module_sources()
                verify_module_sources(sources)
                payload = json.dumps(sources, ensure_ascii=False)
            if not cmds.attributeQuery(SOURCE_ATTRIBUTE, node=root_node, exists=True):
                cmds.addAttr(root_node, longName=SOURCE_ATTRIBUTE, dataType='string')
                cmds.setAttr(root_node + '.' + SOURCE_ATTRIBUTE, payload, type='string')
            cmds.addAttr(root_node, longName=attr, dataType='string')
            cmds.setAttr(root_node + '.' + attr, activation_source(control),
                         type='string')
            added.append(root_node + '.' + attr)
            if not cmds.attributeQuery(RECOVER_ATTRIBUTE, node=root_node,
                                       exists=True):
                cmds.addAttr(root_node, longName=RECOVER_ATTRIBUTE,
                             dataType='string')
                cmds.setAttr(root_node + '.' + RECOVER_ATTRIBUTE, RECOVERY_SOURCE,
                             type='string')
    return added


def clear_scene_activation():
    """Remove the stored activation attributes and the script node."""
    for source in cmds.ls('*.' + SOURCE_ATTRIBUTE, long=True, recursive=True) or []:
        node = source.rsplit('.', 1)[0]
        for attr in cmds.listAttr(node, userDefined=True) or []:
            if (attr.startswith(ACTIVATION_PREFIX) or attr == SOURCE_ATTRIBUTE
                    or attr == RECOVER_ATTRIBUTE):
                try:
                    cmds.deleteAttr(node, attribute=attr)
                except Exception:
                    continue
    if cmds.objExists(TRIGGER_NODE):
        cmds.delete(TRIGGER_NODE)
    return True


def show():
    """Open the TYPE CTL Button dialog and rebind the buttons of the scene.

    The dialog opens even when the buttons cannot be bound, so a binding
    problem never takes the tool away.
    """
    try:
        activate()
    except Exception as exc:
        warn_action('', exc, 'binding the buttons of the scene')
    try:
        install_scene_activation()
    except Exception as exc:
        warn_action('', exc, 'storing the activation code on M_root_CTL')
    dialog = Dialog()
    dialog.show()
    return dialog


if __name__ == '__main__':
    show()
