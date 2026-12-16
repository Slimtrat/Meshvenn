"""Generate a cosmetic torso variant with a caller-owned serial and preserved native geometry."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import author
import glb
from character_set_author import export_selection


def geometry_fingerprint(obj):
    groups = {g.index: g.name for g in obj.vertex_groups}
    value = dict(
        vertices=[list(v.co) for v in obj.data.vertices],
        polygons=[list(p.vertices) for p in obj.data.polygons],
        weights=[
            [(groups[g.group], g.weight) for g in v.groups] for v in obj.data.vertices
        ],
        matrix=[list(row) for row in obj.matrix_world],
        uv0=[list(p.uv) for p in obj.data.uv_layers[0].data],
    )
    return hashlib.sha256(json.dumps(value, allow_nan=False).encode()).hexdigest()


def check_exported_uv2(doc, binary, node_index, body):
    node = doc["nodes"][node_index]
    skin = doc["skins"][node["skin"]]
    inverse = [
        Matrix([v[i : i + 4] for i in range(0, 16, 4)]).transposed()
        for v in glb.values(doc, binary, skin["inverseBindMatrices"])
    ]
    worlds = glb.worlds(doc)
    convert = Matrix.Rotation(-3.141592653589793 / 2, 4, "X")
    tree = KDTree(len(body.data.vertices))
    expected = {}
    for vertex in body.data.vertices:
        tree.insert(convert @ body.matrix_world @ vertex.co, vertex.index)
        expected[vertex.index] = set()
    tree.balance()
    uv2 = body.data.uv_layers[1]
    for loop in body.data.loops:
        uv = uv2.data[loop.index].uv
        expected[loop.vertex_index].add((float(uv.x), 1 - float(uv.y)))
    max_error = 0.0
    count = 0
    for primitive in doc["meshes"][node["mesh"]]["primitives"]:
        attr = primitive["attributes"]
        if "TEXCOORD_1" not in attr:
            raise ValueError(
                "Actual GLB torso lacks TEXCOORD_1; a metadata flag is insufficient"
            )
        positions = glb.values(doc, binary, attr["POSITION"])
        joints = glb.values(doc, binary, attr["JOINTS_0"])
        weights = glb.values(doc, binary, attr["WEIGHTS_0"])
        uvs = glb.values(doc, binary, attr["TEXCOORD_1"])
        if len(uvs) != len(positions):
            raise ValueError("Actual GLB torso UV2 is incomplete")
        for position, js, ws, uv in zip(positions, joints, weights, uvs):
            world = Vector()
            for j, w in zip(js, ws):
                if w:
                    world += (
                        (worlds[skin["joints"][j]] @ inverse[j]) @ Vector(position)
                    ) * w
            candidates = tree.find_range(world, 1e-5)
            if not candidates:
                raise ValueError(
                    "Exported torso vertex differs from unchanged source geometry"
                )
            error = min(
                max(abs(uv[k] - target[k]) for k in range(2))
                for _, index, _ in candidates
                for target in expected[index]
            )
            if error > 1e-5:
                raise ValueError(
                    "Actual TEXCOORD_1 does not match the declared source badge UV2"
                )
            max_error = max(max_error, error)
            count += 1
    return dict(
        verified=True,
        vertices=count,
        max_error=max_error,
        scope="Actual GLB TEXCOORD_1 compared against source UV2 at the same skinned world-rest vertex; no metadata-only inference",
    )


def load_pinned_template(pack_folder, pack):
    record = pack.get("editable_source", {})
    if record.get("file") != "source.blend":
        raise ValueError("Pinned template must declare exactly source.blend")
    if glb.digest(pack_folder / "source.blend") != record.get("sha256"):
        raise ValueError("Source template bytes changed before open; refusing bake")
    bpy.ops.wm.open_mainfile(
        filepath=str(pack_folder / "source.blend"), use_scripts=False
    )
    source = bpy.data.objects["MeshvennScan"]
    rig = source.find_armature()
    snapshot = author.source_snapshot(source, rig)
    if snapshot != pack.get("target", {}).get("source_snapshot_sha256"):
        raise ValueError(
            "Loaded source snapshot differs from the pinned native source; refusing bake"
        )
    return source, rig, snapshot


def run(pack_folder, catalog_folder, prepared, output):
    if output.exists():
        raise FileExistsError("Choose a fresh generated-dummy output")
    appearance = json.loads(prepared.read_bytes())
    badge = appearance.pop("badge")
    generation = appearance.get("generation_number")
    if (
        type(generation) is not int
        or generation <= 0
        or type(appearance.get("seed")) not in (int, str)
    ):
        raise ValueError(
            "An explicit positive generation number and separate seed are required"
        )
    if appearance.get("serial_text") != f"#{generation:04d}":
        raise ValueError(
            "Generation serial must use the caller number, never a model version"
        )
    damage = appearance.get("damage_visual")
    if (
        type(damage) not in (int, float)
        or not math.isfinite(damage)
        or not 0 <= damage <= 1
    ):
        raise ValueError("damage_visual must be finite and in [0,1]")
    for record, base in (
        (appearance["albedo"], catalog_folder),
        (appearance["wear_mask"], catalog_folder),
        (badge, prepared.parent),
    ):
        if glb.digest(base / record["file"]) != record["sha256"]:
            raise ValueError("Prepared appearance PNG bytes changed before bake")
    pack = json.loads((pack_folder / "pack.json").read_bytes())
    if (
        appearance["generation_number"] != badge["generation_number"]
        or appearance["serial_text"] != badge["serial_text"]
    ):
        raise ValueError("Wrong generation badge")
    source, rig, snapshot = load_pinned_template(pack_folder, pack)
    output.mkdir(parents=True)
    body = bpy.data.objects[pack["target"]["region_nodes"]["body-core"]]
    before = geometry_fingerprint(body)
    body.data = body.data.copy()
    uv2 = body.data.uv_layers.get("TorsoSerialUV") or body.data.uv_layers.new(
        name="TorsoSerialUV"
    )
    center_x = (rig.matrix_world @ rig.data.bones["spine"].head_local).x
    width = 0.16
    height = 0.054
    center_z = 1.245
    for polygon in body.data.polygons:
        facing = (body.matrix_world.to_3x3() @ polygon.normal).normalized().y < -0.25
        for index in polygon.loop_indices:
            vertex = body.data.vertices[body.data.loops[index].vertex_index]
            point = body.matrix_world @ vertex.co
            uv2.data[index].uv = (
                (
                    0.5 + (point.x - center_x) / width,
                    0.5 + (point.z - center_z) / height,
                )
                if facing
                else (2.0, 2.0)
            )
    if body.data.uv_layers.find(uv2.name) != 1:
        raise ValueError("The serial layout must occupy the real second UV channel")
    body.data.uv_layers.active_index = 0
    albedo = bpy.data.images.load(
        str(catalog_folder / appearance["albedo"]["file"]), check_existing=False
    )
    wear = bpy.data.images.load(
        str(catalog_folder / appearance["wear_mask"]["file"]), check_existing=False
    )
    wear.colorspace_settings.name = "Non-Color"
    serial = bpy.data.images.load(
        str(prepared.parent / badge["file"]), check_existing=False
    )
    for image in (albedo, wear, serial):
        image.pack()
    target = bpy.data.images.new(
        "Generation " + appearance["serial_text"] + " torso",
        width=2048,
        height=2048,
        alpha=True,
    )
    materials = []
    for original in body.data.materials:
        material = original.copy()
        material.name = (
            "Torso " + appearance["serial_text"] + " " + appearance["record_id"]
        )
        material.use_nodes = True
        nodes = material.node_tree.nodes
        links = material.node_tree.links
        principled = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        output_node = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
        uv = nodes.new("ShaderNodeUVMap")
        uv.uv_map = body.data.uv_layers[0].name
        mapping = nodes.new("ShaderNodeVectorMath")
        mapping.operation = "MULTIPLY"
        mapping.inputs[1].default_value = (*appearance["uv_tiling"], 1.0)
        links.new(uv.outputs["UV"], mapping.inputs[0])
        color = nodes.new("ShaderNodeTexImage")
        color.image = albedo
        links.new(mapping.outputs["Vector"], color.inputs["Vector"])
        damage = nodes.new("ShaderNodeTexImage")
        damage.image = wear
        links.new(mapping.outputs["Vector"], damage.inputs["Vector"])
        if appearance.get("damage_transfer") != "base-patina-plus-scaled-mask-v1":
            raise ValueError("Unknown cosmetic wear transfer")
        separate = nodes.new("ShaderNodeSeparateColor")
        separate.mode = "RGB"
        links.new(damage.outputs["Color"], separate.inputs["Color"])
        scaled = nodes.new("ShaderNodeMath")
        scaled.operation = "MULTIPLY"
        scaled.inputs[1].default_value = 4.0
        scaled.use_clamp = True
        links.new(separate.outputs["Red"], scaled.inputs[0])
        localized = nodes.new("ShaderNodeMath")
        localized.operation = "MULTIPLY"
        localized.inputs[1].default_value = 0.75
        links.new(scaled.outputs[0], localized.inputs[0])
        patina = nodes.new("ShaderNodeMath")
        patina.operation = "ADD"
        patina.inputs[1].default_value = 0.25
        links.new(localized.outputs[0], patina.inputs[0])
        weight = nodes.new("ShaderNodeMath")
        weight.operation = "MULTIPLY"
        weight.inputs[1].default_value = appearance["damage_visual"]
        links.new(patina.outputs[0], weight.inputs[0])
        faded = nodes.new("ShaderNodeMixRGB")
        faded.blend_type = "MULTIPLY"
        faded.inputs[0].default_value = 1
        faded.inputs[2].default_value = (0.45, 0.45, 0.45, 1)
        links.new(color.outputs["Color"], faded.inputs[1])
        tint = nodes.new("ShaderNodeMixRGB")
        tint.blend_type = "ADD"
        tint.inputs[0].default_value = 1
        tint.inputs[2].default_value = (0.17, 0.14, 0.12, 1)
        links.new(faded.outputs[0], tint.inputs[1])
        worn = nodes.new("ShaderNodeMixRGB")
        links.new(weight.outputs[0], worn.inputs[0])
        links.new(color.outputs["Color"], worn.inputs[1])
        links.new(tint.outputs[0], worn.inputs[2])
        badge_uv = nodes.new("ShaderNodeUVMap")
        badge_uv.uv_map = uv2.name
        badge_tex = nodes.new("ShaderNodeTexImage")
        badge_tex.image = serial
        badge_tex.extension = "CLIP"
        links.new(badge_uv.outputs["UV"], badge_tex.inputs["Vector"])
        final = nodes.new("ShaderNodeMixRGB")
        links.new(badge_tex.outputs["Alpha"], final.inputs[0])
        links.new(worn.outputs[0], final.inputs[1])
        links.new(badge_tex.outputs["Color"], final.inputs[2])
        emit = nodes.new("ShaderNodeEmission")
        links.new(final.outputs[0], emit.inputs["Color"])
        links.new(emit.outputs[0], output_node.inputs["Surface"])
        bake = nodes.new("ShaderNodeTexImage")
        bake.image = target
        nodes.active = bake
        materials.append((material, principled, output_node, bake))
    body.data.materials.clear()
    for material, *rest in materials:
        body.data.materials.append(material)
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    body.hide_set(False)
    body.hide_render = False
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.render.bake.margin = 12
    scene.render.bake.use_clear = True
    bpy.ops.object.bake(type="EMIT")
    target.filepath_raw = str(output / "torso-albedo.png")
    target.file_format = "PNG"
    target.save()
    target.pack()
    for material, principled, out, bake in materials:
        links = material.node_tree.links
        for link in list(principled.inputs["Base Color"].links):
            links.remove(link)
        links.new(bake.outputs["Color"], principled.inputs["Base Color"])
        for name, value in (("Metallic", 0.0), ("Roughness", appearance["roughness"])):
            for link in list(principled.inputs[name].links):
                links.remove(link)
            principled.inputs[name].default_value = value
        links.new(principled.outputs[0], out.inputs["Surface"])
    if glb.digest(pack_folder / "source.blend") != pack["editable_source"]["sha256"]:
        raise ValueError("Pinned source template bytes changed during generation")
    if (
        geometry_fingerprint(body) != before
        or author.source_snapshot(source, rig) != snapshot
    ):
        raise ValueError(
            "Torso appearance changed native positions, faces, UV0, weights, frame or rig"
        )
    source.hide_render = True
    source.hide_set(True)
    visible = [
        o
        for o in scene.objects
        if o.type == "MESH" and not o.hide_render and o != source
    ]
    bpy.ops.wm.save_as_mainfile(filepath=str(output / "source.blend"))
    export_selection(visible, rig, output / "character.glb")
    doc, binary = glb.read(output / "character.glb")
    node_index = next(
        i
        for i, n in enumerate(doc["nodes"])
        if n.get("name") == body.name and "mesh" in n
    )
    uv2_proof = check_exported_uv2(doc, binary, node_index, body)
    has_uv2 = uv2_proof["verified"]
    report = dict(
        schema_version=1,
        appearance=appearance,
        badge=badge,
        source_template_sha256=glb.digest(pack_folder / "source.blend"),
        source_preserved=True,
        torso_geometry_preserved=True,
        torso_geometry_sha256=before,
        uv2_layout_id="meshvenn-torso-front-serial-v1",
        uv2_exported=has_uv2,
        uv2_proof=uv2_proof,
        serial_zone=dict(
            center_x_m=center_x,
            center_z_m=center_z,
            width_m=width,
            height_m=height,
            front_normal_y_max=-0.25,
        ),
        character=dict(
            file="character.glb", sha256=glb.digest(output / "character.glb")
        ),
        editable_source=dict(
            file="source.blend", sha256=glb.digest(output / "source.blend")
        ),
        cosmetic_only=True,
        consumer_admission=False,
        verification_status="unknown",
    )
    (output / "generation.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        "DUMMY APPEARANCE GENERATION PASS",
        appearance["serial_text"],
        appearance["record_id"],
        "damage",
        appearance["damage_visual"],
        "UV2",
        has_uv2,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, required=True)
    p.add_argument("--catalog-folder", type=Path, required=True)
    p.add_argument("--prepared", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    run(
        a.pack.resolve(),
        a.catalog_folder.resolve(),
        a.prepared.resolve(),
        a.output.resolve(),
    )
