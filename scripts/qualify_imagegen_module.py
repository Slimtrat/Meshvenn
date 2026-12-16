"""Rebuild frozen ImageGen views through the real engine and qualify actual host assets."""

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
from imagegen_delivery import verify
from build_stytch_imagegen_pack import build
from run_workshop_godot import run as run_godot


def run(blender, godot, native, output):
    output = output.resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh qualification directory")
    output.mkdir(parents=True)
    fixture = ROOT / "example/v2/modules/StytchImagegenHarvestV1"

    def command(name, args, negative=False):
        result = subprocess.run(
            list(map(str, args)),
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        (output / (name + ".log")).write_text(
            result.stdout + "\n" + result.stderr, encoding="utf-8"
        )
        if (result.returncode == 0) == negative:
            raise RuntimeError(
                f"{name} unexpected exit {result.returncode}; see qualification log"
            )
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

    reconstruction = output / "reconstruction"
    pack = output / "pack"
    command(
        "reconstruct",
        [
            sys.executable,
            TOOLS / "imagegen_views.py",
            "--inputs",
            fixture / "inputs",
            "--output",
            reconstruction,
            "--native-library",
            native,
        ],
    )
    host(
        "author",
        TOOLS / "imagegen_author.py",
        ["--reconstruction", reconstruction, "--output", pack],
    )
    host(
        "source-raw-reimport",
        TESTS / "blender_workshop_smoke.py",
        ["--pack", pack, "--compare-pack", fixture],
    )
    for name in ("inputs", "recipe.json", "prompts.json", "README.md"):
        src, dst = fixture / name, pack / name
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    shutil.copytree(reconstruction / "masks", pack / "reconstruction-masks")
    host(
        "attachment",
        TESTS / "blender_module_attachment.py",
        ["--pack", pack, "--output", output / "attachment"],
    )
    host(
        "attachment-negative",
        TESTS / "blender_module_attachment.py",
        [
            "--pack",
            pack,
            "--output",
            output / "attachment-negative",
            "--negative-control",
        ],
        True,
    )
    negative = json.loads(
        (output / "attachment-negative/style-validation.json").read_bytes()
    )
    if negative["passed"] or not negative["synthetic_control"]:
        raise RuntimeError("Detached control did not fail geometrically")
    host(
        "visibility",
        TESTS / "blender_gameplay_visibility.py",
        ["--pack", pack, "--output", output / "visibility"],
    )
    host(
        "visibility-negative",
        TESTS / "blender_gameplay_visibility.py",
        [
            "--pack",
            pack,
            "--output",
            output / "visibility-negative",
            "--negative-control",
        ],
        True,
    )
    negative = json.loads((output / "visibility-negative/visibility.json").read_bytes())
    if negative["passed"] or not negative["synthetic_hidden_control"]:
        raise RuntimeError("Hidden control did not fail visibly")
    host("render", TOOLS / "imagegen_render.py", ["--pack", pack, "--size", "700"])
    shutil.copy2(fixture / "previews/index.html", pack / "previews/index.html")
    run_godot(godot, pack, output / "godot")
    # New identities and exact receipts, never re-use the fixture's old proof hashes.
    provenance = json.loads((fixture / "provenance.json").read_bytes())
    manifest = verify(pack)
    provenance["editable_source"] = manifest["editable_source"]
    provenance["assets"] = {
        m["id"]: {k: m[k]["sha256"] for k in ("skinned", "runtime_scene")}
        for m in manifest["modules"]
    }
    (pack / "provenance.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
    )
    archive = build(pack, output / "stytch-imagegen-harvest-v1.zip")
    portable = output / "portable"
    with zipfile.ZipFile(archive) as z:
        z.extractall(portable)
    host(
        "portable-reexport",
        portable / "authoring/imagegen_author.py",
        ["--from-blend", portable / "source.blend", "--output", output / "reexport"],
    )
    host(
        "portable-compare",
        TESTS / "blender_workshop_smoke.py",
        ["--pack", output / "reexport", "--compare-pack", pack],
    )
    print(
        "IMAGEGEN MODULE QUALIFICATION PASS: real native reconstruction, host deformation, texture, state, negatives and portable source",
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender", type=Path, required=True)
    p.add_argument("--godot", type=Path, required=True)
    p.add_argument("--native-library", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run(a.blender.resolve(), a.godot.resolve(), a.native_library.resolve(), a.output)
