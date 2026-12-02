"""Ensure every registered tab callback has a launcher action."""
import ast
from pathlib import Path
import runpy
import sys
import types
from unittest.mock import Mock, patch
import unittest

from maya_rig_toolkit.ui import (
    arm_tab, control_tab, face_tab, leg_tab, rest_tab,
    skeleton_tab, spine_tab, validation_tab,
)


class UiActionTests(unittest.TestCase):
    def test_execute_entry_point_derives_package_path(self):
        package_dir = Path(__file__).parents[1]
        project_root = package_dir.parent.resolve()
        launcher = types.SimpleNamespace(show=Mock())
        package = types.ModuleType("maya_rig_toolkit")
        package.__path__ = [str(package_dir)]
        package.launcher = launcher
        clean_path = [entry for entry in sys.path
                      if Path(entry or ".").resolve() != project_root]

        with patch.dict(sys.modules, {"maya_rig_toolkit": package}), \
                patch.object(sys, "path", clean_path):
            runpy.run_path(str(package_dir / "execute.py"))
            self.assertIn(str(project_root), sys.path)
            launcher.show.assert_called_once_with(reload_modules=True)

        source = (package_dir / "execute.py").read_text(encoding="utf-8")
        self.assertNotIn("C:\\Users\\", source)

    def test_execute_entry_point_supports_editor_exec_without_file(self):
        package_dir = Path(__file__).parents[1]
        project_root = package_dir.parent.resolve()
        launcher = types.SimpleNamespace(show=Mock())
        package = types.ModuleType("maya_rig_toolkit")
        package.__path__ = [str(package_dir)]
        package.launcher = launcher
        source = (package_dir / "execute.py").read_text(encoding="utf-8")
        editor_globals = {"__name__": "__main__"}

        with patch.dict(sys.modules, {"maya_rig_toolkit": package}), \
                patch.object(sys, "path", [*sys.path, str(project_root)]):
            exec(compile(source, "<mca_editor>", "exec"), editor_globals)
            launcher.show.assert_called_once_with(reload_modules=True)

    def test_importing_launcher_has_no_top_level_scene_or_ui_action(self):
        source_path = Path(__file__).parents[1] / "launcher.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        top_level_calls = [node for node in tree.body
                           if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)]
        self.assertEqual(top_level_calls, [])

    def test_every_button_action_is_registered_by_launcher(self):
        source_path = Path(__file__).parents[1] / "ui" / "main_dialog.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        action_keys = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            if any(isinstance(target, ast.Name) and target.id == "actions"
                   for target in node.targets) and isinstance(node.value, ast.Dict):
                action_keys = {key.value for key in node.value.keys
                               if isinstance(key, ast.Constant) and isinstance(key.value, str)}
                break
        self.assertTrue(action_keys, "Launcher action dictionary was not found")

        referenced = set()
        pages = []
        for module in (control_tab, skeleton_tab, spine_tab, arm_tab,
                       leg_tab, face_tab, rest_tab, validation_tab):
            module.register(lambda title, description, buttons, **kwargs: pages.append((buttons, kwargs)),
                            {key: key for key in action_keys})
        for buttons in pages:
            rows, options = buttons
            referenced.update(button[1] for button in rows)
            referenced.update(button[1] for button in options.get("advanced_buttons", ()))
            referenced.update(selector[2] for selector in options.get("selectors", ()))
        self.assertEqual(referenced - action_keys, set())


if __name__ == "__main__":
    unittest.main()
