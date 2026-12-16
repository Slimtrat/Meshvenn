"""Concrete corruptions must not inherit the patchwork library's real producer receipts."""

from copy import deepcopy
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"))
from style_library_delivery import (
    verify,
    validate_style_sets,
    glb_document,
    check_profile,
)

PACK = ROOT / "example/v2/modules/StytchPatchworkLibraryV1"


class StyleLibraryTests(unittest.TestCase):
    def copied(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "pack"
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

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def mutate(self, folder, name, change):
        value = self.read(folder, name)
        change(value)
        self.write(folder, name, value)

    @staticmethod
    def module(pack, id="amethyst-arm-l-v1"):
        return next(m for m in pack["modules"] if m["id"] == id)

    @staticmethod
    def replace_glb(path, change):
        doc, binary = glb_document(path.read_bytes())
        change(doc)
        payload = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
        payload += b" " * (-len(payload) % 4)
        body = (
            struct.pack("<II", len(payload), 0x4E4F534A)
            + payload
            + struct.pack("<II", len(binary), 0x004E4942)
            + binary
        )
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, len(body) + 12) + body)

    def test_real_ten_modules_five_style_groups_and_five_presets(self):
        p = verify(PACK)
        self.assertEqual(len(p["modules"]), 10)
        self.assertEqual(len(p["style_sets"]), 5)
        self.assertEqual(len(p["presets"]), 5)
        self.assertEqual(p["verification_status"], "unknown")
        self.assertTrue(all(g["gameplay_bonus"] is None for g in p["style_sets"]))

    def test_group_contract_accepts_three_real_known_members(self):
        modules = [
            dict(id=id, replaces_region=region, set_id="future")
            for id, region in (
                ("head", "head"),
                ("arm", "left-arm"),
                ("leg", "right-leg"),
            )
        ]
        groups = [
            dict(
                set_id="future", module_ids=["head", "arm", "leg"], gameplay_bonus=None
            )
        ]
        self.assertEqual(validate_style_sets(groups, modules), [3])
        groups[0]["module_ids"].append("unknown")
        with self.assertRaises(ValueError):
            validate_style_sets(groups, modules)

    def test_changed_module_bytes_refused(self):
        f = self.copied()
        m = self.module(self.read(f, "pack.json"))
        path = f / m["skinned"]["file"]
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaises(ValueError):
            verify(f)

    def test_valid_rehashed_glb_cannot_reuse_old_runtime_receipt(self):
        f = self.copied()
        p = self.read(f, "pack.json")
        m = self.module(p)
        path = f / m["skinned"]["file"]
        self.replace_glb(
            path, lambda d: d["asset"].update(generator="new-valid-source-identity")
        )
        m["skinned"]["sha256"] = self.sha(path)
        m["runtime_scene"]["source_sha256"] = m["skinned"]["sha256"]
        self.write(f, "pack.json", p)
        with self.assertRaisesRegex(ValueError, "per-module native"):
            verify(f)

    def test_rehashed_runtime_cannot_reuse_old_proof(self):
        f = self.copied()
        p = self.read(f, "pack.json")
        m = self.module(p)
        path = f / m["runtime_scene"]["file"]
        path.write_bytes(path.read_bytes() + b"changed-runtime")
        m["runtime_scene"]["sha256"] = self.sha(path)
        self.write(f, "pack.json", p)
        with self.assertRaisesRegex(ValueError, "per-module native"):
            verify(f)

    def test_rehashed_gray_texture_cannot_replace_actual_embedded_color(self):
        f = self.copied()
        p = self.read(f, "pack.json")
        record = self.module(p)["appearance"]["surface_albedo"][0]["texture"]
        path = f / record["file"]
        source = Image.open(BytesIO(path.read_bytes())).convert("RGBA")
        gray = ImageOps.grayscale(source).convert("RGBA")
        gray.putalpha(source.getchannel("A"))
        self.assertNotEqual(source.tobytes(), gray.tobytes())
        gray.save(path)
        record["sha256"] = self.sha(path)
        record["pixel_sha256_rgba8"] = hashlib.sha256(gray.tobytes()).hexdigest()
        self.write(f, "pack.json", p)
        with self.assertRaisesRegex(ValueError, "GLB color pixels"):
            verify(f)

    def test_wrong_surface_or_pixel_receipt_refused(self):
        for kind in ("surface", "pixels"):
            with self.subTest(kind=kind):
                f = self.copied()

                def change(p):
                    rows = self.module(p, "celestial-head-imagegen-v1")["appearance"][
                        "surface_albedo"
                    ]
                    if kind == "surface":
                        rows[1]["surface"] = rows[0]["surface"]
                    else:
                        rows[0]["texture"]["pixel_sha256_rgba8"] = "0" * 64

                self.mutate(f, "pack.json", change)
                with self.assertRaises(ValueError):
                    verify(f)

    def test_derived_reference_cannot_be_rehashed_to_new_shape(self):
        f = self.copied()
        p = self.read(f, "pack.json")
        r = p["target"]["assembly_reference"]
        path = f / r["file"]
        self.replace_glb(
            path, lambda d: d["asset"].update(generator="modified-reference")
        )
        r["sha256"] = self.sha(path)
        self.write(f, "pack.json", p)
        with self.assertRaises(ValueError):
            verify(f)

    def test_derived_route_and_runtime_reference_are_exact(self):
        for field, value in (
            ("native_reference_route", "original-consumer-character"),
            ("runtime_native_reference_sha256", "0" * 64),
        ):
            with self.subTest(field=field):
                f = self.copied()
                self.mutate(
                    f, "godot-validation.json", lambda p: p.update({field: value})
                )
                with self.assertRaises(ValueError):
                    verify(f)

    def test_presence_counts_cannot_drop_head_states(self):
        for field in ("owner_presence_checks", "runtime_owner_presence_checks"):
            with self.subTest(field=field):
                f = self.copied()
                self.mutate(
                    f, "godot-validation.json", lambda p: p.update({field: 160})
                )
                with self.assertRaises(ValueError):
                    verify(f)

    def test_every_preset_needs_exact_selected_modules_and_torso_state(self):
        for field, value in (
            ("torso_visibility_preserved", False),
            ("same_region_conflict_rejected", False),
            ("modules", ["unknown"]),
        ):
            with self.subTest(field=field):
                f = self.copied()
                self.mutate(
                    f,
                    "godot-validation.json",
                    lambda p: p["runtime_body_assembly"]["presets"][0].update(
                        {field: value}
                    ),
                )
                with self.assertRaises(ValueError):
                    verify(f)

    def test_missing_native_texture_or_missing_region_negative_cannot_pass(self):
        for field in (
            "runtime_texture_pixels_preserved",
            "runtime_texture_negative_verified",
            "runtime_missing_region_negative_verified",
        ):
            with self.subTest(field=field):
                f = self.copied()
                self.mutate(
                    f, "godot-validation.json", lambda p: p.update({field: False})
                )
                with self.assertRaises(ValueError):
                    verify(f)

    def test_preset_cannot_equip_two_heads_or_unknown_member(self):
        for ids in (
            ["artisan-head-imagegen-v1", "celestial-head-imagegen-v1"],
            ["unknown", "celestial-leg-l-v1"],
        ):
            with self.subTest(ids=ids):
                f = self.copied()
                self.mutate(
                    f, "pack.json", lambda p: p["presets"][0].update(module_ids=ids)
                )
                with self.assertRaises(ValueError):
                    verify(f)

    def test_unknown_third_style_member_and_inferred_bonus_refused(self):
        for kind in ("third", "bonus"):
            with self.subTest(kind=kind):
                f = self.copied()

                def change(p):
                    if kind == "third":
                        p["style_sets"][0]["module_ids"].append(
                            "unqualified-new-module"
                        )
                    else:
                        p["style_sets"][0]["gameplay_bonus"] = {"jump": 2}

                self.mutate(f, "pack.json", change)
                with self.assertRaises(ValueError):
                    verify(f)

    def test_duplicate_catalogue_identity_refused(self):
        f = self.copied()
        self.mutate(
            f, "pack.json", lambda p: p["modules"][1].update(id=p["modules"][0]["id"])
        )
        with self.assertRaises(ValueError):
            verify(f)

    def test_declared_profile_and_original_snapshot_are_pinned(self):
        for kind in ("profile", "snapshot"):
            with self.subTest(kind=kind):
                f = self.copied()

                def change(p):
                    if kind == "profile":
                        p["target"]["joint_profile"]["head"]["world"][0][3] += 0.1
                    else:
                        p["target"]["source_snapshot_sha256"] = "0" * 64

                self.mutate(f, "pack.json", change)
                with self.assertRaises(ValueError):
                    verify(f)

    def test_actual_glb_rest_and_inverse_bind_cannot_be_relabelled(self):
        p = self.read(PACK, "pack.json")
        doc, binary = glb_document(
            (PACK / p["target"]["assembly_reference"]["file"]).read_bytes()
        )
        profile = p["target"]["joint_profile"]
        changed = deepcopy(doc)
        bone = changed["skins"][0]["joints"][1]
        node = changed["nodes"][bone]
        if "matrix" in node:
            node["matrix"][12] += 0.1
        else:
            node.setdefault("translation", [0, 0, 0])[0] += 0.1
        with self.assertRaises(ValueError):
            check_profile(changed, binary, profile)
        accessor = doc["accessors"][doc["skins"][0]["inverseBindMatrices"]]
        view = doc["bufferViews"][accessor["bufferView"]]
        raw = bytearray(binary)
        offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        struct.pack_into("<f", raw, offset + 12 * 4, 99.0)
        with self.assertRaises(ValueError):
            check_profile(doc, raw, profile)

    def test_two_head_proofs_cannot_be_replaced_by_one(self):
        f = self.copied()
        reports = self.read(f, "head-partitions.json")
        self.write(f, "head-partitions.json", reports[:1])
        with self.assertRaises(ValueError):
            verify(f)

    def test_head_source_identity_gap_and_pose_coverage_are_bound(self):
        for kind in ("source", "gap", "poses", "negative"):
            with self.subTest(kind=kind):
                f = self.copied()

                def change(reports):
                    seam = reports[1]
                    if kind == "source":
                        seam["source_blend_sha256"] = "0" * 64
                    elif kind == "gap":
                        seam["max_lower_seam_gap_m"] = 0.01
                    elif kind == "poses":
                        seam["pose_probes"] = seam["pose_probes"][:1]
                    else:
                        seam["synthetic_negative_weights"] = True

                self.mutate(f, "head-partitions.json", change)
                with self.assertRaises(ValueError):
                    verify(f)

    def test_original_partition_cannot_be_rehashed_after_change(self):
        f = self.copied()
        self.mutate(
            f, "reference-partition.json", lambda p: p["head_face_indices"].pop()
        )
        self.mutate(
            f,
            "pack.json",
            lambda p: p["target"]["assembly_reference"].update(
                partition_sha256=self.sha(f / "reference-partition.json")
            ),
        )
        with self.assertRaises(ValueError):
            verify(f)

    def test_missing_native_evidence_is_failure_without_skip(self):
        f = self.copied()
        (f / "godot-validation.json").unlink()
        with self.assertRaises(ValueError):
            verify(f)

    def test_asset_or_native_acceptance_cannot_be_promoted(self):
        for kind in ("asset", "native"):
            with self.subTest(kind=kind):
                f = self.copied()
                if kind == "asset":
                    self.mutate(
                        f, "pack.json", lambda p: p.update(verification_status="pass")
                    )
                else:
                    self.mutate(
                        f,
                        "godot-validation.json",
                        lambda p: p.update(consumer_admission=True),
                    )
                with self.assertRaises(ValueError):
                    verify(f)

    def test_physics_not_inferred_and_nonfinite_errors_are_refused(self):
        for kind in ("physics", "nonfinite"):
            with self.subTest(kind=kind):
                f = self.copied()
                if kind == "physics":
                    self.mutate(
                        f,
                        "pack.json",
                        lambda p: self.module(p)["geometry"].update(mass_kg=10),
                    )
                else:
                    self.mutate(
                        f,
                        "validation.json",
                        lambda p: p["modules"][0].update(reimport_error_m=float("nan")),
                    )
                with self.assertRaises(ValueError):
                    verify(f)
