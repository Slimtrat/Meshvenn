import math
from copy import deepcopy
import unittest
from meshvenn_humanoid.loft import loft_arm_volumes
from test_surface import tubes


class VolumeLoftTests(unittest.TestCase):
    def test_changes_the_front_profile_without_moving_protected_regions_or_hands(self):
        points, faces, owners, chains, protected = tubes(depth=0.06)
        before = deepcopy((points, faces, owners, chains))
        after, report = loft_arm_volumes(points, faces, owners, chains)
        self.assertEqual((points, faces, owners, chains), before)
        self.assertGreater(max(abs(a[2] - b[2]) for a, b in zip(points, after)), 0.01)
        for i, (a, b) in enumerate(zip(points, after)):
            self.assertEqual(a[0], b[0])
            self.assertLessEqual(math.dist(a, b), 0.045000001)
            self.assertLessEqual(abs(a[2] - b[2]), 0.035000001)
            if i in protected or abs(a[0]) >= 0.68:
                self.assertEqual(a, b)
        self.assertEqual(report["protected_position_changes"], 0)

    def test_invalid_budget_and_missing_anatomy_reject(self):
        p, f, o, c, _ = tubes()
        for kw in (
            {"strength": True},
            {"strength": float("nan")},
            {"max_displacement": 0.2},
            {"max_front_displacement": 0.1},
        ):
            with self.assertRaises(ValueError):
                loft_arm_volumes(p, f, o, c, **kw)
        with self.assertRaises(ValueError):
            loft_arm_volumes(p, f, o[:-1], c)


if __name__ == "__main__":
    unittest.main()
