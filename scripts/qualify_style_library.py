"""Reassemble frozen image-derived GLBs, qualify ten modules and re-export the saved library."""

import argparse
from copy import deepcopy
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
TESTS = ROOT / "extensions/meshvenn_sketch/tests"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
from character_set_textures import finalize as texture_identities
from run_style_library_godot import run as native_check
from style_library_delivery import verify, glb_document, image_payload
from build_stytch_style_library import build
from generate_dummy_variant import generate
from test_torso_appearance import run_native_smoke, run_template_guard_smoke


def preserve_emission(pack):
    """Keep the source-authored Céleste emission record and check real GLB pixels."""
    source = ROOT / "example/v2/modules/StytchCelestialHeadV1"
    original = json.loads((source / "pack.json").read_bytes())["modules"][0][
        "appearance"
    ]["emission"]
    manifest = json.loads((pack / "pack.json").read_bytes())
    module = next(
        m for m in manifest["modules"] if m["id"] == "celestial-head-imagegen-v1"
    )
    doc, binary = glb_document((pack / module["skinned"]["file"]).read_bytes())
    matches = []
    for mat in doc["materials"]:
        if "emissiveTexture" not in mat:
            continue
        image = doc["images"][
            doc["textures"][mat["emissiveTexture"]["index"]]["source"]
        ]
        rgba = Image.open(BytesIO(image_payload(doc, binary, image))).convert("RGBA")
        matches.append(hashlib.sha256(rgba.tobytes()).hexdigest())
    if original["pixel_sha256_rgba8"] not in matches:
        raise ValueError("Céleste authored emission pixels changed in library GLB")
    path = pack / "textures/celestial-head-imagegen-v1-emission.png"
    shutil.copyfile(source / original["file"], path)
    record = deepcopy(original)
    record["file"] = path.relative_to(pack).as_posix()
    module["appearance"]["emission"] = record
    (pack / "pack.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def run(blender, godot, output, render_size=512):
    output = output.resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh style qualification directory")
    output.mkdir(parents=True)
    fixture = ROOT / "example/v2/modules/StytchPatchworkLibraryV1"

    def command(name, args, cwd=ROOT):
        result = subprocess.run(
            list(map(str, args)),
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        (output / (name + ".log")).write_text(
            result.stdout + "\n" + result.stderr, encoding="utf-8", newline="\n"
        )
        if result.returncode:
            raise RuntimeError(f"{name} failed; see qualification log")
        print(name + ": PASS", flush=True)

    def host(name, script, args, cwd=ROOT):
        command(
            name,
            [
                blender,
                "--background",
                "--threads",
                "4",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "--python",
                script,
                "--",
                *args,
            ],
            cwd,
        )

    pack = output / "pack"
    host("frozen-glb-reassembly", TOOLS / "style_library_author.py", ["--output", pack])
    texture_identities(pack)
    preserve_emission(pack)
    host(
        "source-raw-reimport-128",
        TESTS / "blender_workshop_smoke.py",
        ["--pack", pack, "--compare-pack", fixture],
    )
    manifest = json.loads((pack / "pack.json").read_bytes())
    heads = []
    for module in manifest["modules"]:
        if module["replaces_region"] != "head":
            continue
        path = output / ("head-" + module["id"])
        host(
            "partition-" + module["id"],
            TESTS / "blender_character_partition.py",
            ["--pack", pack, "--module-id", module["id"], "--output", path],
        )
        heads.append(json.loads((path / "character-partition.json").read_bytes()))
    (pack / "head-partitions.json").write_text(
        json.dumps(heads, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    host(
        "five-actual-presets",
        TOOLS / "style_library_render.py",
        ["--pack", pack, "--size", str(render_size)],
    )
    native_check(godot, pack, output / "godot")
    # One fresh cosmetic generation, with an explicit caller-owned example number.
    # This is not a ten-silhouette reconstruction or a persistent number allocator.
    torso = output / "torso-0042"
    generate(
        pack,
        ROOT / "example/v2/appearance/StytchTorsoV1/catalog.json",
        blender,
        torso,
        42,
        "stytch",
        0.5,
    )
    generated = json.loads((torso / "generation.json").read_bytes())
    if (
        not generated["source_preserved"]
        or not generated["torso_geometry_preserved"]
        or not generated["uv2_exported"]
    ):
        raise ValueError("Actual torso geometry/UV2 generation failed")
    run_native_smoke(godot, output / "torso-helper-native")
    run_template_guard_smoke(blender, output / "template-guard")
    project = output / "torso-uv2-native"
    project.mkdir()
    (project / "project.godot").write_text(
        'config_version=5\n[application]\nconfig/name="Actual generated UV2 qualification"\n',
        encoding="utf-8",
    )
    command(
        "actual-torso-native-uv2",
        [
            godot,
            "--headless",
            "--path",
            project,
            "--script",
            TESTS / "godot_torso_variant_uv2_smoke.gd",
            "--",
            torso / generated["character"]["file"],
            output / "torso-native-uv2.json",
        ],
    )
    uv2 = json.loads((output / "torso-native-uv2.json").read_bytes())
    if not uv2["passed"] or uv2["character_sha256"] != generated["character"]["sha256"]:
        raise ValueError("Wrong generated torso UV2 receipt")
    manifest = verify(pack)
    shutil.copy2(fixture / "README.md", pack / "README.md")
    if (fixture / "previews/index.html").is_file():
        shutil.copy2(fixture / "previews/index.html", pack / "previews/index.html")
    provenance = dict(
        schema_version=1,
        pack_id=manifest["pack_id"],
        editable_source=manifest["editable_source"],
        assembled_character=manifest["assembled_character"],
        assembly_reference=manifest["target"]["assembly_reference"],
        assets={
            m["id"]: {k: m[k]["sha256"] for k in ("skinned", "runtime_scene")}
            for m in manifest["modules"]
        },
        qualification_scope="Fresh frozen-GLB reassembly, ten modules/128 poses, two heads, five presets, native/PCK, one cosmetic torso generation and portable saved-mesh reexport; no claim of ten silhouette reconstructions",
        consumer_admission=False,
        consumer_default=False,
        visual_acceptance=False,
        physical_contact_qualified=False,
    )
    (pack / "provenance.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    archive = build(pack, output / "stytch-patchwork-library-v1.zip")
    # Truly outside the checkout: the source .blend and bundled authoring helpers
    # are the only production inputs available to this export process.
    with tempfile.TemporaryDirectory(prefix="meshvenn-style-portable-") as temporary:
        portable = Path(temporary) / "delivery"
        with zipfile.ZipFile(archive) as z:
            z.extractall(portable)
            hashes = json.loads(z.read("SHA256SUMS.json"))
            if set(z.namelist()) != set(hashes) | {"SHA256SUMS.json"}:
                raise ValueError("Incomplete archive hash manifest")
            for name, sha in hashes.items():
                if hashlib.sha256(z.read(name)).hexdigest() != sha:
                    raise ValueError("Archive byte mismatch: " + name)
        reexport = Path(temporary) / "reexport"
        host(
            "portable-actual-saved-meshes",
            portable / "authoring/style_library_author.py",
            ["--from-blend", portable / "source.blend", "--output", reexport],
            Path(temporary),
        )
        host(
            "portable-compare-128",
            TESTS / "blender_workshop_smoke.py",
            ["--pack", reexport, "--compare-pack", pack],
            Path(temporary),
        )
    (output / "qualification.json").write_text(
        json.dumps(
            dict(
                schema_version=1,
                passed=True,
                library_modules=10,
                pose_probes=128,
                head_partition_probes=42,
                presets=5,
                archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                scope=provenance["qualification_scope"],
                asset_verification="unknown",
                consumer_admission=False,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        "STYLE LIBRARY QUALIFICATION PASS: frozen GLB reassembly, 128 poses, 42 head probes, native/PCK, actual torso UV2 and portable saved meshes",
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender", type=Path, required=True)
    p.add_argument("--godot", type=Path, required=True)
    p.add_argument(
        "--native-library",
        type=Path,
        help="Accepted for shared CI CLI; frozen-GLB reassembly does not load it",
    )
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--render-size", type=int, default=512)
    a = p.parse_args()
    run(a.blender.resolve(), a.godot.resolve(), a.output, a.render_size)
