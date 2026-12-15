"""Versioned public native probe policies; no fitting or geometry imports."""

import hashlib
import itertools
import json

TRAINING_SET_ID = "native-grid6-chain20-40-60-v1"
FRESH_SET_ID = "native-halton-chains-and-isolated-v1"


def original_cases():
    yield "rest", {}
    for stem, axis, angles in (
        ("upper_arm", "Z", (45, 90)),
        ("forearm", "Z", (45, 90)),
        ("thigh", "X", (45, 90)),
        ("shin", "X", (45, 90)),
        ("foot", "X", (30, 60)),
    ):
        for side in ("L", "R"):
            for angle in angles:
                yield f"{stem}.{side}-{angle}", {f"{stem}.{side}": (axis, angle)}
    yield "compound", {
        "forearm.L": ("Z", 90),
        "upper_arm.R": ("Z", 45),
        "thigh.L": ("X", 45),
        "shin.L": ("X", 90),
    }


def signature(rotations):
    return tuple(
        sorted((name, axis, float(angle)) for name, (axis, angle) in rotations.items())
    )


def continuous_training_cases():
    seen = set()
    for label, rotations in original_cases():
        seen.add(signature(rotations))
        yield label, rotations
    for stem, axis, maximum in (
        ("upper_arm", "Z", 90),
        ("forearm", "Z", 90),
        ("thigh", "X", 90),
        ("shin", "X", 90),
        ("foot", "X", 60),
    ):
        for side in ("L", "R"):
            for angle in range(6, maximum + 1, 6):
                rotations = {f"{stem}.{side}": (axis, angle)}
                if signature(rotations) not in seen:
                    seen.add(signature(rotations))
                    yield f"grid6-{stem}.{side}-{angle}", rotations
    for side in ("L", "R"):
        for shoulder, elbow in itertools.product((20, 40, 60), repeat=2):
            yield f"chain-arm.{side}-{shoulder}-{elbow}", {
                f"upper_arm.{side}": ("Z", shoulder),
                f"forearm.{side}": ("Z", elbow),
            }
        for hip, knee, ankle in itertools.product(
            (20, 40, 60), (20, 40, 60), (0, 20, 40)
        ):
            rotations = {f"thigh.{side}": ("X", hip), f"shin.{side}": ("X", knee)}
            if ankle:
                rotations[f"foot.{side}"] = ("X", ankle)
            yield f"chain-leg.{side}-{hip}-{knee}-{ankle}", rotations


def radical_inverse(index, base):
    result, factor = 0.0, 1.0 / base
    while index:
        index, digit = divmod(index, base)
        result += digit * factor
        factor /= base
    return result


def fresh_evaluation_cases():
    for stem, axis in (
        ("upper_arm", "Z"),
        ("forearm", "Z"),
        ("thigh", "X"),
        ("shin", "X"),
        ("foot", "X"),
    ):
        angles = (13, 37, 53) if stem == "foot" else (17, 41, 67, 83)
        for side in ("L", "R"):
            for angle in angles:
                yield f"fresh-{stem}.{side}-{angle}", {f"{stem}.{side}": (axis, angle)}
    for side in ("L", "R"):
        for index in range(1, 8):
            yield f"fresh-arm.{side}-{index}", {
                f"upper_arm.{side}": ("Z", 10 + 70 * radical_inverse(index, 2)),
                f"forearm.{side}": ("Z", 10 + 70 * radical_inverse(index, 3)),
            }
            yield f"fresh-leg.{side}-{index}", {
                f"thigh.{side}": ("X", 5 + 70 * radical_inverse(index, 2)),
                f"shin.{side}": ("X", 5 + 75 * radical_inverse(index, 3)),
                f"foot.{side}": ("X", 5 + 50 * radical_inverse(index, 5)),
            }
    for index in range(1, 4):
        rotations = {}
        for side, offset in (("L", 0), ("R", 4)):
            k = index + offset
            rotations.update(
                {
                    f"upper_arm.{side}": ("Z", 10 + 65 * radical_inverse(k, 2)),
                    f"forearm.{side}": ("Z", 10 + 65 * radical_inverse(k, 3)),
                    f"thigh.{side}": ("X", 5 + 65 * radical_inverse(k, 5)),
                    f"shin.{side}": ("X", 5 + 70 * radical_inverse(k, 7)),
                    f"foot.{side}": ("X", 5 + 45 * radical_inverse(k, 11)),
                }
            )
        yield f"fresh-bilateral-{index}", rotations


def fingerprint(cases):
    data = [{"id": label, "rotations": rotations} for label, rotations in cases]
    return hashlib.sha256(
        json.dumps(
            data, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
