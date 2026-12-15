"""Offline check for controller/global_reset_bookmark_buttons.py.

Runs without Maya: the module is compiled, the entry points are checked and
stored code execution is forbidden.  Nothing in the scene is touched.
"""
import ast
import json
import os
import sys

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE = os.path.join(SCRIPTS, 'controller', 'global_reset_bookmark_buttons.py')
RESULTS = os.path.join(SCRIPTS, 'validation', 'results',
                       'global_reset_bookmark_buttons_offline.json')

REQUIRED = (
    'module_folder', 'type_ctl_module', 'seamless_module', 'rig_roots',
    'find_rig_root', 'execute_action', 'register_button_handler', 'activate',
    'build', 'Dialog', 'show',
)
BUTTON_ACTIONS = ('RESET_ALL', 'BOOKMARK')
BUTTON_TEXTS = ('R', 'B')


def definitions(tree):
    return {node.name for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.ClassDef))}


def stored_code_calls(tree):
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else None
        if name in ('exec', 'eval', 'compile'):
            found.append('{}:{}'.format(name, node.lineno))
    return found


def bare_file_names(tree):
    return ['{}:{}'.format(node.id, node.lineno) for node in ast.walk(tree)
            if isinstance(node, ast.Name) and node.id == '__file__']


def argument_names(tree, function):
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == function:
            return [arg.arg for arg in node.args.args]
    return []


def main():
    report = {'module': MODULE, 'checks': [], 'errors': []}

    def check(name, ok, detail=''):
        report['checks'].append({'name': name, 'ok': bool(ok), 'detail': detail})
        if not ok:
            report['errors'].append(name + (': ' + str(detail) if detail else ''))

    source = open(MODULE, encoding='utf-8').read()
    try:
        compile(source, MODULE, 'exec')
        check('module compiles', True)
    except SyntaxError as exc:
        check('module compiles', False, str(exc))
        return finish(report)
    tree = ast.parse(source)
    defs = definitions(tree)

    missing = [name for name in REQUIRED if name not in defs]
    check('required definitions', not missing, ', '.join(missing))
    calls = stored_code_calls(tree)
    check('no stored code execution', not calls, ', '.join(calls))
    check('the module finds its folder without __file__',
          'def module_folder():' in source and not bare_file_names(tree),
          ', '.join(bare_file_names(tree)))
    check('the module avoids the old prefix wording', 'mca' not in source.lower())

    specs = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and node.targets and getattr(
                node.targets[0], 'id', '') == 'BUTTON_SPECS':
            specs = ast.literal_eval(node.value)
    check('button specs exist', specs is not None)
    if specs:
        check('two button actions',
              tuple(entry[0] for entry in specs) == BUTTON_ACTIONS,
              str([entry[0] for entry in specs]))
        check('one text per button',
              tuple(entry[1] for entry in specs) == BUTTON_TEXTS,
              str([entry[1] for entry in specs]))

    check('the buttons come from the letter controller module',
          'import TYPE_CTL_Button' not in source
          and "return _import('TYPE_CTL_Button'" in source
          and 'ctl.make_button_ctl(' in source
          and 'ctl.group_buttons(' in source
          and 'ctl.layout_buttons(' in source)
    check('the action kind is registered',
          'register_handler(BUTTON_KIND, execute_action)' in source)
    check('the action is handed to the seamless builder',
          'seamless_module().seamless_execute_action(' in source)
    check('the buttons are switched on from the controller',
          'ctl.connect_buttons_to_control(controller, controls=moved)' in source
          and 'ctl.set_button_work(controller, True)' in source)
    check('the builder takes its placement options',
          argument_names(tree, 'build') == ['controller', 'root', 'height',
                                            'offset', 'name'],
          str(argument_names(tree, 'build')))
    check('a failed build removes what it made',
          'if group and cmds.objExists(group):' in source)
    check('the module ends with a guarded show',
          source.rstrip().endswith('show()')
          and "if __name__ == '__main__':" in source)
    return finish(report)


def finish(report):
    report['result'] = 'PASS' if not report['errors'] else 'FAIL'
    os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
    with open(RESULTS, 'w', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    for entry in report['checks']:
        print('{}: {}'.format('ok' if entry['ok'] else 'FAIL', entry['name'],
                              '' if entry['ok'] else ' -> ' + entry['detail']))
    print('result:', report['result'])
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
