import unittest

from maya_rig_toolkit.core.joint_chain import selected_joint_hierarchy


class FakeCmds:
    def __init__(self, selection=None):
        self.selection = selection or ["|environment"]
        self.types = {
            "|environment": "transform",
            "|environment|mouth_grp": "transform",
            "|environment|root_ENV": "joint",
            "|environment|root_ENV|L_arm_ENV": "joint",
            "|environment|mouth_grp|M_jaw_ENV": "joint",
            "M_jaw_ENV_orientConstraint1": "orientConstraint",
        }
        self.children = {
            "|environment": ["|environment|mouth_grp", "|environment|root_ENV"],
            "|environment|mouth_grp": ["|environment|mouth_grp|M_jaw_ENV"],
            "|environment|root_ENV": ["|environment|root_ENV|L_arm_ENV"],
        }

    def ls(self, node=None, **kwargs):
        if kwargs.get("selection"):
            return list(self.selection)
        return [node] if node in self.types else []

    def nodeType(self, node):
        return self.types[node]

    def objectType(self, node, **kwargs):
        return self.types[node] in ("transform", "joint")

    def listRelatives(self, node, **kwargs):
        if kwargs.get("allDescendents"):
            result = []
            pending = list(self.children.get(node, []))
            while pending:
                child = pending.pop(0)
                if self.types[child] == "joint":
                    result.append(child)
                pending.extend(self.children.get(child, []))
            return result
        return []


class JointHierarchySelectionTests(unittest.TestCase):
    def test_group_selection_collects_branch_joints_and_ignores_groups(self):
        result = selected_joint_hierarchy(FakeCmds())
        self.assertEqual(result, [
            "|environment|root_ENV",
            "|environment|mouth_grp|M_jaw_ENV",
            "|environment|root_ENV|L_arm_ENV",
        ])

    def test_mixed_group_and_selected_constraint_ignores_non_dag_item(self):
        cmds = FakeCmds(selection=["|environment", "M_jaw_ENV_orientConstraint1"])
        result = selected_joint_hierarchy(cmds)
        self.assertEqual(len(result), 3)
        self.assertTrue(all(cmds.types[node] == "joint" for node in result))


if __name__ == "__main__":
    unittest.main()
