from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from meshvenn_collision import (
    SourceSnapshot,
    canonical_bytes,
    digest,
    load_verified,
    select_present,
    validate_document,
    write_new,
)
from meshvenn_collision.contracts import CONTRACT, FRAME, ABSENCE
from meshvenn_collision.geometry import convex


def fixture():
    source = SourceSnapshot(
        {
            "asset_sha256": hashlib.sha256(b"selected-glb").hexdigest(),
            "rig_id": "canonical-biped-v2",
            "rig_version": 2,
            "joint_rest_sha256": "a" * 64,
            "normalization": {
                "convention": "meshvenn-height-v1",
                "normalized_height": True,
                "target_height": 1.82,
                "scale": 0.03,
            },
        },
        {
            "chest": "body-core",
            "neck": "body-core",
            "hand.L": "left-arm",
            "foot.R": "right-leg",
        },
        ("root",),
        ("neck",),
    )
    proxies = [
        {
            "bone": name,
            "region": region,
            "role": "non-contact-helper" if name == "neck" else "surface",
            "bone_local_transform": [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0],
            "shape": {
                "kind": "convex",
                "points": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
            },
        }
        for name, region in source.bone_regions.items()
    ]
    document = {
        "contract": CONTRACT,
        "version": 1,
        "profile_id": "test-source-owned",
        "profile_version": 1,
        "source": deepcopy(source.identity),
        "frame": dict(FRAME),
        "absence_policy": dict(ABSENCE),
        "excluded_bones": ["root"],
        "proxies": proxies,
        "authoring": {
            "source_blend_sha256": "b" * 64,
            "face_ownership_sha256": "c" * 64,
            "recipe": "test-only",
        },
    }
    return source, document


class ContractTests(unittest.TestCase):
    def test_detaches_validated_geometry(self):
        source, doc = fixture()
        value = validate_document(doc, source)
        doc["proxies"][0]["shape"]["points"][0][0] = 100
        self.assertEqual(value["proxies"][0]["shape"]["points"][0][0], 0)

    def test_actual_bytes_and_external_identity(self):
        source, doc = fixture()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            asset, artifact = folder / "character.glb", folder / "collision.json"
            asset.write_bytes(b"selected-glb")
            sha = write_new(artifact, doc, source=source)
            self.assertEqual(sha, digest(artifact))
            self.assertEqual(
                load_verified(artifact, asset, artifact_sha256=sha, source=source), doc
            )
            with self.assertRaises(FileExistsError):
                write_new(artifact, doc, source=source)
            artifact.write_bytes(artifact.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "byte identity"):
                load_verified(artifact, asset, artifact_sha256=sha, source=source)
            artifact.write_bytes(canonical_bytes(doc))
            asset.write_bytes(b"different-glb")
            with self.assertRaisesRegex(ValueError, "GLB byte"):
                load_verified(artifact, asset, artifact_sha256=sha, source=source)

    def test_selected_glb_size_is_checked_before_hashing(self):
        source, doc = fixture()
        with tempfile.TemporaryDirectory() as folder:
            artifact = Path(folder) / "collision.json"
            sha = write_new(artifact, doc, source=source)
            actual_stat = Path.stat

            def file_stat(path, *args, **kwargs):
                if path.name == "oversized.glb":
                    return SimpleNamespace(st_size=256 * 1024 * 1024 + 1)
                return actual_stat(path, *args, **kwargs)

            with patch.object(Path, "stat", file_stat):
                with self.assertRaisesRegex(ValueError, "GLB byte budget"):
                    load_verified(
                        artifact,
                        Path(folder) / "oversized.glb",
                        artifact_sha256=sha,
                        source=source,
                    )

    def test_duplicate_json_keys_are_rejected_even_with_matching_hash(self):
        source, doc = fixture()
        with tempfile.TemporaryDirectory() as folder:
            asset, artifact = (
                Path(folder) / "asset.glb",
                Path(folder) / "collision.json",
            )
            asset.write_bytes(b"selected-glb")
            raw = canonical_bytes(doc).replace(
                b'"version": 1', b'"version": 1, "version": 1'
            )
            artifact.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
                load_verified(
                    artifact, asset, artifact_sha256=digest(artifact), source=source
                )

    def test_presence_is_distinct_from_damage(self):
        source, doc = fixture()
        complete = set(source.bone_regions.values())
        self.assertEqual(len(select_present(doc, source, complete)), 4)
        self.assertEqual(
            len(select_present(doc, source, complete)), 4
        )  # broken but still attached
        missing = select_present(doc, source, complete - {"left-arm"})
        self.assertEqual({p["bone"] for p in missing}, {"chest", "neck", "foot.R"})
        with self.assertRaisesRegex(ValueError, "Unknown anatomical"):
            select_present(doc, source, {"guessed-anatomy"})

    def test_source_roles_frame_and_shape_mutations_reject(self):
        source, doc = fixture()
        mutations = [
            lambda x: x.update(version=True),
            lambda x: x.update(mass=42),
            lambda x: x["source"].update(asset_sha256="d" * 64),
            lambda x: x["source"].update(joint_rest_sha256="d" * 64),
            lambda x: x["source"].update(rig_version=2.0),
            lambda x: x["source"]["normalization"].update(scale=1),
            lambda x: x["frame"].update(normalization_applied=True),
            lambda x: x["frame"].update(space="blender-bone-local"),
            lambda x: x["frame"].update(length_space="normalized-meters"),
            lambda x: x["absence_policy"].update(missing_region="retain"),
            lambda x: x["proxies"].append(deepcopy(x["proxies"][0])),
            lambda x: x["proxies"].pop(),
            lambda x: x["proxies"][0].update(bone="root"),
            lambda x: x["proxies"][0].update(region="left-arm"),
            lambda x: x["proxies"][1].update(role="surface"),
            lambda x: x["proxies"][2].update(role="non-contact-helper"),
            lambda x: x["proxies"][0]["bone_local_transform"].__setitem__(0, -1),
            lambda x: x["proxies"][0]["bone_local_transform"].__setitem__(4, 2),
            lambda x: x["proxies"][0]["bone_local_transform"].__setitem__(
                10, float("nan")
            ),
            lambda x: x["proxies"][0]["shape"].update(kind="compound"),
        ]
        for i, mutate in enumerate(mutations):
            with self.subTest(case=i):
                changed = deepcopy(doc)
                mutate(changed)
                with self.assertRaises(ValueError):
                    validate_document(changed, source)

    def test_nonzero_convex_volume_is_required_after_float32_conversion(self):
        source, doc = fixture()
        for points in (
            [[0, 0, 0]] * 4,
            [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]],
            [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, float("inf")]],
            [[0, 0, 0]] * 257,
            [
                [1e5, 1e5, 1e5],
                [1e5 + 0.001, 1e5, 1e5],
                [1e5, 1e5 + 0.001, 1e5],
                [1e5, 1e5, 1e5 + 0.001],
            ],
        ):
            with self.subTest(points=points[:4]):
                changed = deepcopy(doc)
                changed["proxies"][0]["shape"]["points"] = points
                with self.assertRaises(ValueError):
                    validate_document(changed, source)
        self.assertGreater(
            convex(doc["proxies"][0]["shape"]["points"])[
                "witness_tetrahedron_volume_native_cubed"
            ],
            0,
        )

    def test_explicit_primitive_dimensions(self):
        source, doc = fixture()
        for shape in (
            {"kind": "box", "size": [1, 2, 3]},
            {"kind": "sphere", "radius": 1},
            {"kind": "capsule", "radius": 1, "height": 3},
        ):
            doc["proxies"][0]["shape"] = shape
            validate_document(doc, source)
        for shape in (
            {"kind": "box", "size": [1, 0, 3]},
            {"kind": "sphere", "radius": True},
            {"kind": "capsule", "radius": 1, "height": 1},
            {"kind": "sphere", "radius": 1e-100},
            {"kind": "box", "size": [1, 1e-100, 1]},
            {"kind": "capsule", "radius": 1e-101, "height": 1e-100},
        ):
            doc["proxies"][0]["shape"] = shape
            with self.assertRaises(ValueError):
                validate_document(doc, source)


if __name__ == "__main__":
    unittest.main()
