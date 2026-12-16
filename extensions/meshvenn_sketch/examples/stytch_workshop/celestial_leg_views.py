"""Frozen celestial porcelain leg source, reconstructed through the existing native engine adapter."""

import argparse
import json
from pathlib import Path
import sys
import hashlib
import legs_views as kernel


def run(sheet, output, library, python):
    recipe = json.loads((sheet.parent.parent / "recipe.json").read_bytes())
    if (
        recipe["camera_verified"] is not False
        or hashlib.sha256(sheet.read_bytes()).hexdigest()
        != recipe["inputs"][sheet.name]
    ):
        raise ValueError("Celestial leg input identity changed")
    kernel.PARTS = tuple(tuple(v) for v in recipe["parts"])
    kernel.reconstruct(sheet, output, library, python, 48)
    path = output / "mesh.json"
    data = json.loads(path.read_bytes())
    data["source_anchors_z_px"] = recipe["source_anchors_z_px"]
    kernel.save(path, data)
    path = output / "generation.json"
    data = json.loads(path.read_bytes())
    data.update(
        set_id="celestial-v1",
        set_bonus=None,
        gameplay_stats=None,
        design_family="celestial-porcelain-v1",
        station_definition="Image-derived hip/knee/ankle/sole 910/520/185/0",
    )
    kernel.save(path, data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sheet", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--native-library", type=Path, required=True)
    p.add_argument("--python", type=Path, default=Path(sys.executable))
    a = p.parse_args()
    run(
        a.sheet.resolve(),
        a.output.resolve(),
        a.native_library.resolve(),
        a.python.resolve(),
    )
