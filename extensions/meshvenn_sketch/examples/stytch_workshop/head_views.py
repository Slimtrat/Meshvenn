"""Frozen ImageGen head silhouettes -> native MeshVenn hull and textured surface.

This authoring adapter leaves camera calibration and asset verification unknown.
Original images are retained byte-for-byte; component masks are derived data.
"""

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "lib"))
from meshvenn_engine import MeshvennEngine
from meshvenn_engine.core.geometry_diagnostics import NativeGeometryBackend
from meshvenn_engine.core.image_mask import BinaryMask
from meshvenn_engine.core.native_bridge import NativeProjection
from meshvenn_engine.core.projection_frame import native_projection_axes
from imagegen_views import soften


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def largest_component(image):
    """Keep the main silhouette at alpha128; remove disconnected generation noise."""
    alpha = image.getchannel("A")
    w, h = image.size
    raw = bytearray(int(v >= 128) for v in alpha.tobytes())
    remaining = bytearray(raw)
    best = []
    components = 0
    for seed in range(w * h):
        if not remaining[seed]:
            continue
        remaining[seed] = 0
        front = [seed]
        found = []
        components += 1
        while front:
            index = front.pop()
            found.append(index)
            x = index % w
            for other in (
                index - w,
                index + w,
                index - 1 if x else -1,
                index + 1 if x < w - 1 else -1,
            ):
                if 0 <= other < w * h and remaining[other]:
                    remaining[other] = 0
                    front.append(other)
        if len(found) > len(best):
            best = found
    if len(best) < 10000:
        raise ValueError("Missing coherent generated head silhouette")
    output = bytearray(w * h)
    for i in best:
        output[i] = 255
    mask = Image.frombytes("L", (w, h), bytes(output))
    return mask, dict(
        threshold_alpha=128,
        components=components,
        retained_pixels=len(best),
        discarded_pixels=sum(raw) - len(best),
    )


@dataclass
class View:
    id: str
    image: object
    silhouette: object
    bbox: tuple
    azimuth: float
    nominal: bool = True

    @property
    def axes(self):
        return native_projection_axes(self.azimuth, 0)

    @property
    def source_side(self):
        return (self.bbox[3] - self.bbox[1]) / 0.84

    @property
    def center(self):
        return ((self.bbox[0] + self.bbox[2]) / 2, (self.bbox[1] + self.bbox[3]) / 2)

    def pixel(self, u, v):
        right, up, _ = self.axes
        return (
            self.center[0] + (u - 0.5) * self.source_side * sum(map(abs, right)),
            self.center[1] - (v - 0.5) * self.source_side * sum(map(abs, up)),
        )

    def mask(self, size=256):
        values = bytearray(size * size)
        for y in range(size):
            for x in range(size):
                sx, sy = self.pixel((x + 0.5) / size, (y + 0.5) / size)
                sx, sy = int(sx), int(sy)
                # The producer supplies the exact native collar separately.
                # Exclude the generated connector using a declared image-space cut.
                if sy > self.bbox[3] - 0.12 * (self.bbox[3] - self.bbox[1]):
                    continue
                if 0 <= sx < self.image.width and 0 <= sy < self.image.height:
                    values[y * size + x] = int(self.silhouette.getpixel((sx, sy)) > 0)
        return BinaryMask(size, size, bytes(values))

    def project(self, point):
        right, up, _ = self.axes
        q = [v - 0.5 for v in point]
        # Square atlas cells are isotropic in physical space. Native mask spans
        # are angle-dependent; UV projection is a true physical dot product.
        return (
            0.5 + sum(a * b for a, b in zip(q, right)),
            0.5 - sum(a * b for a, b in zip(q, up)),
        )


def views_from_image(path):
    image = Image.open(path).convert("RGBA")
    w, h = image.size
    crops = (
        (0, 0, w // 2, h // 2),
        (w // 2, 0, w, h // 2),
        (0, h // 2, w // 2, h),
        (w // 2, h // 2, w, h),
    )
    views = []
    notes = []
    for id, box, az in zip(
        ("front", "side", "back", "front-45"), crops, (0.0, 90.0, 180.0, 45.0)
    ):
        part = image.crop(box)
        silhouette, noise = largest_component(part)
        bbox = silhouette.getbbox()
        views.append(View(id, part, silhouette, bbox, az))
        notes.append(
            dict(
                id=id,
                crop=list(box),
                bbox=list(bbox),
                nominal_azimuth=az,
                nominal_elevation=0.0,
                camera_verified=False,
                noise_filter=noise,
            )
        )
    opposite = Image.open(path.parent / "head-opposite45-v1.png").convert("RGBA")
    silhouette, noise = largest_component(opposite)
    bbox = silhouette.getbbox()
    views.append(View("front-opposite-45", opposite, silhouette, bbox, -45.0))
    notes.append(
        dict(
            id="front-opposite-45",
            crop=[0, 0, opposite.width, opposite.height],
            bbox=list(bbox),
            nominal_azimuth=-45.0,
            nominal_elevation=0.0,
            camera_verified=False,
            noise_filter=noise,
        )
    )
    return views, notes


def reconstruct(inputs, output, library, python, resolution=64):
    if output.exists():
        raise FileExistsError("Choose a fresh head reconstruction directory")
    if not 24 <= resolution <= 64:
        raise ValueError("Bounded native resolution required")
    recipe = json.loads((inputs.parent / "recipe.json").read_bytes())
    if recipe.get("camera_verified") is not False:
        raise ValueError("Nominal cameras must stay explicitly unverified")
    for name in ("head-concept-v1.png", "head-opposite45-v1.png"):
        if digest(inputs / name) != recipe["inputs"][name]:
            raise ValueError("Generated head input fingerprint changed")
    views, notes = views_from_image(inputs / "head-concept-v1.png")
    output.mkdir(parents=True)
    (output / "masks").mkdir()
    projections = []
    hashes = {}
    for view in views:
        mask = view.mask()
        path = output / "masks" / (view.id + ".png")
        ImageOps.flip(
            Image.frombytes(
                "L", (mask.width, mask.height), bytes(v * 255 for v in mask.values)
            )
        ).save(path)
        hashes[view.id] = digest(path)
        projections.append((view.id, NativeProjection(mask, view.azimuth, 0.0, False)))
    backend = NativeGeometryBackend(library_path=library, python_executable=python)
    batch = backend.run(
        projections,
        resolution=resolution,
        input_order=[v.id for v in views],
        timeout=30,
        thread_count=1,
    )
    if batch.state != "complete":
        raise RuntimeError(batch.state + ": " + batch.error)
    full = next(e for e in batch.experiments if e.experiment_id == "full")
    if not full.volume.occupied_count:
        raise ValueError("Generated views have no shared head volume")
    save(output / "volume.json", full.volume.to_dict())
    result = MeshvennEngine(native_library=library, python_executable=python).execute(
        "geometry.mesh",
        dict(
            volume=full.volume.to_dict(),
            voxel_size=1 / resolution,
            center_xy=False,
            mesh_mode="surface-nets",
            max_seconds=30,
        ),
    )
    mesh = result["mesh"]
    flat = mesh["vertices"]
    vertices = [flat[i : i + 3] for i in range(0, len(flat), 3)]
    faces = [
        mesh["indices"][s : s + n]
        for s, n in zip(mesh["polygon_starts"], mesh["polygon_sizes"])
    ]
    vertices, movement = soften(vertices, faces, iterations=16)
    if movement > 1.5 / resolution:
        raise ValueError("Head smoothing exceeds declared voxel budget")
    atlas = Image.new("RGB", (2048, 2048), (190, 170, 135))
    texture_faces = {v.id: 0 for v in views}
    for i, view in enumerate(views):
        if i >= 4:
            continue
        cell = view.image.transform(
            (1024, 1024),
            Image.Transform.AFFINE,
            (
                view.source_side / 1024,
                0,
                view.center[0] - view.source_side / 2,
                0,
                view.source_side / 1024,
                view.center[1] - view.source_side / 2,
            ),
            Image.Resampling.BICUBIC,
        )
        # Pad derived color rows across their alpha boundary to stop interpolation
        # from sampling the generator's undefined transparent RGB at the silhouette.
        rgb = cell.convert("RGB")
        alpha = cell.getchannel("A")
        for row in range(1024):
            xs = [x for x in range(1024) if alpha.getpixel((x, row)) >= 128]
            if not xs:
                continue
            left, right = xs[0], xs[-1]
            if left:
                rgb.paste(rgb.getpixel((left, row)), (0, row, left, row + 1))
            if right < 1023:
                rgb.paste(rgb.getpixel((right, row)), (right + 1, row, 1024, row + 1))
        atlas.paste(rgb, (i % 2 * 1024, i // 2 * 1024))
    atlas.save(output / "projection-atlas.png")
    uvs = []
    for face in faces:
        # Stable positional sectors preserve one pair of eyes. Approximate
        # generated oblique portraits otherwise duplicate the facial features.
        center = [sum(vertices[j][k] for j in face) / len(face) - 0.5 for k in range(3)]
        angle = abs(math.atan2(center[0], -center[1]))
        best = 0 if angle <= math.pi / 3 else 2 if angle >= 2 * math.pi / 3 else 1
        texture_faces[views[best].id] += 1
        projected = []
        for j in face:
            u, v = views[best].project(vertices[j])
            if best == 1:
                u = 0.58 + (vertices[j][1] - 0.5) * 0.35
            projected.append(((best % 2 + u) / 2, 1 - (best // 2 + v) / 2))
        uvs.append(projected)
    save(output / "mesh.json", dict(version=1, vertices=vertices, faces=faces, uvs=uvs))
    save(
        output / "generation.json",
        dict(
            schema_version=1,
            method="ImageGen-alpha-native-head-hull-surface-nets-v1",
            verification_status="unknown",
            input=dict(
                file="inputs/head-concept-v1.png",
                sha256=digest(inputs / "head-concept-v1.png"),
            ),
            inputs={
                name: digest(inputs / name)
                for name in ("head-concept-v1.png", "head-opposite45-v1.png")
            },
            views=notes,
            texture_projection_policy=recipe["texture_policy"],
            image_region="head shell only; generated connector below bottom12percent of each silhouette excluded",
            camera_calibration="unverified nominal ImageGen views; side view is approximate, not calibrated",
            photometry="unknown; generated RGB contains shading",
            mask_sha256=hashes,
            native_library_sha256=batch.library_sha256,
            backend_state=batch.state,
            resolution=resolution,
            volume_sha256=full.volume.sha256,
            occupied_voxels=full.volume.occupied_count,
            experiments=[
                dict(
                    id=e.experiment_id,
                    views=list(e.included_view_ids),
                    volume_sha256=e.volume.sha256,
                    occupied_voxels=e.volume.occupied_count,
                )
                for e in batch.experiments
            ],
            action="geometry.mesh",
            provenance=result["provenance"],
            mesh_sha256=hashlib.sha256(
                json.dumps(mesh, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            smoothing_max_movement_normalized=movement,
            texture_camera_faces=texture_faces,
            atlas=dict(
                file="projection-atlas.png",
                sha256=digest(output / "projection-atlas.png"),
                width=2048,
                height=2048,
                pixel_sha256_rgba8=hashlib.sha256(
                    atlas.convert("RGBA").tobytes()
                ).hexdigest(),
            ),
        ),
    )
    print(
        "HEAD IMAGE HULL PASS",
        len(vertices),
        "vertices",
        len(faces),
        "faces",
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--native-library", type=Path, required=True)
    p.add_argument("--python", type=Path, default=Path(sys.executable))
    p.add_argument("--resolution", type=int, default=64)
    a = p.parse_args()
    reconstruct(
        a.inputs.resolve(),
        a.output.resolve(),
        a.native_library.resolve(),
        a.python.resolve(),
        a.resolution,
    )
