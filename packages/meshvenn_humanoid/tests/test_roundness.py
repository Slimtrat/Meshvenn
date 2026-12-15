import math
from copy import deepcopy
import unittest

from meshvenn_humanoid.roundness import round_arm_panels
from test_surface import tubes


class PanelRoundnessTests(unittest.TestCase):
    def test_rounds_square_panels_but_preserves_hands_seams_and_front_projection(self):
        points, faces, owners, chains, protected = tubes(depth=0.06)
        perimeter = (
            [(0.06, -0.06 + k * 0.02) for k in range(6)]
            + [(0.06 - k * 0.02, 0.06) for k in range(6)]
            + [(-0.06, 0.06 - k * 0.02) for k in range(6)]
            + [(-0.06 + k * 0.02, -0.06) for k in range(6)]
        )
        points = [
            (p[0], perimeter[i % 24][0], 1.3 + perimeter[i % 24][1])
            for i, p in enumerate(points)
        ]
        original = deepcopy((points, faces, owners, chains))
        edited, report = round_arm_panels(points, faces, owners, chains)
        self.assertEqual((points, faces, owners, chains), original)
        for i, (before, after) in enumerate(zip(points, edited)):
            self.assertEqual(before[0], after[0])
            self.assertEqual(before[2], after[2])
            self.assertLessEqual(math.dist(before, after), 0.020000001)
            if i in protected or abs(before[0]) >= 0.68:
                self.assertEqual(before, after)
        for region in report["regions"].values():
            self.assertGreater(region["changed_vertices"], 0)
            self.assertLess(
                region["after_mean_excess85"], 0.9 * region["before_mean_excess85"]
            )

    def test_leaves_already_elliptical_sections_unchanged(self):
        points, faces, owners, chains, _ = tubes(depth=0.05)
        edited, _ = round_arm_panels(points, faces, owners, chains)
        self.assertEqual(points, edited)

    def test_detected_panel_fills_a_shallow_dent_within_the_same_motion_bound(self):
        points, faces, owners, chains, _ = tubes(depth=0.06)
        for i, p in enumerate(points):
            angle = i % 24 * math.tau / 24
            points[i] = (
                p[0],
                0.06 * math.copysign(1, math.cos(angle)),
                1.3 + 0.06 * math.copysign(1, math.sin(angle)),
            )
        # A front centre point inside an otherwise square section.
        index = 5 * 24
        points[index] = (points[index][0], 0.025, 1.3)
        edited, _ = round_arm_panels(points, faces, owners, chains)
        self.assertGreater(edited[index][1], points[index][1])
        self.assertLessEqual(math.dist(edited[index], points[index]), 0.020000001)

    def test_rejects_missing_ownership_nonfinite_and_unbounded_policy(self):
        points, faces, owners, chains, _ = tubes()
        for kwargs in (
            {"strength": float("nan")},
            {"strength": True},
            {"max_displacement": 0.04},
        ):
            with self.assertRaises(ValueError):
                round_arm_panels(points, faces, owners, chains, **kwargs)
        with self.assertRaises(ValueError):
            round_arm_panels(points, faces, owners[:-1], chains)
        points[0] = (float("inf"), 0, 1)
        with self.assertRaises(ValueError):
            round_arm_panels(points, faces, owners, chains)


if __name__ == "__main__":
    unittest.main()
