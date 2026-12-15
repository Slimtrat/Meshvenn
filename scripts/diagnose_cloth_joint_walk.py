"""Localize deformation on hash-pinned, already transported reference Walk poses.

No images, dense buffers, matrices or private absolute paths are written to the
numeric report. These are producer reference transforms, not consumer receipts.
"""

import argparse
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packages/meshvenn_humanoid/src"))
from meshvenn_humanoid.blender import source
from scripts.cloth_joint_diagnostics import read_surface, measure
from scripts.cloth_replay_math import (
    accumulated,
    matrix,
    MATRIX_LAYOUT,
    POSE_CONVENTION,
)
from scripts.author_cloth_joint_weights import ASSET_SHA, POSE_REFERENCE_SHA
from scripts.cloth_lod import write_json


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture", type=Path, required=True)
    p.add_argument(
        "--reference",
        type=Path,
        default=ROOT / "example/v2/modular/StytchDummyClothLoft",
    )
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--transport", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1 :])
    manifest = json.loads((a.fixture / "manifest.json").read_text("utf-8"))
    transport = json.loads(a.transport.read_text("utf-8"))
    if (
        source.digest(a.reference / "character.glb") != ASSET_SHA
        or source.digest(a.fixture / "character.glb") != manifest["sha256"]
        or transport["asset_sha256"] != manifest["sha256"]
        or not transport["passed"]
        or len(transport["poses"]) != 180
        or not all(v["passed"] for v in transport["poses"])
    ):
        raise ValueError(
            "Require the exact candidate and its complete 180-pose transport qualification"
        )
    raw, new = read_surface(a.reference / "character.glb"), read_surface(
        a.fixture / "character.glb"
    )
    if raw["names"] != new["names"] or raw["frames"] != new["frames"]:
        raise ValueError("Reference/candidate rests differ")
    palettes = {}
    identities = []
    for record in transport["poses"]:
        name = record["file"]
        if Path(name).name != name or name in palettes:
            raise ValueError("Invalid or duplicate snapshot identity")
        f = a.capture / name
        if source.digest(f) != record["pose_sha256"]:
            raise ValueError("Exact Walk snapshot bytes changed")
        x = json.loads(f.read_text("utf-8-sig"))
        if (
            x["AssetSha256"].lower() != POSE_REFERENCE_SHA
            or x["MatrixLayout"] != MATRIX_LAYOUT
            or x["PoseConvention"] != POSE_CONVENTION
            or x["SchemaVersion"] != 1
        ):
            raise ValueError("Unsupported reference pose identity/convention")
        bones = [dict(b, Index=i) for i, b in enumerate(x["Bones"])]
        parents = [b["Parent"] for b in bones]
        if parents != raw["parents"]:
            raise ValueError("Reference native parent hierarchy differs")
        rest = accumulated(bones, raw["names"], parents, "Rest")
        posed = accumulated(bones, raw["names"], parents, "Pose")
        expected = np.array([raw["frames"][n] for n in raw["names"]])
        if (
            np.max(abs(rest - expected)) > 2e-6
            or np.max(
                abs(posed - np.array([matrix(b["SkeletonSpace"]) for b in bones]))
            )
            > 2e-6
        ):
            raise ValueError("Final-modifier reference rest/local/global mismatch")
        palettes[name] = posed @ raw["inverse_bind"]
        identities.append(dict(file=name, pose_sha256=record["pose_sha256"]))
    report = dict(
        schema_version=1,
        asset_sha256=manifest["sha256"],
        reference_sha256=ASSET_SHA,
        pose_reference_asset_sha256=POSE_REFERENCE_SHA,
        pose_count=len(palettes),
        pose_identities=identities,
        reference=measure(raw, palettes),
        candidate=measure(new, palettes),
        used_for_ranking=False,
        reference_transform_only=True,
        private_raw_data_included=False,
        visual_acceptance=False,
        consumer_admission=False,
        scope="180 exact final-modifier reference transforms, independently hash/rest checked. Spatial area and transported-normal observations; not enclosed volume, inversion proof or new consumer qualification.",
    )
    a.output.mkdir(parents=True, exist_ok=False)
    write_json(a.output / "joint-walk.json", report)
    print("JOINT WALK LOCALIZATION PASS", len(palettes), flush=True)


if __name__ == "__main__":
    main()
