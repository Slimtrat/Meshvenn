"""Freeze public probe provenance independently of Blender and fitting."""

import json
from pathlib import Path
import unittest

from scripts.collision_probe_sets import (
    continuous_training_cases,
    fresh_evaluation_cases,
    fingerprint,
    original_cases,
    signature,
)


class ProbePolicyTests(unittest.TestCase):
    def test_original_probes_match_published_source_qualification(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "example/v2/collision/StytchDollDistalChains/qualification.json"
        )
        frozen = json.loads(path.read_text("utf-8"))["poses"]
        self.assertEqual(len(frozen), 22)
        self.assertEqual(
            fingerprint(original_cases()),
            fingerprint((row["id"], row["rotations"]) for row in frozen),
        )

    def test_probe_content_frozen_before_candidate_evaluation(self):
        # These identities were recorded before fitting/evaluating 9e21ddb0.
        self.assertEqual(
            fingerprint(continuous_training_cases()),
            "d4e982b4ddea074049c34a36f6ae24daf25552417678e345e1595ff935cb72bd",
        )
        self.assertEqual(
            fingerprint(fresh_evaluation_cases()),
            "aa829b683d104aa0ba0ef08f59640b2d57ef24e564ada91ee01bc1e7116eef0e",
        )
        path = (
            Path(__file__).resolve().parents[1]
            / "example/v2/collision/StytchDollDistalChainsContinuous/frozen-probe-sets.json"
        )
        frozen = json.loads(path.read_text("utf-8"))
        for key, rows in (
            ("training", continuous_training_cases()),
            ("fresh", fresh_evaluation_cases()),
        ):
            self.assertEqual(fingerprint(rows), frozen[key + "_sha256"])
            self.assertEqual(
                fingerprint((row["id"], row["rotations"]) for row in frozen[key]),
                frozen[key + "_sha256"],
            )

    def test_fresh_inputs_do_not_leak_into_training(self):
        training = list(continuous_training_cases())
        fresh = list(fresh_evaluation_cases())
        self.assertEqual((len(training), len(fresh)), (222, 69))
        for rows in (training, fresh):
            self.assertEqual(len({name for name, _ in rows}), len(rows))
            self.assertEqual(len({signature(r) for _, r in rows}), len(rows))
        self.assertFalse(
            {signature(r) for _, r in training} & {signature(r) for _, r in fresh}
        )

    def test_domains_remain_within_the_original_native_stress_envelope(self):
        stems = {
            "upper_arm": ("Z", 90),
            "forearm": ("Z", 90),
            "thigh": ("X", 90),
            "shin": ("X", 90),
            "foot": ("X", 60),
        }
        for _, rotations in [*continuous_training_cases(), *fresh_evaluation_cases()]:
            for name, (axis, degrees) in rotations.items():
                stem, side = name.split(".")
                self.assertIn(side, ("L", "R"))
                expected_axis, maximum = stems[stem]
                self.assertEqual(axis, expected_axis)
                self.assertGreater(degrees, 0)
                self.assertLessEqual(degrees, maximum)


if __name__ == "__main__":
    unittest.main()
