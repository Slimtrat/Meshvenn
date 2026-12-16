"""Rebuild the complete style set from frozen ImageGen inputs and qualify real exports."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
TESTS = ROOT / "extensions/meshvenn_sketch/tests"
sys.path.insert(0, str(TOOLS))
from character_set_textures import finalize as texture_identities
from run_workshop_godot import run as native_check
from build_stytch_character_set import build
from character_set_delivery import verify


def run(blender, godot, library, output):
    output = output.resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh qualification directory")
    output.mkdir(parents=True)
    fixtures = ROOT / "example/v2/modules"
    fixture = fixtures / "StytchImagegenCharacterSetV1"

    def command(name, arguments, negative=False):
        result = subprocess.run(
            list(map(str, arguments)),
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )
        (output / (name + ".log")).write_text(
            result.stdout + "\n" + result.stderr, encoding="utf-8"
        )
        if (result.returncode == 0) == negative:
            raise RuntimeError(f"{name} failed; see qualification log")
        print(name + ": PASS", flush=True)

    def host(name, script, args, negative=False):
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
            negative,
        )

    arm_reconstruction = output / "arm-reconstruction"
    arm = output / "arm"
    command(
        "arm-hull",
        [
            sys.executable,
            TOOLS / "imagegen_views.py",
            "--inputs",
            fixtures / "StytchImagegenHarvestV1/inputs",
            "--output",
            arm_reconstruction,
            "--native-library",
            library,
        ],
    )
    host(
        "arm-author",
        TOOLS / "imagegen_author.py",
        ["--reconstruction", arm_reconstruction, "--output", arm],
    )
    head_reconstruction = output / "head-reconstruction"
    head = output / "head"
    command(
        "head-hull",
        [
            sys.executable,
            TOOLS / "head_views.py",
            "--inputs",
            fixtures / "StytchImagegenHeadV1/inputs",
            "--output",
            head_reconstruction,
            "--native-library",
            library,
        ],
    )
    host(
        "head-author",
        TOOLS / "head_author.py",
        ["--reconstruction", head_reconstruction, "--output", head],
    )
    for kind in ("boot", "hoof"):
        command(
            kind + "-hull",
            [
                sys.executable,
                TOOLS / "legs_views.py",
                "--sheet",
                fixtures / f"StytchImagegenLegsV1/inputs/{kind}-sheet-v1.png",
                "--output",
                output / (kind + "-reconstruction"),
                "--native-library",
                library,
            ],
        )
    legs = output / "legs"
    host(
        "legs-author",
        TOOLS / "legs_author.py",
        [
            "--boot",
            output / "boot-reconstruction",
            "--hoof",
            output / "hoof-reconstruction",
            "--output",
            legs,
        ],
    )
    pack = output / "pack"
    host(
        "assemble",
        TOOLS / "character_set_author.py",
        [
            "--input-pack",
            arm,
            "--input-pack",
            head,
            "--input-pack",
            legs,
            "--output",
            pack,
        ],
    )
    texture_identities(pack)
    host(
        "source-raw-reimport",
        TESTS / "blender_workshop_smoke.py",
        ["--pack", pack, "--compare-pack", fixture],
    )
    host(
        "partition",
        TESTS / "blender_character_partition.py",
        ["--pack", pack, "--output", output / "partition"],
    )
    shutil.copy2(
        output / "partition/character-partition.json", pack / "character-partition.json"
    )
    for negative in ("weights", "offset"):
        host(
            "partition-negative-" + negative,
            TESTS / "blender_character_partition.py",
            [
                "--pack",
                pack,
                "--output",
                output / ("partition-negative-" + negative),
                "--negative-" + negative,
            ],
            True,
        )
        proof = json.loads(
            (
                output / ("partition-negative-" + negative) / "character-partition.json"
            ).read_bytes()
        )
        if proof["passed"] or not proof["synthetic_negative_" + negative]:
            raise RuntimeError("Wrong collar control did not fail geometrically")
    host("render", TOOLS / "character_set_render.py", ["--pack", pack, "--size", "512"])
    native_check(godot, pack, output / "godot")
    for name in ("input-assets", "README.md"):
        src, dst = fixture / name, pack / name
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    shutil.copy2(fixture / "previews/index.html", pack / "previews/index.html")
    provenance = json.loads((fixture / "provenance.json").read_bytes())
    manifest = verify(pack)
    provenance.update(
        editable_source=manifest["editable_source"],
        assembled_character=manifest["assembled_character"],
        assembly_reference=manifest["target"]["assembly_reference"],
        assets={
            m["id"]: {k: m[k]["sha256"] for k in ("skinned", "runtime_scene")}
            for m in manifest["modules"]
        },
    )
    (pack / "provenance.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    archive = build(pack, output / "stytch-imagegen-character-set-v1.zip")
    portable = output / "portable"
    with zipfile.ZipFile(archive) as z:
        z.extractall(portable)
    host(
        "portable-reexport",
        portable / "authoring/character_set_author.py",
        ["--from-blend", portable / "source.blend", "--output", output / "reexport"],
    )
    host(
        "portable-compare",
        TESTS / "blender_workshop_smoke.py",
        ["--pack", output / "reexport", "--compare-pack", pack],
    )
    print(
        "CHARACTER SET QUALIFICATION PASS: real native reconstruction, exact collar, 52 exports poses, native/PCK and portable source"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender", type=Path, required=True)
    p.add_argument("--godot", type=Path, required=True)
    p.add_argument("--native-library", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run(a.blender.resolve(), a.godot.resolve(), a.native_library.resolve(), a.output)
