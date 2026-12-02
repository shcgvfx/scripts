"""Public launcher entry point. Run inside Maya Script Editor."""
import importlib
import sys


def reload_toolkit_modules():
    """Reload loaded toolkit modules in dependency order during development."""
    order = (
        "core.constraints", "core.hierarchy", "core.joint_chain", "core.joint_utils",
        "core.logging_utils", "core.matrix_utils", "core.metadata", "core.naming",
        "core.transactions", "core.transforms",
        "modules.control_builder", "modules.cog_builder", "modules.ik_fk_match", "modules.space_switch",
        "modules.reverse_foot", "modules.env_bridge", "modules.rest_manager",
        "modules.scene_snapshot",
        "modules.rig_reset", "modules.rig_validator", "modules.rig_structure_manager",
        "modules.hierarchy_builder",
        "modules.spine_builder", "modules.upchest_builder", "modules.arm_builder",
        "modules.leg_builder", "modules.hand_builder", "modules.face_builder",
        "modules.module_rebuild",
        "ui.report_formatters", "ui.control_tab", "ui.skeleton_tab", "ui.spine_tab", "ui.arm_tab",
        "ui.leg_tab", "ui.face_tab", "ui.rest_tab", "ui.validation_tab",
        "ui.main_dialog",
    )
    loaded = []
    for relative_name in order:
        name = "maya_rig_toolkit." + relative_name
        module = sys.modules.get(name)
        if module is not None:
            importlib.reload(module)
            loaded.append(name)
    return loaded


def show(reload_modules=False):
    """Open the toolkit dialog; optionally reload cached code during development."""
    if reload_modules:
        reload_toolkit_modules()
    from maya_rig_toolkit.ui.main_dialog import show as show_dialog
    return show_dialog()


if __name__ == "__main__":
    show(reload_modules=True)
