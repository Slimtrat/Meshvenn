"""Regress native-coordinate and point-order drift seen on Linux/Windows."""

import json
import math
import unittest

from scripts.collision_serialization import canonical_surface


class SerializationTests(unittest.TestCase):
    def test_actual_thigh_offsets_produce_identical_bytes(self):
        windows = [-0.46455650478677235, 4.643414697264814, -2.6934549426135552]
        linux = [-0.46455650466673465, 4.643414695348982, -2.6934549412975137]
        left = [
            (-2.7452349927294972, 7.085494065249146, 5.256764835001164),
            (-2.745234992729497, -1.2397765230941853, 1.742219488218072),
        ]
        right = [
            (-2.74523499260946, -1.2397765250100183, 1.7422194895341092),
            (-2.7452349926094595, 7.08549406333331, 5.256764836317205),
        ]
        self.assertEqual(
            json.dumps(canonical_surface(windows, left)),
            json.dumps(canonical_surface(linux, right)),
        )

    def test_signed_zero_and_duplicates_have_one_encoding(self):
        offset, points = canonical_surface(
            [-1e-12, 0.0], [(0.0, -1e-12, 1.0), (-1e-12, 0.0, 1.0)]
        )
        self.assertEqual(
            json.dumps((offset, points)), "[[0.0, 0.0], [[0.0, 0.0, 1.0]]]"
        )

    def test_worst_case_combined_error_stays_below_existing_transport_allowance(self):
        scale = 0.02780744983140751
        value = (0.49999e-6, -0.49999e-6, 0.49999e-6)
        offset, points = canonical_surface(value, [value])
        actual_world_error_m = (
            math.dist(
                [2 * v for v in value], [a + b for a, b in zip(offset, points[0])]
            )
            * scale
        )
        self.assertGreater(actual_world_error_m, 0.048e-6)
        self.assertLess(actual_world_error_m, 0.05e-6)


if __name__ == "__main__":
    unittest.main()
