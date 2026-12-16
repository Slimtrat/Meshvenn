"""Build a qualified utility pack, optionally with the existing door/loot chest."""

import argparse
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
sys.path.insert(0, str(ROOT / "scripts"))
from gameplay_metadata import finalize
from gameplay_delivery import verify, checked_file
from build_stytch_workshop_pack import build as build_modules
from build_stytch_chamber_pack import build as build_chamber


def build(pack, output, *, with_chamber=False, revision=None):
    pack, output = Path(pack), Path(output)
    if output.exists():
        raise FileExistsError("Choose a fresh delivery ZIP")
    if revision is None and (pack / "provenance.json").is_file():
        current = verify(pack)
        provenance = json.loads((pack / "provenance.json").read_text("utf-8"))
        expected = {
            m["id"]: {
                k: m[k]["sha256"]
                for k in (
                    "skinned",
                    "attachment",
                    "runtime_scene",
                    "runtime_attachment_scene",
                )
            }
            for m in current["modules"]
        }
        if (
            provenance["assets"] != expected
            or provenance["editable_source"] != current["editable_source"]
        ):
            raise ValueError(
                "Stale provenance; finalize the newly qualified source explicitly"
            )
        media = json.loads((pack / "preview-files.json").read_text("utf-8"))
        for name, sha in media["files"].items():
            checked_file(pack, dict(file=name, sha256=sha))
    else:
        revision = (
            revision
            or subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip()
        )
        finalize(pack, revision)
    if not with_chamber:
        return build_modules(output, pack)
    with tempfile.TemporaryDirectory() as temporary:
        module_zip = build_modules(Path(temporary) / "modules.zip", pack)
        chamber_zip = build_chamber(
            ROOT / "example/v2/props/StytchChamberV1", Path(temporary) / "chamber.zip"
        )
        files = {
            "README.md": b"Stytch starter assets\n\nModules/: eight qualified utility module assets.\nChamber/: existing door and loot chest, with hinge clips.\nKeep each manifest and its paths unchanged. Consumer gameplay, physical contacts and rights admission remain separate.\n"
        }
        for prefix, path in [("Modules", module_zip), ("Chamber", chamber_zip)]:
            with zipfile.ZipFile(path) as source:
                for name in source.namelist():
                    files[prefix + "/" + name] = source.read(name)
        output.parent.mkdir(parents=True, exist_ok=True)
        staged = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=output.parent, suffix=".zip", delete=False
            ) as stream:
                staged = Path(stream.name)
            with zipfile.ZipFile(staged, "w") as archive:
                for name, data in sorted(files.items()):
                    info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    archive.writestr(info, data)
            os.link(staged, output)
        finally:
            if staged is not None:
                staged.unlink(missing_ok=True)
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--pack", type=Path, default=ROOT / "example/v2/modules/StytchGameplayV1"
    )
    p.add_argument(
        "--output", type=Path, default=ROOT / "dist/stytch-gameplay-modules-v1.zip"
    )
    p.add_argument("--with-chamber", action="store_true")
    p.add_argument("--revision")
    a = p.parse_args()
    print(build(a.pack, a.output, with_chamber=a.with_chamber, revision=a.revision))
