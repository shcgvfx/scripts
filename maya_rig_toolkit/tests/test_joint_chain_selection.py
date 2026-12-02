import unittest

from maya_rig_toolkit.core.joint_chain import selected_joint_chain


class FakeJointCmds:
    def __init__(self, children, selection):
        self.children = children
        self.selection = list(selection)
        self.parents = {
            child: parent
            for parent, descendants in children.items()
            for child in descendants
        }
        self.nodes = set(children) | set(self.parents)

    def ls(self, node=None, **kwargs):
        if kwargs.get("selection"):
            return list(self.selection)
        return [node] if node in self.nodes else []

    def nodeType(self, node):
        return "joint" if node in self.nodes else "transform"

    def listRelatives(self, node, **kwargs):
        if kwargs.get("children"):
            return list(self.children.get(node, []))
        if kwargs.get("parent"):
            parent = self.parents.get(node)
            return [parent] if parent else []
        return []


class JointChainSelectionTests(unittest.TestCase):
    def test_single_root_expands_an_unbranched_chain(self):
        cmds = FakeJointCmds({"|finger01": ["|finger02"],
                              "|finger02": ["|finger03"],
                              "|finger03": []}, ["|finger01"])

        self.assertEqual(selected_joint_chain(cmds),
                         ["|finger01", "|finger02", "|finger03"])

    def test_single_branch_root_is_rejected(self):
        cmds = FakeJointCmds({"|wrist": ["|index01", "|thumb01"]}, ["|wrist"])

        with self.assertRaisesRegex(ValueError, "분기됩니다"):
            selected_joint_chain(cmds)

    def test_single_terminal_joint_is_rejected(self):
        cmds = FakeJointCmds({"|toe": []}, ["|toe"])

        with self.assertRaisesRegex(ValueError, "자식 joint가 없습니다"):
            selected_joint_chain(cmds)

    def test_explicit_multi_selection_still_orders_by_hierarchy(self):
        cmds = FakeJointCmds({"|root": ["|middle"], "|middle": ["|end"]},
                             ["|end", "|root", "|middle"])

        self.assertEqual(selected_joint_chain(cmds), ["|root", "|middle", "|end"])


if __name__ == "__main__":
    unittest.main()
