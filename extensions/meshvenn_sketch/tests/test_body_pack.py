"""Qualification, invalid receipts and actual portable whole-limb delivery."""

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
from body_delivery import verify
from body_metadata import finalize
from build_stytch_body_pack import build

PACK = ROOT / "example/v2/modules/StytchBodyV1"


class BodyPackTests(unittest.TestCase):
    def copied(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "pack"
        shutil.copytree(PACK, folder)
        return folder

    def mutate(self, folder, file, change):
        path = folder / file
        doc = json.loads(path.read_bytes())
        change(doc)
        path.write_text(json.dumps(doc), encoding="utf-8")

    def test_prepare_without_an_untracked_empty_rigid_folder(self):
        from prepare_workshop_godot import prepare

        folder = self.copied()
        rigid = folder / "attachments"
        if rigid.exists():
            rigid.rmdir()
        project = prepare(folder, folder.parent / "project")
        self.assertTrue((project / "attachments").is_dir())
        self.assertTrue((project / "godot_body_assembly.gd").is_file())

    def test_exact_four_whole_regions(self):
        p = verify(PACK)
        self.assertEqual(
            {m["replaces_region"] for m in p["modules"]},
            {"left-arm", "right-arm", "left-leg", "right-leg"},
        )
        self.assertTrue(
            all(
                len(m["native_chain"]) == 3 and "attachment" not in m
                for m in p["modules"]
            )
        )

    def test_foreign_region_or_single_bone_rejected(self):
        f = self.copied()
        self.mutate(
            f,
            "pack.json",
            lambda p: p["modules"][0].update(
                replaces_region="right-arm", native_chain=["hand.L"]
            ),
        )
        with self.assertRaises(ValueError):
            verify(f)

    def test_relabelled_stale_scene_rejected(self):
        f = self.copied()
        p = json.loads((f / "pack.json").read_bytes())
        record = p["modules"][0]["runtime_scene"]
        file = f / record["file"]
        file.write_bytes(file.read_bytes() + b"stale")
        record["sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
        (f / "pack.json").write_text(json.dumps(p), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "per-limb"):
            verify(f)

    def test_missing_native_install_remove_receipt_rejected(self):
        f = self.copied()
        self.mutate(
            f,
            "godot-validation.json",
            lambda p: p["body_assembly"].update(original_state_preserved=False),
        )
        with self.assertRaisesRegex(ValueError, "install/remove"):
            verify(f)

    def test_missing_source_free_assembly_rejected(self):
        f = self.copied()
        self.mutate(
            f,
            "godot-validation.json",
            lambda p: p["runtime_body_assembly"].update(mask_checks=0),
        )
        with self.assertRaises(ValueError):
            verify(f)

    def test_rendered_original_limb_must_be_hidden(self):
        f = self.copied()
        self.mutate(
            f, "visibility.json", lambda p: p.update(replaced_regions_hidden=False)
        )
        with self.assertRaisesRegex(ValueError, "visibility"):
            verify(f)

    def test_actual_archive_reproducible_complete_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            a = build(PACK, Path(temp) / "a.zip")
            b = build(PACK, Path(temp) / "b.zip")
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(FileExistsError):
                build(PACK, a)
            with zipfile.ZipFile(a) as z:
                self.assertIn("godot_body_assembly.gd", z.namelist())
                self.assertIn("Source/body_designs.py", z.namelist())
                self.assertEqual(
                    len([n for n in z.namelist() if n.startswith("skinned/")]), 4
                )
                self.assertFalse(
                    any(
                        "TEST ONLY" in z.read(n).decode("utf-8", errors="ignore")
                        for n in z.namelist()
                        if n.endswith(".gd")
                    )
                )
                self.assertEqual(
                    z.read("provenance.json"), (PACK / "provenance.json").read_bytes()
                )

    def test_starter_keeps_replacements_equipment_props_separate(self):
        with tempfile.TemporaryDirectory() as temp:
            path = build(PACK, Path(temp) / "starter.zip", with_starter=True)
            with zipfile.ZipFile(path) as z:
                self.assertEqual(
                    len(json.loads(z.read("BodyModules/pack.json"))["modules"]), 4
                )
                self.assertEqual(
                    len(json.loads(z.read("Equipment/pack.json"))["modules"]), 8
                )
                self.assertIn("Chamber/pack.json", z.namelist())

    def test_saved_edits_do_not_inherit_original_input_rights(self):
        f = self.copied()
        self.mutate(
            f, "pack.json", lambda p: p.update(authoring_mode="saved-mesh-reexport")
        )
        finalize(f, "edited-input")
        p = json.loads((f / "provenance.json").read_bytes())
        self.assertIsNone(p["module_geometry_and_materials"]["license"])
        self.assertFalse(p["consumer_admission"])


if __name__ == "__main__":
    unittest.main()
