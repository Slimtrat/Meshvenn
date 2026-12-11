"""Render intended source geometry changes without mislabelling them LOD errors."""

import argparse, json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.render_cloth_lod import render_asset
from scripts.cloth_lod import write_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("reference", "candidate", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    a.output = a.output.resolve()
    a.output.mkdir(exist_ok=False, parents=True)
    policy = dict(
        min_front_silhouette_iou=0.995,
        scope="Intentional source arm depth change. Side/posed silhouette and shading deltas are reported, not passed off as unchanged-source LOD fidelity.",
    )
    write_json(a.output / "budget.json", policy)
    values = []
    for key in ("reference", "candidate"):
        folder = a.output / key
        folder.mkdir()
        values.append(render_asset(getattr(a, key).resolve(strict=True), folder))
    report = dict(
        policy=policy,
        views=[],
        passed=False,
        visual_acceptance=False,
        consumer_admission=False,
    )
    for label in values[0]:
        left, right = values[0][label], values[1][label]
        ma, mb = left[:, :, 3] > 0.5, right[:, :, 3] > 0.5
        intersection = ma & mb
        iou = float(intersection.sum() / (ma | mb).sum())
        rgb = float(
            np.sqrt(
                np.mean(
                    (left[:, :, :3][intersection] - right[:, :, :3][intersection]) ** 2
                )
            )
        )
        report["views"].append(
            dict(
                view=label,
                silhouette_iou=iou,
                interior_linear_rgb_rmse=rgb,
                intentional_shape_change=label != "front",
            )
        )
    report["passed"] = (
        next(r["silhouette_iou"] for r in report["views"] if r["view"] == "front")
        >= policy["min_front_silhouette_iou"]
    )
    write_json(a.output / "renders.json", report)
    if not report["passed"]:
        raise ValueError("Front projection preservation failed")


if __name__ == "__main__":
    main()
