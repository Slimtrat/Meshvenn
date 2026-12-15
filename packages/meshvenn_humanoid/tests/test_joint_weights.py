from copy import deepcopy
import math
import unittest
from meshvenn_humanoid.joint_weights import refine_arm_weights
from test_surface import tubes


def fixture():
    p, f, o, chains, protected = tubes(depth=0.04)
    bones = {
        stem + "." + side: seg
        for role, side in (("left-arm", "L"), ("right-arm", "R"))
        for stem, seg in zip(("upper_arm", "forearm", "hand"), chains[role])
    }
    weights = []
    for i, point in enumerate(p):
        side = "L" if point[0] > 0 else "R"
        x = abs(point[0])
        if i in protected:
            weights.append({"chest": 0.8, "upper_arm." + side: 0.2})
        elif x < 0.45:
            weights.append({"upper_arm." + side: 0.99, "forearm." + side: 0.01})
        elif x < 0.68:
            weights.append({"forearm." + side: 1.0})
        else:
            weights.append({"hand." + side: 1.0})
    return p, f, o, weights, bones, protected


class JointWeightsTests(unittest.TestCase):
    def test_smooths_attachment_without_leaking_elbow_motion_into_shoulder(self):
        p, f, o, w, b, protected = fixture()
        before = deepcopy((p, f, o, w, b))
        after, report = refine_arm_weights(p, f, o, w, b)
        self.assertEqual((p, f, o, w, b), before)
        for i in protected:
            self.assertEqual(after[i], w[i])
        for i, point in enumerate(p):
            side = "L" if point[0] > 0 else "R"
            if abs(point[0]) < 0.275:
                self.assertEqual(
                    after[i].get("forearm." + side), w[i].get("forearm." + side)
                )
            if abs(point[0]) >= 0.68:
                self.assertEqual(after[i], w[i])
            self.assertLessEqual(len(after[i]), 4)
            self.assertTrue(all(v > 0 for v in after[i].values()))
            self.assertAlmostEqual(sum(after[i].values()), 1)
        # Across the first free shoulder ring, the abrupt upper-arm jump shrinks.
        self.assertLess(after[24]["upper_arm.L"] - after[0]["upper_arm.L"], 0.79)
        self.assertEqual(report["protected_row_changes"], 0)

    def test_elbow_has_continuous_parent_child_support(self):
        p, f, o, w, b, _ = fixture()
        after, _ = refine_arm_weights(p, f, o, w, b)
        ring = 5 * 24
        self.assertGreater(after[ring]["upper_arm.L"], 0.45)
        self.assertGreater(after[ring]["forearm.L"], 0.45)
        self.assertEqual(after[11 * 24], w[11 * 24])

    def test_bad_policy_and_ambiguous_authority_reject(self):
        p, f, o, w, b, _ = fixture()
        for kw in (
            {"diffusion_steps": True},
            {"diffusion_steps": 257},
            {"elbow_half_fraction": float("nan")},
            {"shoulder_fraction": 0.8},
        ):
            with self.assertRaises(ValueError):
                refine_arm_weights(p, f, o, w, b, **kw)
        with self.assertRaises(ValueError):
            refine_arm_weights(p, f, o[:-1], w, b)
        with self.assertRaises(ValueError):
            refine_arm_weights(p, f, ["body-core"] * len(o), w, b)
        broken = deepcopy(w)
        broken[4] = {"upper_arm.L": 0.5}
        with self.assertRaises(ValueError):
            refine_arm_weights(p, f, o, broken, b)


if __name__ == "__main__":
    unittest.main()
