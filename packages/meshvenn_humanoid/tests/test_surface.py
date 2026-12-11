import math
from copy import deepcopy
import unittest

from meshvenn_humanoid.skinning import Segment
from meshvenn_humanoid.surface import round_arm_sections


def tubes(depth=0.15):
    points, faces, owners, chains, protected = [], [], [], {}, []
    for role, sign in (("left-arm", 1), ("right-arm", -1)):
        start = len(points)
        for ring in range(13):
            for angle in range(24):
                t = angle * math.tau / 24
                points.append(
                    (
                        sign * (0.2 + ring * 0.05),
                        depth * math.cos(t),
                        1.3 + 0.06 * math.sin(t),
                    )
                )
        for ring in range(12):
            for angle in range(24):
                a = start + ring * 24 + angle
                b = start + ring * 24 + (angle + 1) % 24
                faces.append((a, b, b + 24, a + 24))
                owners.append(role)
        faces.append(tuple(range(start, start + 24)))
        owners.append("body-core")
        protected.extend(range(start, start + 24))
        chains[role] = (
            Segment((sign * 0.2, 0, 1.3), (sign * 0.45, 0, 1.3)),
            Segment((sign * 0.45, 0, 1.3), (sign * 0.68, 0, 1.3)),
            Segment((sign * 0.68, 0, 1.3), (sign * 0.8, 0, 1.3)),
        )
    return points, faces, owners, chains, protected


class SurfaceAuthoringTests(unittest.TestCase):
    def test_rounds_depth_without_changing_front_height_or_shared_boundary(self):
        points, faces, owners, chains, protected = tubes()
        originals = deepcopy((points, faces, owners, chains))
        edited, report = round_arm_sections(points, faces, owners, chains)
        self.assertEqual((points, faces, owners, chains), originals)
        self.assertTrue(any(a != b for a, b in zip(points, edited)))
        for i in protected:
            self.assertEqual(points[i], edited[i])
        for a, b in zip(points, edited):
            self.assertEqual(a[0], b[0])
            self.assertEqual(a[2], b[2])
        for region in report["regions"].values():
            self.assertGreater(region["changed_vertices"], 100)
            self.assertTrue(all(s["before_ratio"] > 2.4 for s in region["sections"]))
            self.assertTrue(
                all(1.09 < s["after_ratio"] < 1.11 for s in region["sections"])
            )
        self.assertEqual(report["protected_position_changes"], 0)

    def test_does_not_inflate_already_coherent_sections(self):
        points, faces, owners, chains, _ = tubes(depth=0.05)
        edited, report = round_arm_sections(points, faces, owners, chains)
        self.assertEqual(edited, points)
        self.assertTrue(
            all(r["changed_vertices"] == 0 for r in report["regions"].values())
        )

    def test_contour_reduces_flat_side_panels_with_the_same_front_and_motion_bound(
        self,
    ):
        points, faces, owners, chains, protected = tubes()
        perimeter = (
            [(0.15, -0.06 + k * 0.02) for k in range(6)]
            + [(0.15 - k * 0.05, 0.06) for k in range(6)]
            + [(-0.15, 0.06 - k * 0.02) for k in range(6)]
            + [(-0.15 + k * 0.05, -0.06) for k in range(6)]
        )
        points = [
            (p[0], perimeter[i % 24][0], 1.3 + perimeter[i % 24][1])
            for i, p in enumerate(points)
        ]
        edited, report = round_arm_sections(
            points, faces, owners, chains, contour_strength=0.5
        )
        for i in protected:
            self.assertEqual(points[i], edited[i])
        for a, b in zip(points, edited):
            self.assertEqual(a[0], b[0])
            self.assertEqual(a[2], b[2])
            self.assertLessEqual(math.dist(a, b), 0.100000001)
        for region in report["regions"].values():
            before = sum(
                s["before_panel_height_fraction"] for s in region["sections"]
            ) / len(region["sections"])
            after = sum(
                s["after_panel_height_fraction"] for s in region["sections"]
            ) / len(region["sections"])
            self.assertLess(after, 0.7 * before)

    def test_rejects_missing_ownership_and_native_chain(self):
        points, faces, owners, chains, _ = tubes()
        with self.assertRaises(ValueError):
            round_arm_sections(points, faces, owners[:-1], chains)
        with self.assertRaises(ValueError):
            round_arm_sections(points, faces, owners, {"left-arm": chains["left-arm"]})
        with self.assertRaises(ValueError):
            round_arm_sections(points, faces, ["body-core"] * len(faces), chains)

    def test_rejects_invalid_coordinates_and_policy(self):
        points, faces, owners, chains, _ = tubes()
        for ratio in (0, 2, float("nan")):
            with self.subTest(ratio=ratio), self.assertRaises(ValueError):
                round_arm_sections(points, faces, owners, chains, target_ratio=ratio)
        with self.assertRaises(ValueError):
            round_arm_sections(
                points, faces, owners, chains, contour_strength=float("nan")
            )
        with self.assertRaises(ValueError):
            round_arm_sections(points, faces, owners, chains, target_ratio=True)
        points[0] = (float("inf"), 0, 0)
        with self.assertRaises(ValueError):
            round_arm_sections(points, faces, owners, chains)


if __name__ == "__main__":
    unittest.main()
