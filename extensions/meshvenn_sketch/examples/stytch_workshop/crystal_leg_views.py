"""Image-derived amethyst leg; reuse the frozen leg projection engine adapter."""

import argparse
import json
from pathlib import Path
import sys

import legs_views as kernel


def mineral_polish(vertices, faces, iterations=12):
    """Low-pass binary hull raster ripples; caller enforces <=1.5 voxel motion."""
    import math

    neighbors = [set() for _ in vertices]
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1]):
            neighbors[a].add(b)
            neighbors[b].add(a)
    original = vertices
    for _ in range(iterations):
        vertices = [
            [
                v[k]
                + 0.35
                * (sum(vertices[j][k] for j in neighbors[i]) / len(neighbors[i]) - v[k])
                for k in range(3)
            ]
            for i, v in enumerate(vertices)
        ]
    return vertices, max(math.dist(a, b) for a, b in zip(original, vertices))


def reconstruct(sheet, output, library, python):
    # These stations come from THIS crystal sheet, never from the cloth legs.
    kernel.PARTS = (
        (530.0, 970.0, "thigh"),
        (148.0, 575.0, "shin"),
        (-15.0, 195.0, "foot"),
    )
    kernel.soften = mineral_polish
    kernel.reconstruct(sheet, output, library, python, 48)
    path = output / "mesh.json"
    data = json.loads(path.read_bytes())
    data["source_anchors_z_px"] = [880.0, 550.0, 167.0, 0.0]
    kernel.save(path, data)
    path = output / "generation.json"
    data = json.loads(path.read_bytes())
    data["design_family"] = "opaque-amethyst-mineral"
    data["host_polish"] = (
        "12 bounded Laplacian low-pass iterations, lambda0.35; maximum1.5voxels"
    )
    data["station_definition"] = (
        "Crystal image hip/knee/ankle/sole: 880/550/167/0 source pixels"
    )
    kernel.save(path, data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sheet", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--native-library", type=Path, required=True)
    p.add_argument("--python", type=Path, default=Path(sys.executable))
    a = p.parse_args()
    reconstruct(
        a.sheet.resolve(),
        a.output.resolve(),
        a.native_library.resolve(),
        a.python.resolve(),
    )
