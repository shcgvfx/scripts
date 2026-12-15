# -*- coding: utf-8 -*-
"""Global reset all and bookmark buttons as letter controllers.

A seamless rig keeps a pose library on its controls root and offers two
global actions through seamless_fkik_builder.seamless_execute_action():

* RESET_ALL - puts the controls back to the pose stored as original.  Its
              scope dialog keeps or resets the global placement controls.
* BOOKMARK  - saves the current pose of all controls or of the selected
              controls under a name, loads a saved bookmark again and stores
              the current pose as original.

seamless_fkik_builder builds these two actions as polygon meshes.  This tool
builds the same two actions as letter shaped controllers through
controller/TYPE_CTL_Button.py, so they behave like every other CTL button:
one text, one controller, one click.  The buttons are created under the
controller that was selected.

Nothing here stores or runs code in the scene.  A button keeps its action in
the string attribute typeCtlAction on the button controller and the pose
library stays where the seamless rig keeps it, so the buttons survive save
and reload and are rebound by activate().
"""
import glob
import os
import sys

import maya.cmds as cmds
from PySide6 import QtWidgets

MODULE_NAME = 'global_reset_bookmark_buttons'
BUTTON_KIND = 'seamlessglobal'
BUTTON_SPECS = (
    ('RESET_ALL', 'R', 17),
    ('BOOKMARK', 'B', 18),
)
USER_SETUP_BEGIN = '# BEGIN_GLOBAL_RESET_BOOKMARK_AUTO_ACTIVATE'
USER_SETUP_END = '# END_GLOBAL_RESET_BOOKMARK_AUTO_ACTIVATE'


# ---------------------------------------------------------------------------
# Modules and node helpers
# ---------------------------------------------------------------------------
def module_folder():
    """Return the controller folder, even when an editor runs this without __file__."""
    name = MODULE_NAME + '.py'
    candidates = [globals().get('__file__')]
    try:
        candidates.append(module_folder.__code__.co_filename)
    except AttributeError:
        pass
    module = sys.modules.get(__name__)
    if module is not None:
        candidates.append(getattr(module, '__file__', None))
    folders = [entry for entry in sys.path if entry]
    try:
        folders.append(cmds.internalVar(userScriptDir=True))
    except Exception:
        pass
    folders.append(os.getcwd())
    for folder in folders:
        candidates.append(os.path.join(folder, name))
        candidates.append(os.path.join(folder, 'controller', name))
    try:
        documents = os.path.dirname(os.path.dirname(
            cmds.internalVar(userAppDir=True).rstrip('/\\')))
        for pattern in ('*/scripts/controller/' + name,
                        '*/*/scripts/controller/' + name,
                        '*/controller/' + name):
            candidates.extend(sorted(glob.glob(os.path.join(documents, pattern))))
    except Exception:
        pass
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return os.path.dirname(os.path.abspath(candidate)).replace('\\', '/')
    raise ValueError('Cannot locate controller/' + name + '; add the '
                     'controller folder to sys.path.')


def _import(name, what):
    module = sys.modules.get(name)
    if module is not None:
        return module
    folder = module_folder()
    if folder not in sys.path:
        sys.path.insert(0, folder)
    try:
        __import__(name)
    except ImportError as exc:
        raise ValueError('The buttons need controller/' + name + ', which is '
                         'not importable.') from exc
    return sys.modules[name]


def type_ctl_module():
    """Return controller/TYPE_CTL_Button.py, which builds the letter shapes."""
    return _import('TYPE_CTL_Button', 'the letter buttons')


def seamless_module():
    """Return controller/seamless_fkik_builder.py, the owner of the actions."""
    return _import('seamless_fkik_builder', 'the global actions')


def leaf(node):
    return node.rsplit('|', 1)[-1].rsplit(':', 1)[-1]


def _uuid(node):
    matches = cmds.ls(node, uuid=True) or []
    if len(matches) != 1:
        raise ValueError('Cannot identify node: ' + str(node))
    return matches[0]


def _resolve(node, what):
    matches = cmds.ls(node, long=True, type='transform') or []
    if len(matches) != 1:
        raise ValueError('Expected one {} for {!r}; found {}.'.format(
            what, node, len(matches)))
    return matches[0]


# ---------------------------------------------------------------------------
# Rig root
# ---------------------------------------------------------------------------
def rig_roots():
    """Every node that stores seamless rig metadata.

    The lookup is handed to the seamless builder, so a rig saved under any
    of its attribute names is found without repeating those names here.
    """
    finder = getattr(seamless_module(), '_seamless_rig_roots', None)
    if finder is None:
        raise ValueError('controller/seamless_fkik_builder.py cannot list the '
                         'rig roots; use the current version of that file.')
    roots = finder() or []
    if not roots:
        raise ValueError('This scene has no seamless rig metadata.')
    return roots


def find_rig_root(node):
    """Return the rig root that owns node: nearest ancestor, else the only root."""
    roots = rig_roots()
    current = _resolve(node, 'controller')
    while current:
        if current in roots:
            return current
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None
    if len(roots) == 1:
        return roots[0]
    raise ValueError('This controller is not inside a rig with saved metadata.')


# ---------------------------------------------------------------------------
# Button action
# ---------------------------------------------------------------------------
def execute_action(payload, selected_before_click=None):
    """Run the global action stored on a reset all or bookmark button."""
    try:
        action = payload.get('action')
        if action not in ('RESET_ALL', 'BOOKMARK'):
            raise ValueError('Unknown global button action: ' + str(action))
        seamless_module().seamless_execute_action(
            (payload['root'], None, action), selected_before_click)
    except Exception as exc:
        QtWidgets.QMessageBox.warning(None, 'Global Reset / Bookmark', str(exc))


def register_button_handler():
    """Teach TYPE_CTL_Button how to run the buttons built by this module."""
    type_ctl_module().register_handler(BUTTON_KIND, execute_action)


def activate():
    """Rebind every global button of the current scene; safe to call again."""
    register_button_handler()
    return type_ctl_module().activate()


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def build(controller, root=None, height=1.0, offset=(0.0, 0.0, 0.0), name=None):
    """Create the reset all and bookmark buttons under controller.

    Returns a dict with controller, root, group and buttons.
    """
    ctl = type_ctl_module()
    controller = _resolve(controller, 'controller')
    root = _resolve(root, 'rig root') if root else find_rig_root(controller)
    root_id = _uuid(root)
    base = (name or leaf(controller)).strip()
    if not base:
        raise ValueError('The buttons need a name.')
    matrix = ctl.matrix_product(
        ctl.translation_matrix(tuple(float(value) for value in offset)),
        ctl.world_matrix(controller))
    created = []
    group = None
    buttons = {}
    try:
        for action, text, color in BUTTON_SPECS:
            created.append(ctl.make_button_ctl(
                '{}_{}_btn'.format(base, action), controller, matrix, text,
                float(height), color=color))
        group, moved = ctl.group_buttons(created, controller,
                                          base + '_global_btn_grp')
        ctl.layout_buttons(moved, matrix)
        for (action, _text, _color), control in zip(BUTTON_SPECS, moved):
            ctl.set_action(control, {'kind': BUTTON_KIND, 'root': root_id,
                                     'action': action})
            buttons[action] = control
        ctl.connect_buttons_to_control(controller, controls=moved)
        # A new pair of buttons has to work as soon as it is built, so the
        # controller is switched on here instead of relying on the default
        # value of the work attribute.
        ctl.set_button_work(controller, True)
    except Exception:
        if group and cmds.objExists(group):
            cmds.delete(group)
        for control in created:
            if cmds.objExists(control):
                cmds.delete(control)
        raise
    activate()
    return {'controller': controller, 'root': root, 'group': group,
            'buttons': buttons}


# ---------------------------------------------------------------------------
# Dialog
# ---------------------------------------------------------------------------
class Dialog(QtWidgets.QDialog):
    """Build the global buttons under the controller that was selected."""

    def __init__(self, parent=None):
        super().__init__(parent or type_ctl_module().maya_main_window())
        self.setWindowTitle('Global Reset / Bookmark Buttons')
        self.controller = None
        self.controller_id = None
        self._build()

    def _build(self):
        layout = QtWidgets.QVBoxLayout(self)

        select_row = QtWidgets.QHBoxLayout()
        self.select_button = QtWidgets.QPushButton('Select controller')
        self.target_label = QtWidgets.QLabel('(none)')
        select_row.addWidget(self.select_button)
        select_row.addWidget(self.target_label, 1)
        layout.addLayout(select_row)

        form = QtWidgets.QFormLayout()
        self.name_edit = QtWidgets.QLineEdit('')
        self.size_spin = QtWidgets.QDoubleSpinBox()
        self.size_spin.setRange(0.01, 100.0)
        self.size_spin.setValue(1.0)
        self.offset_x = QtWidgets.QDoubleSpinBox()
        self.offset_y = QtWidgets.QDoubleSpinBox()
        self.offset_z = QtWidgets.QDoubleSpinBox()
        for spin in (self.offset_x, self.offset_y, self.offset_z):
            spin.setRange(-10000.0, 10000.0)
            spin.setValue(0.0)
        form.addRow('Name', self.name_edit)
        form.addRow('Size', self.size_spin)
        form.addRow('Offset X', self.offset_x)
        form.addRow('Offset Y', self.offset_y)
        form.addRow('Offset Z', self.offset_z)
        layout.addLayout(form)

        self.create_button = QtWidgets.QPushButton('Create buttons')
        layout.addWidget(self.create_button)
        self.info = QtWidgets.QLabel('')
        layout.addWidget(self.info)

        switch_box = QtWidgets.QGroupBox('Button switch')
        switch_layout = QtWidgets.QVBoxLayout(switch_box)
        switch_row = QtWidgets.QHBoxLayout()
        self.on_button = QtWidgets.QPushButton('Buttons on')
        self.off_button = QtWidgets.QPushButton('Buttons off')
        switch_row.addWidget(self.on_button)
        switch_row.addWidget(self.off_button)
        switch_layout.addLayout(switch_row)
        self.connect_button = QtWidgets.QPushButton('Connect visibility')
        switch_layout.addWidget(self.connect_button)
        layout.addWidget(switch_box)

        self.select_button.clicked.connect(self._select)
        self.create_button.clicked.connect(self._create)
        self.on_button.clicked.connect(lambda checked=False: self._set_work(True))
        self.off_button.clicked.connect(lambda checked=False: self._set_work(False))
        self.connect_button.clicked.connect(self._connect_visibility)

    def _refresh_controller(self):
        """Re-resolve the chosen controller; it may have been renamed or undone."""
        found = []
        if self.controller_id:
            found = cmds.ls(self.controller_id, long=True, type='transform') or []
        if not found and self.controller:
            found = cmds.ls(self.controller, long=True, type='transform') or []
        self.controller = found[0] if len(found) == 1 else None
        return self.controller

    def _need_controller(self):
        if self._refresh_controller():
            return True
        QtWidgets.QMessageBox.warning(
            self, 'Global Reset / Bookmark',
            'Select the controller that should hold the buttons.')
        return False

    def _select(self):
        selection = cmds.ls(selection=True, long=True, type='transform') or []
        if len(selection) != 1:
            QtWidgets.QMessageBox.warning(
                self, 'Global Reset / Bookmark',
                'Select exactly one controller first.')
            return
        self.controller_id = (cmds.ls(selection[0], uuid=True) or [None])[0]
        self.controller = selection[0]
        self.target_label.setText(leaf(self.controller))
        try:
            root = find_rig_root(self.controller)
        except Exception as exc:
            self.info.setText(str(exc))
            return
        self.info.setText('Rig root: ' + leaf(root))

    def _create(self):
        if not self._need_controller():
            return
        try:
            result = build(self.controller,
                           height=self.size_spin.value(),
                           offset=(self.offset_x.value(), self.offset_y.value(),
                                   self.offset_z.value()),
                           name=self.name_edit.text().strip() or None)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Global Reset / Bookmark', str(exc))
            return
        self.info.setText('Created R and B under {}. The buttons are switched '
                          'on.'.format(leaf(result['controller'])))

    def _set_work(self, enabled):
        if not self._need_controller():
            return
        try:
            type_ctl_module().set_button_work(self.controller, enabled)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Global Reset / Bookmark', str(exc))

    def _connect_visibility(self):
        if not self._need_controller():
            return
        try:
            controls = type_ctl_module().button_controls()
            type_ctl_module().connect_buttons_to_control(self.controller,
                                                         controls=controls)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Global Reset / Bookmark', str(exc))


# ---------------------------------------------------------------------------
# Automatic activation across scenes and Maya restarts
# ---------------------------------------------------------------------------
def _deferred_activate(*args):
    try:
        import maya.utils as utils
        utils.executeDeferred(activate)
    except Exception:
        pass


def install_auto_activate():
    """Add permanent script jobs that rebind the buttons whenever a scene loads."""
    for job in getattr(cmds, '_global_reset_bookmark_jobs', None) or []:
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
    cmds._global_reset_bookmark_jobs = jobs
    _deferred_activate()
    return jobs


def user_setup_block(module_path=None):
    """Return the startup block that installs the scene script jobs."""
    module_path = module_path or module_folder()
    return '\n'.join([
        USER_SETUP_BEGIN,
        'import sys as _global_reset_bookmark_sys',
        "_global_reset_bookmark_path = r'" + module_path + "'",
        'if _global_reset_bookmark_path not in _global_reset_bookmark_sys.path:',
        '    _global_reset_bookmark_sys.path.insert(0, _global_reset_bookmark_path)',
        'try:',
        '    import maya.utils as _global_reset_bookmark_utils',
        '    import ' + MODULE_NAME + ' as _global_reset_bookmark_module',
        '    _global_reset_bookmark_utils.executeDeferred('
        '_global_reset_bookmark_module.install_auto_activate)',
        'except Exception as _global_reset_bookmark_error:',
        "    print('global_reset_bookmark_buttons auto activation failed:', "
        '_global_reset_bookmark_error)',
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


def show():
    """Open the dialog and rebind the global buttons of the scene."""
    try:
        activate()
    except Exception as exc:
        type_ctl_module().warn_action('', exc, 'binding the global buttons')
    dialog = Dialog()
    dialog.show()
    return dialog


if __name__ == '__main__':
    show()
