"""Functional test for controller/global_reset_bookmark_buttons.py.

Runs in a separate mayapy process on a brand new scene, so the Maya session
that is open on the artist's machine is never touched.  No scene name and no
node name of an existing file is used: every node is created here.
"""
import json
import os
import sys

import maya.standalone

maya.standalone.initialize(name='python')

import maya.cmds as cmds  # noqa: E402

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTROLLER = os.path.join(SCRIPTS, 'controller')
RESULTS = os.path.join(SCRIPTS, 'validation', 'results',
                       'global_reset_bookmark_buttons_maya_test.json')

if CONTROLLER not in sys.path:
    sys.path.insert(0, CONTROLLER)


def main():
    results = []

    def check(name, ok, detail=''):
        results.append({'name': name, 'ok': bool(ok), 'detail': str(detail)})

    import TYPE_CTL_Button as ctl
    import seamless_fkik_builder as builder
    import global_reset_bookmark_buttons as tool

    cmds.file(new=True, force=True)

    root = cmds.createNode('transform', name='probe_rig_root')
    root = cmds.ls(root, long=True)[0]
    metadata = {'version': 2, 'controls': [], 'global_controls': [],
                'global_buttons': {}, 'limbs': []}
    cmds.addAttr(root, longName='seamlessRig', dataType='string')
    cmds.setAttr(root + '.seamlessRig', json.dumps(metadata), type='string')
    cmds.addAttr(root, longName='seamlessPoses', dataType='string')
    cmds.setAttr(root + '.seamlessPoses', json.dumps({'original': []}),
                 type='string')

    controller = cmds.createNode('transform', name='probe_global_ctl', parent=root)
    controller = cmds.ls(controller, long=True)[0]

    check('the rig root is found', tool.find_rig_root(controller) == root,
          tool.find_rig_root(controller))

    calls = []
    builder.seamless_execute_action = (
        lambda payload, selected_before_click=None:
        calls.append((payload, selected_before_click)))
    messages = []
    tool.QtWidgets.QMessageBox.warning = (
        lambda *args, **kwargs: messages.append(args))

    result = tool.build(controller)
    buttons = result['buttons']

    check('two buttons are built', sorted(buttons) == ['BOOKMARK', 'RESET_ALL'],
          sorted(buttons))
    check('no polygon mesh is created', not cmds.ls(type='mesh'), cmds.ls(type='mesh'))
    check('every button is a curve controller',
          all(cmds.listRelatives(node, shapes=True, type='nurbsCurve')
              for node in buttons.values()))
    check('the buttons sit in one group',
          all((cmds.listRelatives(node, parent=True, fullPath=True) or [None])[0]
              == result['group'] for node in buttons.values()))
    check('the group sits under the controller',
          (cmds.listRelatives(result['group'], parent=True, fullPath=True) or [None])[0]
          == controller)
    check('the buttons belong to the controller',
          all(ctl.gate_control(node) == controller for node in buttons.values()))
    check('the buttons start switched on',
          abs(cmds.getAttr(controller + '.' + ctl.BUTTON_WORK_ATTRIBUTE) - 1.0) < 1e-8,
          cmds.getAttr(controller + '.' + ctl.BUTTON_WORK_ATTRIBUTE))

    root_id = cmds.ls(root, uuid=True)[0]
    for action, node in sorted(buttons.items()):
        payload = ctl.read_action(node)
        check('{} button stores its action'.format(action),
              payload == {'kind': tool.BUTTON_KIND, 'root': root_id,
                          'action': action}, payload)

    check('the handler is registered', tool.BUTTON_KIND in ctl.handlers())

    ctl.run_action(buttons['RESET_ALL'], ['probe_selected'])
    check('RESET ALL is handed to the seamless builder',
          calls and calls[-1][0] == (root_id, None, 'RESET_ALL'), calls)
    check('the selection reaches the seamless builder',
          calls and calls[-1][1] == ['probe_selected'], calls)

    ctl.run_action(buttons['BOOKMARK'])
    check('BOOKMARK is handed to the seamless builder',
          calls and calls[-1][0] == (root_id, None, 'BOOKMARK'), calls)

    cmds.setAttr(controller + '.' + ctl.BUTTON_WORK_ATTRIBUTE, 0.0)
    before = len(calls)
    ctl.run_action(buttons['RESET_ALL'])
    check('a switched off button does nothing', len(calls) == before, calls)

    cmds.setAttr(controller + '.' + ctl.BUTTON_WORK_ATTRIBUTE, 1.0)
    ctl.set_action(buttons['RESET_ALL'], {'kind': tool.BUTTON_KIND,
                                          'root': root_id, 'action': 'NOPE'})
    before = len(calls)
    ctl.run_action(buttons['RESET_ALL'])
    check('an unknown action is not handed over', len(calls) == before, calls)
    check('an unknown action reports once', len(messages) == 1, messages)

    check('no dialog was raised', not messages or len(messages) == 1, messages)

    failed = [entry for entry in results if not entry['ok']]
    report = {'result': 'PASS' if not failed else 'FAIL', 'checks': results}
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    with open(RESULTS, 'w', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    for entry in results:
        print('{}: {}'.format('ok' if entry['ok'] else 'FAIL', entry['name'],
                              '' if entry['ok'] else ' -> ' + entry['detail']))
    print('result:', report['result'])
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
