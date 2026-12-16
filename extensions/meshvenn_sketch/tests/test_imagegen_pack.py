"""Image-derived assets must preserve source identity, uncertain cameras and real host receipts."""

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
from imagegen_delivery import verify
from build_stytch_imagegen_pack import build

PACK = ROOT / "example/v2/modules/StytchImagegenHarvestV1"


class ImagegenPackTests(unittest.TestCase):
    def copied(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "pack"
        shutil.copytree(PACK, folder)
        return folder

    def mutate(self, folder, name, change):
        path = folder / name
        value = json.loads(path.read_bytes())
        change(value)
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_actual_complete_image_derived_limb(self):
        pack = verify(PACK)
        self.assertEqual(pack["modules"][0]["replaces_region"], "left-arm")
        self.assertEqual(pack["verification_status"], "unknown")

    def test_changed_original_image_refused_before_native_execution(self):
        from imagegen_views import registered_views

        f = self.copied()
        path = f / "inputs/concept-sheet-v1.png"
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            registered_views(f / "inputs")
        with self.assertRaisesRegex(ValueError, "image changed"):
            verify(f)

    def test_generated_cameras_cannot_be_promoted(self):
        f = self.copied()
        self.mutate(
            f, "generation.json", lambda g: g["views"][0].update(camera_verified=True)
        )
        with self.assertRaisesRegex(ValueError, "certified"):
            verify(f)

    def test_relabelled_scene_does_not_inherit_receipt(self):
        f = self.copied()
        p = json.loads((f / "pack.json").read_bytes())
        record = p["modules"][0]["runtime_scene"]
        path = f / record["file"]
        path.write_bytes(path.read_bytes() + b"stale")
        record["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        (f / "pack.json").write_text(json.dumps(p), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Stale native"):
            verify(f)

    def test_lost_texture_receipt_refused(self):
        f = self.copied()
        self.mutate(
            f,
            "godot-validation.json",
            lambda g: g.update(runtime_texture_pixels_preserved=False),
        )
        with self.assertRaisesRegex(ValueError, "producer gate"):
            verify(f)

    def test_changed_region_mask_refused(self):
        f = self.copied()
        path = next((f / "reconstruction-masks").glob("*.png"))
        path.write_bytes(path.read_bytes() + b"tampered")
        with self.assertRaisesRegex(ValueError, "silhouette"):
            verify(f)

    def test_wrong_chain_or_replacement_refused(self):
        f = self.copied()
        self.mutate(
            f, "pack.json", lambda g: g["modules"][0].update(native_chain=["hand.L"])
        )
        with self.assertRaisesRegex(ValueError, "chain"):
            verify(f)

    def test_detached_or_hidden_module_not_deliverable(self):
        for name in ("style-validation.json", "visibility.json"):
            with self.subTest(name=name):
                f = self.copied()
                self.mutate(f, name, lambda g: g.update(passed=False))
                with self.assertRaisesRegex(ValueError, "Failed/stale"):
                    verify(f)

    def test_physics_not_inferred_from_appearance(self):
        f = self.copied()
        self.mutate(
            f, "pack.json", lambda g: g["modules"][0]["geometry"].update(mass_kg=10)
        )
        with self.assertRaisesRegex(ValueError, "physics"):
            verify(f)

    def test_registration_preserves_aspect_and_explicit_two_finger_correspondence(self):
        from imagegen_views import registered_views

        views = registered_views(PACK / "inputs")
        self.assertEqual(
            [v.id for v in views], ["front", "top", "back", "front-top-45"]
        )
        # Camera vertical span is sqrt(2), while its horizontal axis remains one.
        axes = views[-1].axes
        self.assertAlmostEqual(sum(map(abs, axes[0])), 1)
        self.assertAlmostEqual(sum(map(abs, axes[1])), 2**0.5)
        for view in views:
            all_pixels = view.mask(1190, 1495).values
            upper = view.mask(1190, 1495, region="upper-finger").values
            lower = view.mask(1190, 1495, region="lower-finger").values
            self.assertGreater(sum(upper), 100)
            self.assertGreater(sum(lower), 100)
            self.assertTrue(
                all(
                    not (a and b) and (not a or c) and (not b or c)
                    for a, b, c in zip(upper, lower, all_pixels)
                )
            )

    def test_archive_refuses_unqualified_consumer_acceptance(self):
        f = self.copied()
        self.mutate(f, "provenance.json", lambda p: p.update(consumer_admission=True))
        with self.assertRaisesRegex(ValueError, "acceptance"):
            build(f, f.parent / "invalid.zip")

    def test_archive_has_exact_bytes_editable_source_and_prompts(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = build(PACK, Path(temp) / "delivery.zip")
            with zipfile.ZipFile(archive) as z:
                hashes = json.loads(z.read("SHA256SUMS.json"))
                self.assertEqual(set(z.namelist()), set(hashes) | {"SHA256SUMS.json"})
                for name, sha in hashes.items():
                    self.assertEqual(
                        hashlib.sha256(z.read(name)).hexdigest(), sha, name
                    )
                for name in (
                    "source.blend",
                    "prompts.json",
                    "recipe.json",
                    "authoring/imagegen_author.py",
                    "inputs/concept-sheet-v1.png",
                ):
                    self.assertIn(name, hashes)
