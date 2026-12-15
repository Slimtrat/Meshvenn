import math
import unittest
from meshvenn_collision.feasibility import union_separation_bound

IDENTITY = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
CUBE = [[x, y, z] for x in (-1, 0) for y in (-1, 1) for z in (-1, 1)]


def bound(point, frame=IDENTITY, normals=None, cohorts=None):
    return union_separation_bound(
        point,
        normals or {"a": [1, 0, 0]},
        cohorts or {"a": CUBE},
        {name: frame for name in (cohorts or {"a": CUBE})},
        max_rest_excess_m=0.04,
        normalization_scale=1,
        target_gap_m=0.005,
        numeric_slack_m=0,
    )


class FeasibilityTests(unittest.TestCase):
    def test_support_plane_proves_unreachable_gap(self):
        result = bound([0.06, 0, 0])
        self.assertAlmostEqual(result["union_gap_lower_bound_m"], 0.02)
        self.assertTrue(result["infeasible_for_frozen_envelopes"])

    def test_weak_bound_is_not_positive_coverage_acceptance(self):
        result = bound([0.03, 0, 0])
        self.assertEqual(result["union_gap_lower_bound_m"], 0)
        self.assertFalse(result["infeasible_for_frozen_envelopes"])
        self.assertNotIn("coverage_passed", result)

    def test_any_other_body_can_prevent_a_union_certificate(self):
        result = bound(
            [0.06, 0, 0],
            normals={"a": [1, 0, 0], "b": [1, 0, 0]},
            cohorts={"a": CUBE, "b": [[x + 1, y, z] for x, y, z in CUBE]},
        )
        self.assertEqual(result["union_gap_lower_bound_m"], 0)

    def test_coordinate_translation_rotation_and_affine_scale(self):
        translated = IDENTITY[:9] + [-1, 0, 0]
        self.assertAlmostEqual(
            bound([1.06, 0, 0], translated)["union_gap_lower_bound_m"], 0.02
        )
        rotated = [0, -1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0]
        self.assertAlmostEqual(
            bound([0, 0.06, 0], rotated)["union_gap_lower_bound_m"], 0.02
        )
        stretched = [0.5, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
        self.assertAlmostEqual(
            bound([0.12, 0, 0], stretched)["union_gap_lower_bound_m"], 0.04
        )

    def test_normal_scale_cannot_fabricate_a_stronger_bound(self):
        result = bound([0.06, 0, 0], normals={"a": [100, 0, 0]})
        self.assertAlmostEqual(result["union_gap_lower_bound_m"], 0.02)

    def test_missing_body_bad_frames_and_nonfinite_data_reject(self):
        with self.assertRaises(ValueError):
            union_separation_bound(
                [0, 0, 0],
                {},
                {"a": CUBE},
                {},
                max_rest_excess_m=0.04,
                normalization_scale=1,
                target_gap_m=0.005,
            )
        for frame in ([0] * 12, [-1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]):
            with self.assertRaises(ValueError):
                bound([0.06, 0, 0], frame)
        for normal in ([0, 0, 0], [math.nan, 0, 0]):
            with self.assertRaises(ValueError):
                bound([0.06, 0, 0], normals={"a": normal})


if __name__ == "__main__":
    unittest.main()
