
"""Maya Script Editor entry point for the toolkit."""
from pathlib import Path
import sys


try:
    # When Maya executes this file directly, derive the package root from its
    # location so the launcher works after the toolkit folder is moved.
    _toolkit_root = Path(__file__).resolve().parent.parent
except NameError:
    # `exec(open(...).read())` has no __file__; in that case the installation
    # directory must already be on Maya's Python path.
    _toolkit_root = None

if _toolkit_root is not None:
    _root_string = str(_toolkit_root)
    if _root_string not in sys.path:
        sys.path.insert(0, _root_string)

try:
    from maya_rig_toolkit import launcher
except ImportError as exc:
    raise ImportError(
        "maya_rig_toolkit을 찾을 수 없습니다. 패키지를 Maya scripts 경로에 설치하거나 "
        "maya_rig_toolkit/execute.py 파일을 Maya Script Editor에서 직접 실행하세요."
    ) from exc

launcher.show(reload_modules=True)
