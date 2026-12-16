"""Cosmetic appearance identities, exact generation text, tampering and badge raster proof."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"
sys.path.insert(0, str(TOOLS))
from torso_appearance import (
    GLYPHS,
    prepare_appearance,
    render_serial_badge,
    serial_text,
)


def synthetic_catalog(folder):
    folder = Path(folder)
    (folder / "inputs").mkdir(parents=True)
    records = []
    for index, color in enumerate(((230, 220, 190), (20, 35, 60), (110, 30, 50))):
        path = folder / "inputs" / (f"base-{index}.png")
        Image.new("RGB", (8, 8), color).save(path)
        records.append(
            dict(
                id=f"material-{index}",
                file=path.relative_to(folder).as_posix(),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                roughness=0.8 - index * 0.1,
            )
        )
    path = folder / "inputs/wear.png"
    Image.new("L", (8, 8), 180).save(path)
    catalog = dict(
        contract="meshvenn.sketch.torso-appearance",
        version=1,
        catalog_id="test-only-torso",
        textures=records,
        wear_mask=dict(
            file="inputs/wear.png", sha256=hashlib.sha256(path.read_bytes()).hexdigest()
        ),
    )
    path = folder / "catalog.json"
    path.write_text(json.dumps(catalog), encoding="utf-8")
    return path


class TorsoAppearanceTests(unittest.TestCase):
    def fixture(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        return folder, synthetic_catalog(folder)

    def test_real_catalog_images_match_their_pinned_hashes(self):
        record = prepare_appearance(
            ROOT / "example/v2/appearance/StytchTorsoV1/catalog.json", 42, "stytch"
        )
        self.assertEqual(record["serial_text"], "#0042")
        self.assertIn(
            record["record_id"], ("canvas-cream", "canvas-night", "leather-wine")
        )
        self.assertEqual(len(record["albedo"]["pixel_sha256_rgba8"]), 64)

    def test_actual_patchwork_examples_preserve_serial_and_show_wear(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from generate_dummy_variant import verify_wear_comparison

        folder = ROOT / "example/v2/appearance/StytchTorsoV1/examples"
        proof = verify_wear_comparison(
            folder / "0042-clean", folder / "0042-worn-half", folder / "0042-worn-full"
        )
        self.assertTrue(proof["passed"])
        self.assertEqual(proof["frames"][1]["protected_serial_max_rgb8_error"], 0)
        self.assertGreater(proof["frames"][1]["mean_changed_rgb8"], 2)
        records = [
            json.loads((folder / name / "generation.json").read_bytes())["appearance"]
            for name in ("0042-clean", "0043-wine", "0044-cream")
        ]
        self.assertEqual(
            {r["record_id"] for r in records},
            {"canvas-night", "canvas-cream", "leather-wine"},
        )

    def test_explicit_generation_number_and_seed_required(self):
        _, path = self.fixture()
        for number in (None, 0, -1, True, 42.0, "42"):
            with self.subTest(number=number), self.assertRaises(ValueError):
                prepare_appearance(path, number, 1)
        for seed in (None, True, [], 1.5, ""):
            with self.subTest(seed=seed), self.assertRaises(ValueError):
                prepare_appearance(path, 1, seed)
        with self.assertRaises(TypeError):
            prepare_appearance(path, 1)

    def test_seed_and_generation_choose_reproducibly_without_a_ledger(self):
        _, path = self.fixture()
        first = prepare_appearance(path, 42, 123)
        self.assertEqual(first, prepare_appearance(path, 42, 123))
        self.assertNotEqual(
            first["selection_sha256"],
            prepare_appearance(path, 42, "123")["selection_sha256"],
        )
        identities = [prepare_appearance(path, n, 123) for n in range(1, 33)]
        self.assertGreater(len({p["record_id"] for p in identities}), 1)
        self.assertGreater(len({tuple(p["uv_tiling"]) for p in identities}), 1)
        self.assertEqual(len({p["appearance_id"] for p in identities}), 32)

    def test_cosmetic_damage_does_not_change_badge_identity_or_image_choices(self):
        _, path = self.fixture()
        clean = prepare_appearance(path, 42, 1, 0)
        worn = prepare_appearance(path, 42, 1, 1)
        self.assertEqual(
            {k: v for k, v in clean.items() if k != "damage_visual"},
            {k: v for k, v in worn.items() if k != "damage_visual"},
        )
        for value in (True, -0.01, 1.01, float("nan"), float("inf"), None, "0.5"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                prepare_appearance(path, 42, 1, value)

    def test_cosmetic_transfer_is_explicit_and_never_uses_gameplay_health(self):
        _, path = self.fixture()
        record = prepare_appearance(path, 42, 1, 1)
        self.assertEqual(record["damage_transfer"], "base-patina-plus-scaled-mask-v1")
        self.assertEqual(record["damage_transfer_coefficients"]["base_patina"], 0.25)
        self.assertNotIn("health", record)
        self.assertTrue(record["cosmetic_only"])

    def test_all_catalog_pngs_are_checked_even_when_not_selected(self):
        folder, path = self.fixture()
        selected = prepare_appearance(path, 42, 1)["albedo"]["file"]
        other = next(
            p
            for p in (folder / "inputs").glob("base-*.png")
            if p.relative_to(folder).as_posix() != selected
        )
        other.write_bytes(other.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            prepare_appearance(path, 42, 1)

    def test_catalog_cannot_escape_or_duplicate_material_records(self):
        _, path = self.fixture()
        original = json.loads(path.read_bytes())
        changed = json.loads(path.read_bytes())
        changed["textures"][0]["file"] = "../private.png"
        path.write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "relative"):
            prepare_appearance(path, 42, 1)
        original["textures"].append(original["textures"][0])
        path.write_text(json.dumps(original), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unique"):
            prepare_appearance(path, 42, 1)

    def test_generation_text_never_truncates_or_uses_a_model_version(self):
        for number, text in (
            (1, "#0001"),
            (42, "#0042"),
            (9999, "#9999"),
            (10000, "#10000"),
            (123456789, "#123456789"),
        ):
            self.assertEqual(serial_text(number), text)

    def test_raster_contains_exact_readable_monospace_digits_and_opaque_alpha(self):
        folder, _ = self.fixture()
        record = render_serial_badge(42, folder / "badge.png")
        image = Image.open(folder / "badge.png").convert("RGBA")
        self.assertEqual(image.size, (320, 96))
        self.assertEqual(image.getextrema()[3], (255, 255))
        self.assertEqual(
            record["pixel_sha256_rgba8"], hashlib.sha256(image.tobytes()).hexdigest()
        )
        text = "#0042"
        scale = 8
        left = (320 - (len(text) * 6 - 1) * scale) // 2
        top = (96 - 7 * scale) // 2
        for index, char in enumerate(text):
            for y, row in enumerate(GLYPHS[char]):
                for x, value in enumerate(row):
                    dark = image.getpixel(
                        (left + (index * 6 + x) * scale + 4, top + y * scale + 4)
                    )[:3] == (23, 40, 61)
                    self.assertEqual(dark, value == "1")

    def test_long_serial_badge_grows_and_existing_outputs_are_immutable(self):
        folder, _ = self.fixture()
        short = render_serial_badge(9999, folder / "short.png")
        long = render_serial_badge(10000, folder / "long.png")
        self.assertGreater(long["width"], short["width"])
        self.assertEqual(long["serial_text"], "#10000")
        raw = (folder / "short.png").read_bytes()
        with self.assertRaises(FileExistsError):
            render_serial_badge(42, folder / "short.png")
        self.assertEqual((folder / "short.png").read_bytes(), raw)


def run_native_smoke(godot, output):
    """Explicit extra host check on a synthetic TEST ONLY UV2 mesh, no consumer claim."""
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh native torso proof directory")
    project = output / "project"
    project.mkdir(parents=True)
    catalog = synthetic_catalog(project)
    input_data = {}
    for number in (42, 43):
        input_data[f"appearance{number}"] = prepare_appearance(
            catalog, number, "test-only", 0
        )
        badge = render_serial_badge(number, project / f"badge{number}.png")
        badge.pop("output_path")
        input_data[f"badge{number}"] = badge
    (project / "test-input.json").write_text(json.dumps(input_data), encoding="utf-8")
    (project / "project.godot").write_text(
        'config_version=5\n[application]\nconfig/name="TEST ONLY torso cosmetic proof"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n',
        encoding="utf-8",
    )
    for source, name in (
        (TOOLS / "godot_torso_appearance.gd", "torso.gd"),
        (
            ROOT / "extensions/meshvenn_sketch/tests/godot_torso_appearance_smoke.gd",
            "check.gd",
        ),
    ):
        shutil.copy2(source, project / name)

    def stage(name, folder, mode, marker):
        result = subprocess.run(
            [
                str(Path(godot).resolve()),
                "--headless",
                "--path",
                str(folder),
                "--script",
                "check.gd",
                "--",
                mode,
            ],
            cwd=folder,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        log = result.stdout + "\n" + result.stderr
        (output / (name + ".log")).write_text(log, encoding="utf-8")
        if (
            result.returncode
            or marker not in log
            or "SCRIPT ERROR:" in log
            or "ERROR:" in log
        ):
            raise RuntimeError(name + " failed: " + log[-2000:])

    stage("native", project, "build", "TORSO APPEARANCE NATIVE PASS")
    isolated = output / "source-free"
    isolated.mkdir()
    for name in ("project.godot", "torso.gd", "check.gd", "compiled-torso.scn"):
        shutil.copy2(project / name, isolated / name)
    stage("source-free", isolated, "runtime", "TORSO APPEARANCE SOURCE-FREE PASS")
    return output


def run_template_guard_smoke(blender, output):
    """Real Blender pre-bake template byte/snapshot negatives; source images stay fixed."""
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Choose a fresh template guard proof directory")
    output.mkdir(parents=True)
    source = ROOT / "example/v2/modules/StytchPatchworkLibraryV1"
    catalog = ROOT / "example/v2/appearance/StytchTorsoV1/catalog.json"
    record = prepare_appearance(catalog, 42, "stytch")
    badge = render_serial_badge(42, output / "serial-badge.png")
    badge.pop("output_path")
    (output / "prepared.json").write_text(
        json.dumps({**record, "badge": badge}), encoding="utf-8"
    )
    manifest = json.loads((source / "pack.json").read_bytes())
    bad = output / "tampered-template"
    bad.mkdir()
    shutil.copy2(source / "source.blend", bad / "source.blend")
    with (bad / "source.blend").open("ab") as file:
        file.write(b"tampered template bytes")
    (bad / "pack.json").write_text(json.dumps(manifest), encoding="utf-8")
    arguments = [
        str(Path(blender).resolve()),
        "--background",
        "--threads",
        "4",
        "--factory-startup",
        "--disable-autoexec",
        "--python-exit-code",
        "1",
        "--python",
        str(TOOLS / "torso_apply.py"),
        "--",
        "--pack",
        str(bad),
        "--catalog-folder",
        str(catalog.parent),
        "--prepared",
        str(output / "prepared.json"),
        "--output",
        str(output / "must-not-bake"),
    ]
    result = subprocess.run(
        arguments,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )
    log = result.stdout + "\n" + result.stderr
    (output / "tampered-before-open.log").write_text(log, encoding="utf-8")
    if (
        result.returncode == 0
        or "Source template bytes changed before open" not in log
        or "Read blend:" in log
        or (output / "must-not-bake").exists()
    ):
        raise RuntimeError("Altered source was not rejected before open/bake")
    # The positive template is opened and its snapshot read, without rebaking images.
    probe = output / "source-snapshot-check.py"
    probe.write_text(
        "import sys,json\nfrom pathlib import Path\nsys.path.insert(0,"
        + repr(str(TOOLS))
        + ")\nfrom torso_apply import load_pinned_template\nfolder=Path("
        + repr(str(source))
        + ")\npack=json.loads((folder/'pack.json').read_bytes())\nload_pinned_template(folder,pack)\nprint('PINNED TEMPLATE POSITIVE PASS')\npack['target']['source_snapshot_sha256']='0'*64\ntry:load_pinned_template(folder,pack)\nexcept ValueError as exc:\n    assert 'snapshot differs' in str(exc)\n    print('STALE NATIVE SNAPSHOT NEGATIVE PASS')\nelse:raise RuntimeError('Altered source snapshot accepted')\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        arguments[: arguments.index("--python") + 1] + [str(probe)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )
    log = result.stdout + "\n" + result.stderr
    (output / "positive-and-snapshot.log").write_text(log, encoding="utf-8")
    if (
        result.returncode
        or "PINNED TEMPLATE POSITIVE PASS" not in log
        or "STALE NATIVE SNAPSHOT NEGATIVE PASS" not in log
    ):
        raise RuntimeError("Native template snapshot guard failed")
    return output


if __name__ == "__main__":
    unittest.main()
