"""Matched public native shoulder/elbow close-ups, with direct skinned normals."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.render_cloth_lod import render_asset, source
from scripts.cloth_joint_diagnostics import read_surface, probe_palettes
from scripts.cloth_lod import write_json


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "candidate", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1 :])
    a.output.mkdir(parents=True, exist_ok=False)
    raw = read_surface(a.reference)
    new = read_surface(a.candidate)
    if raw["frames"] != new["frames"]:
        raise ValueError("Matched close-ups need the same native rest frames")
    dev = probe_palettes(raw)
    grid = probe_palettes(raw, fresh=True)
    palettes = {"shoulder": grid["grid-032"], "elbow90": dev["motion-036"]}
    views = [
        ("shoulder", (0.9, -4, 1.48), (0.34, 0, 1.37), 0.72),
        ("elbow90", (0.9, -4, 1.35), (0.39, 0, 1.27), 0.72),
    ]
    identities = {k: source.digest(getattr(a, k)) for k in ("reference", "candidate")}
    for label in ("reference", "candidate"):
        folder = a.output / label
        folder.mkdir()
        render_asset(
            getattr(a, label).resolve(strict=True),
            folder,
            views=views,
            palettes=palettes,
            appearance="clay",
            samples=32,
            resolution=640,
            collect_pixels=False,
        )
    if any(source.digest(getattr(a, k)) != v for k, v in identities.items()):
        raise ValueError("Review rendering changed input bytes")
    write_json(
        a.output / "review.json",
        dict(
            schema_version=1,
            asset_sha256=identities,
            public_probes={"shoulder": "grid-032", "elbow90": "motion-036"},
            views=views,
            normals="Direct LBS rest normals; no posed-normal repair",
            visual_acceptance=False,
            consumer_admission=False,
        ),
    )


if __name__ == "__main__":
    main()
