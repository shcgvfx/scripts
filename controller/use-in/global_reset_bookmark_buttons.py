# -*- coding: utf-8 -*-
"""Global reset all and bookmark buttons as letter controllers.

A seamless rig keeps a pose library on its controls root and offers two
global actions, RESET_ALL and BOOKMARK.  Both run from this file alone: the
pose helpers live here, so no other module has to be installed or embedded:

* RESET_ALL - puts the controls back to the pose stored as original.  Its
              scope dialog keeps or resets the global placement controls.
* BOOKMARK  - saves the current pose of all controls or of the selected
              controls under a name, loads a saved bookmark again and stores
              the current pose as original.

The rig builder can also build these two actions as polygon meshes.  This tool
builds the same two actions as letter shaped controllers through
controller/TYPE_CTL_Button.py, so they behave like every other CTL button:
one text, one controller, one click.  The buttons are created under the
controller that was selected.

Nothing here stores or runs code in the scene.  A button keeps its action in
the string attribute typeCtlAction on the button controller and the pose
library stays where the seamless rig keeps it, so the buttons survive save
and reload and are rebound by activate().
"""
import json
import math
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
    """Return the folder of this file.

    Only this file's own location is used; nothing searches for a controller
    or scripts folder, because the scene carries the code it needs.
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
                     'folder.')


def _import(name, what):
    """Return a module by name; only this file's own folder is added."""
    module = sys.modules.get(name)
    if module is not None:
        return module
    try:
        __import__(name)
        return sys.modules[name]
    except ImportError:
        pass
    try:
        folder = module_folder()
    except ValueError:
        folder = None
    for candidate in (folder, os.path.dirname(folder) if folder else None):
        if candidate and candidate not in sys.path:
            sys.path.insert(0, candidate)
    try:
        __import__(name)
    except ImportError as exc:
        raise ValueError('The buttons need ' + name + ', which is not '
                         'importable.') from exc
    return sys.modules[name]


def type_ctl_module():
    """Return controller/TYPE_CTL_Button.py, which builds the letter shapes."""
    return _import('TYPE_CTL_Button', 'the letter buttons')


RIG_ATTRIBUTE = 'seamlessRig'
POSE_ATTRIBUTE = 'seamlessPoses'


def _attribute_names(node, name):
    """Saved attribute names on node that hold name, current name first."""
    try:
        names = cmds.listAttr(node, userDefined=True) or []
    except Exception:
        return []
    wanted = name.lower()
    current = [attr for attr in names if attr.lower() == wanted]
    prefixed = [attr for attr in names
                if attr.lower().endswith(wanted) and attr.lower() != wanted]
    return current + prefixed


def _seamless_read_attribute(node, name):
    """Return (plug, value) for a saved attribute, preferring the current name."""
    failure = None
    for attr in _attribute_names(node, name) or [name]:
        plug = node + '.' + attr
        try:
            return plug, cmds.getAttr(plug)
        except Exception as exc:
            failure = exc
    raise ValueError('Missing saved attribute on {}: {} ({})'.format(
        node, name, failure))


def _seamless_node(identifier):
    matches = cmds.ls(identifier, long=True) or []
    if len(matches) != 1:
        raise ValueError('Saved rig node is missing or ambiguous: ' + str(identifier))
    return matches[0]


def seamless_pose_library_get(serialized, name):
    try:
        library = json.loads(serialized or '{}')
    except (TypeError, ValueError) as exc:
        raise ValueError('Invalid pose library JSON.') from exc
    if not isinstance(library, dict):
        raise ValueError('Invalid pose library.')
    result = library[name]
    if not isinstance(result, list):
        raise ValueError('Invalid saved pose.')
    return result


def seamless_pose_library_update(serialized, name, snapshot):
    if not isinstance(name, str) or not name.strip():
        raise ValueError('Pose name must not be empty.')
    try:
        library = json.loads(serialized or '{}')
    except (TypeError, ValueError) as exc:
        raise ValueError('Invalid pose library JSON.') from exc
    if not isinstance(library, dict) or not isinstance(snapshot, list):
        raise ValueError('Invalid pose library or snapshot.')
    library[name.strip()] = snapshot
    return json.dumps(library, ensure_ascii=False, allow_nan=False,
                      sort_keys=True)


def seamless_filter_pose(snapshot, control_ids):
    wanted = set(control_ids)
    if not wanted:
        raise ValueError('Select at least one control.')
    result = [entry for entry in snapshot if entry.get('uuid') in wanted]
    if not result:
        raise ValueError('The selected controls are not present in this pose.')
    return result


def seamless_capture_pose(nodes):
    """Capture keyable scalar values on the given controls."""
    result = []
    seen = set()
    for node in nodes:
        matches = cmds.ls(node, long=True, type='transform') or []
        if len(matches) != 1:
            raise ValueError('Expected one pose control for {!r}; found {}.'.format(
                node, len(matches)))
        path = matches[0]
        identifiers = cmds.ls(path, uuid=True) or []
        if len(identifiers) != 1:
            raise ValueError('Cannot identify pose control: ' + path)
        identifier = identifiers[0]
        if identifier in seen:
            continue
        seen.add(identifier)
        values = {}
        for attr in cmds.listAttr(path, keyable=True, scalar=True,
                                  unlocked=True) or []:
            plug = path + '.' + attr
            if not cmds.getAttr(plug, settable=True):
                continue
            value = cmds.getAttr(plug)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('Unsupported or non-finite pose value: ' + plug)
            values[attr] = value
        result.append({'uuid': identifier, 'path': path, 'values': values})
    return result


def _prepare_pose_restore(snapshot):
    """Resolve and validate every saved channel before modifying any of them."""
    if not isinstance(snapshot, list):
        raise ValueError('Invalid pose snapshot: expected a list of controls.')
    writes, seen = [], set()
    for entry in snapshot:
        if not isinstance(entry, dict) or not isinstance(entry.get('uuid'), str):
            raise ValueError('Invalid pose control record.')
        values = entry.get('values')
        if not isinstance(values, dict):
            raise ValueError('Invalid pose channel record.')
        matches = cmds.ls(entry['uuid'], long=True, type='transform') or []
        if len(matches) != 1:
            raise ValueError('Saved pose control is missing or ambiguous: '
                             '{}'.format(entry.get('path', entry['uuid'])))
        for attr, value in values.items():
            if (not isinstance(attr, str) or not attr
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)):
                raise ValueError('Invalid saved pose channel or value.')
            plug = matches[0] + '.' + attr
            if plug in seen:
                raise ValueError('Duplicate saved pose channel: ' + plug)
            seen.add(plug)
            if not cmds.objExists(plug) or not cmds.getAttr(plug, settable=True):
                raise ValueError('Saved pose channel is missing or cannot be '
                                 'set: ' + plug)
            writes.append((plug, value))
    return writes


def seamless_apply_pose(snapshot, key=False):
    """Restore a checked snapshot as a single undoable operation."""
    writes = _prepare_pose_restore(snapshot)
    if not writes:
        return
    if not cmds.undoInfo(query=True, state=True):
        raise ValueError('Enable Maya undo before restoring a pose.')
    cmds.undoInfo(openChunk=True, chunkName='Restore FKIK Pose')
    changed = False
    try:
        for plug, value in writes:
            cmds.setAttr(plug, value)
            changed = True
            if key:
                cmds.setKeyframe(plug)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        if changed:
            cmds.undo()
        raise
    else:
        cmds.undoInfo(closeChunk=True)


class _PoseTools:
    """The pose helpers of this file, shaped like the module they replace."""

    _seamless_read_attribute = staticmethod(_seamless_read_attribute)
    seamless_pose_library_get = staticmethod(seamless_pose_library_get)
    seamless_pose_library_update = staticmethod(seamless_pose_library_update)
    seamless_filter_pose = staticmethod(seamless_filter_pose)
    seamless_capture_pose = staticmethod(seamless_capture_pose)
    seamless_apply_pose = staticmethod(seamless_apply_pose)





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

    The current attribute name is matched first; a scene that still stores the
    metadata under a prefixed name is found by scanning the transforms.
    """
    roots = []
    for plug in cmds.ls('*.' + RIG_ATTRIBUTE, long=True, recursive=True) or []:
        root = plug.rsplit('.', 1)[0]
        if root not in roots:
            roots.append(root)
    if not roots:
        for node in cmds.ls(type='transform', long=True) or []:
            if _attribute_names(node, RIG_ATTRIBUTE) and node not in roots:
                roots.append(node)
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
def _root_candidates():
    """Every rig root of the scene, or an empty list when there is none."""
    try:
        return rig_roots()
    except Exception:
        return []


def _root_from_identifier(identifier):
    """The saved rig root when the stored identifier still resolves to one node.

    A button stores the identifier of the rig root it was built for.  A scene
    that was imported again, a rig that was rebuilt or a duplicated hierarchy
    gives that node a new identifier, so the stored one comes back missing or
    ambiguous and the click cannot run.
    """
    if not identifier:
        return None
    matches = cmds.ls(identifier, long=True, type='transform') or []
    return matches[0] if len(matches) == 1 else None


def _nearest_root(node, roots):
    """The rig root above node, so a button finds the rig it sits in."""
    current = node
    for _ in range(64):
        if not current:
            return None
        if current in roots:
            return current
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        current = parents[0] if parents else None
    return None


def _relink(control, payload, root):
    """Store a recovered rig root on the button, so the next click is clean."""
    if not control or not cmds.objExists(control):
        return
    try:
        action = dict(payload)
        action['root'] = _uuid(root)
        type_ctl_module().set_action(control, action)
        cmds.warning('Global Reset / Bookmark: the buttons were relinked to '
                     'the rig root {}.'.format(leaf(root)))
    except Exception:
        pass


def _resolve_root(payload, control=None):
    """Return the rig root of a button, recovering a stale saved identifier."""
    stored = payload.get('root')
    root = _root_from_identifier(stored)
    if root:
        return root
    roots = _root_candidates()
    found = _nearest_root(control, roots) if control else None
    if not found and len(roots) == 1:
        found = roots[0]
    if not found:
        raise ValueError(
            'Saved rig node is missing or ambiguous: {}. Select the controller '
            'that holds the buttons and build them again.'.format(stored))
    _relink(control, payload, found)
    return found


def _saved_paths(library):
    """Map every saved control identifier to the path it was captured at.

    The pose library keeps a path beside every identifier, so a control that
    was rebuilt and got a new identifier can still be found.
    """
    index = {}
    try:
        data = json.loads(library or '{}')
    except (TypeError, ValueError):
        return index
    if not isinstance(data, dict):
        return index
    for snapshot in data.values():
        if not isinstance(snapshot, list):
            continue
        for entry in snapshot:
            if (isinstance(entry, dict) and isinstance(entry.get("uuid"), str)
                    and entry.get("path")):
                index.setdefault(entry["uuid"], entry["path"])
    return index


def _find_replacement(path):
    """The control that took the place of a saved one, by path then by name."""
    if not path:
        return None
    for candidate in (path, path.rsplit('|', 1)[-1]):
        if not candidate:
            continue
        matches = cmds.ls(candidate, long=True, type='transform') or []
        if len(matches) == 1:
            return matches[0]
    return None


def _live_controls(identifiers, paths=None):
    """Resolve saved control identifiers into nodes.

    Returns (nodes, dead, healed).  A saved identifier that no longer resolves
    is looked up by the path it was captured at, so a rebuilt control is used
    again; healed maps the saved identifier to the identifier it has now.
    """
    paths = paths or {}
    nodes, dead, healed = [], [], {}
    for identifier in identifiers:
        matches = cmds.ls(identifier, long=True, type='transform') or []
        if len(matches) == 1:
            nodes.append(matches[0])
            continue
        node = _find_replacement(paths.get(identifier))
        if node is None:
            dead.append(str(identifier))
            continue
        try:
            healed[identifier] = _uuid(node)
        except Exception:
            dead.append(str(identifier))
            continue
        nodes.append(node)
    return nodes, dead, healed


def _live_pose(snapshot, paths=None):
    """Heal a saved pose: current identifiers and channels that still exist.

    Returns (entries, dead, dropped) where dropped counts saved channels that
    the control no longer has or no longer allows to be set.
    """
    paths = paths or {}
    live, dead, dropped, seen = [], [], 0, set()
    for entry in snapshot:
        if not isinstance(entry, dict) or not isinstance(entry.get("uuid"), str):
            dead.append(str(entry))
            continue
        identifier = entry["uuid"]
        matches = cmds.ls(identifier, long=True, type='transform') or []
        node = matches[0] if len(matches) == 1 else _find_replacement(
            entry.get("path") or paths.get(identifier))
        if node is None:
            dead.append(str(entry.get("path", identifier)))
            continue
        try:
            current = _uuid(node)
        except Exception:
            dead.append(str(entry.get("path", identifier)))
            continue
        if current in seen:
            continue
        seen.add(current)
        values = {}
        for attr, value in (entry.get("values") or {}).items():
            plug = node + "." + str(attr)
            if (isinstance(attr, str) and attr
                    and isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and math.isfinite(value)
                    and cmds.objExists(plug)
                    and cmds.getAttr(plug, settable=True)):
                values[attr] = value
            else:
                dropped += 1
        if not values:
            dead.append(str(entry.get("path", identifier)))
            continue
        live.append({"uuid": current, "path": node, "values": values})
    return live, dead, dropped


def _report_state(dead, healed=None, dropped=0):
    """Write warnings about what was relinked and what was skipped."""
    healed = healed or {}
    try:
        if healed:
            cmds.warning('Global Reset / Bookmark: {} saved control(s) were '
                         'relinked to the controls that replaced them.'.format(
                             len(healed)))
        if dropped:
            cmds.warning('Global Reset / Bookmark: {} saved channel(s) no '
                         'longer exist and were skipped.'.format(dropped))
        if dead:
            shown = ', '.join(dead[:5]) + (' ...' if len(dead) > 5 else '')
            cmds.warning('Global Reset / Bookmark: {} saved control(s) no '
                         'longer exist and were skipped: {}'.format(
                             len(dead), shown))
    except Exception:
        pass


class BookmarkEditor(QtWidgets.QDialog):
    """List, load and delete named bookmarks."""
    def __init__(self, plug, parent=None):
        super().__init__(parent)
        self.plug = plug
        self.setWindowTitle('Bookmark Editor')
        self.resize(360, 350)
        layout = QtWidgets.QVBoxLayout(self)
        self.items = QtWidgets.QListWidget()
        layout.addWidget(self.items)
        self.scope = QtWidgets.QComboBox()
        self.scope.addItems(['Saved controls', 'Selected controls only'])
        layout.addWidget(self.scope)
        buttons = QtWidgets.QHBoxLayout()
        load = QtWidgets.QPushButton('Load')
        delete = QtWidgets.QPushButton('Delete')
        close = QtWidgets.QPushButton('Close')
        for button in (load, delete, close):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        load.clicked.connect(self.accept)
        self.items.itemDoubleClicked.connect(lambda item: self.accept())
        delete.clicked.connect(self.delete_selected)
        close.clicked.connect(self.reject)
        self.refresh()

    def refresh(self):
        self.items.clear()
        data = json.loads(cmds.getAttr(self.plug) or '{}')
        self.items.addItems(sorted(name for name in data if name != 'original'))
        if self.items.count():
            self.items.setCurrentRow(0)

    def delete_selected(self):
        item = self.items.currentItem()
        if not item:
            return
        name = item.text()
        answer = QtWidgets.QMessageBox.question(
            self, 'Delete bookmark', 'Delete {!r}?'.format(name),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No)
        if answer != QtWidgets.QMessageBox.Yes:
            return
        data = json.loads(cmds.getAttr(self.plug) or '{}')
        if name in data and name != 'original':
            del data[name]
            cmds.setAttr(self.plug, json.dumps(data, ensure_ascii=False,
                                              allow_nan=False, sort_keys=True), type='string')
        self.refresh()


def _run_global_action(module, root, action, selected_before_click):
    """Run a global action with the controls that exist in the scene now.

    Saved controls are resolved by identifier first and by the path they were
    captured at second, so a rebuilt control is used again.  What cannot be
    resolved is skipped and reported instead of stopping the whole action.
    """
    _, raw = module._seamless_read_attribute(root, 'seamlessRig')
    metadata = json.loads(raw)
    plug, library = module._seamless_read_attribute(root, 'seamlessPoses')
    library = library or '{}'
    key = bool(getattr(cmds, '_seamless_key', False))
    paths = _saved_paths(library)
    saved = list(metadata.get('controls') or [])
    nodes, dead, healed = _live_controls(saved, paths)
    if not nodes:
        raise ValueError('None of the saved controls of this rig exist any more. '
                         'Build the rig again.')
    current = [_uuid(node) for node in nodes]
    placement, placement_dead, placement_healed = _live_controls(
        list(metadata.get('global_controls') or []), paths)
    keep = {_uuid(node) for node in placement}
    _report_state(dead + placement_dead, dict(healed, **placement_healed))

    def healed_pose(name):
        """The saved pose of name, healed against the controls of today."""
        pose = module.seamless_pose_library_get(library, name)
        pose, pose_dead, dropped = _live_pose(pose, paths)
        _report_state(pose_dead, {}, dropped)
        if not pose:
            raise ValueError('The saved pose {!r} has no control that still '
                             'exists.'.format(name))
        return pose

    if action == 'RESET_ALL':
        choice, accepted = QtWidgets.QInputDialog.getItem(
            None, 'Reset character', 'Scope',
            ['Body only (keep global placement)',
             'All controls (including global placement)'], 0, False)
        if not accepted:
            return
        pose = healed_pose('original')
        if choice == 'Body only (keep global placement)':
            pose = module.seamless_filter_pose(
                pose, [identifier for identifier in current if identifier not in keep])
        module.seamless_apply_pose(pose, key=key)
        return

    choice, accepted = QtWidgets.QInputDialog.getItem(
        None, 'Pose bookmark', 'Action',
        ['Save all controls', 'Save selected controls', 'Load bookmark',
         'Save current pose as original', 'Import pose JSON',
         'Export pose JSON', 'Import animation JSON',
         'Export animation JSON'], 0, False)
    if not accepted:
        return
    if choice == 'Export animation JSON':
        start, ok = QtWidgets.QInputDialog.getDouble(
            None, 'Export animation', 'Start frame', cmds.playbackOptions(q=True, min=True), decimals=3)
        if not ok:
            return
        end, ok = QtWidgets.QInputDialog.getDouble(
            None, 'Export animation', 'End frame', cmds.playbackOptions(q=True, max=True), decimals=3)
        if not ok:
            return
        if end < start:
            raise ValueError('End frame must not precede start frame.')
        records = []
        for node in nodes:
            channels = {}
            for attr in cmds.listAttr(node, keyable=True, scalar=True) or []:
                channel = node + '.' + attr
                times = cmds.keyframe(channel, q=True, time=(start, end), timeChange=True) or []
                values = cmds.keyframe(channel, q=True, time=(start, end), valueChange=True) or []
                if times:
                    channels[attr] = [[t, v] for t, v in zip(times, values)]
            if channels:
                records.append({'uuid': _uuid(node), 'path': node, 'channels': channels})
        if not records:
            raise ValueError('No controller keys found in that range.')
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, 'Export animation JSON', 'animation.json', 'JSON files (*.json)')
        if filename:
            with open(filename, 'w', encoding='utf-8') as handle:
                json.dump({'format': 'controller-animation-1', 'start': start,
                           'end': end, 'controls': records}, handle,
                          ensure_ascii=False, allow_nan=False, indent=2)
        return
    if choice == 'Import animation JSON':
        filename, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, 'Import animation JSON', '', 'JSON files (*.json)')
        if not filename:
            return
        with open(filename, 'r', encoding='utf-8') as handle:
            document = json.load(handle)
        if (not isinstance(document, dict) or document.get('format') != 'controller-animation-1'
                or not isinstance(document.get('controls'), list)):
            raise ValueError('Invalid animation JSON.')
        allowed = set(current)
        writes, seen = [], set()
        for entry in document['controls']:
            if not isinstance(entry, dict) or not isinstance(entry.get('uuid'), str) or not isinstance(entry.get('channels'), dict):
                raise ValueError('Invalid animation control.')
            matches = cmds.ls(entry['uuid'], long=True, type='transform') or []
            node = matches[0] if len(matches) == 1 else _find_replacement(entry.get('path'))
            if not node or _uuid(node) not in allowed:
                raise ValueError('Animation contains a missing or non-rig control.')
            for attr, keys in entry['channels'].items():
                if not isinstance(attr, str) or not attr or not isinstance(keys, list):
                    raise ValueError('Invalid animation channel.')
                plug_name = node + '.' + attr
                if not cmds.objExists(plug_name) or attr not in (cmds.listAttr(node, keyable=True, scalar=True) or []):
                    raise ValueError('Animation channel is missing or not keyable: ' + plug_name)
                for pair in keys:
                    if (not isinstance(pair, list) or len(pair) != 2 or
                            any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in pair)):
                        raise ValueError('Invalid animation key.')
                    identity = (plug_name, pair[0])
                    if identity in seen:
                        raise ValueError('Duplicate animation key.')
                    seen.add(identity)
                    writes.append((plug_name, pair[0], pair[1]))
        if not writes:
            raise ValueError('Animation contains no keys.')
        answer = QtWidgets.QMessageBox.question(
            None, 'Import animation JSON',
            'Import {} keys at their saved frames? Existing keys at those frames may be replaced.'.format(len(writes)),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
        if answer != QtWidgets.QMessageBox.Yes:
            return
        if not cmds.undoInfo(query=True, state=True):
            raise ValueError('Enable Maya undo before importing animation.')
        cmds.undoInfo(openChunk=True, chunkName='Import controller animation')
        changed = False
        try:
            for channel, frame, value in writes:
                cmds.setKeyframe(channel, time=frame, value=value)
                changed = True
        except Exception:
            cmds.undoInfo(closeChunk=True)
            if changed:
                cmds.undo()
            raise
        else:
            cmds.undoInfo(closeChunk=True)
        return
    if choice == 'Import pose JSON':
        filename, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, 'Import pose JSON', '', 'JSON files (*.json)')
        if not filename:
            return
        with open(filename, 'r', encoding='utf-8') as handle:
            document = json.load(handle)
        if (not isinstance(document, dict) or document.get('format') != 'pose-bookmark-1'
                or not isinstance(document.get('name'), str)
                or not document['name'].strip() or document['name'].strip() == 'original'
                or not isinstance(document.get('pose'), list)):
            raise ValueError('Invalid pose bookmark JSON.')
        name = document['name'].strip()
        # Capture can include controls with no settable scalar channels.
        # Such records have nothing to restore and must not block a round trip.
        records = []
        for entry in document['pose']:
            if not isinstance(entry, dict) or not isinstance(entry.get('values'), dict):
                raise ValueError('Invalid pose control or channel record.')
            if not entry['values']:
                continue
            entry = dict(entry)
            entry['values'] = {attr: int(value) if isinstance(value, bool) else value
                               for attr, value in entry['values'].items()}
            records.append(entry)
        pose, missing, dropped = _live_pose(records, paths)
        # Imported records may only target controls belonging to this rig.
        allowed = set(current)
        outside = [entry.get('path', entry['uuid']) for entry in pose
                   if entry['uuid'] not in allowed]
        if missing or dropped or outside or len(pose) != len(records) or not pose:
            raise ValueError('Cannot import pose. Missing or invalid controls: {}; '
                             'invalid or unavailable channels: {}; '
                             'controls outside this rig: {}. '
                             'The file may also contain duplicate controls or no values.'
                             .format(', '.join(missing[:5]) or 'none', dropped,
                                     ', '.join(outside[:5]) or 'none'))
        if name in json.loads(library):
            answer = QtWidgets.QMessageBox.question(
                None, 'Import pose JSON', 'Replace bookmark {!r}?'.format(name),
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No)
            if answer != QtWidgets.QMessageBox.Yes:
                return
        cmds.setAttr(plug, module.seamless_pose_library_update(library, name, pose),
                     type='string')
        return
    if choice == 'Export pose JSON':
        names = sorted(entry for entry in json.loads(library) if entry != 'original')
        if not names:
            raise ValueError('No pose bookmarks have been saved.')
        name, accepted = QtWidgets.QInputDialog.getItem(
            None, 'Export pose JSON', 'Pose name', names, 0, False)
        if not accepted:
            return
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, 'Export pose JSON', name + '.json', 'JSON files (*.json)')
        if not filename:
            return
        document = {'format': 'pose-bookmark-1', 'name': name,
                    'pose': module.seamless_pose_library_get(library, name)}
        with open(filename, 'w', encoding='utf-8') as handle:
            json.dump(document, handle, ensure_ascii=False, allow_nan=False, indent=2)
        return
    if choice == 'Save current pose as original':
        name = 'original'
    elif choice in ('Save all controls', 'Save selected controls'):
        name, accepted = QtWidgets.QInputDialog.getText(
            None, 'Save bookmark', 'Pose name')
        if not accepted:
            return
        name = name.strip()
        if not name:
            raise ValueError('Pose name must not be empty.')
        if name == 'original':
            raise ValueError('Use the original pose command for that name.')
    else:
        editor = BookmarkEditor(plug)
        if editor.exec() != QtWidgets.QDialog.Accepted or not editor.items.currentItem():
            return
        name = editor.items.currentItem().text()
        library = cmds.getAttr(plug) or '{}'
        pose = healed_pose(name)
        scope = editor.scope.currentText()
        if scope == 'Selected controls only':
            selected = {_uuid(node) for node in (selected_before_click or [])}
            pose = module.seamless_filter_pose(
                pose, [identifier for identifier in current if identifier in selected])
        module.seamless_apply_pose(pose, key=key)
        return

    if choice == 'Save selected controls':
        selected = {_uuid(node) for node in (selected_before_click or [])}
        nodes = [node for node in nodes if _uuid(node) in selected]
        if not nodes:
            raise ValueError('Select one or more controls on this character '
                             'before clicking B.')
    snapshot = module.seamless_capture_pose(nodes)
    cmds.setAttr(plug, module.seamless_pose_library_update(library, name, snapshot),
                 type='string')


def execute_action(payload, selected_before_click=None):
    """Run the global action stored on a reset all or bookmark button."""
    try:
        action = payload.get('action')
        if action not in ('RESET_ALL', 'BOOKMARK'):
            raise ValueError('Unknown global button action: ' + str(action))
        root = _resolve_root(payload,
                             getattr(cmds, '_type_ctl_current_button', None))
        _run_global_action(_PoseTools, root, action, selected_before_click)
    except Exception as exc:
        QtWidgets.QMessageBox.warning(None, 'Global Reset / Bookmark', str(exc))


def _type_ctl_copies():
    """Every loaded copy of TYPE_CTL_Button that can take a handler.

    An editor that runs the file with exec() and a module that imports it are
    different objects, so a handler bound through one copy may be invisible to
    the copy that finally handles the click.
    """
    copies = []
    for name, module in list(sys.modules.items()):
        if module is None or not hasattr(module, 'register_handler'):
            continue
        if name.rsplit('.', 1)[-1] != 'TYPE_CTL_Button':
            continue
        if module not in copies:
            copies.append(module)
    return copies


def register_button_handler():
    """Teach every loaded copy of TYPE_CTL_Button how to run these buttons."""
    registered = False
    for module in _type_ctl_copies():
        try:
            module.register_handler(BUTTON_KIND, execute_action)
            registered = True
        except Exception:
            continue
    table = getattr(cmds, '_type_ctl_handlers', None)
    if isinstance(table, dict):
        table[BUTTON_KIND] = execute_action
        registered = True
    if not registered:
        type_ctl_module().register_handler(BUTTON_KIND, execute_action)
    return True


def handler_installed():
    """True when a click can find the handler of this button kind."""
    table = getattr(cmds, '_type_ctl_handlers', None)
    if isinstance(table, dict) and table.get(BUTTON_KIND) is not None:
        return True
    for module in _type_ctl_copies():
        try:
            if (module.handlers() or {}).get(BUTTON_KIND) is not None:
                return True
        except Exception:
            continue
    return False


def _ensure_handler(*args):
    """Rebind the handler when a reload or a new scene dropped it."""
    try:
        if not handler_installed():
            register_button_handler()
    except Exception:
        pass


def install_handler_guard():
    """Keep the handler bound for the whole session; safe to call again."""
    job = getattr(cmds, '_global_reset_bookmark_guard_job', None)
    if job is not None:
        try:
            if cmds.scriptJob(exists=job):
                cmds.scriptJob(kill=job, force=True)
        except Exception:
            pass
    try:
        job = cmds.scriptJob(event=['SelectionChanged', _ensure_handler])
    except Exception:
        job = None
    cmds._global_reset_bookmark_guard_job = job
    return job


def activate():
    """Rebind every global button of the current scene; safe to call again."""
    register_button_handler()
    install_handler_guard()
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

        root_row = QtWidgets.QHBoxLayout()
        self.root_button = QtWidgets.QPushButton('Root Select')
        self.root_store_button = QtWidgets.QPushButton('Store code')
        self.root_label = QtWidgets.QLabel('')
        root_row.addWidget(self.root_button)
        root_row.addWidget(self.root_store_button)
        root_row.addWidget(self.root_label, 1)
        layout.addLayout(root_row)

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
        self.root_button.clicked.connect(self._select_root)
        self.root_store_button.clicked.connect(self._store_code)
        self.create_button.clicked.connect(self._create)
        self._sync_root()
        self.on_button.clicked.connect(lambda checked=False: self._set_work(True))
        self.off_button.clicked.connect(lambda checked=False: self._set_work(False))
        self.connect_button.clicked.connect(self._connect_visibility)

    def _sync_root(self):
        """Show which M_root_CTL receives the stored activation code."""
        module = type_ctl_module()
        selected = module.selected_roots()
        roots = selected or module.root_controls()
        if not roots:
            self.root_label.setText('(no M_root_CTL)')
        elif selected:
            self.root_label.setText('selected: ' + ', '.join(
                module.leaf(node) for node in selected))
        else:
            self.root_label.setText('all roots: ' + ', '.join(
                module.leaf(node) for node in roots))

    def _select_root(self):
        """Select every M_root_CTL, so the code goes where the user points."""
        module = type_ctl_module()
        roots = module.root_controls()
        if not roots:
            QtWidgets.QMessageBox.warning(self, 'Global Reset / Bookmark',
                                          'This scene has no M_root_CTL.')
            return
        cmds.select(roots, replace=True)
        self._sync_root()

    def _store_code(self):
        """Store the activation code on the selected M_root_CTL."""
        try:
            stored = type_ctl_module().install_scene_activation()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, 'Global Reset / Bookmark', str(exc))
            return
        self.root_label.setText('stored {} attribute(s)'.format(len(stored)))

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
        'import os as _global_reset_bookmark_os',
        'import sys as _global_reset_bookmark_sys',
        "_global_reset_bookmark_path = r'" + module_path + "'",
        'for _global_reset_bookmark_folder in (',
        '        _global_reset_bookmark_path,',
        '        _global_reset_bookmark_os.path.dirname(_global_reset_bookmark_path)):',
        '    if (_global_reset_bookmark_folder and',
        '            _global_reset_bookmark_folder not in _global_reset_bookmark_sys.path):',
        '        _global_reset_bookmark_sys.path.insert(0, _global_reset_bookmark_folder)',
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


# A button that was built in an earlier session has to work as soon as this
# module is imported, so the handler is bound here as well and not only from
# activate().
try:
    register_button_handler()
    install_handler_guard()
except Exception as _registration_error:
    pass


if __name__ == '__main__':
    show()
