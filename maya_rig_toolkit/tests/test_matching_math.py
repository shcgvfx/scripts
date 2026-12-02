import unittest
from maya_rig_toolkit.modules.ik_fk_match import pole_vector_position


class PoleVectorMathTests(unittest.TestCase):
    def test_pole_vector_is_outside_bend_plane(self):
        point = pole_vector_position((0, 0, 0), (1, 1, 0), (2, 0, 0))
        self.assertAlmostEqual(point[0], 1.0)
        self.assertGreater(point[1], 1.0)
        self.assertAlmostEqual(point[2], 0.0)

    def test_straight_chain_requires_defined_bend_plane(self):
        with self.assertRaises(ValueError):
            pole_vector_position((0, 0, 0), (1, 0, 0), (2, 0, 0))


if __name__ == "__main__":
    unittest.main()
