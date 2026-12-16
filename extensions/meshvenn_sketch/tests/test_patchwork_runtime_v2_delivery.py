"""V2-native region tags and independently pinned delivery identities."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples"))
sys.path.insert(0, str(ROOT / "scripts"))
from stytch_workshop import patchwork_runtime_delivery as delivery
from stytch_workshop import patchwork_runtime as legacy
from package_patchwork_runtime import build as package_runtime

PACK = ROOT / "example/v2/modules/StytchPatchworkRuntimeV2"
V1 = ROOT / "example/v2/modules/StytchPatchworkRuntimeV1"


class PatchworkRuntimeV2DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = delivery.verify(PACK)

    def copied(self):
        temporary = tempfile.TemporaryDirectory(prefix="patchwork-v2-delivery-")
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name) / "pack"
        shutil.copytree(PACK, folder)
        return folder

    def rejected(self, folder):
        with self.assertRaises((ValueError, KeyError, FileNotFoundError)):
            delivery.verify(folder)

    def change_report(self, folder, change):
        path = folder / "godot-validation.json"
        report = json.loads(path.read_bytes())
        change(report)
        delivery.write_json(path, report)

    def test_v2_body_semantics_and_cosmetics_are_exact_v1_copies(self):
        self.assertEqual(self.runtime["pack_id"], delivery.V2_PACK_ID)
        self.assertEqual(self.runtime["state_semantics"], delivery.SEMANTICS)
        for file in [
            "torso/catalog.json",
            "torso/vectors.json",
            "helpers/patchwork_torso_runtime.gd",
        ] + [
            "torso/inputs/" + name + ".png"
            for name in ["canvas-cream", "canvas-night", "leather-wine", "wear-mask"]
        ]:
            self.assertEqual((PACK / file).read_bytes(), (V1 / file).read_bytes())
        self.assertIsNone(self.runtime["gameplay_bonus"])

    def test_frozen_v1_route_remains_supported(self):
        old = delivery.verify(V1)
        self.assertEqual(old["pack_id"], delivery.V1_PACK_ID)
        self.assertEqual(old["base"]["sha256"], delivery.BASE_SHA)
        self.assertEqual(old["base_manifest"]["sha256"], delivery.MANIFEST_SHA)

    def test_entire_v1_bin_and_asset_envelope_are_unchanged(self):
        old, old_bin = legacy.read_glb(V1 / "character.glb")
        current, current_bin = legacy.read_glb(PACK / "character.glb")
        self.assertEqual(current_bin, old_bin)
        self.assertEqual(current["asset"], old["asset"])
        contract = current["asset"]["extras"][legacy.KEY]
        for region in contract["spec"]["regions"]:
            node = current["nodes"][contract["bindings"]["region_nodes"][region["id"]]]
            self.assertEqual(node["extras"]["meshvenn_region_id"], region["id"])
            self.assertEqual(node["extras"]["meshvenn_region_role"], region["role"])

    def test_v1_wrapper_cannot_admit_v2_base(self):
        folder = self.copied()
        path = folder / "runtime.json"
        runtime = json.loads(path.read_bytes())
        runtime["pack_id"] = delivery.V1_PACK_ID
        delivery.write_json(path, runtime)
        self.rejected(folder)

    def test_untagged_legacy_glb_rejected_even_after_artifact_rehash(self):
        folder = self.copied()
        raw = (V1 / "character.glb").read_bytes()
        (folder / "character.glb").write_bytes(raw)
        manifest = json.loads((folder / "manifest.json").read_bytes())
        manifest["artifact"].update(sha256=delivery.digest(raw), byte_length=len(raw))
        delivery.write_json(folder / "manifest.json", manifest)
        runtime = json.loads((folder / "runtime.json").read_bytes())
        runtime["base"]["sha256"] = delivery.digest(raw)
        runtime["base_manifest"]["sha256"] = delivery.digest(
            (folder / "manifest.json").read_bytes()
        )
        delivery.write_json(folder / "runtime.json", runtime)
        self.rejected(folder)

    def test_region_tag_tampering_cannot_inherit_rehashed_receipt(self):
        for tag in ["meshvenn_region_id", "meshvenn_region_role"]:
            with self.subTest(tag=tag):
                folder = self.copied()
                document, binary = legacy.read_glb(folder / "character.glb")
                contract = document["asset"]["extras"][legacy.KEY]
                document["nodes"][contract["bindings"]["region_nodes"]["head"]][
                    "extras"
                ][tag] = "body-core"
                raw = legacy.encode_glb(document, binary)
                (folder / "character.glb").write_bytes(raw)
                manifest = json.loads((folder / "manifest.json").read_bytes())
                manifest["artifact"].update(
                    sha256=delivery.digest(raw), byte_length=len(raw)
                )
                delivery.write_json(folder / "manifest.json", manifest)
                self.rejected(folder)

    def test_native_tag_proof_is_required(self):
        folder = self.copied()
        self.change_report(
            folder, lambda x: x["native_base"].update(native_region_tags_verified=False)
        )
        self.rejected(folder)

    def test_all_twelve_native_tags_must_be_verified(self):
        folder = self.copied()
        self.change_report(
            folder, lambda x: x["native_base"].update(native_region_tag_count=10)
        )
        self.rejected(folder)

    def test_untagged_runtime_negative_cannot_be_omitted(self):
        folder = self.copied()
        self.change_report(
            folder, lambda x: x["negative_controls"].remove("untagged_runtime")
        )
        self.rejected(folder)

    def test_v1_native_proof_cannot_transfer(self):
        folder = self.copied()
        self.change_report(
            folder,
            lambda x: x["native_base"].update(character_sha256=delivery.BASE_SHA),
        )
        self.rejected(folder)

    def test_v2_archive_contains_only_one_new_base_and_matching_receipt(self):
        temporary = tempfile.TemporaryDirectory(prefix="patchwork-v2-archive-")
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name) / "stytch-patchwork-runtime-v2.zip"
        receipt = package_runtime(PACK, path)
        self.assertEqual(receipt["pack_id"], delivery.V2_PACK_ID)
        self.assertFalse(receipt["module_dependency"]["included"])
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(
                archive.read("character.glb"), (PACK / "character.glb").read_bytes()
            )
            self.assertEqual(
                len([x for x in archive.namelist() if x.endswith(".glb")]), 1
            )
            self.assertIn(
                "regeneration/scripts/build_patchwork_runtime_v2.py", archive.namelist()
            )
            for row in archive.read("SHA256SUMS").decode().splitlines():
                sha, file = row.split("  ", 1)
                self.assertEqual(delivery.digest(archive.read(file)), sha)


if __name__ == "__main__":
    unittest.main()
