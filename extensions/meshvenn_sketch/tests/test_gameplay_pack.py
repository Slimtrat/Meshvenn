"""Complete producer delivery and meaningful stale/foreign asset rejections."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"))
sys.path.insert(0, str(ROOT / "scripts"))
from gameplay_delivery import verify
from build_stytch_gameplay_pack import build

PACK = ROOT / "example/v2/modules/StytchGameplayV1"


class GameplayDeliveryTests(unittest.TestCase):
    def copied(self, folder):
        return Path(
            shutil.copytree(
                PACK, Path(folder) / "pack", ignore=shutil.ignore_patterns("previews")
            )
        )

    def test_eight_useful_pieces_have_eight_existing_sockets_and_no_gameplay_activation(
        self,
    ):
        pack = verify(PACK)
        self.assertEqual(
            Counter(m["family"] for m in pack["modules"]),
            dict(interaction=2, locomotion=2, transport=2, protection=2),
        )
        self.assertEqual(len({m["socket_id"] for m in pack["modules"]}), 8)
        self.assertEqual(len({m["consumer_mount"] for m in pack["modules"]}), 8)
        self.assertTrue(
            all(
                m["replaces_region"] is None
                and not m["design_intent"]["implemented_gameplay"]
                for m in pack["modules"]
            )
        )

    def test_changed_rigid_geometry_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = self.copied(folder)
            path = pack / "attachments/salvage-claw.glb"
            path.write_bytes(path.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                verify(pack)

    def test_relabelled_runtime_still_needs_its_actual_native_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = self.copied(folder)
            path = pack / "pack.json"
            doc = json.loads(path.read_text())
            runtime = doc["modules"][0]["runtime_attachment_scene"]
            asset = pack / runtime["file"]
            asset.write_bytes(asset.read_bytes() + b"changed")
            runtime["sha256"] = hashlib.sha256(asset.read_bytes()).hexdigest()
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "per-module native proof"):
                verify(pack)

    def test_foreign_owner_and_duplicate_asset_ids_reject(self):
        for mutation in ("owner", "duplicate"):
            with (
                self.subTest(mutation=mutation),
                tempfile.TemporaryDirectory() as folder,
            ):
                pack = self.copied(folder)
                path = pack / "pack.json"
                doc = json.loads(path.read_text())
                if mutation == "owner":
                    doc["modules"][0]["owner_region"] = "body-core"
                else:
                    doc["modules"][0] = doc["modules"][1]
                path.write_text(json.dumps(doc))
                with self.assertRaises(ValueError):
                    verify(pack)

    def test_missing_source_and_invented_mass_reject(self):
        for mutation in ("source", "mass"):
            with (
                self.subTest(mutation=mutation),
                tempfile.TemporaryDirectory() as folder,
            ):
                pack = self.copied(folder)
                if mutation == "source":
                    (pack / "source.blend").unlink()
                else:
                    path = pack / "pack.json"
                    doc = json.loads(path.read_text())
                    doc["modules"][0]["geometry"]["mass_kg"] = 1.0
                    path.write_text(json.dumps(doc))
                with self.assertRaises((ValueError, FileNotFoundError)):
                    verify(pack)

    def test_owner_presence_proof_cannot_be_truncated(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = self.copied(folder)
            path = pack / "godot-validation.json"
            doc = json.loads(path.read_text())
            doc["owner_presence_checks"] = 128
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "owner-presence"):
                verify(pack)

    def test_native_success_cannot_hide_a_failed_visual_fit(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = self.copied(folder)
            path = pack / "visibility.json"
            doc = json.loads(path.read_text())
            doc["passed"] = False
            doc["modules"][0]["best_visible_fraction"] = 0.1
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "visibility"):
                verify(pack)

    def test_module_and_starter_zips_are_complete_and_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            pack = Path(shutil.copytree(PACK, folder / "pack"))
            one = build(pack, folder / "one.zip", revision="a" * 40)
            two = build(pack, folder / "two.zip", revision="a" * 40)
            self.assertEqual(one.read_bytes(), two.read_bytes())
            with self.assertRaises(FileExistsError):
                build(pack, one, revision="a" * 40)
            with zipfile.ZipFile(one) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(
                    sum(n.endswith(".glb") for n in archive.namelist()), 16
                )
                self.assertEqual(
                    sum(n.endswith(".scn") for n in archive.namelist()), 16
                )
                self.assertIn("Source/gameplay_delivery.py", archive.namelist())
                self.assertIn("previews/index.html", archive.namelist())
                self.assertFalse(any(n.startswith("core/") for n in archive.namelist()))
            starter = build(
                pack, folder / "starter.zip", with_chamber=True, revision="a" * 40
            )
            with zipfile.ZipFile(starter) as archive:
                self.assertIsNone(archive.testzip())
                names = set(archive.namelist())
                self.assertTrue(
                    {
                        "Modules/pack.json",
                        "Modules/source.blend",
                        "Chamber/pack.json",
                        "Chamber/chamber-door-v1.glb",
                        "Chamber/chamber-loot-cache-v1.glb",
                    }
                    <= names
                )

    def test_packaging_keeps_the_recorded_authoring_revision_and_source_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            pack = Path(shutil.copytree(PACK, folder / "pack"))
            names = (
                "provenance.json",
                "consumer-intake.json",
                "preview-files.json",
                "previews/index.html",
            )
            before = {name: (pack / name).read_bytes() for name in names}
            build(pack, folder / "unchanged.zip")
            self.assertEqual(
                before, {name: (pack / name).read_bytes() for name in names}
            )


if __name__ == "__main__":
    unittest.main()
