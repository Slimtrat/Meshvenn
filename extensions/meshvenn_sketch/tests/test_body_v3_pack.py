"""Latest dummy, actual engine provenance and distinct V3 portable delivery."""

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
sys.path.insert(0, str(ROOT / "lib"))
from body_delivery import verify
from body_metadata import finalize
from build_stytch_body_pack import build
from engine_shapes import EngineShapes
from meshvenn_engine import EngineError
from body_v3_catalog import TARGET_SHA, SOURCE_SHA

PACK = ROOT / "example/v2/modules/StytchBodyV3"


class BodyV3Tests(unittest.TestCase):
    def copied(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "pack"
        shutil.copytree(PACK, folder)
        return folder

    def mutate(self, folder, name, change):
        path = folder / name
        doc = json.loads(path.read_bytes())
        change(doc)
        path.write_text(json.dumps(doc), encoding="utf-8")

    def test_exact_latest_dummy_and_real_whole_limbs(self):
        p = verify(PACK)
        self.assertEqual(p["target"]["character_sha256"], TARGET_SHA)
        self.assertEqual(p["target"]["source_sha256"], SOURCE_SHA)
        self.assertTrue(
            all(n.startswith("Cloth_") for n in p["target"]["region_nodes"].values())
        )
        self.assertEqual(len(p["modules"]), 4)
        self.assertTrue(
            all(
                m["replaces_region"] == m["owner_region"]
                and len(m["native_chain"]) == 3
                for m in p["modules"]
            )
        )

    def test_old_dummy_is_not_silently_substituted(self):
        f = self.copied()
        self.mutate(
            f,
            "pack.json",
            lambda p: p["target"].update(
                character_sha256="58bb85ca53f4bc437b7eb62777ea2d25aeb84aee7b46c4a53f837a507f89849b"
            ),
        )
        with self.assertRaises(ValueError):
            verify(f)

    def test_missing_engine_action_cannot_claim_generated_geometry(self):
        f = self.copied()
        self.mutate(f, "engine-generation.json", lambda p: p["calls"].pop())
        p = json.loads((f / "pack.json").read_bytes())
        p["engine_generation"]["sha256"] = hashlib.sha256(
            (f / "engine-generation.json").read_bytes()
        ).hexdigest()
        (f / "pack.json").write_text(json.dumps(p), encoding="utf-8")
        with self.assertRaises(ValueError):
            verify(f)

    def test_detached_parts_reject_despite_native_success(self):
        f = self.copied()
        self.mutate(f, "style-validation.json", lambda p: p.update(passed=False))
        with self.assertRaises(ValueError):
            verify(f)

    def test_profile_bounds_fail_before_dispatch(self):
        engine = EngineShapes(ROOT / "missing.dll", sys.executable, ROOT)
        invalid = [
            [],
            [(0, 0.2, 0.2, 0, 0), (0, 0.2, 0.2, 0, 0)],
            [(0, float("nan"), 0.2, 0, 0), (1, 0.2, 0.2, 0, 0)],
            [(0, 0.6, 0.2, 0, 0), (1, 0.2, 0.2, 0, 0)],
        ]
        for profile in invalid:
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                engine.loft("test", profile)
        self.assertEqual(engine.calls, [])

    def test_missing_native_host_has_no_primitive_fallback(self):
        engine = EngineShapes(ROOT / "missing.dll", sys.executable, ROOT)
        with self.assertRaises(EngineError) as raised:
            engine.loft("test", [(0, 0.08, 0.08, 0, 0), (1, 0.08, 0.08, 0, 0)])
        self.assertEqual(raised.exception.code, "native_unavailable")
        self.assertEqual(engine.calls, [])

    def test_starter_uses_latest_dummy_and_keeps_old_equipment_out(self):
        with tempfile.TemporaryDirectory() as temp:
            zpath = build(PACK, Path(temp) / "starter.zip", with_starter=True)
            with zipfile.ZipFile(zpath) as z:
                self.assertEqual(
                    hashlib.sha256(z.read("Dummy/character.glb")).hexdigest(),
                    TARGET_SHA,
                )
                self.assertEqual(
                    hashlib.sha256(z.read("Dummy/source.blend")).hexdigest(), SOURCE_SHA
                )
                self.assertEqual(
                    len(json.loads(z.read("BodyModules/pack.json"))["modules"]), 4
                )
                self.assertIn("Chamber/pack.json", z.namelist())
                self.assertFalse(any(n.startswith("Equipment/") for n in z.namelist()))

    def test_archive_has_actual_profiles_and_preserves_provenance(self):
        with tempfile.TemporaryDirectory() as temp:
            a = build(PACK, Path(temp) / "a.zip")
            b = build(PACK, Path(temp) / "b.zip")
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(FileExistsError):
                build(PACK, a)
            with zipfile.ZipFile(a) as z:
                self.assertEqual(
                    len([n for n in z.namelist() if n.startswith("drawings/")]), 17
                )
                self.assertIn("engine-generation.json", z.namelist())
                self.assertIn("Source/engine_shapes.py", z.namelist())
                self.assertEqual(
                    z.read("provenance.json"), (PACK / "provenance.json").read_bytes()
                )

    def test_edited_inputs_do_not_receive_original_rights(self):
        f = self.copied()
        self.mutate(
            f, "pack.json", lambda p: p.update(authoring_mode="saved-mesh-reexport")
        )
        finalize(f, "edited-source")
        p = json.loads((f / "provenance.json").read_bytes())
        self.assertIsNone(p["module_geometry_and_materials"]["license"])
        self.assertIn("edited", p["module_geometry_and_materials"]["origin"])


if __name__ == "__main__":
    unittest.main()
