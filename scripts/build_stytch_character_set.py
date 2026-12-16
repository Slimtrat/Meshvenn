"""Package the complete image-derived style set and its editable source."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
sys.path.insert(0, str(TOOLS))
from character_set_delivery import verify
from build_stytch_body_pack import archive


def build(pack, output):
    pack = Path(pack)
    manifest = verify(pack)
    provenance = json.loads((pack / "provenance.json").read_bytes())
    expected = {
        m["id"]: {k: m[k]["sha256"] for k in ("skinned", "runtime_scene")}
        for m in manifest["modules"]
    }
    if (
        provenance["assets"] != expected
        or provenance["editable_source"] != manifest["editable_source"]
        or provenance["assembly_reference"] != manifest["target"]["assembly_reference"]
    ):
        raise ValueError("Stale source, preview or module provenance")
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
    files = {
        p.relative_to(pack).as_posix(): p.read_bytes()
        for p in pack.rglob("*")
        if p.is_file()
    }
    if any(n.endswith((".blend1", ".import")) or "/.godot/" in n for n in files):
        raise ValueError("Transient files in delivery")
    for name in (
        "character_set_author.py",
        "author.py",
        "glb.py",
        "designs.py",
        "geometry.py",
        "reference_regions.py",
        "godot_module_adapter.gd",
        "godot_body_assembly.gd",
    ):
        files["authoring/" + name] = (TOOLS / name).read_bytes()
    files["SHA256SUMS.json"] = (
        json.dumps(
            {n: hashlib.sha256(data).hexdigest() for n, data in sorted(files.items())},
            indent=2,
        )
        + "\n"
    ).encode()
    return archive(Path(output), files)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--pack",
        type=Path,
        default=ROOT / "example/v2/modules/StytchImagegenCharacterSetV1",
    )
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    print(build(a.pack, a.output))
