"""Celestial porcelain recipe on the established public native head reconstruction adapter."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from PIL import Image
from head_views import reconstruct as native_reconstruct


def run(inputs, output, library, python, resolution=64):
    native_reconstruct(inputs, output, library, python, resolution)
    generation = json.loads((output / "generation.json").read_bytes())
    atlas = Image.open(output / "projection-atlas.png").convert("RGB")
    # Deliberate authored material behavior: only cyan eye pixels emit. This
    # derives a new material map from unchanged generated colors, not geometry.
    raw = bytearray()
    count = 0
    for red, green, blue in atlas.get_flattened_data():
        cyan = green - red > 35 and green > 135 and blue > 150
        raw.extend((red, green, blue) if cyan else (0, 0, 0))
        count += int(cyan)
    emission = Image.frombytes("RGB", atlas.size, bytes(raw))
    path = output / "emission-atlas.png"
    emission.save(path)
    generation["design_family"] = "celestial-porcelain-v1"
    generation["emission"] = dict(
        file="emission-atlas.png",
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        width=atlas.width,
        height=atlas.height,
        pixel_sha256_rgba8=hashlib.sha256(
            emission.convert("RGBA").tobytes()
        ).hexdigest(),
        cyan_pixels=count,
        authoring_rule="G-R>35,G>135,B>150 in generated RGB8",
        strength=0.35,
    )
    (output / "generation.json").write_text(
        json.dumps(generation, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        "CELESTIAL HEAD VIEWS PASS", count, "authored emissive eye pixels", flush=True
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--native-library", type=Path, required=True)
    p.add_argument("--python", type=Path, default=Path(sys.executable))
    p.add_argument("--resolution", type=int, default=64)
    a = p.parse_args()
    run(
        a.inputs.resolve(),
        a.output.resolve(),
        a.native_library.resolve(),
        a.python.resolve(),
        a.resolution,
    )
