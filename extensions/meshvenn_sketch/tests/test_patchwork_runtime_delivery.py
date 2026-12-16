"""Concrete delivery corruptions for the separately versioned runtime bundle."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples"))
sys.path.insert(0, str(ROOT / "scripts"))
from stytch_workshop import patchwork_runtime_delivery as delivery
from package_patchwork_runtime import build as package_runtime

PACK = ROOT / "example/v2/modules/StytchPatchworkRuntimeV1"


class PatchworkRuntimeDeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = delivery.verify(PACK)

    def copied(self):
        temporary = tempfile.TemporaryDirectory(prefix="patchwork-delivery-corrupt-")
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name) / "pack"
        shutil.copytree(PACK, folder)
        return folder

    def change_wrapper(self, folder, change):
        path = folder / "runtime.json"
        wrapper = json.loads(path.read_bytes())
        change(wrapper)
        delivery.write_json(path, wrapper)

    def rejected(self, folder):
        with self.assertRaises((ValueError, KeyError, FileNotFoundError)):
            delivery.verify(folder)

    def test_delivery_is_naked_and_library_explicitly_external(self):
        self.assertEqual(
            self.runtime["module_dependency"]["pack_manifest_sha256"],
            delivery.LIBRARY_SHA,
        )
        self.assertFalse(self.runtime["module_dependency"]["included"])
        self.assertEqual(
            self.runtime["state_semantics"]["generation_number"],
            "caller-owned-positive-integer-badge-only",
        )
        self.assertIsNone(self.runtime["gameplay_bonus"])

    def test_archive_roundtrip_excludes_library_and_authoring_payloads(self):
        temporary = tempfile.TemporaryDirectory(prefix="patchwork-archive-test-")
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / "runtime.zip"
        receipt = package_runtime(PACK, path)
        self.assertFalse(receipt["qualified_pck_included"])
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            self.assertIn("character.glb", names)
            self.assertEqual(
                archive.read("character.glb"), (PACK / "character.glb").read_bytes()
            )
            self.assertIn("SHA256SUMS", names)
            self.assertEqual(len([x for x in names if x.endswith(".glb")]), 1)
            self.assertFalse(
                any(
                    x.endswith((".blend", ".dll", ".exe", ".scn", ".pck"))
                    for x in names
                )
            )
            for row in archive.read("SHA256SUMS").decode().splitlines():
                sha, file = row.split("  ", 1)
                self.assertEqual(delivery.digest(archive.read(file)), sha)

    def test_rehashed_base_corruption_is_rejected(self):
        folder = self.copied()
        path = folder / "character.glb"
        raw = bytearray(path.read_bytes())
        raw[-10] ^= 1
        path.write_bytes(raw)
        manifest = json.loads((folder / "manifest.json").read_bytes())
        manifest["artifact"]["sha256"] = delivery.digest(raw)
        delivery.write_json(folder / "manifest.json", manifest)
        self.change_wrapper(
            folder, lambda x: x["base"].update(sha256=delivery.digest(raw))
        )
        self.rejected(folder)

    def test_applicator_change_is_rejected(self):
        folder = self.copied()
        path = folder / "helpers/patchwork_torso_runtime.gd"
        path.write_bytes(path.read_bytes() + b"\n# changed")
        self.rejected(folder)

    def test_generation_driven_material_policy_is_rejected(self):
        folder = self.copied()
        self.change_wrapper(
            folder,
            lambda x: x["state_semantics"].update(body_selection="seed-and-generation"),
        )
        self.rejected(folder)

    def test_fabric_pixel_change_with_updated_file_hash_is_rejected(self):
        folder = self.copied()
        path = folder / "torso/inputs/canvas-night.png"
        with Image.open(path) as source:
            image = source.convert("RGBA")
        image.putpixel((0, 0), (255, 0, 255, 255))
        image.save(path)
        catalog = json.loads((folder / "torso/catalog.json").read_bytes())
        next(x for x in catalog["textures"] if x["id"] == "canvas-night")["sha256"] = (
            delivery.digest(path.read_bytes())
        )
        delivery.write_json(folder / "torso/catalog.json", catalog)
        self.change_wrapper(
            folder,
            lambda x: x["catalog"].update(
                sha256=delivery.digest((folder / "torso/catalog.json").read_bytes())
            ),
        )
        self.rejected(folder)

    def test_unknown_library_identity_is_rejected(self):
        folder = self.copied()
        self.change_wrapper(
            folder,
            lambda x: x["module_dependency"].update(pack_manifest_sha256="0" * 64),
        )
        self.rejected(folder)

    def test_consumer_admission_is_rejected(self):
        folder = self.copied()
        self.change_wrapper(folder, lambda x: x.update(consumer_admission=True))
        self.rejected(folder)

    def test_uv2_contract_change_is_rejected(self):
        folder = self.copied()
        self.change_wrapper(folder, lambda x: x["uv2_contract"].update(width_m=0.32))
        self.rejected(folder)

    def test_stale_native_report_is_rejected(self):
        folder = self.copied()
        report = json.loads((folder / "godot-validation.json").read_bytes())
        report["runtime_wrapper_sha256"] = "0" * 64
        delivery.write_json(folder / "godot-validation.json", report)
        self.rejected(folder)

    def test_missing_native_negative_control_is_rejected(self):
        folder = self.copied()
        report = json.loads((folder / "godot-validation.json").read_bytes())
        report["negative_controls"].remove("missing_uv2")
        delivery.write_json(folder / "godot-validation.json", report)
        self.rejected(folder)

    def test_raw_sources_in_pck_are_rejected(self):
        folder = self.copied()
        report = json.loads((folder / "godot-validation.json").read_bytes())
        report["raw_texture_sources_available"] = True
        delivery.write_json(folder / "godot-validation.json", report)
        self.rejected(folder)

    def test_native_hero_substitution_is_rejected(self):
        folder = self.copied()
        report = json.loads((folder / "godot-validation.json").read_bytes())
        report["native_base"]["triangles"] = 99000
        delivery.write_json(folder / "godot-validation.json", report)
        self.rejected(folder)


if __name__ == "__main__":
    unittest.main()
