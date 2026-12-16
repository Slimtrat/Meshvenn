"""Preview-only copies of explicitly authored source face regions."""

import bpy


def prepare(source, rig, spec):
    nodes = {r["id"]: r["node_name"] for r in spec["regions"]}
    owners = spec["ownership"][source.name]
    if len(owners) != len(source.data.polygons):
        raise ValueError("Face ownership is stale")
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
