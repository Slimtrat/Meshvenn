"""Deliver whole-limb replacements, optionally with separate equipment and props."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
sys.path.insert(0, str(TOOLS))
from body_delivery import verify
from body_metadata import finalize
from gameplay_delivery import checked_file
from build_stytch_gameplay_pack import build as build_equipment
from build_stytch_chamber_pack import build as build_chamber


def archive(output, files):
    output = Path(output)
    if output.exists():
        raise FileExistsError("Choose a fresh ZIP output")
    output.parent.mkdir(parents=True, exist_ok=True)
    staged = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=output.parent, suffix=".zip", delete=False
        ) as f:
            staged = Path(f.name)
        with zipfile.ZipFile(staged, "w") as z:
            for name, data in sorted(files.items()):
                i = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                i.compress_type = zipfile.ZIP_DEFLATED
                i.create_system = 3
                i.external_attr = 0o100644 << 16
                z.writestr(i, data)
        os.link(staged, output)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    return output


def build(pack, output, *, with_starter=False, revision=None):
    pack, output = Path(pack), Path(output)
    if output.exists():
        raise FileExistsError("Choose a fresh ZIP output")
    if revision is not None or not (pack / "provenance.json").is_file():
        revision = (
            revision
            or subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip()
        )
        current = finalize(pack, revision)
    else:
        current = verify(pack)
    body3 = current["pack_id"] == "stytch-body-v3"
    provenance = json.loads((pack / "provenance.json").read_bytes())
    expected = {
        m["id"]: {k: m[k]["sha256"] for k in ("skinned", "runtime_scene")}
        for m in current["modules"]
    }
    if (
        provenance["assets"] != expected
        or provenance["editable_source"] != current["editable_source"]
    ):
        raise ValueError("Stale body provenance")
    files = {}
    for m in current["modules"]:
        for k in ("skinned", "runtime_scene"):
            files[m[k]["file"]] = checked_file(pack, m[k])
    for name in (
        "source.blend",
        "pack.json",
        "validation.json",
        "godot-validation.json",
        "visibility.json",
        "provenance.json",
        "consumer-intake.json",
        "preview-files.json",
    ):
        files[name] = (pack / name).read_bytes()
    if body3:
        for name in ("engine-generation.json", "style-validation.json"):
            files[name] = (pack / name).read_bytes()
    media = json.loads(files["preview-files.json"])["files"]
    expected_media = {
        "previews/" + name + ".png"
        for name in (
            "native",
            "equipment",
            "replacements",
            "accessories",
            "accessories-back",
            "complete",
            "articulated",
        )
    }
    expected_media.update(
        "previews/" + m["id"] + suffix + ".png"
        for m in current["modules"]
        for suffix in ("", "-detail")
    )
    expected_media.add("previews/index.html")
    if body3:
        expected_media.update(
            "previews/" + v + ".png" for v in ("front", "side", "back")
        )
        generation = json.loads(files["engine-generation.json"])
        expected_media.update(
            "drawings/" + c["label"].replace("/", "--") + ".svg"
            for c in generation["calls"]
        )
    if set(media) != expected_media:
        raise ValueError("Incomplete whole-limb review")
    for name, sha in media.items():
        files[name] = checked_file(pack, dict(file=name, sha256=sha))
    files["README.md"] = (
        ROOT
        / (
            "example/v2/modules/StytchBodyV3/README.md"
            if body3
            else "example/v2/modules/StytchBodyV1/README.md"
        )
    ).read_bytes()
    files["LICENSE"] = (ROOT / "LICENSE").read_bytes()
    for name in (
        "godot_module_adapter.gd",
        "godot_body_assembly.gd",
        "compile_runtime.gd",
    ):
        files[name] = (TOOLS / name).read_bytes()
    for p in TOOLS.glob("*.py"):
        files["Source/" + p.name] = p.read_bytes()
    if not with_starter:
        return archive(output, files)
    if body3:
        combined = {
            "README.md": b"Stytch modular starter V3\n\nDummy/: exact latest 47BC public character, original source and provenance unchanged.\nBodyModules/: four stylized whole-limb replacements generated through MeshVenn native geometry.mesh.\nChamber/: existing door and loot chest.\nThe old 58BB equipment pack is a separate legacy reference and is not included as compatible with this dummy. Consumer gameplay, physical contacts, artistic acceptance and rights admission remain separate.\n"
        }
        for name, data in files.items():
            combined["BodyModules/" + name] = data
        target = ROOT / "example/v2/modular/StytchDummyClothJoints"
        if (
            hashlib.sha256((target / "character.glb").read_bytes()).hexdigest()
            != current["target"]["character_sha256"]
            or hashlib.sha256((target / "source.blend").read_bytes()).hexdigest()
            != current["target"]["source_sha256"]
        ):
            raise ValueError("Latest starter dummy bytes changed")
        for name in (
            "character.glb",
            "source.blend",
            "authoring.json",
            "manifest.json",
            "provenance.json",
        ):
            combined["Dummy/" + name] = (target / name).read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            path = build_chamber(
                ROOT / "example/v2/props/StytchChamberV1", Path(temp) / "chamber.zip"
            )
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    combined["Chamber/" + name] = z.read(name)
        return archive(output, combined)
    combined = {
        "README.md": b"Stytch modular starter V2\n\nBodyModules/: four whole native-chain replacements, hide original region on install.\nEquipment/: eight separate utility accessories, never replacements.\nChamber/: existing door and loot chest.\nUse each independent manifest; do not activate conflicting geometry by inference. Consumer gameplay, physical contacts and rights admission remain separate.\n"
    }
    for name, data in files.items():
        combined["BodyModules/" + name] = data
    with tempfile.TemporaryDirectory() as temp:
        for prefix, path in (
            (
                "Equipment",
                build_equipment(
                    ROOT / "example/v2/modules/StytchGameplayV1",
                    Path(temp) / "equipment.zip",
                ),
            ),
            (
                "Chamber",
                build_chamber(
                    ROOT / "example/v2/props/StytchChamberV1",
                    Path(temp) / "chamber.zip",
                ),
            ),
        ):
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    combined[prefix + "/" + name] = z.read(name)
    return archive(output, combined)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--pack", type=Path, default=ROOT / "example/v2/modules/StytchBodyV3"
    )
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--with-starter", action="store_true")
    p.add_argument("--revision")
    a = p.parse_args()
    print(build(a.pack, a.output, with_starter=a.with_starter, revision=a.revision))
