"""Package the qualified style library, portable sources, original inputs and torso data."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
sys.path.insert(0, str(TOOLS))
from style_library_delivery import verify
from gameplay_delivery import checked_file
from build_stytch_body_pack import archive

SOURCE_PACKS = (
    "StytchImagegenHarvestV1",
    "StytchImagegenHeadV1",
    "StytchImagegenLegsV1",
    "StytchCelestialHeadV1",
    "StytchCelestialLegV1",
    "StytchForgeArmV1",
    "StytchForgeLegV1",
    "StytchCrystalArmV1",
    "StytchCrystalLegV1",
)
PORTABLE_CODE = (
    "style_library_author.py",
    "style_library_render.py",
    "character_set_author.py",
    "author.py",
    "glb.py",
    "designs.py",
    "geometry.py",
    "reference_regions.py",
    "godot_module_adapter.gd",
    "godot_body_assembly.gd",
)
TORSO_CODE = (
    "torso_appearance.py",
    "torso_apply.py",
    "torso_render.py",
    "godot_torso_appearance.gd",
    "character_set_author.py",
    "author.py",
    "glb.py",
    "designs.py",
    "geometry.py",
    "reference_regions.py",
)


def build(pack, output):
    pack, output = Path(pack).resolve(), Path(output)
    if output.exists():
        raise FileExistsError("Choose a fresh archive output")
    manifest = verify(pack)
    provenance = json.loads((pack / "provenance.json").read_bytes())
    expected = {
        m["id"]: {k: m[k]["sha256"] for k in ("skinned", "runtime_scene")}
        for m in manifest["modules"]
    }
    if (
        provenance["assets"] != expected
        or provenance["editable_source"] != manifest["editable_source"]
        or provenance["assembled_character"] != manifest["assembled_character"]
        or provenance["assembly_reference"] != manifest["target"]["assembly_reference"]
    ):
        raise ValueError("Stale source, hero, preview or module provenance")
    if any(
        provenance[k] is not False
        for k in (
            "consumer_admission",
            "consumer_default",
            "visual_acceptance",
            "physical_contact_qualified",
        )
    ):
        raise ValueError("Unsupported consumer acceptance claim")
    files = {}
    for path in pack.rglob("*"):
        if not path.is_file():
            continue
        name = path.relative_to(pack).as_posix()
        if any(
            part in (".godot", "torso-examples", "TorsoExamples")
            for part in path.relative_to(pack).parts
        ):
            continue
        if path.name.endswith((".blend1", ".blend2", ".import", ".log")):
            continue
        if path.suffix == ".blend" and name != "source.blend":
            continue
        files[name] = path.read_bytes()
    if "README.md" not in files:
        raise ValueError("Library usage documentation is required")
    for name in PORTABLE_CODE:
        files["authoring/" + name] = (TOOLS / name).read_bytes()
    # Input history is data only: never duplicate old module GLBs/Blends or native
    # imported caches. The actual editable library source is already delivered.
    for name in SOURCE_PACKS:
        folder = ROOT / "example/v2/modules" / name
        for required in ("pack.json", "prompts.json", "recipe.json", "generation.json"):
            files[f"source-inputs/{name}/{required}"] = (folder / required).read_bytes()
        images = [p for p in (folder / "inputs").rglob("*") if p.is_file()]
        if not images:
            raise ValueError("Missing original generated inputs: " + name)
        for path in images:
            if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".json", ".svg"):
                raise ValueError("Unexpected source input type")
            files[
                f"source-inputs/{name}/inputs/{path.relative_to(folder/'inputs').as_posix()}"
            ] = path.read_bytes()
        for optional in ("README.md", "provenance.json"):
            if (folder / optional).is_file():
                files[f"source-inputs/{name}/{optional}"] = (
                    folder / optional
                ).read_bytes()
    torso = ROOT / "example/v2/appearance/StytchTorsoV1"
    catalog = json.loads((torso / "catalog.json").read_bytes())
    if (
        catalog["contract"] != "meshvenn.sketch.torso-appearance"
        or catalog["version"] != 1
        or len(catalog["textures"]) != 3
        or len({r["id"] for r in catalog["textures"]}) != 3
    ):
        raise ValueError("The torso requires its three authored image choices")
    for record in [*catalog["textures"], catalog["wear_mask"]]:
        files["torso-appearance/" + record["file"]] = checked_file(torso, record)
    for name in ("catalog.json", "prompts.json"):
        files["torso-appearance/" + name] = (torso / name).read_bytes()
    if (torso / "README.md").is_file():
        files["torso-appearance/README.md"] = (torso / "README.md").read_bytes()
    # Preserve the small project-shaped script tree so the cosmetic generator's
    # relative imports also work outside the checkout with an explicit catalog.
    for name in TORSO_CODE:
        files["extensions/meshvenn_sketch/examples/stytch_workshop/" + name] = (
            TOOLS / name
        ).read_bytes()
    files["scripts/generate_dummy_variant.py"] = (
        ROOT / "scripts/generate_dummy_variant.py"
    ).read_bytes()
    for license_name in ("LICENSE", "COPYING"):
        if (ROOT / license_name).is_file():
            files[license_name] = (ROOT / license_name).read_bytes()
    files["PORTABLE.md"] = ("""# Edit the delivered library

Open source.blend. Edit a module mesh and preserve the original body/rig. Export the actual saved geometry into a new directory:

    blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python authoring/style_library_author.py -- --from-blend source.blend --output /fresh/edited-library

This path needs Blender only: no original checkout, source inputs or native DLL. It exports all ten editable candidates and ONE hero selected by default_preset; conflicting replacements are refused. Edited identities need fresh source/texture/native validation and receive no inherited acceptance.

For cosmetic torso variants, Python with Pillow and Blender are needed; supply your own positive generation number and seed:

    python scripts/generate_dummy_variant.py --pack . --catalog torso-appearance/catalog.json --blender /trusted/blender --generation-number 42 --seed example --damage-visual 0.5 --output /fresh/cosmetic-dummy

The number above is an explicit example, not a global allocator. Wear is cosmetic and independent from gameplay health. Torso images and mask are original data; the generator does not alter them.

source-inputs/ preserves original images, exact prompts and recipes. These are provenance inputs, not a claim that ten view reconstructions were rerun in this library assembly. Native reconstruction requires the MeshVenn source checkout and its trusted compiled engine.
""").encode()
    files.pop("SHA256SUMS.json", None)
    files["SHA256SUMS.json"] = (
        json.dumps(
            {
                name: hashlib.sha256(data).hexdigest()
                for name, data in sorted(files.items())
            },
            indent=2,
        )
        + "\n"
    ).encode()
    return archive(output, files)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--pack",
        type=Path,
        default=ROOT / "example/v2/modules/StytchPatchworkLibraryV1",
    )
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    print(build(a.pack, a.output))
