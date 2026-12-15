"""Matched public native shoulder/elbow motion; no private capture or art admission."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.render_cloth_lod import render_asset, source, api
from scripts.cloth_lod import write_json


def motion(path, count):
    reader = api("implementations.glb_export.modular_gltf")
    document, _ = reader.read_glb(path)
    names = [document["nodes"][i]["name"] for i in document["skins"][0]["joints"]]
    frames = source.glb_frames(path)
    if len(names) != 18:
        raise ValueError("Expected the exact 18-joint native doll")
    palettes, probes = {}, []
    for i in range(count):
        phase = i * 3 / count
        segment = int(phase)
        t = phase - segment
        # Every cycle starts/ends at the same pose with zero angular speed.
        pulse = math.sin(math.pi * t) ** 2
        shoulder = 20 + (15 if segment == 1 else 40) * pulse
        elbow = (
            0
            if segment == 0
            else (90 * pulse if segment == 1 else 60 * math.sin(math.tau * t) ** 2)
        )
        palette = np.tile(np.eye(4), (18, 1, 1))
        for side, sign in (("L", 1), ("R", -1)):

            def delta(bone, degrees):
                pivot = Vector(frames[bone + "." + side][j][3] for j in range(3))
                return (
                    Matrix.Translation(pivot)
                    @ Matrix.Rotation(math.radians(-sign * degrees), 4, "Z")
                    @ Matrix.Translation(-pivot)
                )

            parent = delta("upper_arm", shoulder)
            distal = parent @ delta("forearm", elbow)
            palette[names.index("upper_arm." + side)] = np.array(parent)
            for stem in ("forearm", "hand"):
                palette[names.index(stem + "." + side)] = np.array(distal)
        label = f"frame-{i:03d}"
        palettes[label] = palette
        probes.append(dict(frame=i, shoulder_degrees=shoulder, elbow_degrees=elbow))
    return palettes, probes, frames


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "candidate", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--ffmpeg", type=Path, required=True)
    p.add_argument("--frames", type=int, default=72)
    p.add_argument("--appearance", choices=("clay", "pbr"), default="clay")
    p.add_argument("--framing", choices=("full", "upper-body"), default="full")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if not 12 <= a.frames <= 180:
        raise ValueError("Bound native motion to 12..180 frames")
    a.output = a.output.resolve()
    a.output.mkdir(parents=True, exist_ok=False)
    palettes, probes, frames = motion(a.reference, a.frames)
    other, _, other_frames = motion(a.candidate, a.frames)
    if set(frames) != set(other_frames) or any(
        np.max(abs(np.array(frames[n]) - np.array(other_frames[n]))) > 1e-6
        for n in frames
    ):
        raise ValueError("Matched motion requires the same native rest rig")
    scale = 1.45 if a.framing == "upper-body" else 1.8
    target = (0, 0, 1.35) if a.framing == "upper-body" else (0, 0, 1.25)
    views = [
        (f"frame-{i:03d}", (2.7, -4, 1.65), target, scale) for i in range(a.frames)
    ]
    identities = {
        key: source.digest(getattr(a, key)) for key in ("reference", "candidate")
    }
    for key in ("reference", "candidate"):
        folder = a.output / key
        folder.mkdir()
        render_asset(
            getattr(a, key).resolve(strict=True),
            folder,
            views=views,
            palettes=palettes if key == "reference" else other,
            appearance=a.appearance,
            samples=16,
            resolution=512,
            collect_pixels=False,
        )
    video = a.output / "comparison.mp4"
    subprocess.run(
        [
            str(a.ffmpeg.resolve(strict=True)),
            "-v",
            "error",
            "-nostdin",
            "-n",
            "-framerate",
            "24",
            "-i",
            str(a.output / "reference/frame-%03d.png"),
            "-framerate",
            "24",
            "-i",
            str(a.output / "candidate/frame-%03d.png"),
            "-filter_complex",
            "hstack=inputs=2",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=True,
    )
    if any(source.digest(getattr(a, k)) != v for k, v in identities.items()):
        raise ValueError("Rendering changed source bytes")
    write_json(
        a.output / "motion.json",
        dict(
            schema_version=1,
            asset_sha256=identities,
            frames=a.frames,
            fps=24,
            appearance=a.appearance,
            framing=a.framing,
            probes=probes,
            comparison_video_sha256=source.digest(video),
            normals="Direct LBS rest normals; no recomputed posed geometric normals",
            pbr_tangents="Blender UV-derived tangent basis; not an exact Godot shader reproduction",
            camera=views[0][1:],
            source_unchanged=True,
            private_consumer_data_used=False,
            visual_acceptance=False,
            consumer_admission=False,
            scope="Public synthetic native motion. Left=reference; right=candidate, identified by SHA. Independent from private Walk replay and consumer admission.",
        ),
    )


if __name__ == "__main__":
    main()
