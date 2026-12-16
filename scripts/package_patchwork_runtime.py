"""Package the frozen naked-base runtime delivery; never duplicate library modules."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples"))
from stytch_workshop import patchwork_runtime_delivery as delivery

DEFAULT_PACK = ROOT / "example/v2/modules/StytchPatchworkRuntimeV2"


def entries(pack):
    runtime = delivery.verify(pack)
    files = {
        name: pack / name
        for name in (
            "character.glb",
            "manifest.json",
            "runtime.json",
            "godot-validation.json",
            "README.md",
            "torso/catalog.json",
            "torso/README.md",
            "torso/vectors.json",
            "torso/prompts.json",
            "helpers/patchwork_torso_runtime.gd",
        )
    }
    catalog = json.loads((pack / "torso/catalog.json").read_bytes())
    for record in catalog["textures"] + [catalog["wear_mask"]]:
        name = "torso/" + record["file"]
        files[name] = pack / name
    files["LICENSE"] = ROOT / "LICENSE"
    for name in (
        "scripts/build_patchwork_runtime.py",
        "scripts/qualify_patchwork_runtime.py",
        "scripts/package_patchwork_runtime.py",
        "extensions/meshvenn_sketch/examples/stytch_workshop/patchwork_runtime.py",
        "extensions/meshvenn_sketch/examples/stytch_workshop/patchwork_runtime_delivery.py",
        "extensions/meshvenn_sketch/tests/godot_patchwork_base_smoke.gd",
        "extensions/meshvenn_sketch/tests/godot_patchwork_torso_runtime_smoke.gd",
        "extensions/meshvenn_sketch/tests/godot_patchwork_pck_inventory.gd",
    ):
        files["regeneration/" + name] = ROOT / name
    if runtime["pack_id"] == delivery.V2_PACK_ID:
        for name in (
            "scripts/build_patchwork_runtime_v2.py",
            "extensions/meshvenn_sketch/examples/stytch_workshop/patchwork_runtime_v2.py",
        ):
            files["regeneration/" + name] = ROOT / name
    for name, path in files.items():
        if not path.is_file():
            raise FileNotFoundError("Required delivery file is missing: " + name)
    return runtime, files


def build(pack, output, *, qualified_pck=None):
    pack, output = Path(pack).resolve(), Path(output).resolve()
    runtime, files = entries(pack)
    if output.exists():
        raise FileExistsError("Choose a fresh archive path")
    if qualified_pck:
        qualified_pck = Path(qualified_pck)
        report = json.loads((pack / "godot-validation.json").read_bytes())
        if delivery.digest(qualified_pck.read_bytes()) != report["pck_sha256"]:
            raise ValueError("Qualified PCK differs from the native receipt")
        files["qualification/patchwork-runtime.pck"] = qualified_pck
    forbidden = {".blend", ".dll", ".exe", ".scn"}
    if any(path.suffix.lower() in forbidden for path in files.values()):
        raise ValueError(
            "Authoring or duplicated module payload entered the runtime archive"
        )
    payload = {name: path.read_bytes() for name, path in files.items()}
    checksums = "".join(
        delivery.digest(raw) + "  " + name + "\n"
        for name, raw in sorted(payload.items())
    )
    payload["SHA256SUMS"] = checksums.encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(
        output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as archive:
        for name, raw in sorted(payload.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 16, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(
                info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6
            )
    with zipfile.ZipFile(output) as archive:
        if set(archive.namelist()) != set(payload):
            raise ValueError("Archive file set changed")
        for name, raw in payload.items():
            if archive.read(name) != raw:
                raise ValueError("Archive roundtrip differs: " + name)
    receipt = {
        "contract": "meshvenn.patchwork.runtime-archive",
        "version": 1,
        "archive": output.name,
        "pack_id": runtime["pack_id"],
        "sha256": delivery.digest(output.read_bytes()),
        "bytes": output.stat().st_size,
        "files": len(payload),
        "base_sha256": runtime["base"]["sha256"],
        "base_manifest_sha256": runtime["base_manifest"]["sha256"],
        "runtime_wrapper_sha256": delivery.digest((pack / "runtime.json").read_bytes()),
        "module_dependency": runtime["module_dependency"],
        "qualified_pck_included": qualified_pck is not None,
        "consumer_admission": False,
        "verification_status": "unknown",
        "scope": "Naked body, standalone Godot cosmetics and producer evidence; external library modules not included",
    }
    delivery.write_json(output.parent / "delivery-receipt.json", receipt)
    print(
        "PATCHWORK RUNTIME ARCHIVE PASS:", receipt["sha256"], receipt["bytes"], "bytes"
    )
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--qualified-pck", type=Path)
    args = parser.parse_args()
    build(args.pack, args.output, qualified_pck=args.qualified_pck)
