import unittest

from maya_rig_toolkit.modules.module_rebuild import _resolve_uuid
from maya_rig_toolkit.modules.scene_snapshot import _node_by_uuid


class _UuidAddressableCmds:
    """Fake `cmds.ls` that supports Maya's documented UUID object lookup."""

    def __init__(self):
        self.calls = []

    def ls(self, item=None, **kwargs):
        self.calls.append((item, kwargs))
        if kwargs.get("long"):
            if item is None:
                raise AssertionError("UUID lookup must not enumerate the whole scene")
            return ["|rig|M_test_CTL"] if item == "test-uuid" else []
        if kwargs.get("uuid") and item == "|rig|M_test_CTL":
            return ["test-uuid"]
        return []


class UuidLookupTests(unittest.TestCase):
    def test_snapshot_lookup_resolves_uuid_without_scene_enumeration(self):
        cmds = _UuidAddressableCmds()
        self.assertEqual(_node_by_uuid(cmds, "test-uuid"), "|rig|M_test_CTL")
        self.assertEqual(cmds.calls[0], ("test-uuid", {"long": True}))

    def test_rebuild_lookup_resolves_uuid_without_scene_enumeration(self):
        cmds = _UuidAddressableCmds()
        self.assertEqual(_resolve_uuid(cmds, "test-uuid"), "|rig|M_test_CTL")
        self.assertEqual(cmds.calls[0], ("test-uuid", {"long": True}))

    def test_missing_uuid_is_reported(self):
        cmds = _UuidAddressableCmds()
        self.assertIsNone(_node_by_uuid(cmds, "missing-uuid"))
        with self.assertRaisesRegex(RuntimeError, "missing-uuid"):
            _resolve_uuid(cmds, "missing-uuid")


if __name__ == "__main__":
    unittest.main()
