"""Deterministic cosmetic torso appearance and explicit caller-owned serial badges.

This extension helper never changes body geometry, rig, weights, gameplay health
or any catalog input image. Generation numbers are required caller data.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

from PIL import Image, ImageDraw

CATALOG_CONTRACT = "meshvenn.sketch.torso-appearance"
INSTANCE_CONTRACT = "meshvenn.sketch.torso-appearance-instance"
GLYPHS = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "10000", "11110", "00001", "00001", "11110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    "#": ("01010", "01010", "11111", "01010", "11111", "01010", "01010"),
}


def serial_text(generation_number):
    if type(generation_number) is not int or generation_number <= 0:
        raise ValueError("An explicit positive integer generation_number is required")
    return f"#{generation_number:04d}"


def checked_damage(value):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not 0 <= value <= 1
    ):
        raise ValueError("damage_visual must be a finite cosmetic value in [0,1]")
    return float(value)


def _image_record(root, record):
    if type(record) is not dict or not isinstance(record.get("file"), str):
        raise ValueError("A catalog PNG record is required")
    name = record["file"]
    relative = Path(name)
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or "\\" in name
        or ":" in name
        or relative.suffix.lower() != ".png"
    ):
        raise ValueError("Catalog PNG paths must remain relative to the catalog")
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Catalog PNG escapes its directory")
    sha = record.get("sha256")
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha):
        raise ValueError("A canonical SHA256 is required for every catalog PNG")
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("Catalog PNG exceeds the 32MiB image budget")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("Catalog PNG fingerprint changed: " + name)
    with Image.open(path) as image:
        if (
            image.format != "PNG"
            or not 1 <= image.width <= 4096
            or not 1 <= image.height <= 4096
        ):
            raise ValueError("Catalog requires bounded PNG images")
        image.load()
        width, height = image.size
        pixel_sha = hashlib.sha256(image.convert("RGBA").tobytes()).hexdigest()
    return dict(
        file=relative.as_posix(),
        sha256=sha,
        width=width,
        height=height,
        pixel_sha256_rgba8=pixel_sha,
    )


def prepare_appearance(catalog_path, generation_number, seed, damage_visual=0):
    """Prepare immutable image choices; damage is an independent cosmetic scalar.

    SHA256 of catalog_id, typed seed and generation_number chooses the material.
    A finite catalog can repeat a material on adjacent generations; its choice
    and UV tiling are deterministic without a ledger or a global counter.
    """
    text = serial_text(generation_number)
    damage = checked_damage(damage_visual)
    if (
        type(seed) not in (int, str)
        or isinstance(seed, str)
        and (not seed or len(seed) > 1024)
    ):
        raise ValueError(
            "An explicit integer or nonempty bounded string seed is required"
        )
    path = Path(catalog_path).resolve()
    raw = path.read_bytes()
    if len(raw) > 1024 * 1024:
        raise ValueError("Appearance catalog exceeds its bounded data budget")
    catalog = json.loads(raw)
    if (
        type(catalog) is not dict
        or catalog.get("contract") != CATALOG_CONTRACT
        or catalog.get("version") != 1
    ):
        raise ValueError("Unsupported torso appearance catalog")
    catalog_id = catalog.get("catalog_id")
    if not isinstance(catalog_id, str) or not catalog_id or len(catalog_id) > 128:
        raise ValueError("A bounded catalog_id is required")
    textures = catalog.get("textures")
    if not isinstance(textures, list) or not 1 <= len(textures) <= 32:
        raise ValueError("A bounded nonempty material catalog is required")
    records = []
    seen = set()
    for item in textures:
        if type(item) is not dict:
            raise ValueError("Every texture catalog item must be an object")
        identity = item.get("id")
        if not isinstance(identity, str) or not identity or identity in seen:
            raise ValueError("Unique texture record IDs are required")
        seen.add(identity)
        image = _image_record(path.parent, item)
        roughness = item.get("roughness")
        if (
            type(roughness) not in (int, float)
            or not math.isfinite(roughness)
            or not 0 <= roughness <= 1
        ):
            raise ValueError("Catalog roughness must be a finite value in [0,1]")
        records.append((identity, image, float(roughness)))
    # Validate all PNGs, not just the selected material.
    wear = _image_record(path.parent, catalog.get("wear_mask"))
    selection = json.dumps(
        dict(catalog_id=catalog_id, seed=seed, generation_number=generation_number),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    digest = hashlib.sha256(selection).digest()
    choice = int.from_bytes(digest[:8], "big") % len(records)
    identity, albedo, roughness = records[choice]
    tile = 2.0 + (digest[8] % 9) * 0.25
    return dict(
        contract=INSTANCE_CONTRACT,
        version=1,
        catalog_id=catalog_id,
        catalog_sha256=hashlib.sha256(raw).hexdigest(),
        appearance_id=catalog_id + ":" + digest.hex()[:16],
        record_id=identity,
        selection_sha256=digest.hex(),
        seed=seed,
        generation_number=generation_number,
        serial_text=text,
        damage_visual=damage,
        damage_transfer="base-patina-plus-scaled-mask-v1",
        damage_transfer_coefficients=dict(
            base_patina=0.25,
            mask_scale=4.0,
            mask_weight=0.75,
            color_scale=0.45,
            tint_rgb=[0.17, 0.14, 0.12],
        ),
        albedo=albedo,
        wear_mask=wear,
        roughness=roughness,
        uv_tiling=[tile, tile],
        requires_body_uv2=True,
        cosmetic_only=True,
    )


def render_serial_badge(generation_number, output_png):
    """Rasterize the exact serial with a built-in 5x7 monospace face, never AI text.

    The opaque RGBA image grows horizontally for numbers above four digits;
    it does not truncate, abbreviate or reinterpret a model version.
    """
    text = serial_text(generation_number)
    scale = 8
    text_width = (len(text) * 6 - 1) * scale
    width = max(320, text_width + 64)
    height = 96
    if width > 32768:
        raise ValueError(
            "Serial badge exceeds the bounded raster width; number is never truncated"
        )
    output = Path(output_png)
    if output.suffix.lower() != ".png":
        raise ValueError("Serial badge output must be a PNG")
    if output.exists():
        raise FileExistsError("Choose a new immutable badge PNG output")
    image = Image.new("RGBA", (width, height), (243, 233, 209, 255))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (2, 2, width - 3, height - 3), radius=15, outline=(125, 130, 130, 255), width=2
    )
    for x in range(20, width - 20, 13):
        draw.line(
            (x, 10, min(x + 5, width - 20), 10), fill=(160, 158, 146, 255), width=1
        )
        draw.line(
            (x, height - 11, min(x + 5, width - 20), height - 11),
            fill=(160, 158, 146, 255),
            width=1,
        )
    left = (width - text_width) // 2
    top = (height - 7 * scale) // 2
    for index, char in enumerate(text):
        for y, row in enumerate(GLYPHS[char]):
            for x, value in enumerate(row):
                if value == "1":
                    px = left + (index * 6 + x) * scale
                    py = top + y * scale
                    draw.rectangle(
                        (px, py, px + scale - 1, py + scale - 1), fill=(23, 40, 61, 255)
                    )
    output.parent.mkdir(parents=True, exist_ok=True)
    staged = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=output.parent, suffix=".png", delete=False
        ) as file:
            staged = Path(file.name)
        image.save(staged, format="PNG")
        os.link(staged, output)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    return dict(
        file=output.name,
        output_path=str(output.resolve()),
        sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        width=width,
        height=height,
        pixel_sha256_rgba8=hashlib.sha256(image.tobytes()).hexdigest(),
        generation_number=generation_number,
        serial_text=text,
        typography="procedural-5x7-monospace",
        opaque=True,
    )
