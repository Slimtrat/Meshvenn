"""Native region identity metadata and immutable V1 -> V2 derivation tests.

The expected properties come from the public modular export contract; these
checks do not import or reproduce any downstream application's implementation.
"""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"))
import patchwork_runtime as legacy
import patchwork_runtime_v2 as current
from core.modular_character import ModularCharacterSpec


def binary_chunk(path):
    raw=Path(path).read_bytes()
    offset=12
    chunks=[]
    while offset<len(raw):
        length,kind=struct.unpack_from("<II",raw,offset)
        chunks.append((kind,raw[offset+8:offset+8+length]))
        offset+=8+length
    if len(chunks)!=2 or chunks[1][0]!=0x004E4942:raise AssertionError("Expected one complete embedded BIN")
    return chunks[1][1]


class PatchworkRuntimeV2BaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary=tempfile.TemporaryDirectory(prefix="patchwork-v2-tests-")
        cls.folder=Path(cls.temporary.name)/"v2"
        cls.manifest=current.build(cls.folder)
        cls.doc,cls.binary=legacy.read_glb(cls.folder/"character.glb")
        cls.parent_doc,cls.parent_binary=legacy.read_glb(current.PARENT/"character.glb")
        cls.parent_manifest=json.loads((current.PARENT/"manifest.json").read_bytes())

    @classmethod
    def tearDownClass(cls):cls.temporary.cleanup()

    def copied(self):
        temporary=tempfile.TemporaryDirectory(prefix="patchwork-v2-corruption-")
        self.addCleanup(temporary.cleanup)
        folder=Path(temporary.name)/"v2"
        shutil.copytree(self.folder,folder)
        return folder

    def corrupted(self,change):
        folder=self.copied()
        doc,binary=legacy.read_glb(folder/"character.glb")
        binary=bytearray(binary)
        change(doc,binary)
        raw=legacy.encode_glb(doc,binary)
        (folder/"character.glb").write_bytes(raw)
        manifest=json.loads((folder/"manifest.json").read_bytes())
        manifest["artifact"].update(sha256=hashlib.sha256(raw).hexdigest(),byte_length=len(raw))
        (folder/"manifest.json").write_bytes(current.manifest_bytes(manifest))
        return folder

    def test_namespace_package_and_direct_script_routes_produce_identical_assets(self):
        import importlib
        sys.path.insert(0,str(ROOT / "extensions/meshvenn_sketch/examples"))
        package=importlib.import_module("stytch_workshop.patchwork_runtime_v2")
        raw,manifest=package.construct()
        self.assertEqual(package.BASE_SHA,current.BASE_SHA)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),current.BASE_SHA)
        self.assertEqual(package.verify(self.folder),self.manifest)

    def test_existing_public_v1_contract_accepts_six_actual_regions_and_capabilities(self):
        envelope=self.doc["asset"]["extras"][legacy.KEY]
        spec=ModularCharacterSpec.from_dict(envelope["spec"])
        self.assertEqual(len(spec.regions),6)
        self.assertEqual(envelope,self.parent_doc["asset"]["extras"][legacy.KEY])
        self.assertEqual(spec.to_dict(),envelope["spec"])
        self.assertEqual(envelope["spec"]["capabilities"],spec.capabilities)
        self.assertTrue(spec.capabilities["modular_regions"])
        self.assertEqual(len(spec.sockets),8)
        self.assertEqual(sum(len(x) for x in spec.ownership.values()),17512)
        self.assertEqual(spec.coordinates.normalization.scale,1)
        self.assertFalse(spec.coordinates.normalization.normalized_height)
        self.assertEqual(current.validate_native_contract(self.doc),envelope)

    def test_all_twelve_node_identity_values_match_spec_and_resolved_owners(self):
        e=self.doc["asset"]["extras"][legacy.KEY]
        matches=[]
        for region in e["spec"]["regions"]:
            index=e["bindings"]["region_nodes"][region["id"]]
            node=self.doc["nodes"][index]
            self.assertEqual(node["name"],region["node_name"])
            self.assertEqual(node["extras"][current.REGION_ID],region["id"])
            self.assertEqual(node["extras"][current.REGION_ROLE],region["role"])
            self.assertEqual(node["skin"],e["bindings"]["skin"])
            matches.append(index)
        self.assertEqual(len(set(matches)),6)
        h=e["bindings"]["sockets"]["attach-head"]
        self.assertEqual(h["owner_region_node"],e["bindings"]["region_nodes"]["head"])
        self.assertEqual(self.doc["nodes"][h["parent_joint_node"]]["name"],"head")

    def test_only_the_two_public_identity_tags_are_added_to_the_six_nodes(self):
        normalized=deepcopy(self.doc)
        e=normalized["asset"]["extras"][legacy.KEY]
        changed=0
        for index in e["bindings"]["region_nodes"].values():
            previous=self.parent_doc["nodes"][index].get("extras",{})
            extras=normalized["nodes"][index]["extras"]
            for tag in (current.REGION_ID,current.REGION_ROLE):
                self.assertNotIn(tag,previous)
                del extras[tag];changed+=1
            self.assertEqual(extras,previous)
            if "extras" not in self.parent_doc["nodes"][index]:del normalized["nodes"][index]["extras"]
        self.assertEqual(changed,12)
        self.assertEqual(normalized,self.parent_doc)

    def test_complete_bin_including_uv2_and_original_native_skin_are_bit_identical(self):
        self.assertEqual(binary_chunk(self.folder/"character.glb"),binary_chunk(current.PARENT/"character.glb"))
        self.assertEqual(self.binary,self.parent_binary)
        for key in ("meshes","accessors","bufferViews","skins","materials","images","textures","samplers"):
            self.assertEqual(self.doc.get(key),self.parent_doc.get(key),key)
        self.assertEqual(len(self.doc["skins"][0]["joints"]),18)
        body=self.doc["meshes"][0]["primitives"][0]
        uv=legacy.read_accessor(self.doc,self.binary,body["attributes"]["TEXCOORD_1"])
        self.assertEqual(len(uv),3665)
        self.assertEqual(self.manifest["torso_uv2"],self.parent_manifest["torso_uv2"])
        self.assertEqual(sum(self.doc["accessors"][p["indices"]]["count"]//3 for m in self.doc["meshes"] for p in m["primitives"]),17512)

    def test_preexisting_node_extras_survive_identity_tag_derivation(self):
        parent=deepcopy(self.parent_doc)
        parent["nodes"][19]["extras"]={"test_only_authoring_provenance":{"opaque":"keep exact"}}
        result=current._with_identity_tags(parent)
        self.assertEqual(result["nodes"][19]["extras"]["test_only_authoring_provenance"],parent["nodes"][19]["extras"]["test_only_authoring_provenance"])
        self.assertNotIn(current.REGION_ID,parent["nodes"][19]["extras"])
        current.prove_metadata_only(parent,self.parent_binary,result,self.binary)

    def test_each_identity_tag_missing_on_each_region_is_rejected(self):
        e=self.doc["asset"]["extras"][legacy.KEY]
        for region,index in e["bindings"]["region_nodes"].items():
            for tag in (current.REGION_ID,current.REGION_ROLE):
                doc=deepcopy(self.doc);del doc["nodes"][index]["extras"][tag]
                with self.subTest(region=region,tag=tag),self.assertRaisesRegex(ValueError,tag):
                    current.validate_native_contract(doc)
            doc=deepcopy(self.doc);del doc["nodes"][index]["extras"]
            with self.subTest(region=region,tags="both"),self.assertRaises(ValueError):
                current.validate_native_contract(doc)

    def test_changed_role_or_region_identity_is_rejected(self):
        for tag in (current.REGION_ID,current.REGION_ROLE):
            doc=deepcopy(self.doc);doc["nodes"][19]["extras"][tag]="body-core"
            with self.subTest(tag=tag),self.assertRaisesRegex(ValueError,tag):
                current.validate_native_contract(doc)

    def test_region_tags_on_non_owner_nodes_are_rejected(self):
        doc=deepcopy(self.doc)
        doc["nodes"][0]["extras"]={current.REGION_ID:"head",current.REGION_ROLE:"head"}
        with self.assertRaisesRegex(ValueError,"outside.*owner"):
            current.validate_native_contract(doc)

    def test_bound_region_tags_cannot_be_swapped_between_owners(self):
        doc=deepcopy(self.doc)
        doc["nodes"][18]["extras"],doc["nodes"][19]["extras"]=doc["nodes"][19]["extras"],doc["nodes"][18]["extras"]
        with self.assertRaisesRegex(ValueError,"meshvenn_region_id"):
            current.validate_native_contract(doc)

    def test_v1_is_still_valid_legacy_but_cannot_claim_this_v2_profile(self):
        self.assertEqual(legacy.verify(current.PARENT),self.parent_manifest)
        with self.assertRaisesRegex(ValueError,"meshvenn_region_id"):
            current.validate_native_contract(self.parent_doc)
        folder=self.copied()
        (folder/"character.glb").write_bytes((current.PARENT/"character.glb").read_bytes())
        manifest=json.loads((folder/"manifest.json").read_bytes())
        manifest["artifact"].update(sha256=current.PARENT_BASE_SHA,byte_length=(folder/"character.glb").stat().st_size)
        (folder/"manifest.json").write_bytes(current.manifest_bytes(manifest))
        with self.assertRaisesRegex(ValueError,"meshvenn_region_id"):
            current.verify(folder)

    def test_complete_bin_tamper_cannot_be_hidden_by_rehashing_artifact(self):
        def change(doc,binary):binary[0]^=1
        folder=self.corrupted(change)
        with self.assertRaisesRegex(ValueError,"complete parent BIN"):
            current.verify(folder)

    def test_json_changes_outside_identity_tags_are_refused(self):
        for key,change in (
            ("transform",lambda d,b:d["nodes"][0].update(translation=[0,0,0])),
            ("material",lambda d,b:d["materials"][0].update(name="changed")),
            ("other_extra",lambda d,b:d["nodes"][19]["extras"].update(unrelated=True)),
        ):
            folder=self.corrupted(change)
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,"outside the twelve"):
                current.verify(folder)

    def test_existing_public_contract_requirements_are_not_relaxed_by_node_tags(self):
        cases=(
            lambda e:e["bindings"]["sockets"]["attach-head"].update(owner_region_node=18),
            lambda e:e["spec"]["coordinates"]["normalization"].update(scale=2),
            lambda e:e["spec"]["capabilities"].update(supported_socket_ids=[]),
            lambda e:e["spec"]["seams"].update(caps=["fake"]),
            lambda e:e["spec"]["ownership_source_sha256"].update(MeshvennScan="invalid"),
        )
        for index,change in enumerate(cases):
            doc=deepcopy(self.doc);change(doc["asset"]["extras"][legacy.KEY])
            with self.subTest(index=index),self.assertRaises(ValueError):current.validate_native_contract(doc)

    def test_v2_identities_and_provenance_are_immutable_and_deterministic(self):
        artifact,manifest=current.construct()
        self.assertEqual(legacy.digest(artifact),current.BASE_SHA)
        self.assertEqual(legacy.digest(current.manifest_bytes(manifest)),current.MANIFEST_SHA)
        self.assertEqual(current.verify(self.folder),manifest)
        self.assertEqual(manifest["pack_id"],current.PACK_ID)
        self.assertEqual(manifest["provenance"]["parent_runtime"]["sha256"],current.PARENT_BASE_SHA)
        self.assertEqual(manifest["provenance"]["parent_manifest"]["sha256"],current.PARENT_MANIFEST_SHA)
        self.assertEqual(manifest["provenance"]["parent_publication_commit"],current.PARENT_PUBLICATION_COMMIT)
        self.assertIsNone(manifest["baked_generation_number"])
        self.assertFalse(manifest["consumer_admission"])
        self.assertFalse(manifest["physical_contact_qualified"])
        with self.assertRaises(FileExistsError):current.build(self.folder)
        # Constructing V2 cannot rewrite or restamp its public parent.
        self.assertEqual(legacy.digest(current.PARENT/"character.glb"),current.PARENT_BASE_SHA)
        self.assertEqual(legacy.digest(current.PARENT/"manifest.json"),current.PARENT_MANIFEST_SHA)


if __name__=="__main__":unittest.main()
