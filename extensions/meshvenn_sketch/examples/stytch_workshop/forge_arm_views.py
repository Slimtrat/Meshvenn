"""Image-derived authoring outside the engine; nominal cameras never certify a model.

CPython/Pillow front-end. Actual hull carving and meshing use MeshVenn native APIs.
"""

from dataclasses import dataclass
import argparse
import hashlib
import json
import math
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

ALPHA = 128
SCALE = 1536. / 1774.
SOURCE_ANCHORS = tuple(v*SCALE for v in (190.,690.,1280.,1630.))
SLABS = tuple((start*SCALE,end*SCALE,bone,"whole") for start,end,bone in (
    (100.,710.,"upper_arm.R"),(670.,1300.,"forearm.R"),(1260.,1670.,"hand.R")))
CENTERLINE = []


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


@dataclass
class View:
    id: str
    image: object
    axis_y: float
    scale: float
    center_x: float
    azimuth: float
    elevation: float
    flip_x: bool

    @property
    def axes(self):
        right, up, backward = native_projection_axes(self.azimuth, self.elevation)
        if self.flip_x:
            right = tuple(-v for v in right)
        return right, up, backward

    def mask(self, start, end, size=256, region="whole"):
        # Isotropic registration: do not stretch a short image strip into a cube.
        side = max((end - start) / 0.88, 400.0)
        cx = (start + end) / 2
        right, up, _ = self.axes
        horizontal, vertical = sum(map(abs, right)), sum(map(abs, up))
        alpha = self.image.getchannel("A")
        values = bytearray(size * size)
        for y in range(size):
            v = (y + 0.5) / size
            sy = int(self.axis_y - (v - 0.5) * side * vertical / self.scale)
            if not 0 <= sy < alpha.height:
                continue
            if region == "upper-finger" and sy >= self.axis_y:
                continue
            if region == "lower-finger" and sy <= self.axis_y:
                continue
            for x in range(size):
                sx_ref = cx + ((x + 0.5) / size - 0.5) * side * horizontal
                if not start <= sx_ref <= end:
                    continue
                sx = int(self.center_x + (sx_ref - 768.0) / self.scale)
                if 0 <= sx < alpha.width:
                    values[y * size + x] = int(alpha.getpixel((sx, sy)) >= ALPHA)
        return BinaryMask(size, size, bytes(values))

    def project(self, point):
        # point is global source-pixel space, x absolute, y/z relative to arm axis.
        q = (point[0] - 768.0, point[1], point[2])
        right, up, _ = self.axes
        return (
            768.0 + sum(a * b for a, b in zip(q, right)),
            256.0 - sum(a * b for a, b in zip(q, up)),
        )


def registered_views(folder):
    global CENTERLINE
    recipe=json.loads((folder.parent/"recipe.json").read_bytes())
    if recipe.get("camera_verified") is not False:raise ValueError("Generated view cameras are not verified")
    for name in ("concept-sheet-v1.png","oblique-v1.png"):
        if digest(folder/name)!=recipe["inputs"][name]:raise ValueError("Forge image source changed")
    sheet=Image.open(folder/"concept-sheet-v1.png").convert("RGBA")
    if sheet.size!=(1774,887):raise ValueError("Frozen Forge sheet dimensions changed")
    def axis(image,x):
        alpha=image.getchannel("A");centers=[]
        for col in range(max(0,int(x)-5),min(image.width,int(x)+6)):
            rows=[y for y in range(image.height) if alpha.getpixel((col,y))>=ALPHA]
            if rows:centers.append((min(rows)+max(rows))/2)
        if not centers:raise ValueError("Empty source pivot station")
        return statistics.median(centers)
    views=[]
    for id,box,az,el,flip in (
        ("front",(0,0,1774,318),0.,0.,False),
        ("top",(0,318,1774,578),0.,-90.,False),
        ("back",(0,578,1774,887),180.,0.,True)):
        image=sheet.crop(box)
        views.append(View(id,image,axis(image,690.),SCALE,887.,az,el,flip))
    image=Image.open(folder/"oblique-v1.png").convert("RGBA")
    bounds=image.getchannel("A").point(lambda x:255 if x>=ALPHA else 0).getbbox()
    front_bounds=views[0].image.getchannel("A").point(lambda x:255 if x>=ALPHA else 0).getbbox()
    scale=(front_bounds[2]-front_bounds[0])*SCALE/(bounds[2]-bounds[0])
    canonical_center=(front_bounds[0]+front_bounds[2])/2*SCALE
    cx=(bounds[0]+bounds[2])/2+(768.-canonical_center)/scale
    elbow=cx+(SOURCE_ANCHORS[1]-768.)/scale
    views.append(View("front-top-45",image,axis(image,elbow),scale,cx,0.,-45.,False))
    CENTERLINE=[[x*SCALE,(views[1].axis_y-axis(views[1].image,x))*SCALE,
                 (views[0].axis_y-axis(views[0].image,x))*SCALE] for x in (190.,690.,1280.,1630.)]
    return views


def soften(vertices, faces, iterations=4):
    neighbors = [set() for _ in vertices]
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1]):
            neighbors[a].add(b)
            neighbors[b].add(a)
    original = vertices
    for factor in (0.4, -0.42) * iterations:
        updated = []
        for i, v in enumerate(vertices):
            ns = neighbors[i]
            if not ns:
                raise ValueError("Isolated native vertex")
            updated.append(
                [
                    v[k] + factor * (sum(vertices[j][k] for j in ns) / len(ns) - v[k])
                    for k in range(3)
                ]
            )
        vertices = updated
    movement = max(math.dist(a, b) for a, b in zip(original, vertices))
    return vertices, movement


def reconstruct(inputs, output, library, python, resolution=48):
    if output.exists():
        raise FileExistsError("Choose a fresh reconstruction output")
    if not 24 <= resolution <= 64:
        raise ValueError("Authoring resolution must be 24..64")
    views = registered_views(inputs)
    output.mkdir(parents=True)
    (output / "masks").mkdir()
    atlas = Image.new("RGBA", (3072, 1024), (190, 155, 100, 255))
    for i, view in enumerate(views):
        cell = view.image.transform(
            (1536, 512),
            Image.Transform.AFFINE,
            (
                1 / view.scale,
                0,
                view.center_x - 768 / view.scale,
                0,
                1 / view.scale,
                view.axis_y - 256 / view.scale,
            ),
            Image.Resampling.BICUBIC,
        )
        # RGB under alpha is preserved from the original generation, never keyed.
        atlas.paste(cell.convert("RGB"), (i % 2 * 1536, i // 2 * 512))
    atlas.convert("RGB").save(output / "projection-atlas.png")
    backend = NativeGeometryBackend(library_path=library, python_executable=python)
    engine = MeshvennEngine(native_library=library, python_executable=python)
    parts = []
    evidence = []
    for part_index, (start, end, bone, region) in enumerate(SLABS):
        projections = []
        hashes = {}
        for view in views:
            mask = view.mask(start, end, region=region)
            if mask.occupied_count < 256:
                raise ValueError("Insufficient visible silhouette")
            path = output / "masks" / f"{part_index}-{view.id}.png"
            ImageOps.flip(
                Image.frombytes(
                    "L", (mask.width, mask.height), bytes(v * 255 for v in mask.values)
                )
            ).save(path)
            hashes[view.id] = digest(path)
            projections.append(
                (
                    view.id,
                    NativeProjection(mask, view.azimuth, view.elevation, view.flip_x),
                )
            )
        batch = backend.run(
            projections,
            resolution=resolution,
            input_order=[v.id for v in views],
            timeout=30,
            thread_count=1,
        )
        if batch.state != "complete":
            raise RuntimeError(f"Native reconstruction {batch.state}: {batch.error}")
        full = next(e for e in batch.experiments if e.experiment_id == "full")
        if not full.volume.occupied_count:
            raise ValueError("Image views produce an empty hull")
        save(output / f"volume-{part_index}.json", full.volume.to_dict())
        result = engine.execute(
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
            mesh["indices"][a : a + s]
            for a, s in zip(mesh["polygon_starts"], mesh["polygon_sizes"])
        ]
        vertices, movement = soften(vertices, faces)
        if movement > 1.5 / resolution:
            raise ValueError("Smoothing exceeded voxel budget")
        side = max((end - start) / 0.88, 400.0)
        cx = (start + end) / 2
        vertices = [
            [cx + (x - 0.5) * side, (y - 0.5) * side, (z - 0.5) * side]
            for x, y, z in vertices
        ]
        uv = []
        selections = {v.id: 0 for v in views}
        for face in faces:
            a, b, c = (vertices[j] for j in face[:3])
            u = [b[k] - a[k] for k in range(3)]
            v = [c[k] - a[k] for k in range(3)]
            normal = (
                u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0],
            )
            # Surface nets winding is outward; choose actual source camera by facing.
            best = max(
                range(len(views)),
                key=lambda i: sum(a * b for a, b in zip(normal, views[i].axes[2])),
            )
            view = views[best]
            selections[view.id] += 1
            coords = [view.project(vertices[j]) for j in face]
            uv.append(
                [
                    ((best % 2 * 1536 + x) / 3072, 1 - (best // 2 * 512 + y) / 1024)
                    for x, y in coords
                ]
            )
        parts.append(
            dict(
                bone=bone,
                source_region=region,
                source_interval=[start, end],
                vertices=vertices,
                faces=faces,
                uvs=uv,
            )
        )
        evidence.append(
            dict(
                bone=bone,
                source_region=region,
                resolution=resolution,
                mask_sha256=hashes,
                volume_sha256=full.volume.sha256,
                occupied_voxels=full.volume.occupied_count,
                native_library_sha256=batch.library_sha256,
                backend_state=batch.state,
                experiments=[
                    dict(
                        id=e.experiment_id,
                        views=list(e.included_view_ids),
                        volume_sha256=e.volume.sha256,
                        occupied=e.volume.occupied_count,
                    )
                    for e in batch.experiments
                ],
                action="geometry.mesh",
                mesh_sha256=hashlib.sha256(
                    json.dumps(mesh, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
                provenance=result["provenance"],
                verification_status=result["verification_status"],
                smoothing_max_movement=movement,
                texture_camera_faces=selections,
            )
        )
        print(
            "IMAGE HULL",
            bone,
            len(vertices),
            "vertices",
            len(faces),
            "faces",
            flush=True,
        )
    save(
        output / "mesh.json",
        dict(version=1, parts=parts, source_anchors=SOURCE_ANCHORS, source_centerline=CENTERLINE),
    )
    save(
        output / "generation.json",
        dict(
            schema_version=1,
            method="ImageGen-forge-alpha-to-native-hull-to-surface-nets-v1",
            verification_status="unknown",
            camera_calibration="unverified nominal views; ImageGen is not a calibrated multi-view renderer",
            photometry="unknown; generated RGB contains shading",
            inputs={p.name: digest(p) for p in sorted(inputs.glob("*.png"))},
            views=[
                dict(
                    id=v.id,
                    nominal_azimuth=v.azimuth,
                    nominal_elevation=v.elevation,
                    flip_x=v.flip_x,
                    axis_y=v.axis_y,
                    uniform_scale=v.scale,
                    center_x=v.center_x,
                    camera_verified=False,
                )
                for v in views
            ],
            parts=evidence,
            atlas=dict(
                file="projection-atlas.png",
                sha256=digest(output / "projection-atlas.png"),
                width=3072,
                height=1024,
                pixel_sha256_rgba8=hashlib.sha256(
                    atlas.convert("RGBA").tobytes()
                ).hexdigest(),
            ),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--native-library", type=Path, required=True)
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument("--resolution", type=int, default=48)
    args = parser.parse_args()
    reconstruct(
        args.inputs.resolve(),
        args.output.resolve(),
        args.native_library.resolve(),
        args.python.resolve(),
        args.resolution,
    )
