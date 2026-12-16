"""Independent exact-body/UV2 corruption checks for the native runtime base."""

from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"))
import patchwork_runtime as runtime
from core.modular_character import ModularCharacterSpec


def encoded_rows(doc, binary, index):
    """Independent component-byte extractor, including stride/normalization metadata."""
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    columns = {"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
    width = {5120:1,5121:1,5122:2,5123:2,5125:4,5126:4}[a["componentType"]] * columns
    start = view.get("byteOffset",0) + a.get("byteOffset",0)
    stride = view.get("byteStride",width)
    return [binary[start+i*stride:start+i*stride+width] for i in range(a["count"])]


def indices(doc, binary, primitive):
    a = doc["accessors"][primitive["indices"]]
    fmt = {5121:"<B",5123:"<H",5125:"<I"}[a["componentType"]]
    return [struct.unpack(fmt, row)[0] for row in encoded_rows(doc,binary,primitive["indices"])]


def vecs(doc, binary, index):
    a = doc["accessors"][index]
    width = {"VEC2":2,"VEC3":3,"VEC4":4}[a["type"]]
    return [struct.unpack("<"+"f"*width,row) for row in encoded_rows(doc,binary,index)]


class PatchworkRuntimeBaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="patchwork-runtime-tests-")
        cls.folder = Path(cls.temporary.name) / "base"
        cls.manifest = runtime.build(cls.folder)
        cls.doc, cls.binary = runtime.read_glb(cls.folder / "character.glb")
        cls.before, cls.before_bin = runtime.read_glb(runtime.REFERENCE)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def copied(self):
        temporary = tempfile.TemporaryDirectory(prefix="patchwork-runtime-corruption-")
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name) / "base"
        shutil.copytree(self.folder, folder)
        return folder

    def corrupt_glb(self, folder, change):
        doc, binary = runtime.read_glb(folder / "character.glb")
        binary = bytearray(binary)
        change(doc,binary)
        raw = runtime.encode_glb(doc,binary)
        (folder / "character.glb").write_bytes(raw)
        manifest = json.loads((folder / "manifest.json").read_bytes())
        manifest["artifact"].update(sha256=hashlib.sha256(raw).hexdigest(),byte_length=len(raw))
        (folder / "manifest.json").write_text(json.dumps(manifest),encoding="utf-8")

    def test_native_v1_spec_and_six_unique_actual_bindings(self):
        contract = self.doc["asset"]["extras"][runtime.KEY]
        spec = ModularCharacterSpec.from_dict(contract["spec"])
        self.assertEqual(len(spec.regions),6)
        self.assertEqual(runtime.validate_contract(self.doc),contract)
        binding = contract["bindings"]
        self.assertEqual(tuple(binding["joint_nodes"]),runtime.NATIVE_NAMES)
        self.assertEqual(len(set(binding["region_nodes"].values())),6)
        self.assertEqual(set(binding["region_nodes"]),set(runtime.REGIONS))
        for region in spec.regions:
            node = self.doc["nodes"][binding["region_nodes"][region.id]]
            self.assertEqual(node["name"],region.node_name)
            self.assertEqual(node["skin"],binding["skin"])
        self.assertEqual(self.manifest["artifact"]["triangles"],17512)
        self.assertLess(self.manifest["artifact"]["triangles"],18000)

    def test_head_owned_socket_preserves_original_bone_and_trs(self):
        source, _ = runtime.read_glb(runtime.SOURCE)
        original = source["asset"]["extras"][runtime.KEY]["spec"]
        contract = self.doc["asset"]["extras"][runtime.KEY]
        for a,b in zip(original["sockets"],contract["spec"]["sockets"]):
            expected = deepcopy(a)
            if expected["id"] == "attach-head":
                expected["region_id"] = "head"
            self.assertEqual(expected,b)
        bindings = contract["bindings"]
        head = bindings["sockets"]["attach-head"]
        self.assertEqual(head["owner_region_node"],bindings["region_nodes"]["head"])
        self.assertEqual(self.doc["nodes"][head["parent_joint_node"]]["name"],"head")
        self.assertNotEqual(head["owner_region_node"],bindings["region_nodes"]["body-core"])

    def test_pinned_source_face_ownership_is_complete_and_exclusive(self):
        ownership = self.manifest["contract"]["spec"]["ownership"]["MeshvennScan"]
        partition = json.loads(runtime.PARTITION.read_bytes())
        self.assertEqual(len(ownership),17512)
        self.assertEqual(Counter(ownership)["head"],1134)
        self.assertEqual([i for i,x in enumerate(ownership) if x=="head"],partition["head_face_indices"])
        self.assertEqual(hashlib.sha256(runtime.PARTITION.read_bytes()).hexdigest(),runtime.PARTITION_SHA)
        for region,index in self.manifest["contract"]["bindings"]["region_nodes"].items():
            mesh=self.doc["meshes"][self.doc["nodes"][index]["mesh"]]
            self.assertEqual(sum(len(indices(self.doc,self.binary,p))//3 for p in mesh["primitives"]),ownership.count(region))

    def test_all_original_bin_bytes_and_descriptors_are_preserved(self):
        self.assertEqual(self.binary[:len(self.before_bin)],self.before_bin)
        for key in ("bufferViews","accessors"):
            self.assertEqual(self.doc[key][:len(self.before[key])],self.before[key])
        self.assertEqual(self.doc["nodes"],self.before["nodes"])
        self.assertEqual(self.doc["skins"],self.before["skins"])
        for key in ("materials","textures","images","samplers"):
            self.assertEqual(self.doc.get(key),self.before.get(key))
        source,sbin=runtime.read_glb(runtime.SOURCE)
        a=source["skins"][0]["inverseBindMatrices"]
        b=self.doc["skins"][0]["inverseBindMatrices"]
        self.assertEqual(encoded_rows(source,sbin,a),encoded_rows(self.doc,self.binary,b))
        for old,new in zip(source["skins"][0]["joints"],self.doc["skins"][0]["joints"]):
            self.assertEqual(source["nodes"][old],self.doc["nodes"][new])

    def test_non_uv2_components_match_bit_exact_at_every_triangle_corner(self):
        corners=0
        for oldmesh,newmesh in zip(self.before["meshes"],self.doc["meshes"]):
            for old,new in zip(oldmesh["primitives"],newmesh["primitives"]):
                oi,ni=indices(self.before,self.before_bin,old),indices(self.doc,self.binary,new)
                self.assertEqual(len(oi),len(ni))
                self.assertEqual(old.get("material"),new.get("material"))
                for name,index in old["attributes"].items():
                    oldrows=encoded_rows(self.before,self.before_bin,index)
                    newrows=encoded_rows(self.doc,self.binary,new["attributes"][name])
                    self.assertEqual([oldrows[i] for i in oi],[newrows[i] for i in ni],name)
                corners+=len(ni)
        self.assertEqual(corners,52536)

    def test_uv2_whole_triangle_mask_and_actual_front_chest_projection(self):
        primitive=self.doc["meshes"][0]["primitives"][0]
        points=vecs(self.doc,self.binary,primitive["attributes"]["POSITION"])
        uv=vecs(self.doc,self.binary,primitive["attributes"]["TEXCOORD_1"])
        self.assertEqual(len(points),len(uv))
        self.assertGreater(len(points),self.before["accessors"][0]["count"])
        self.assertTrue(all(math.isfinite(x) for value in uv for x in value))
        self.assertTrue(all("TEXCOORD_1" not in mesh["primitives"][0]["attributes"] for mesh in self.doc["meshes"][1:]))
        ix=indices(self.doc,self.binary,primitive)
        front=masked=0
        triangles=[]
        cx=self.manifest["torso_uv2"]["spine_x_m"]
        # B289 is already in native metre rest-space; independent raw POSITION
        # projection differs from skin-world evaluation by <5e-6 in UV units.
        for start in range(0,len(ix),3):
            tri=[points[i] for i in ix[start:start+3]]
            us=[uv[i] for i in ix[start:start+3]]
            a,b,c=tri
            u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
            n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
            facing=n[2]/math.sqrt(sum(x*x for x in n))>.25
            if facing:
                front+=1
                triangles.append(us)
                for p,t in zip(tri,us):
                    self.assertAlmostEqual(t[0],.5+(p[0]-cx)/.16,delta=1e-4)
                    self.assertAlmostEqual(t[1],.5-(p[1]-1.245)/.054,delta=1e-4)
            else:
                masked+=1
                self.assertEqual(us,[(2.,2.)]*3)
        self.assertEqual((front,masked),(2216,3514))
        # Independent point-in-triangle coverage at every corner/edge/interior
        # of the requested badge rectangle, rather than a count-only receipt.
        hits=0
        for j in range(5):
            for i in range(9):
                p=(i/8,j/4)
                def inside(t):
                    signs=[(t[(k+1)%3][0]-t[k][0])*(p[1]-t[k][1])-(t[(k+1)%3][1]-t[k][1])*(p[0]-t[k][0]) for k in range(3)]
                    return min(signs)>=-1e-7 or max(signs)<=1e-7
                hits+=any(inside(t) for t in triangles)
        self.assertEqual(hits,45)

    def test_skin_equivalence_under_test_only_compound_palettes(self):
        # Different noncommuting per-joint rotations/translations, applied by an
        # independent CPU LBS evaluator. No claim about physics or GPU pixels.
        import random
        for seed in (17,42,103):
            r=random.Random(seed)
            palettes=[]
            for _ in range(18):
                a,b,c=[r.uniform(-.8,.8) for _ in range(3)]
                sx,cx=math.sin(a),math.cos(a);sy,cy=math.sin(b),math.cos(b);sz,cz=math.sin(c),math.cos(c)
                palettes.append(((cy*cz,cz*sx*sy-cx*sz,sx*sz+cx*cz*sy,r.uniform(-.2,.2)),
                                 (cy*sz,cx*cz+sx*sy*sz,cx*sy*sz-cz*sx,r.uniform(-.2,.2)),
                                 (-sy,cy*sx,cx*cy,r.uniform(-.2,.2))))
            def posed(doc,binary,p):
                attrs=p["attributes"]
                ps=vecs(doc,binary,attrs["POSITION"])
                ws=vecs(doc,binary,attrs["WEIGHTS_0"])
                a=doc["accessors"][attrs["JOINTS_0"]]
                js=[struct.unpack("<"+({5121:"B",5123:"H"}[a["componentType"]])*4,row) for row in encoded_rows(doc,binary,attrs["JOINTS_0"])]
                out=[]
                for pos,joints,weights in zip(ps,js,ws):
                    value=[]
                    for row in range(3):
                        value.append(sum(w*(sum(palettes[j][row][k]*pos[k] for k in range(3))+palettes[j][row][3]) for j,w in zip(joints,weights)))
                    out.append(tuple(value))
                return [out[i] for i in indices(doc,binary,p)]
            for oldmesh,newmesh in zip(self.before["meshes"],self.doc["meshes"]):
                for old,new in zip(oldmesh["primitives"],newmesh["primitives"]):
                    self.assertEqual(posed(self.before,self.before_bin,old),posed(self.doc,self.binary,new))

    def test_builder_is_deterministic_and_will_not_overwrite(self):
        data,manifest=runtime.construct()
        self.assertEqual(data,(self.folder/"character.glb").read_bytes())
        self.assertEqual(manifest,self.manifest)
        self.assertEqual(runtime.verify(self.folder),self.manifest)
        with self.assertRaises(FileExistsError):runtime.build(self.folder)
        self.assertIsNone(manifest["baked_generation_number"])
        self.assertFalse(manifest["consumer_admission"])

    def test_bad_reference_sha_rejected_before_output(self):
        folder=self.copied();bad=folder/"bad-reference.glb"
        bad.write_bytes(runtime.REFERENCE.read_bytes()+b"tampered")
        out=folder/"must-not-exist"
        with self.assertRaisesRegex(ValueError,"B289 reference SHA256"):
            runtime.build(out,reference=bad)
        self.assertFalse(out.exists())

    def test_stale_source_or_partition_sha_is_rejected(self):
        folder=self.copied()
        for key,path in (("source",runtime.SOURCE),("partition",runtime.PARTITION)):
            bad=folder/(key+".bin");bad.write_bytes(path.read_bytes()+b"tampered")
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,"SHA256"):
                runtime.construct(**{key:bad})

    def test_missing_head_node_is_rejected(self):
        d=deepcopy(self.doc);d["nodes"][19]["name"]="MissingHead"
        with self.assertRaisesRegex(ValueError,"Missing.*head"):runtime.validate_contract(d)

    def test_duplicate_region_and_body_alias_are_rejected(self):
        for mutate in (
            lambda s:s["regions"].append(deepcopy(s["regions"][1])),
            lambda s:s["regions"][1].update(node_name="Cloth_body_core"),
        ):
            d=deepcopy(self.doc);mutate(d["asset"]["extras"][runtime.KEY]["spec"])
            with self.assertRaises(ValueError):runtime.validate_contract(d)

    def test_old_47bc_binding_indices_cannot_be_reused(self):
        d=deepcopy(self.doc)
        d["asset"]["extras"][runtime.KEY]["bindings"]["region_nodes"]["right-arm"]=21
        with self.assertRaisesRegex(ValueError,"bindings differ"):runtime.validate_contract(d)

    def test_wrong_head_owner_is_rejected(self):
        d=deepcopy(self.doc);e=d["asset"]["extras"][runtime.KEY]
        e["bindings"]["sockets"]["attach-head"]["owner_region_node"]=18
        with self.assertRaisesRegex(ValueError,"bindings differ"):runtime.validate_contract(d)

    def test_artifact_tamper_cannot_inherit_receipt_even_after_rehash(self):
        folder=self.copied()
        def change(doc,binary):
            view=doc["bufferViews"][doc["accessors"][0]["bufferView"]]
            binary[view["byteOffset"]]^=1
        self.corrupt_glb(folder,change)
        with self.assertRaisesRegex(ValueError,"exact pinned production output"):runtime.verify(folder)

    def test_uv2_nan_and_finite_wrong_projection_are_rejected(self):
        for value in (float("nan"),.123):
            folder=self.copied()
            def change(doc,binary):
                a=doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_1"]
                view=doc["bufferViews"][doc["accessors"][a]["bufferView"]]
                struct.pack_into("<f",binary,view["byteOffset"],value)
            self.corrupt_glb(folder,change)
            with self.subTest(value=value),self.assertRaises(ValueError):runtime.verify(folder)

    def test_sidecar_claims_and_source_identity_must_match_actual_derivation(self):
        for key,mutate in (
            ("source",lambda m:m["provenance"]["source_character"].update(sha256="0"*64)),
            ("partition",lambda m:m["provenance"]["source_partition"].update(sha256="0"*64)),
            ("admission",lambda m:m.update(consumer_admission=True)),
            ("verification",lambda m:m.update(verification_status="verified")),
            ("physics",lambda m:m.update(physical_contact_qualified=True)),
            ("serial",lambda m:m.update(baked_generation_number=42)),
        ):
            folder=self.copied();m=json.loads((folder/"manifest.json").read_bytes());mutate(m)
            (folder/"manifest.json").write_text(json.dumps(m),encoding="utf-8")
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,"manifest/contract/provenance"):
                runtime.verify(folder)


if __name__ == "__main__":
    unittest.main()
