"""Independent rigid/collapse/false-binding controls for joint qualification."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packages/meshvenn_humanoid/src"))
from scripts.cloth_joint_diagnostics import read_surface, measure, compare
from scripts.author_cloth_joint_weights import fail_native
from meshvenn_humanoid.blender import source
from meshvenn_humanoid.blender.evaluation import make_regions, measure as native_measure
from scripts.cloth_lod import surface


class DiagnosticControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = ROOT / "example/v2/modular/StytchDummyClothLoft"
        cls.raw = read_surface(cls.fixture / "character.glb")
        cls.identity = np.tile(np.eye(4), (18, 1, 1))
        cls.rest = measure(cls.raw, {"rest": cls.identity})

    def test_rigid_pose_does_not_create_compression_or_facing_findings(self):
        a = np.radians(117)
        c, s = np.cos(a), np.sin(a)
        rigid = np.array([[c, -s, 0, 2], [s, c, 0, -0.7], [0, 0, 1, 0.4], [0, 0, 0, 1]])
        attrs = self.raw["attributes"]
        weights = np.zeros((len(attrs["POSITION"]), 18))
        np.add.at(
            weights,
            (np.arange(len(weights))[:, None], attrs["JOINTS_0"].astype(int)),
            attrs["WEIGHTS_0"],
        )
        # Isolate mathematical rigid invariance from float32 export row-sum noise.
        weights /= weights.sum(axis=1, keepdims=True)
        rest = measure(self.raw, {"rest": self.identity}, dense_weights=weights)
        observed = measure(
            self.raw, {"rigid": np.tile(rigid, (18, 1, 1))}, dense_weights=weights
        )
        for name, value in observed.items():
            self.assertAlmostEqual(value["min_area_p01"], 1, places=5)
            self.assertAlmostEqual(value["max_area_p99"], 1, places=5)
            self.assertEqual(value["new_facing_negative_sum"], 0)
            self.assertAlmostEqual(
                value["max_angle_p95_deg"], rest[name]["max_angle_p95_deg"], places=4
            )

    def test_collapsed_surface_is_measured_as_failure(self):
        collapsed = self.identity.copy()
        collapsed[:, :3, :3] = 0
        report = measure(self.raw, {"collapsed": collapsed})
        self.assertTrue(all(v["min_area_p01"] == 0 for v in report.values()))
        self.assertFalse(compare(self.rest, report)["passed"])

    def test_unchanged_source_cannot_pass_as_a_repair(self):
        self.assertFalse(compare(self.rest, self.rest)["passed"])

    def test_unknown_nonfinite_and_empty_inputs_reject(self):
        with self.assertRaises(ValueError):
            measure(self.raw, {})
        bad = self.identity.copy()
        bad[0, 0, 0] = float("nan")
        with self.assertRaises(ValueError):
            measure(self.raw, {"bad": bad})
        with self.assertRaises(ValueError):
            measure(self.raw, {"bad": self.identity}, dense_weights=np.zeros((1, 18)))

    def test_frozen_native_rigidity_rejects_a_motionless_false_binding(self):
        mesh, rig = source.load(self.fixture / "source.blend")
        p, t = surface(mesh)
        regions = make_regions(mesh, rig, p)
        rows = source.weights(mesh)
        for i, row in enumerate(rows):
            if sum(row.get(n, 0) for n in ("upper_arm.L", "forearm.L", "hand.L")) > 0.6:
                rows[i] = {"chest": 1.0}
        source.apply_weights(mesh, rows)
        values, _ = native_measure(mesh, rig, regions, triangles=t)
        self.assertIn("distal_link_error", fail_native(values))
        self.assertIn("shoulder_link_error", fail_native(values))


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(DiagnosticControls)
    )
    if not result.wasSuccessful():
        raise SystemExit(1)
