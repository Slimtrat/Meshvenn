"""Frozen ImageGen leg silhouettes to native MeshVenn volumes, outside the pure engine."""

import argparse
import hashlib
import json
from pathlib import Path
import statistics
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

PARTS = ((542.,970.,"thigh"),(150.,590.,"shin"),(-18.,200.,"foot"))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


class View:
    def __init__(self, id, image, azimuth):
        self.id, self.image, self.azimuth = id, image, azimuth
        mask = image.getchannel("A").point(lambda x: 255 if x >= 128 else 0)
        box = mask.getbbox()
        if not box:
            raise ValueError("Empty leg view")
        self.top, self.bottom = box[1], box[3] - 1
        self.scale = 950.0 / (self.bottom - self.top)
        centers = []
        for y in range(self.top + 5, self.top + 38):
            xs = [x for x in range(image.width) if mask.getpixel((x, y))]
            if xs:
                centers.append((min(xs) + max(xs)) / 2)
        self.center_x = statistics.median(centers)
        self.axes = native_projection_axes(azimuth, 0)

    def sample(self, u, z):
        # u and z are isotropically registered source pixels; z=0 is the sole.
        return self.center_x + u / self.scale, self.bottom - z / self.scale

    def mask(self, start, end, size=256):
        side = max((end - start) / 0.88, 600.0 if start < 0 else 450.0)
        center = (start + end) / 2
        right, up, _ = self.axes
        horizontal = sum(map(abs, right))
        alpha = self.image.getchannel("A")
        values = bytearray(size * size)
        for y in range(size):
            z = center + ((y + 0.5) / size - 0.5) * side
            if not start <= z <= end:
                continue
            for x in range(size):
                u = ((x + 0.5) / size - 0.5) * side * horizontal
                sx, sy = self.sample(u, z)
                ix, iy = int(sx), int(sy)
                if 0 <= ix < alpha.width and 0 <= iy < alpha.height:
                    values[y * size + x] = int(alpha.getpixel((ix, iy)) >= 128)
        return BinaryMask(size, size, bytes(values))

    def project(self, point):
        right, _, _ = self.axes
        return sum(a * b for a, b in zip(point, right)), point[2]


def reconstruct(sheet, output, library, python, resolution=48):
    if output.exists():
        raise FileExistsError("Choose a fresh leg reconstruction directory")
    image = Image.open(sheet).convert("RGBA")
    if image.size != (1536, 1024):
        raise ValueError("Frozen leg sheet dimensions changed")
    recipe=json.loads((sheet.parent.parent/"recipe.json").read_bytes())
    if recipe.get("camera_verified") is not False:raise ValueError("Generated cameras are not calibrated")
    for name in (sheet.name,"oblique-v1.png"):
        if digest(sheet.parent/name)!=recipe["inputs"][name]:raise ValueError("Forge leg input changed")
    views=[View(id,image.crop(box),az) for id,box,az in (
        ("front",(0,0,500,1024),0.),("right",(500,0,1000,1024),90.),("back",(1000,0,1536,1024),180.))]
    oblique=Image.open(sheet.parent/"oblique-v1.png").convert("RGBA")
    views.append(View("front-right-45",oblique,45.))
    def axis_at(view,z):
        _,sy=view.sample(0,z);alpha=view.image.getchannel("A");rows=[]
        for y in range(max(0,int(sy)-4),min(alpha.height,int(sy)+5)):
            xs=[x for x in range(alpha.width) if alpha.getpixel((x,y))>=128]
            if xs:rows.append((min(xs)+max(xs))/2)
        if not rows:raise ValueError("Missing source leg pivot")
        return (statistics.median(rows)-view.center_x)*view.scale
    centerline=[[axis_at(views[0],z),axis_at(views[1],z),z] for z in (887.,566.,172.)]
    output.mkdir(parents=True)
    (output / "masks").mkdir()
    # Four high-density view cells, each -256..256 horizontal by 0..1024 vertical.
    atlas = Image.new("RGBA", (2560, 1024), (190, 155, 100, 255))
    for i, view in enumerate(views):
        sx0, sy0 = view.sample(-320, 1024)
        cell = view.image.transform(
            (640, 1024),
            Image.Transform.AFFINE,
            (1 / view.scale, 0, sx0, 0, 1 / view.scale, sy0),
            Image.Resampling.BICUBIC,
        )
        atlas.paste(cell.convert("RGB"), (i * 640, 0))
    atlas.convert("RGB").save(output / "projection-atlas.png")
    backend = NativeGeometryBackend(library_path=library, python_executable=python)
    engine = MeshvennEngine(native_library=library, python_executable=python)
    parts = []
    evidence = []
    for index, (start, end, bone) in enumerate(PARTS):
        projections = []
        hashes = {}
        for view in views:
            mask = view.mask(start, end)
            if mask.occupied_count < 256:
                raise ValueError("Insufficient leg silhouette")
            path = output / "masks" / f"{index}-{view.id}.png"
            ImageOps.flip(
                Image.frombytes(
                    "L", (mask.width, mask.height), bytes(v * 255 for v in mask.values)
                )
            ).save(path)
            hashes[view.id] = digest(path)
            projections.append(
                (view.id, NativeProjection(mask, view.azimuth, 0.0, False))
            )
        part_resolution = max(resolution, 64) if bone == "foot" else resolution
        batch = backend.run(
            projections,
            resolution=part_resolution,
            input_order=[v.id for v in views],
            timeout=30,
            thread_count=1,
        )
        if batch.state != "complete":
            raise RuntimeError(f"Native reconstruction {batch.state}: {batch.error}")
        full = next(e for e in batch.experiments if e.experiment_id == "full")
        if not full.volume.occupied_count:
            raise ValueError("Leg views produced an empty hull")
        result = engine.execute(
            "geometry.mesh",
            dict(
                volume=full.volume.to_dict(),
                voxel_size=1 / part_resolution,
                center_xy=False,
                mesh_mode="surface-nets",
                max_seconds=30,
            ),
        )
        mesh = result["mesh"]
        flat = mesh["vertices"]
        vertices = [flat[i : i + 3] for i in range(0, len(flat), 3)]
        faces = [
            mesh["indices"][a : a + s]
            for a, s in zip(mesh["polygon_starts"], mesh["polygon_sizes"])
        ]
        vertices, movement = soften(vertices, faces)
        if movement > 1.5 / part_resolution:
            raise ValueError("Leg smoothing exceeded voxel budget")
        side = max((end - start) / 0.88, 600.0 if start < 0 else 450.0)
        center = (start + end) / 2
        vertices = [
            [(x - 0.5) * side, (y - 0.5) * side, center + (z - 0.5) * side]
            for x, y, z in vertices
        ]
        uv = []
        selections = {v.id: 0 for v in views}
        for face in faces:
            a, b, c = (vertices[j] for j in face[:3])
            u = [b[k] - a[k] for k in range(3)]
            v = [c[k] - a[k] for k in range(3)]
            n = (
                u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0],
            )
            # Generated oblique details are not photometrically coherent with the
            # front drawing. Keep its silhouette for hull carving, but use the
            # three principal source views for color and favor the face artwork.
            magnitude = sum(v * v for v in n) ** 0.5
            best = max(
                range(3),
                key=lambda i: sum(a * b for a, b in zip(n, views[i].axes[2]))
                + (0.25 * magnitude if i in (0, 2) else 0.0),
            )
            view = views[best]
            selections[view.id] += 1
            coords = [view.project(vertices[j]) for j in face]
            uv.append([((best * 640 + u + 320) / 2560, z / 1024) for u, z in coords])
        parts.append(
            dict(
                bone=bone,
                source_interval=[start, end],
                vertices=vertices,
                faces=faces,
                uvs=uv,
            )
        )
        save(output / f"volume-{index}.json", full.volume.to_dict())
        evidence.append(
            dict(
                bone=bone,
                resolution=part_resolution,
                mask_sha256=hashes,
                volume_sha256=full.volume.sha256,
                occupied_voxels=full.volume.occupied_count,
                native_library_sha256=batch.library_sha256,
                backend_state=batch.state,
                action="geometry.mesh",
                provenance=result["provenance"],
                verification_status=result["verification_status"],
                mesh_sha256=hashlib.sha256(
                    json.dumps(mesh, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
                smoothing_max_movement=movement,
                texture_camera_faces=selections,
            )
        )
        print(
            "LEG IMAGE HULL",
            bone,
            len(vertices),
            "vertices",
            len(faces),
            "faces",
            flush=True,
        )
    save(
        output / "mesh.json",
        dict(version=1, parts=parts, source_anchors_z_px=[887.,566.,172.,0.], source_centerline=centerline),
    )
    save(
        output / "generation.json",
        dict(
            schema_version=1,
            method="ImageGen-forge-alpha-native-leg-hull-surface-nets-v1",
            verification_status="unknown",
            camera_calibration="unverified nominal ImageGen views",
            photometry="unknown; generated RGB contains shading",
            texture_camera_policy="principal views; oblique silhouette only; front/back artwork preferred",
            inputs={sheet.name:digest(sheet),"oblique-v1.png":digest(sheet.parent/"oblique-v1.png")},
            views=[
                dict(
                    id=v.id,
                    nominal_azimuth=v.azimuth,
                    nominal_elevation=0.0,
                    camera_verified=False,
                    axis_x=v.center_x,
                    sole_y=v.bottom,
                    uniform_scale=v.scale,
                )
                for v in views
            ],
            parts=evidence,
            atlas=dict(
                file="projection-atlas.png",
                sha256=digest(output / "projection-atlas.png"),
                width=2560,
                height=1024,
                pixel_sha256_rgba8=hashlib.sha256(
                    atlas.convert("RGBA").tobytes()
                ).hexdigest(),
            ),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sheet", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--native-library", type=Path, required=True)
    p.add_argument("--python", type=Path, default=Path(sys.executable))
    p.add_argument("--resolution", type=int, default=48)
    a = p.parse_args()
    reconstruct(
        a.sheet.resolve(),
        a.output.resolve(),
        a.native_library.resolve(),
        a.python.resolve(),
        a.resolution,
    )
