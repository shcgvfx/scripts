"""Run with Maya 2024 or 2027 mayapy. Never opens or saves the interactive Maya scene."""
import argparse
import collections
import datetime
import hashlib
import json
import os
import pathlib
import re
import sys
import traceback
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scene', type=pathlib.Path)
    parser.add_argument('--project', type=pathlib.Path, help='Maya project containing workspace.mel')
    parser.add_argument('--output-dir', type=pathlib.Path, default=pathlib.Path(__file__).parent / 'results')
    # Some Windows mayapy builds decode Unicode command-line paths using UTF-8
    # surrogateescape even though the launcher supplied the ANSI code page.
    argv = sys.argv[1:]
    if os.name == 'nt':
        import ctypes
        kernel = ctypes.windll.kernel32
        shell = ctypes.windll.shell32
        kernel.GetCommandLineW.restype = ctypes.c_wchar_p
        shell.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
        shell.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
        argc = ctypes.c_int()
        wide = shell.CommandLineToArgvW(kernel.GetCommandLineW(), ctypes.byref(argc))
        if not wide: raise OSError('Cannot read Windows command line')
        try: argv = [wide[i] for i in range(2, argc.value)]
        finally:
            kernel.LocalFree.argtypes = [ctypes.c_void_p]
            kernel.LocalFree(ctypes.cast(wide, ctypes.c_void_p))
    args = parser.parse_args(argv)
    scene = args.scene.resolve()
    report = {'schema_version': 1, 'scene': str(scene), 'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'findings': [], 'checks': [], 'messages': [], 'limitations': ['Script nodes disabled; initialization-dependent results and saved playback/current-frame settings may differ.', 'Static inspection at the runtime current frame; no pose, collision, render, or animation playback validation.', 'Custom plugin asset attributes and completeness of image sequences are not exhaustively checked.']}
    def finding(area, status, message, **details):
        report['findings'].append(dict(area=area, status=status, message=message, **details))
    initialized = False
    callback = None
    before = None
    try:
        if scene.suffix.lower() != '.ma' or not scene.is_file():
            raise ValueError('Input must be an existing .ma file')
        raw = scene.read_bytes()
        before = hashlib.sha256(raw).hexdigest()
        report['sha256_before'] = before
        header = raw.decode('utf-8', errors='replace')
        report['requirements'] = [{'plugin': m[0], 'version': m[1]} for m in re.findall(r'^requires\b[^;]*?"([^"\r\n]+)"\s+"([^"\r\n]+)"\s*;', header, re.M)]
        version = re.search(r'^requires\s+maya\s+"([^"]+)"', header, re.M)
        report['file_maya_version'] = version.group(1) if version else None
        supported_versions = {'2024', '2027'}
        if version and version.group(1).split('.', 1)[0] not in supported_versions:
            finding('file', 'warning', 'File Maya version is outside supported versions 2024/2027', version=version.group(1))
        finding('file', 'pass', 'Readable Maya ASCII file', bytes=len(raw))
        import maya.standalone
        maya.standalone.initialize(name='python')
        initialized = True
        import maya.cmds as cmds
        import maya.api.OpenMaya as om
        from checks.scene_checks import CHECKS
        report['maya_version'] = cmds.about(version=True)
        if str(report['maya_version']).split('.', 1)[0] not in supported_versions:
            finding('runtime', 'warning', 'Expected Maya 2024 or 2027', actual=report['maya_version'])
        def message(text, kind, *_):
            if kind in (om.MCommandMessage.kWarning, om.MCommandMessage.kError):
                report['messages'].append({'kind': 'error' if kind == om.MCommandMessage.kError else 'warning', 'text': text})
        callback = om.MCommandMessage.addCommandOutputCallback(message)
        project = args.project.resolve() if args.project else None
        if project and not (project / 'workspace.mel').is_file():
            raise ValueError('--project must contain workspace.mel')
        if project is None:
            project = next((p for p in scene.parents if (p / 'workspace.mel').is_file()), None)
        if project:
            cmds.workspace(str(project), openWorkspace=True)
        else:
            finding('dependencies', 'warning', 'No project found; relative paths resolved against scene directory')
        report['project'] = str(project) if project else None
        context = {'cmds': cmds, 'om': om, 'base': project or scene.parent, 'finding': finding}
        try:
            cmds.file(str(scene), open=True, force=True, prompt=False, executeScriptNodes=False)
            load_error = cmds.file(q=True, errorStatus=True)
            reported = load_error or bool(report['messages'])
            finding('load', 'warning' if reported else 'pass', 'Scene loaded with reported warnings/errors' if reported else 'Scene loaded')
        except Exception:
            finding('load', 'error', 'Scene load failed; checks of partial scene skipped', detail=traceback.format_exc())
        else:
            for name, check in CHECKS:
                start = len(report['findings'])
                try:
                    check(context)
                    report['checks'].append({'name': name, 'status': 'completed', 'findings': len(report['findings']) - start})
                except Exception:
                    finding(name, 'unavailable', 'Check did not complete', detail=traceback.format_exc())
                    report['checks'].append({'name': name, 'status': 'unavailable'})
        for requirement in report['requirements']:
            plugin = requirement['plugin']
            if plugin != 'maya':
                try: loaded = cmds.pluginInfo(plugin, q=True, loaded=True)
                except RuntimeError: loaded = False
                finding('plugins', 'pass' if loaded else 'unavailable', 'Required plugin loaded' if loaded else 'Required plugin unavailable', **requirement)
        finding('motion', 'skipped', 'Pose testing requires explicit targets, axes, angles and deformation criteria')
    except Exception:
        finding('runtime', 'error', 'Validation could not complete', detail=traceback.format_exc())
    finally:
        if callback is not None:
            om.MMessage.removeCallback(callback)
        if before is not None:
            try:
                after = hashlib.sha256(scene.read_bytes()).hexdigest()
                report['sha256_after'] = after
                finding('file', 'pass' if before == after else 'error', 'Source hash unchanged' if before == after else 'Source changed during validation')
            except OSError as exc:
                finding('file', 'error', 'Cannot verify source hash after inspection', detail=str(exc))
        counts = collections.Counter(x['status'] for x in report['findings'])
        report['summary'] = dict(counts)
        report['result'] = 'error' if counts['error'] else 'incomplete' if counts['unavailable'] else 'review' if counts['warning'] else 'pass'
        args.output_dir.mkdir(parents=True, exist_ok=True)
        stem = datetime.datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + scene.stem + '_' + uuid.uuid4().hex[:8]
        destination = args.output_dir / stem
        destination.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=True, indent=2), encoding='utf-8')
        lines = ['# Maya scene validation', '', str(scene), '', 'Result: ' + report['result'], '', 'Counts: ' + str(dict(counts)), '']
        for item in report['findings']:
            lines.append('- [{status}] {area}: {message}'.format(**item))
        lines.extend(['', '## Limitations', ''] + ['- ' + s for s in report['limitations']])
        destination.with_suffix('.md').write_text('\n'.join(lines), encoding='utf-8')
        print('REPORT: ' + str(destination.with_suffix('.json')))
        print('RESULT: ' + report['result'])
        if initialized:
            maya.standalone.uninitialize()
    return 2 if report['result'] in ('error', 'incomplete') else 0


if __name__ == '__main__':
    sys.exit(main())
