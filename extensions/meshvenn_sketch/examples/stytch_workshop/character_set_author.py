"""Assemble image-derived modules on one immutable native rig, outside the engine."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROOT = next(
    (
        p
        for p in HERE.parents
        if (p / "extensions/meshvenn_sketch").is_dir() and (p / "example/v2").is_dir()
    ),
    None,
)
sys.path.insert(0, str(HERE))
import author
import glb
from reference_regions import prepare

PACK_ID = "stytch-imagegen-character-set-v1"
TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"
REGIONS = ["left-arm", "right-arm", "left-leg", "right-leg", "head"]


def save(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def export_selection(objects, rig, path):
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    for obj in [*objects, rig]:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    result = bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_animations=False,
        export_apply=False,
        export_def_bones=False,
        export_rest_position_armature=True,
        export_current_frame=True,
        export_extras=False,
        export_yup=True,
        export_skins=True,
    )
    if result != {"FINISHED"}:
        raise RuntimeError("Set GLB export cancelled")


def weld_import_seams(obj):
    """Restore shared topology split by GLB UV islands; retain every corner UV/normal."""
    old = obj.data
    weights = [
        tuple(
            sorted(
                (obj.vertex_groups[g.group].name, g.weight)
                for g in v.groups
                if g.weight > 0
            )
        )
        for v in old.vertices
    ]
    lookup = {}
    points = []
    rows = []
    remap = []
    for vertex, row in zip(old.vertices, weights):
        key = (
            tuple(round(c, 8) for c in vertex.co),
            tuple((n, round(w, 8)) for n, w in row),
        )
        if key not in lookup:
            lookup[key] = len(points)
            points.append(vertex.co.copy())
            rows.append(row)
        remap.append(lookup[key])
    data = bpy.data.meshes.new(obj.name + ".SharedTopology")
    faces = [[remap[v] for v in p.vertices] for p in old.polygons]
    if any(len(set(f)) < 3 for f in faces):
        raise ValueError("Import seam merge would collapse a face")
    data.from_pydata(points, [], faces)
    data.update()
    for mat in old.materials:
        data.materials.append(mat)
    for layer in old.uv_layers:
        uv = data.uv_layers.new(name=layer.name)
        for p, q in zip(old.polygons, data.polygons):
            for a, b in zip(p.loop_indices, q.loop_indices):
                uv.data[b].uv = layer.data[a].uv
    for p, q in zip(old.polygons, data.polygons):
        q.material_index = p.material_index
        q.use_smooth = p.use_smooth
    data.normals_split_custom_set([n.vector for n in old.corner_normals])
    obj.data = data
    for group in list(obj.vertex_groups):
        obj.vertex_groups.remove(group)
    for name in sorted({n for row in rows for n, w in row}):
        obj.vertex_groups.new(name=name)
    for i, row in enumerate(rows):
        for name, w in row:
            obj.vertex_groups[name].add([i], w, "REPLACE")
    return dict(
        import_vertices=len(old.vertices),
        restored_vertices=len(points),
        preserved_corner_uvs=True,
        preserved_corner_normals=True,
    )


def add_native_collar(obj, source, spec):
    owners = spec["ownership"][source.name]
    faces = [
        p
        for p in source.data.polygons
        if owners[p.index] == "body-core" and 1.45 <= p.center.z < 1.53
    ]
    used = sorted({v for p in faces for v in p.vertices})
    old = obj.data
    offset = len(old.vertices)
    mapping = {v: offset + i for i, v in enumerate(used)}
    data = bpy.data.meshes.new(obj.name + ".WithExactNativeCollar")
    data.from_pydata(
        [v.co for v in old.vertices] + [source.data.vertices[v].co for v in used],
        [],
        [list(p.vertices) for p in old.polygons]
        + [[mapping[v] for v in p.vertices] for p in faces],
    )
    data.update()
    for material in [*old.materials, *source.data.materials]:
        data.materials.append(material)
    uv = data.uv_layers.new(name=source.data.uv_layers.active.name)
    for p, q in zip(old.polygons, data.polygons):
        q.material_index = p.material_index
        q.use_smooth = p.use_smooth
        for a, b in zip(p.loop_indices, q.loop_indices):
            uv.data[b].uv = old.uv_layers.active.data[a].uv
    for p, q in zip(faces, list(data.polygons)[len(old.polygons) :]):
        q.material_index = len(old.materials) + p.material_index
        q.use_smooth = p.use_smooth
        for a, b in zip(p.loop_indices, q.loop_indices):
            uv.data[b].uv = source.data.uv_layers.active.data[a].uv
    data.normals_split_custom_set(
        [n.vector for n in old.corner_normals]
        + [source.data.corner_normals[i].vector for p in faces for i in p.loop_indices]
    )
    weights = [
        [(obj.vertex_groups[g.group].name, g.weight) for g in v.groups]
        for v in old.vertices
    ]
    weights.extend(
        [
            [
                (source.vertex_groups[g.group].name, g.weight)
                for g in source.data.vertices[v].groups
            ]
            for v in used
        ]
    )
    obj.data = data
    for group in list(obj.vertex_groups):
        obj.vertex_groups.remove(group)
    for name in sorted({name for row in weights for name, w in row if w > 0}):
        obj.vertex_groups.new(name=name)
    for i, row in enumerate(weights):
        for name, weight in row:
            if weight > 0:
                obj.vertex_groups[name].add([i], weight, "REPLACE")
    selected = {p.index for p in faces}
    head = {
        p.index
        for p in source.data.polygons
        if owners[p.index] == "body-core" and p.center.z >= 1.45
    }
    torso = {
        p.index
        for p in source.data.polygons
        if owners[p.index] == "body-core" and p.center.z < 1.45
    }
    top = head - selected
    vertices = lambda indices: {
        v for i in indices for v in source.data.polygons[i].vertices
    }
    lower = sorted(vertices(selected) & vertices(torso))
    upper = sorted(vertices(selected) & vertices(top))
    return dict(
        source_face_indices=sorted(selected),
        source_to_module_vertices={str(k): v for k, v in mapping.items()},
        lower_source_vertices=lower,
        upper_source_vertices=upper,
        collar_vertex_indices=list(mapping.values()),
        generated_vertex_count=offset,
        generated_face_count=len(old.polygons),
        cut_z=1.45,
        top_z=1.53,
        topology="Two intentional exact native rims; generated head remains closed; upper rim overlaps inside generated head",
    )


def module_geometry(obj):
    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    world = [(p.x, p.z, -p.y) for p in points]
    low = [min(p[i] for p in world) for i in range(3)]
    high = [max(p[i] for p in world) for i in range(3)]
    return dict(
        frame="normalized-gltf-world-rest",
        bounds_min_m=low,
        bounds_max_m=high,
        dimensions_m=[b - a for a, b in zip(low, high)],
        triangles=sum(len(p.vertices) - 2 for p in obj.data.polygons),
        primitives=len({p.material_index for p in obj.data.polygons}),
        mass_kg=None,
        collision_shape=None,
    )


def run(inputs, output):
    if ROOT is None:
        raise ValueError("Fresh assembly requires source checkout")
    if output.exists():
        raise FileExistsError("Choose a fresh assembled set")
    paths = [Path(p).resolve() for p in inputs]
    incoming = []
    for folder in paths:
        pack = json.loads((folder / "pack.json").read_bytes())
        if pack["target"]["character_sha256"] != TARGET_SHA:
            raise ValueError("Foreign module target")
        for module in pack["modules"]:
            if module["replaces_region"] not in (
                "head",
                "left-arm",
                "left-leg",
                "right-leg",
            ):
                raise ValueError("Unexpected replacement")
            record = module["skinned"]
            path = folder / record["file"]
            if glb.digest(path) != record["sha256"]:
                raise ValueError("Incoming module bytes changed")
            doc, binary = glb.read(path)
            glb.check_rig(doc, binary, pack["target"]["joint_profile"])
            incoming.append((folder, module, path))
    if len(incoming) != 4 or {m[1]["replaces_region"] for m in incoming} != {
        "head",
        "left-arm",
        "left-leg",
        "right-leg",
    }:
        raise ValueError("Exactly four complementary modules required")
    target_folder = ROOT / "example/v2/modular/StytchDummyClothJoints"
    if glb.digest(target_folder / "character.glb") != TARGET_SHA:
        raise ValueError("Reference changed")
    bpy.ops.wm.open_mainfile(
        filepath=str(target_folder / "source.blend"), use_scripts=False
    )
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    spec = json.loads((target_folder / "authoring.json").read_bytes())
    nodes = prepare(source, rig, spec, split_head=True)
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    native = [bpy.data.objects[n] for n in nodes.values()]
    export_selection(native, rig, output / "reference-preview.glb")
    for obj in native:
        obj.select_set(False)
    doc, binary = glb.read(target_folder / "character.glb")
    profile = glb.joint_profile(doc, binary)
    assembly_reference = dict(
        file="reference-preview.glb",
        sha256=glb.digest(output / "reference-preview.glb"),
        source_character_sha256=TARGET_SHA,
        route="producer-preview-exact-face-partition",
        consumer_admission=False,
    )
    partition = json.loads(bpy.context.scene["meshvenn_head_preview_partition"])
    save(output / "reference-partition.json", partition)
    assembly_reference["partition_sha256"] = glb.digest(
        output / "reference-partition.json"
    )
    target = dict(
        character_sha256=TARGET_SHA,
        source_sha256=glb.digest(target_folder / "source.blend"),
        coordinates=spec["coordinates"],
        sockets=spec["sockets"],
        joint_profile=profile,
        source_snapshot_sha256=snapshot,
        region_nodes=nodes,
        assembly_reference=assembly_reference,
    )
    modules = []
    objects = []
    for folder, original, path in incoming:
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=True)
        added = set(bpy.context.scene.objects) - before
        meshes = [o for o in added if o.type == "MESH"]
        if len(meshes) != 1:
            raise ValueError("Incoming module is not one mesh")
        obj = meshes[0]
        matrix = source.matrix_world.inverted() @ obj.matrix_world
        obj.parent = None
        obj.data.transform(matrix)
        obj.matrix_world = source.matrix_world.copy()
        for modifier in obj.modifiers:
            if modifier.type != "ARMATURE":
                raise ValueError("Unexpected incoming modifier")
            modifier.object = rig
        for extra in added - {obj}:
            bpy.data.objects.remove(extra, do_unlink=True)
        obj.name = original["id"]
        weld = weld_import_seams(obj)
        module = {
            k: deepcopy(v)
            for k, v in original.items()
            if k not in ("skinned", "runtime_scene", "geometry", "appearance")
        }
        module["import_seam_restore"] = weld
        module["source_module"] = dict(
            pack_id=json.loads((folder / "pack.json").read_bytes())["pack_id"],
            glb_sha256=original["skinned"]["sha256"],
        )
        if module["replaces_region"] == "head":
            module["reference_seam"] = add_native_collar(obj, source, spec)
            module["native_chain"] = ["spine", "chest", "neck", "head"]
        obj["meshvenn_workshop_module"] = json.dumps(module, sort_keys=True)
        out = output / "skinned" / (module["id"] + ".glb")
        author.export_module(obj, rig, out)
        d, b = glb.read(out)
        glb.check_rig(d, b, profile)
        glb.module_metadata(
            out,
            {
                **module,
                "contract": "meshvenn.sketch.module-asset",
                "version": 1,
                "target_character_sha256": TARGET_SHA,
            },
        )
        positive = {
            obj.vertex_groups[g.group].name
            for v in obj.data.vertices
            for g in v.groups
            if g.weight > 0
        }
        record = {
            **module,
            "skinned": dict(
                file=out.relative_to(output).as_posix(),
                sha256=glb.digest(out),
                binding="reuse-native-skin-by-name",
                deform_bones=sorted(positive),
            ),
            "geometry": module_geometry(obj),
        }
        modules.append(record)
        objects.append(obj)
    replaced = {m["replaces_region"] for m in modules}
    for region, name in nodes.items():
        obj = bpy.data.objects[name]
        obj.hide_render = region in replaced
        obj.hide_set(region in replaced)
    if author.source_snapshot(source, rig) != snapshot:
        raise ValueError("Original native source was changed")
    source.hide_render = True
    source.hide_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"))
    visible = [
        bpy.data.objects[n] for r, n in nodes.items() if r not in replaced
    ] + objects
    export_selection(visible, rig, output / "complete-character.glb")
    manifest = dict(
        contract="meshvenn.sketch.module-pack",
        version=1,
        pack_id=PACK_ID,
        target=target,
        modules=modules,
        authoring_mode="ImageGen-silhouettes-native-hull-source-collar-and-modular-assembly",
        verification_status="unknown",
        editable_source=dict(
            file="source.blend", sha256=glb.digest(output / "source.blend")
        ),
        assembled_character=dict(
            file="complete-character.glb",
            sha256=glb.digest(output / "complete-character.glb"),
            consumer_admission=False,
        ),
    )
    save(output / "pack.json", manifest)
    print(
        "CHARACTER SET AUTHOR PASS:",
        len(modules),
        "modules, one native rig, exact native collar; derived preview reference explicitly identified",
    )


def reexport(from_blend, output):
    if output.exists():
        raise FileExistsError("Choose a fresh edited set output")
    previous = json.loads((from_blend.parent / "pack.json").read_bytes())
    if (
        previous["pack_id"] != PACK_ID
        or previous["target"]["character_sha256"] != TARGET_SHA
    ):
        raise ValueError("Foreign saved character set")
    bpy.ops.wm.open_mainfile(filepath=str(from_blend), use_scripts=False)
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    if snapshot != previous["target"]["source_snapshot_sha256"]:
        raise ValueError("Original native source was edited")
    models = {
        json.loads(o["meshvenn_workshop_module"])["id"]: o
        for o in bpy.context.scene.objects
        if "meshvenn_workshop_module" in o
    }
    if set(models) != {m["id"] for m in previous["modules"]}:
        raise ValueError("Saved module objects changed")
    output.mkdir(parents=True)
    (output / "skinned").mkdir()
    (output / "attachments").mkdir()
    native = [bpy.data.objects[n] for n in previous["target"]["region_nodes"].values()]
    export_selection(native, rig, output / "reference-preview.glb")
    previous["target"]["assembly_reference"]["sha256"] = glb.digest(
        output / "reference-preview.glb"
    )
    import shutil

    shutil.copyfile(
        from_blend.parent / "reference-partition.json",
        output / "reference-partition.json",
    )
    for module in previous["modules"]:
        obj = models[module["id"]]
        path = output / module["skinned"]["file"]
        author.export_module(obj, rig, path)
        doc, binary = glb.read(path)
        glb.check_rig(doc, binary, previous["target"]["joint_profile"])
        metadata = {
            k: v
            for k, v in module.items()
            if k not in ("skinned", "runtime_scene", "geometry", "appearance")
        }
        glb.module_metadata(
            path,
            {
                **metadata,
                "contract": "meshvenn.sketch.module-asset",
                "version": 1,
                "target_character_sha256": TARGET_SHA,
            },
        )
        module["skinned"]["sha256"] = glb.digest(path)
        module.pop("runtime_scene", None)
        module.pop("appearance", None)
        module["geometry"] = module_geometry(obj)
    replaced = {m["replaces_region"] for m in previous["modules"]}
    visible = [
        bpy.data.objects[n]
        for r, n in previous["target"]["region_nodes"].items()
        if r not in replaced
    ] + list(models.values())
    for r, n in previous["target"]["region_nodes"].items():
        bpy.data.objects[n].hide_render = r in replaced
        bpy.data.objects[n].hide_set(r in replaced)
    source.hide_render = True
    source.hide_set(True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"))
    export_selection(visible, rig, output / "complete-character.glb")
    previous["editable_source"]["sha256"] = glb.digest(output / "source.blend")
    previous["assembled_character"]["sha256"] = glb.digest(
        output / "complete-character.glb"
    )
    previous["authoring_mode"] = "saved-mesh-reexport"
    save(output / "pack.json", previous)
    print(
        "CHARACTER SET REEXPORT PASS: actual saved meshes; regenerate texture identities and proof receipts"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input-pack", type=Path, action="append")
    p.add_argument("--from-blend", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if bool(a.input_pack) == bool(a.from_blend):
        p.error("Choose input packs OR a saved Blender set")
    if a.from_blend:
        reexport(a.from_blend.resolve(), a.output.resolve())
    else:
        run(a.input_pack, a.output.resolve())
