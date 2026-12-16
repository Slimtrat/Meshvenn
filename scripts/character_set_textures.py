"""Bind every exported surface to exact embedded color pixels before native compilation."""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import struct
from PIL import Image


def finalize(folder):
    pack = json.loads((folder / "pack.json").read_bytes())
    (folder / "textures").mkdir(exist_ok=True)
    for module in pack["modules"]:
        raw = (folder / module["skinned"]["file"]).read_bytes()
        size, kind = struct.unpack_from("<II", raw, 12)
        doc = json.loads(raw[20 : 20 + size])
        offset = 20 + size
        length, kind = struct.unpack_from("<II", raw, offset)
        binary = raw[offset + 8 : offset + 8 + length]
        if len(doc["meshes"]) != 1:
            raise ValueError("Exactly one exported module mesh required")
        rows = []
        for surface, primitive in enumerate(doc["meshes"][0]["primitives"]):
            mat = doc["materials"][primitive["material"]]
            texture = mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            image = doc["images"][doc["textures"][texture]["source"]]
            if "bufferView" not in image:
                raise ValueError("Color must be embedded in the module GLB")
            view = doc["bufferViews"][image["bufferView"]]
            start = view.get("byteOffset", 0)
            pixels = Image.open(
                BytesIO(binary[start : start + view["byteLength"]])
            ).convert("RGBA")
            path = folder / "textures" / f"{module['id']}-{surface}.png"
            pixels.save(path)
            rows.append(
                dict(
                    surface=surface,
                    texture=dict(
                        file=path.relative_to(folder).as_posix(),
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                        width=pixels.width,
                        height=pixels.height,
                        pixel_sha256_rgba8=hashlib.sha256(pixels.tobytes()).hexdigest(),
                    ),
                )
            )
        module["appearance"] = dict(
            surface_albedo=rows,
            photometry="unknown; generated RGB contains shading, native collar material retained",
        )
    (folder / "pack.json").write_text(
        json.dumps(pack, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        "SET TEXTURE IDENTITIES PASS:",
        sum(len(m["appearance"]["surface_albedo"]) for m in pack["modules"]),
        "surfaces",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, required=True)
    finalize(p.parse_args().pack.resolve())
