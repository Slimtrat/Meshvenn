"""Qualify the naked runtime base and torso in Godot, then a real isolated PCK.

No Blender, native geometry DLL or ImageGen call is made. The library modules are
an explicit external dependency and are not loaded by this bounded qualification.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples"))
sys.path.insert(0, str(ROOT / "scripts"))
from stytch_workshop import patchwork_runtime as base
from stytch_workshop import patchwork_runtime_delivery as delivery
from package_patchwork_runtime import build as package_runtime

DEFAULT_PACK = ROOT / "example/v2/modules/StytchPatchworkRuntimeV2"
TESTS = ROOT / "extensions/meshvenn_sketch/tests"
BAD = re.compile(
    r"(?im)(?:^|\n)(?:ERROR:|SCRIPT ERROR:|WARNING:)|Broken external resource|invalid UID|Can.t load dependency"
)


def negative_variants(pack, folder):
    folder.mkdir()
    raw_document, raw_binary = base.read_glb(pack / "character.glb")
    result = {"old_base": base.REFERENCE}
    names = ["bad_metadata", "missing_head", "missing_uv2", "reversed_face"]
    is_v2 = (
        json.loads((pack / "manifest.json").read_bytes())["pack_id"]
        == delivery.V2_PACK_ID
    )
    if is_v2:
        result["untagged_runtime"] = (
            ROOT / "example/v2/modules/StytchPatchworkRuntimeV1/character.glb"
        )
        names += [
            "missing_region_id",
            "missing_region_role",
            "wrong_region_id",
            "wrong_region_role",
            "swapped_region_roles",
        ]
    for name in names:
        document = json.loads(json.dumps(raw_document))
        binary = bytearray(raw_binary)
        contract = document["asset"]["extras"][base.KEY]
        if name in delivery.V2_TAG_NEGATIVES:
            head = document["nodes"][contract["bindings"]["region_nodes"]["head"]][
                "extras"
            ]
            if name == "missing_region_id":
                del head["meshvenn_region_id"]
            elif name == "missing_region_role":
                del head["meshvenn_region_role"]
            elif name == "wrong_region_id":
                head["meshvenn_region_id"] = "body-core"
            elif name == "wrong_region_role":
                head["meshvenn_region_role"] = "body-core"
            else:
                left = document["nodes"][
                    contract["bindings"]["region_nodes"]["left-arm"]
                ]["extras"]
                right = document["nodes"][
                    contract["bindings"]["region_nodes"]["right-arm"]
                ]["extras"]
                left["meshvenn_region_role"], right["meshvenn_region_role"] = (
                    right["meshvenn_region_role"],
                    left["meshvenn_region_role"],
                )
        elif name == "bad_metadata":
            contract["bindings"]["sockets"]["attach-head"]["owner_region_node"] = (
                contract["bindings"]["region_nodes"]["body-core"]
            )
        elif name == "missing_head":
            del document["nodes"][contract["bindings"]["region_nodes"]["head"]]["mesh"]
        else:
            body_node = document["nodes"][
                contract["bindings"]["region_nodes"]["body-core"]
            ]
            primitive = document["meshes"][body_node["mesh"]]["primitives"][0]
            if name == "missing_uv2":
                del primitive["attributes"]["TEXCOORD_1"]
            else:
                accessor = document["accessors"][primitive["indices"]]
                view = document["bufferViews"][accessor["bufferView"]]
                format = {5121: "B", 5123: "H", 5125: "I"}[accessor["componentType"]]
                width = struct.calcsize(format)
                offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
                stride = view.get("byteStride", width)
                rows = base.read_accessor(document, binary, primitive["indices"])
                first = next(
                    i
                    for i in range(0, len(rows), 3)
                    if len({rows[i + j][0] for j in range(3)}) == 3
                )
                a = offset + first * stride
                b = offset + (first + 1) * stride
                binary[a : a + width], binary[b : b + width] = (
                    binary[b : b + width],
                    binary[a : a + width],
                )
        path = folder / (name + ".glb")
        path.write_bytes(base.encode_glb(document, bytes(binary)))
        result[name] = path
    return result


def run(godot, output, pack=DEFAULT_PACK):
    godot, output, pack = (
        Path(godot).resolve(),
        Path(output).resolve(),
        Path(pack).resolve(),
    )
    runtime = delivery.verify(pack, require_validation=False)
    if output.exists():
        raise FileExistsError("Choose a fresh runtime qualification directory")
    if godot.name.endswith("_console.exe"):
        direct = godot.with_name(godot.name.replace("_console.exe", ".exe"))
        if direct.is_file():
            godot = direct
    output.mkdir(parents=True)
    project = output / "project"
    project.mkdir()
    for file in ("character.glb", "manifest.json", "runtime.json"):
        shutil.copy2(pack / file, project / file)
    shutil.copytree(pack / "torso", project / "torso")
    shutil.copytree(pack / "helpers", project / "helpers")
    for source, target in (
        ("godot_patchwork_base_smoke.gd", "check-base.gd"),
        ("godot_patchwork_torso_runtime_smoke.gd", "check-torso.gd"),
        ("godot_patchwork_pck_inventory.gd", "check-pck.gd"),
    ):
        shutil.copy2(TESTS / source, project / target)
    (project / "project.godot").write_text(
        'config_version=5\n[application]\nconfig/name="Meshvenn patchwork runtime qualification"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n',
        encoding="utf-8",
    )
    (project / "export_presets.cfg").write_text(
        '[preset.0]\nname="Patchwork runtime"\nplatform="Linux"\nrunnable=true\nexport_filter="all_resources"\ninclude_filter="*.json"\nexclude_filter=""\nscript_export_mode=1\n[preset.0.options]\nbinary_format/architecture="x86_64"\n',
        encoding="utf-8",
    )

    def stage(name, arguments, marker=None, *, cwd=project, negative=False):
        result = subprocess.run(
            [str(godot), "--headless", *map(str, arguments)],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )
        log = result.stdout + "\n" + result.stderr
        (output / (name + ".log")).write_text(log, encoding="utf-8", newline="\n")
        clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", log)
        expected = 1 if negative else 0
        if (
            result.returncode != expected
            or (not negative and BAD.search(clean))
            or (marker and marker not in clean)
        ):
            raise RuntimeError(
                f"{name} failed: {output / (name + '.log')}\n{log[-3500:]}"
            )
        if negative and "PATCHWORK BASE NATIVE PASS" in clean:
            raise RuntimeError("A negative case emitted success")
        print(name + ": PASS", flush=True)

    stage("import", ["--path", project, "--editor", "--import"])
    changed = False
    for sidecar in project.rglob("*.png.import"):
        original = sidecar.read_text(encoding="utf-8")
        strict = original.replace(
            "process/fix_alpha_border=true", "process/fix_alpha_border=false"
        ).replace("process/premult_alpha=true", "process/premult_alpha=false")
        if strict != original:
            sidecar.write_text(strict, encoding="utf-8", newline="\n")
            changed = True
    if changed:
        stage("strict-color-import", ["--path", project, "--editor", "--import"])
    native_path = output / "native-base.json"
    base_args = [
        pack / "character.glb",
        pack / "manifest.json",
        base.REFERENCE,
        base.SOURCE,
        native_path,
    ]
    stage(
        "native-base",
        ["--path", project, "--script", "check-base.gd", "--", *base_args],
        "PATCHWORK BASE NATIVE PASS",
    )
    negatives = negative_variants(pack, output / "negative-inputs")
    rejection_reasons = {
        "old_base": "Native v1 GLB envelope differs from manifest",
        "bad_metadata": "Native v1 GLB envelope differs from manifest",
        "missing_head": "Expected unequipped six-mesh body",
        "missing_uv2": "Actual torso has no complete UV2",
        "reversed_face": "Actual imported triangle-corner geometry, UV0 or skin values changed",
    }
    if runtime["pack_id"] == delivery.V2_PACK_ID:
        rejection_reasons.update(
            {
                "untagged_runtime": "Native region ID tag missing or invalid: body-core",
                "missing_region_id": "Native region ID tag missing or invalid: head",
                "missing_region_role": "Native region role tag missing or invalid: head",
                "wrong_region_id": "Native region ID tag missing or invalid: head",
                "wrong_region_role": "Native region role tag missing or invalid: head",
                "swapped_region_roles": "Native region role tag missing or invalid: left-arm",
            }
        )
    for name, path in negatives.items():
        proof = output / ("negative-" + name + ".json")
        stage(
            "negative-" + name,
            [
                "--path",
                project,
                "--script",
                "check-base.gd",
                "--",
                path,
                pack / "manifest.json",
                base.REFERENCE,
                base.SOURCE,
                proof,
            ],
            "PATCHWORK BASE FAIL: " + rejection_reasons[name],
            negative=True,
        )
        if proof.exists():
            raise RuntimeError("A negative import wrote a success receipt")
    raw_path = output / "raw-torso.json"
    stage(
        "raw-torso",
        [
            "--path",
            project,
            "--script",
            "check-torso.gd",
            "--",
            "res://character.glb",
            "res://",
            "raw",
            raw_path,
        ],
        "PATCHWORK TORSO RUNTIME PASS",
    )
    pck = output / "patchwork-runtime-proof.pck"
    stage("export", ["--path", project, "--export-pack", "Patchwork runtime", pck])
    isolated = output / "isolated"
    isolated.mkdir()
    inventory_path, runtime_path = (
        output / "pck-inventory.json",
        output / "runtime-torso.json",
    )
    stage(
        "pck-inventory",
        ["--main-pack", pck, "--script", "res://check-pck.gd", "--", inventory_path],
        "PATCHWORK PCK INVENTORY PASS",
        cwd=isolated,
    )
    stage(
        "runtime-torso",
        [
            "--main-pack",
            pck,
            "--script",
            "res://check-torso.gd",
            "--",
            "res://character.glb",
            "res://",
            "pck",
            runtime_path,
        ],
        "PATCHWORK TORSO RUNTIME PASS",
        cwd=isolated,
    )
    inventory = json.loads(inventory_path.read_bytes())
    report = {
        "contract": "meshvenn.patchwork.runtime-validation",
        "version": 1,
        "passed": True,
        "pack_id": runtime["pack_id"],
        "character_sha256": delivery.digest((pack / "character.glb").read_bytes()),
        "base_manifest_sha256": delivery.digest((pack / "manifest.json").read_bytes()),
        "runtime_wrapper_sha256": delivery.digest((pack / "runtime.json").read_bytes()),
        "godot_version": subprocess.check_output(
            [str(godot), "--version"], encoding="utf-8"
        ).strip(),
        "native_base": json.loads(native_path.read_bytes()),
        "raw_torso": json.loads(raw_path.read_bytes()),
        "runtime_torso": json.loads(runtime_path.read_bytes()),
        "negative_controls": list(negatives),
        "negative_rejection_reasons": rejection_reasons,
        "source_free_pck": inventory["passed"],
        "raw_glb_available": inventory["raw_glb_available"],
        "raw_texture_sources_available": inventory["raw_texture_sources_available"],
        "pck_sha256": delivery.digest(pck.read_bytes()),
        "pck_bytes": pck.stat().st_size,
        "pck_file": pck.name,
        "pck_scope": "test-only smoke scripts; not a Stytch production pack",
        "compiled_resource_count": inventory["compiled_resources"],
        "verification_status": "unknown",
        "consumer_admission": False,
        "scope": "Headless producer import and compiled PCK application; no GPU rendering, physics, consumer rights or asset admission",
    }
    delivery.write_json(output / "godot-validation.json", report)
    delivery.write_json(output / "qualification.json", report)
    shutil.copy2(output / "godot-validation.json", pack / "godot-validation.json")
    delivery.verify(pack)
    package_runtime(pack, output / (runtime["pack_id"] + ".zip"))
    print(
        f"PATCHWORK RUNTIME QUALIFICATION PASS: naked six-region import, {len(negatives)} negative controls, torso application and isolated source-free PCK",
        flush=True,
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK)
    args = parser.parse_args()
    run(args.godot, args.output, args.pack)
