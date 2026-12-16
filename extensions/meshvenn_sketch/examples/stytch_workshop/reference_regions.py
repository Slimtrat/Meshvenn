"""Preview-only copies of explicitly authored source face regions."""

import bpy
import hashlib
import json
from mathutils import Vector


def prepare(source, rig, spec, *, split_head=False):
    nodes = {r["id"]: r["node_name"] for r in spec["regions"]}
    owners = list(spec["ownership"][source.name])
    if len(owners) != len(source.data.polygons):
        raise ValueError("Face ownership is stale")
    if split_head:
        if "head" in nodes or "neck" not in rig.data.bones:
            raise ValueError(
                "Explicit new head partition requires an unsplit source and original neck joint"
            )
        # Whole source faces are partitioned for the producer preview only. Nothing
        # clips, heals, reweights or renormalizes the reference source.
        local = source.matrix_world.inverted() @ rig.matrix_world
        point = local @ rig.data.bones["neck"].head_local
        point.z = (
            1.45  # measured natural collar of the immutable 47BC metre-space source
        )
        normal = (
            source.matrix_world.inverted().to_3x3() @ Vector((0, 0, 1))
        ).normalized()
        selected = [
            p.index
            for p in source.data.polygons
            if owners[p.index] == "body-core" and (p.center - point).dot(normal) >= 0
        ]
        if not selected or len(selected) == owners.count("body-core"):
            raise ValueError("Head partition must leave both a head and torso")
        for index in selected:
            owners[index] = "head"
        nodes["head"] = "Cloth_head"
        partition = dict(
            schema_version=1,
            route="producer-preview-whole-face-partition",
            source_object=source.name,
            source_face_count=len(owners),
            source_mesh_positions_sha256=hashlib.sha256(
                json.dumps(
                    [list(v.co) for v in source.data.vertices], allow_nan=False
                ).encode()
            ).hexdigest(),
            cut=dict(
                joint="neck",
                joint_location="measured-neck-collar-below-head_local",
                point_source_local=list(point),
                normal_source_local=list(normal),
                assignment="body-core face centroid on or above plane -> head",
            ),
            head_face_indices=selected,
            ownership_sha256=hashlib.sha256(
                json.dumps(owners, separators=(",", ":")).encode()
            ).hexdigest(),
            original_source_modified=False,
            consumer_region_admitted=False,
            scope="Preview-only exact face copies, source UVs/corner normals/materials/weights retained. This is not a consumer canonical-region declaration.",
        )
        bpy.context.scene["meshvenn_head_preview_partition"] = json.dumps(
            partition, allow_nan=False
        )
    collection = bpy.data.collections.new("Reference regions, original source retained")
    bpy.context.scene.collection.children.link(collection)
    for region, name in nodes.items():
        if name in bpy.data.objects:
            raise ValueError("Reference region already exists")
        polygons = [p for p, o in zip(source.data.polygons, owners) if o == region]
        used = sorted({v for p in polygons for v in p.vertices})
        remap = {v: i for i, v in enumerate(used)}
        data = bpy.data.meshes.new(name + ".Mesh")
        data.from_pydata(
            [source.data.vertices[v].co for v in used],
            [],
            [[remap[v] for v in p.vertices] for p in polygons],
        )
        data.update()
        for mat in source.data.materials:
            data.materials.append(mat)
        for layer in source.data.uv_layers:
            uv = data.uv_layers.new(name=layer.name)
            for old, new in zip(polygons, data.polygons):
                for a, b in zip(old.loop_indices, new.loop_indices):
                    uv.data[b].uv = layer.data[a].uv
        for old, new in zip(polygons, data.polygons):
            new.material_index = old.material_index
            new.use_smooth = old.use_smooth
        data.normals_split_custom_set(
            [
                source.data.corner_normals[i].vector
                for old in polygons
                for i in old.loop_indices
            ]
        )
        obj = bpy.data.objects.new(name, data)
        collection.objects.link(obj)
        obj.parent = source.parent
        obj.matrix_world = source.matrix_world.copy()
        for group in source.vertex_groups:
            obj.vertex_groups.new(name=group.name)
        for i, v in enumerate(used):
            for g in source.data.vertices[v].groups:
                obj.vertex_groups[g.group].add([i], g.weight, "REPLACE")
        obj.modifiers.new("Original native skin", "ARMATURE").object = rig
        obj["meshvenn_reference_region"] = region
    source.hide_render = True
    source.hide_set(True)
    return nodes
