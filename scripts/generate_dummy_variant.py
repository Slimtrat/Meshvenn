"""New dummy cosmetic generation: reproducible torso choice, caller-owned serial, independent wear."""

import argparse
import hashlib
import io
import struct
import shutil
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
sys.path.insert(0, str(TOOLS))
from torso_appearance import prepare_appearance, render_serial_badge


def generate(pack, catalog, blender, output, generation_number, seed, damage_visual=0):
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh generation output")
    record = prepare_appearance(catalog, generation_number, seed, damage_visual)
    with tempfile.TemporaryDirectory(prefix="meshvenn-torso-instance-") as temporary:
        temp = Path(temporary)
        badge = render_serial_badge(generation_number, temp / "serial-badge.png")
        prepared = {
            **record,
            "badge": {k: v for k, v in badge.items() if k != "output_path"},
        }
        (temp / "prepared.json").write_text(
            json.dumps(prepared, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        result = subprocess.run(
            [
                str(blender),
                "--background",
                "--threads",
                "4",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "--python",
                str(TOOLS / "torso_apply.py"),
                "--",
                "--pack",
                str(Path(pack).resolve()),
                "--catalog-folder",
                str(Path(catalog).resolve().parent),
                "--prepared",
                str(temp / "prepared.json"),
                "--output",
                str(output),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        output.mkdir(parents=True, exist_ok=True)
        if result.returncode == 0:
            shutil.copy2(temp / "serial-badge.png", output / "serial-badge.png")
        (output / "generation.log").write_text(
            result.stdout + "\n" + result.stderr, encoding="utf-8"
        )
        if result.returncode or "DUMMY APPEARANCE GENERATION PASS" not in result.stdout:
            raise RuntimeError(
                "Appearance generation failed; see output/generation.log"
            )
    return output


def _torso_glb_data(path):
    """Independent raw GLB reader for actual exported color/UV evidence."""
    from PIL import Image

    raw = Path(path).read_bytes()
    if struct.unpack_from("<4sII", raw) != (b"glTF", 2, len(raw)):
        raise ValueError("Invalid derived GLB")
    size, kind = struct.unpack_from("<II", raw, 12)
    if kind != 0x4E4F534A:
        raise ValueError("Missing GLB document")
    doc = json.loads(raw[20 : 20 + size])
    offset = 20 + size
    length, kind = struct.unpack_from("<II", raw, offset)
    if kind != 0x004E4942:
        raise ValueError("Missing GLB binary")
    binary = raw[offset + 8 : offset + 8 + length]

    def values(index):
        accessor = doc["accessors"][index]
        view = doc["bufferViews"][accessor["bufferView"]]
        width = {"VEC2": 2, "SCALAR": 1}[accessor["type"]]
        fmt = "<" + {5126: "f", 5123: "H", 5125: "I"}[accessor["componentType"]] * width
        start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        stride = view.get("byteStride", struct.calcsize(fmt))
        return [
            struct.unpack_from(fmt, binary, start + i * stride)
            for i in range(accessor["count"])
        ]

    node = next(
        n for n in doc["nodes"] if n.get("name") == "Cloth_body_core" and "mesh" in n
    )
    primitives = doc["meshes"][node["mesh"]]["primitives"]
    parts = []
    images = []
    for primitive in primitives:
        attr = primitive["attributes"]
        uv0 = values(attr["TEXCOORD_0"])
        uv2 = values(attr["TEXCOORD_1"])
        indices = [v[0] for v in values(primitive["indices"])]
        parts.append(
            (uv0, uv2, [indices[i : i + 3] for i in range(0, len(indices), 3)])
        )
        material = doc["materials"][primitive["material"]]
        texture = doc["textures"][
            material["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        ]
        image = doc["images"][texture["source"]]
        view = doc["bufferViews"][image["bufferView"]]
        start = view.get("byteOffset", 0)
        images.append(
            Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert(
                "RGBA"
            )
        )
    if any(im.tobytes() != images[0].tobytes() for im in images[1:]):
        raise ValueError("Torso uses unexpected distinct baked maps")
    return images[0], parts


def verify_wear_comparison(clean_folder, half_folder, full_folder):
    """Prove significant actual exported wear and identical protected serial pixels."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

    folders = [Path(p) for p in (clean_folder, half_folder, full_folder)]
    reports = [json.loads((p / "generation.json").read_bytes()) for p in folders]
    first = reports[0]
    for index, report in enumerate(reports):
        if report["appearance"]["damage_visual"] != (0, 0.5, 1)[index]:
            raise ValueError("Expected clean/half/full cosmetic frames")
        if (
            report["badge"] != first["badge"]
            or report["torso_geometry_sha256"] != first["torso_geometry_sha256"]
            or report["source_template_sha256"] != first["source_template_sha256"]
        ):
            raise ValueError(
                "Wear comparison changed badge, geometry or source generation"
            )
        a = {k: v for k, v in report["appearance"].items() if k != "damage_visual"}
        b = {k: v for k, v in first["appearance"].items() if k != "damage_visual"}
        if a != b:
            raise ValueError("Wear comparison changed material, seed or generation")
    decoded = [_torso_glb_data(p / "character.glb") for p in folders]
    images = [item[0] for item in decoded]
    if any(im.size != images[0].size for im in images):
        raise ValueError("Baked torso image sizes differ")
    width, height = images[0].size
    body = Image.new("L", (width, height))
    stamp = Image.new("L", (width, height))
    body_draw = ImageDraw.Draw(body)
    stamp_draw = ImageDraw.Draw(stamp)

    def clipped(polygon, axis, bound, greater):
        result = []
        for previous, current in zip(polygon[-1:] + polygon[:-1], polygon):
            previous_in = (
                previous[axis] >= bound if greater else previous[axis] <= bound
            )
            current_in = current[axis] >= bound if greater else current[axis] <= bound
            if previous_in != current_in:
                t = (bound - previous[axis]) / (current[axis] - previous[axis])
                result.append(tuple(a + (b - a) * t for a, b in zip(previous, current)))
            if current_in:
                result.append(current)
        return result

    for uv0, uv2, triangles in decoded[0][1]:
        for triangle in triangles:
            body_draw.polygon(
                [(uv0[j][0] * width, uv0[j][1] * height) for j in triangle], fill=255
            )
            poly = [(*uv2[j], *uv0[j]) for j in triangle]
            for axis, bound, greater in (
                (0, 0.07, True),
                (0, 0.93, False),
                (1, 0.12, True),
                (1, 0.88, False),
            ):
                if poly:
                    poly = clipped(poly, axis, bound, greater)
            if len(poly) >= 3:
                stamp_draw.polygon(
                    [(v[2] * width, v[3] * height) for v in poly], fill=255
                )
    body = body.filter(ImageFilter.MinFilter(3))
    stamp = stamp.filter(ImageFilter.MinFilter(5))
    outside = ImageChops.subtract(body, stamp)
    if sum(stamp.tobytes()) // 255 < 64:
        raise ValueError("Insufficient actual UV0 support for serial proof")
    metrics = []
    for index in (1, 2):
        difference = ImageChops.difference(
            images[0].convert("RGB"), images[index].convert("RGB")
        )
        protected = Image.new("RGB", difference.size)
        protected.paste(difference, mask=stamp)
        maximum = max(maximum for minimum, maximum in protected.getextrema())
        mean = sum(ImageStat.Stat(difference, mask=outside).mean) / 3
        active = outside.tobytes()
        changed = difference.tobytes()
        denominator = sum(v > 0 for v in active)
        changed_fraction = (
            sum(
                v > 0 and max(changed[i * 3 : i * 3 + 3]) > 2
                for i, v in enumerate(active)
            )
            / denominator
        )
        if maximum != 0:
            raise ValueError(
                "Cosmetic wear changed protected serial pixels in actual GLB"
            )
        metrics.append(
            dict(
                damage_visual=(0.5, 1)[index - 1],
                mean_changed_rgb8=mean,
                changed_fraction_over_2_rgb8=changed_fraction,
                protected_serial_max_rgb8_error=maximum,
            )
        )
    if (
        metrics[1]["mean_changed_rgb8"] <= 2
        or metrics[1]["changed_fraction_over_2_rgb8"] <= 0.25
        or metrics[0]["mean_changed_rgb8"] >= metrics[1]["mean_changed_rgb8"]
    ):
        raise ValueError(
            "Cosmetic wear is not sufficiently visible or ordered in the actual GLB"
        )
    return dict(
        schema_version=1,
        passed=True,
        generation_number=first["appearance"]["generation_number"],
        seed=first["appearance"]["seed"],
        damage_transfer=first["appearance"]["damage_transfer"],
        protected_serial_pixels=sum(stamp.tobytes()) // 255,
        appearance_and_geometry_preserved=True,
        badge_sha256=first["badge"]["sha256"],
        frames=metrics,
        character_sha256=[r["character"]["sha256"] for r in reports],
        scope="Decoded actual GLB baked torso maps; serial interior protected via clipped UV2-to-UV0 mapping. Cosmetic image change only, no gameplay or GPU/consumer admission.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, required=True)
    p.add_argument(
        "--catalog",
        type=Path,
        default=ROOT / "example/v2/appearance/StytchTorsoV1/catalog.json",
    )
    p.add_argument("--blender", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--generation-number", type=int, required=True)
    p.add_argument("--seed", required=True)
    p.add_argument("--damage-visual", type=float, default=0)
    a = p.parse_args()
    print(
        generate(
            a.pack,
            a.catalog,
            a.blender.resolve(),
            a.output,
            a.generation_number,
            a.seed,
            a.damage_visual,
        )
    )
