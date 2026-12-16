"""Reject corrupted assembled deliveries without laundering their old host receipts."""

from copy import deepcopy
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"))
from character_set_delivery import verify

PACK = ROOT / "example/v2/modules/StytchImagegenCharacterSetV1"
TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"
SOURCE_SHA = "cfb09d64305b4cb15e817c3c3e9caa8bc12a2c34dbe2bb40f90556acd92d7267"


class CharacterSetPackTests(unittest.TestCase):
    def copied(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name) / "pack"
        shutil.copytree(PACK, folder)
        return folder

    @staticmethod
    def read(folder, name):
        return json.loads((folder / name).read_bytes())

    @staticmethod
    def write(folder, name, value):
        (folder / name).write_text(
            json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n"
        )

    def mutate(self, folder, name, change):
        value = self.read(folder, name)
        change(value)
        self.write(folder, name, value)

    @staticmethod
    def module(pack, region):
        return next(m for m in pack["modules"] if m["replaces_region"] == region)

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def alter_partition_and_rehash(self, folder, change):
        self.mutate(folder, "reference-partition.json", change)
        self.mutate(
            folder,
            "pack.json",
            lambda p: p["target"]["assembly_reference"].update(
                partition_sha256=self.sha(folder / "reference-partition.json")
            ),
        )

    def test_complete_real_four_region_delivery_keeps_torso_independent(self):
        pack = verify(PACK)
        self.assertEqual(len(pack["modules"]), 4)
        self.assertEqual(len({m["id"] for m in pack["modules"]}), 4)
        self.assertEqual(
            {m["replaces_region"] for m in pack["modules"]},
            {"head", "left-arm", "left-leg", "right-leg"},
        )
        self.assertEqual(pack["target"]["character_sha256"], TARGET_SHA)
        self.assertEqual(pack["target"]["source_sha256"], SOURCE_SHA)
        self.assertNotEqual(
            pack["target"]["region_nodes"]["head"],
            pack["target"]["region_nodes"]["body-core"],
        )
        for module in pack["modules"]:
            self.assertEqual(module["category"], "replacement")
            self.assertEqual(module["owner_region"], module["replaces_region"])
            self.assertIsNone(module["socket_id"])
            self.assertNotIn("attachment", module)

    def test_duplicate_module_cannot_stand_in_for_missing_leg(self):
        folder = self.copied()

        def duplicate(pack):
            head = deepcopy(self.module(pack, "head"))
            index = next(
                i
                for i, m in enumerate(pack["modules"])
                if m["replaces_region"] == "left-leg"
            )
            pack["modules"][index] = head

        self.mutate(folder, "pack.json", duplicate)
        with self.assertRaises(ValueError):
            verify(folder)

    def test_duplicate_id_cannot_reuse_another_module_receipt(self):
        folder = self.copied()
        self.mutate(
            folder,
            "pack.json",
            lambda p: self.module(p, "left-leg").update(
                id=self.module(p, "head")["id"]
            ),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_head_node_cannot_alias_torso(self):
        folder = self.copied()
        self.mutate(
            folder,
            "pack.json",
            lambda p: p["target"]["region_nodes"].update(
                head=p["target"]["region_nodes"]["body-core"]
            ),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_foreign_character_or_saved_source_identity_refused(self):
        for key in ("character_sha256", "source_sha256"):
            with self.subTest(key=key):
                folder = self.copied()
                self.mutate(
                    folder, "pack.json", lambda p: p["target"].update({key: "0" * 64})
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_derived_reference_bytes_must_match_declared_fingerprint(self):
        folder = self.copied()
        reference = self.read(folder, "pack.json")["target"]["assembly_reference"]
        path = folder / reference["file"]
        path.write_bytes(path.read_bytes() + b"changed-derived-preview")
        with self.assertRaises(ValueError):
            verify(folder)

    def test_rehashed_derived_reference_requires_new_native_receipt(self):
        folder = self.copied()
        reference = self.read(folder, "pack.json")["target"]["assembly_reference"]
        path = folder / reference["file"]
        path.write_bytes(path.read_bytes() + b"changed-derived-preview")
        self.mutate(
            folder,
            "pack.json",
            lambda p: p["target"]["assembly_reference"].update(sha256=self.sha(path)),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_derived_reference_cannot_claim_foreign_source_or_admission(self):
        for field, value in (
            ("source_character_sha256", "0" * 64),
            ("consumer_admission", True),
        ):
            with self.subTest(field=field):
                folder = self.copied()
                self.mutate(
                    folder,
                    "pack.json",
                    lambda p: p["target"]["assembly_reference"].update({field: value}),
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_source_free_native_route_cannot_impersonate_original_character(self):
        folder = self.copied()
        self.mutate(
            folder,
            "godot-validation.json",
            lambda n: n.update(native_reference_route="original-consumer-character"),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_rehashed_runtime_does_not_inherit_previous_module_proof(self):
        folder = self.copied()
        record = self.module(self.read(folder, "pack.json"), "head")["runtime_scene"]
        path = folder / record["file"]
        path.write_bytes(path.read_bytes() + b"changed-compiled-material-or-skin")
        self.mutate(
            folder,
            "pack.json",
            lambda p: self.module(p, "head")["runtime_scene"].update(
                sha256=self.sha(path)
            ),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_sixteen_state_limb_receipts_cannot_stand_in_for_head_presence(self):
        for field in ("owner_presence_checks", "runtime_owner_presence_checks"):
            with self.subTest(field=field):
                folder = self.copied()
                self.mutate(
                    folder, "godot-validation.json", lambda n: n.update({field: 64})
                )
                with self.assertRaises(ValueError):
                    verify(folder)
        for key in ("body_assembly", "runtime_body_assembly"):
            with self.subTest(assembly=key):
                folder = self.copied()
                self.mutate(
                    folder,
                    "godot-validation.json",
                    lambda n: n[key].update(mask_checks=64),
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_body_must_remain_visible_when_head_presence_changes(self):
        for key in ("body_assembly", "runtime_body_assembly"):
            with self.subTest(assembly=key):
                folder = self.copied()
                self.mutate(
                    folder,
                    "godot-validation.json",
                    lambda n: n[key].update(torso_visibility_preserved=False),
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_texture_loss_or_absent_negative_texture_receipt_refused(self):
        for key in (
            "module_texture_pixels_preserved",
            "runtime_texture_pixels_preserved",
            "runtime_texture_negative_verified",
        ):
            with self.subTest(gate=key):
                folder = self.copied()
                self.mutate(
                    folder, "godot-validation.json", lambda n: n.update({key: False})
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_surface_indices_cannot_duplicate_one_colored_material(self):
        folder = self.copied()

        def duplicate_surface(pack):
            surfaces = self.module(pack, "head")["appearance"]["surface_albedo"]
            self.assertGreaterEqual(
                len(surfaces),
                2,
                "Head must check both generated material and the native collar",
            )
            surfaces[1]["surface"] = surfaces[0]["surface"]

        self.mutate(folder, "pack.json", duplicate_surface)
        with self.assertRaises(ValueError):
            verify(folder)

    def test_pixel_fingerprint_cannot_be_relabelled_without_requalification(self):
        folder = self.copied()
        self.mutate(
            folder,
            "pack.json",
            lambda p: self.module(p, "left-arm")["appearance"]["surface_albedo"][0][
                "texture"
            ].update(pixel_sha256_rgba8="0" * 64),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_grayscale_texture_rehash_cannot_launder_original_color_receipt(self):
        from PIL import Image, ImageOps

        folder = self.copied()
        pack = self.read(folder, "pack.json")
        record = self.module(pack, "left-arm")["appearance"]["surface_albedo"][0][
            "texture"
        ]
        path = folder / record["file"]
        original = Image.open(BytesIO(path.read_bytes())).convert("RGBA")
        grayscale = ImageOps.grayscale(original).convert("RGBA")
        grayscale.putalpha(original.getchannel("A"))
        self.assertNotEqual(
            original.tobytes(),
            grayscale.tobytes(),
            "The test must actually remove generated color",
        )
        grayscale.save(path)
        record["sha256"] = self.sha(path)
        record["pixel_sha256_rgba8"] = hashlib.sha256(grayscale.tobytes()).hexdigest()
        self.write(folder, "pack.json", pack)
        with self.assertRaises(ValueError):
            verify(folder)

    def test_partition_bytes_cannot_change_without_new_identity(self):
        folder = self.copied()
        path = folder / "reference-partition.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            verify(folder)

    def test_rehashed_partition_cannot_inherit_old_collar_geometry_proof(self):
        folder = self.copied()
        self.alter_partition_and_rehash(folder, lambda p: p["head_face_indices"].pop())
        with self.assertRaises(ValueError):
            verify(folder)

    def test_partition_cannot_claim_original_source_was_modified(self):
        folder = self.copied()
        self.alter_partition_and_rehash(
            folder, lambda p: p.update(original_source_modified=True)
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_collar_proof_must_bind_actual_source_and_head_glb(self):
        for key in ("source_blend_sha256", "module_glb_sha256"):
            with self.subTest(field=key):
                folder = self.copied()
                self.mutate(
                    folder,
                    "character-partition.json",
                    lambda p: p.update({key: "0" * 64}),
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_negative_collar_control_cannot_be_accepted_as_positive_evidence(self):
        for key in ("synthetic_negative_weights", "synthetic_negative_offset"):
            with self.subTest(field=key):
                folder = self.copied()
                self.mutate(
                    folder,
                    "character-partition.json",
                    lambda p: p.update({key: True, "passed": True}),
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_large_seam_gap_cannot_be_hidden_by_passed_boolean(self):
        folder = self.copied()
        self.mutate(
            folder,
            "character-partition.json",
            lambda p: p.update(max_lower_seam_gap_m=0.01, passed=True),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_missing_head_neck_pose_probes_cannot_reuse_old_success(self):
        folder = self.copied()
        self.mutate(
            folder,
            "character-partition.json",
            lambda p: p.update(pose_probes=p["pose_probes"][:1], passed=True),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_head_cut_cannot_be_relabelled_after_native_qualification(self):
        folder = self.copied()
        self.mutate(
            folder,
            "pack.json",
            lambda p: self.module(p, "head")["reference_seam"].update(cut_z=1.48),
        )
        with self.assertRaises(ValueError):
            verify(folder)

    def test_native_inertia_or_gameplay_collision_not_inferred_from_appearance(self):
        for field, value in (("mass_kg", 5.0), ("collision_shape", {"kind": "convex"})):
            with self.subTest(field=field):
                folder = self.copied()
                self.mutate(
                    folder,
                    "pack.json",
                    lambda p: self.module(p, "head")["geometry"].update({field: value}),
                )
                with self.assertRaises(ValueError):
                    verify(folder)

    def test_generated_view_set_cannot_be_promoted_to_verified_asset(self):
        folder = self.copied()
        self.mutate(folder, "pack.json", lambda p: p.update(verification_status="pass"))
        with self.assertRaises(ValueError):
            verify(folder)
