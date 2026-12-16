"""Exercise the complete style library in native Godot and a real source-free PCK."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

from prepare_workshop_godot import prepare

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / "extensions/meshvenn_sketch/tests/godot_style_library_smoke.gd"
BAD = re.compile(
    r"(?im)(?:^|\n)(?:ERROR:|SCRIPT ERROR:|WARNING:)|Broken external resource|invalid UID|Can.t load dependency"
)


def write_json(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def run(godot, pack, output):
    godot, pack, output = godot.resolve(), pack.resolve(), output.resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh native library qualification directory")
    if godot.name.endswith("_console.exe"):
        direct = godot.with_name(godot.name.replace("_console.exe", ".exe"))
        if direct.is_file():
            godot = direct
    original = json.loads((pack / "pack.json").read_bytes())
    if (
        original["pack_id"] != "stytch-patchwork-library-v1"
        or len(original["modules"]) != 10
    ):
        raise ValueError("Exactly ten style-library module assets are required")
    project = prepare(pack, output / "project")
    shutil.copy2(TEST, project / "check.gd")

    def stage(name, arguments, marker=None, cwd=project, timeout=180, expected_exit=0):
        try:
            result = subprocess.run(
                [str(godot), "--headless", *map(str, arguments)],
                cwd=cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"{name} exceeded {timeout}s") from exc
        log = result.stdout + "\n" + result.stderr
        (output / (name + ".log")).write_text(log, encoding="utf-8", newline="\n")
        clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", log)
        if (
            result.returncode != expected_exit
            or BAD.search(clean)
            or (marker and marker not in clean)
        ):
            raise RuntimeError(
                f"{name} failed; see {output / (name + '.log')}\n{log[-2500:]}"
            )
        print(name + ": PASS", flush=True)
        return clean

    stage("import", ["--path", project, "--editor", "--import"])
    changed = False
    for sidecar in project.rglob("*.png.import"):
        text = sidecar.read_text(encoding="utf-8")
        new = text.replace(
            "process/fix_alpha_border=true", "process/fix_alpha_border=false"
        )
        new = new.replace("process/premult_alpha=true", "process/premult_alpha=false")
        if new != text:
            sidecar.write_text(new, encoding="utf-8", newline="\n")
            changed = True
    if changed:
        stage("strict_color_import", ["--path", project, "--editor", "--import"])
    stage(
        "compile",
        ["--path", project, "--script", "compile_runtime.gd"],
        "WORKSHOP COMPILE PASS",
    )
    compiled = json.loads((project / "pack.json").read_bytes())
    records = {m["id"]: m["runtime_scene"] for m in compiled["modules"]}
    if len(records) != 10 or set(records) != {m["id"] for m in original["modules"]}:
        raise ValueError("Compiled catalogue changed module identities")
    for module in original["modules"]:
        module["runtime_scene"] = records[module["id"]]
    write_json(project / "pack.json", original)
    reference_sha = hashlib.sha256((project / "reference.glb").read_bytes()).hexdigest()
    if reference_sha != original["target"]["assembly_reference"]["sha256"]:
        raise ValueError(
            "Prepared preview reference does not match the declared exact bytes"
        )
    native_path = output / "native-report.json"
    stage(
        "native",
        ["--path", project, "--script", "check.gd", "--", "--report", native_path],
        "STYLE LIBRARY NATIVE PASS",
    )
    stage(
        "cache",
        ["--path", project, "--script", "cache_check.gd"],
        "WORKSHOP CACHE PASS: 9 ",
    )
    first = original["modules"][0]
    source = project / first["skinned"]["file"]
    raw, manifest_bytes = source.read_bytes(), (project / "pack.json").read_bytes()
    modified = bytearray(raw)
    key = modified.index(b'"generator"')
    value = modified.index(b'"', modified.index(b":", key) + 1) + 1
    modified[value] = ord("X") if modified[value] != ord("X") else ord("Y")
    try:
        source.write_bytes(modified)
        probe = json.loads(manifest_bytes)
        probe["modules"][0]["skinned"]["sha256"] = hashlib.sha256(modified).hexdigest()
        write_json(project / "pack.json", probe)
        stage(
            "stale_import",
            ["--path", project, "--script", "compile_runtime.gd"],
            "WORKSHOP COMPILE FAIL: imported scene is stale",
            expected_exit=1,
        )
    finally:
        source.write_bytes(raw)
        (project / "pack.json").write_bytes(manifest_bytes)
    sidecar = source.with_suffix(source.suffix + ".import").read_text(encoding="utf-8")
    imported_name = re.search(r'(?m)^path="(res://[^"]+)"', sidecar).group(1)
    imported = project / imported_name.removeprefix("res://")
    imported_bytes = imported.read_bytes()
    modified = bytearray(imported_bytes)
    modified[-1] ^= 1
    try:
        imported.write_bytes(modified)
        stage(
            "tampered_import",
            ["--path", project, "--script", "compile_runtime.gd"],
            "WORKSHOP COMPILE FAIL: imported scene is stale",
            expected_exit=1,
        )
    finally:
        imported.write_bytes(imported_bytes)
    pck = output / "style-library-runtime.pck"
    stage(
        "export",
        ["--path", project, "--export-pack", "Module acceptance", pck],
        timeout=240,
    )
    isolated = output / "runtime-only"
    isolated.mkdir()
    runtime_path = output / "runtime-report.json"
    stage(
        "runtime",
        [
            "--main-pack",
            pck,
            "--script",
            "res://check.gd",
            "--",
            "--runtime",
            "--report",
            runtime_path,
        ],
        "STYLE LIBRARY SOURCE-FREE PCK PASS",
        cwd=isolated,
    )
    previous_native, previous_runtime = (
        native_path.read_bytes(),
        runtime_path.read_bytes(),
    )
    for flag, message in (
        ("--negative-cache", "Compiled module fingerprint changed"),
        ("--negative-texture", "Module texture pixels changed"),
        ("--negative-region", "Unique original native region mesh required"),
    ):
        result = stage(
            flag.removeprefix("--"),
            [
                "--main-pack",
                pck,
                "--script",
                "res://check.gd",
                "--",
                "--runtime",
                "--report",
                runtime_path,
                flag,
            ],
            "STYLE LIBRARY FAIL: " + message,
            cwd=isolated,
            expected_exit=1,
        )
        if (
            "STYLE LIBRARY SOURCE-FREE PCK PASS" in result
            or native_path.read_bytes() != previous_native
            or runtime_path.read_bytes() != previous_runtime
        ):
            raise RuntimeError(
                "A failed runtime emitted success or overwrote valid proof bytes"
            )
    native = json.loads(previous_native)
    runtime = json.loads(previous_runtime)
    if (
        native["module_artifacts"] != runtime["module_artifacts"]
        or native["native_reference_sha256"] != runtime["native_reference_sha256"]
    ):
        raise ValueError("The runtime replay changed qualified artifact identities")
    native.update(
        source_free_pck=True,
        source_glbs_available=False,
        runtime_modules=runtime["skinned_modules"],
        runtime_owner_presence_checks=runtime["owner_presence_checks"],
        runtime_individual_install_remove_cycles=runtime[
            "individual_install_remove_cycles"
        ],
        runtime_native_rests_preserved=runtime["native_rests_preserved"],
        runtime_texture_pixels_preserved=runtime["module_texture_pixels_preserved"],
        runtime_body_assembly=runtime["body_assembly"],
        runtime_native_reference_sha256=runtime["native_reference_sha256"],
        runtime_native_reference_remap_available=runtime[
            "native_reference_remap_available"
        ],
        runtime_style_sets_verified=runtime["style_sets_verified"],
        runtime_rigid_attachments=0,
        runtime_cache_rejections=9,
        stale_import_rejected=True,
        tampered_import_rejected=True,
        runtime_failure_exit_verified=True,
        runtime_texture_negative_verified=True,
        runtime_missing_region_negative_verified=True,
        texture_import_policy={
            "fix_alpha_border": False,
            "premult_alpha": False,
            "scope": "Producer exact embedded color compilation; consumer imports remain separate",
        },
    )
    write_json(output / "godot-validation.json", native)
    # Only compiled scene records and their actual receipts leave this disposable project.
    write_json(pack / "pack.json", original)
    shutil.copy2(output / "godot-validation.json", pack / "godot-validation.json")
    shutil.copytree(project / "runtime", pack / "runtime", dirs_exist_ok=True)
    print(
        "STYLE LIBRARY QUALIFICATION PASS: 10 real modules, five exact duos, five presets, source-free PCK and negative controls",
        flush=True,
    )
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", type=Path, required=True)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.godot, args.pack, args.output))
