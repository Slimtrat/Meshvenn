extends SceneTree
## Synthetic TEST ONLY source-free lifecycle proof; no Stytch or GPU art admission.
const Appearance = preload("res://torso.gd")
var checks: int = 0

func _initialize():call_deferred("check")

func require(condition: bool,message: String) -> bool:
    if not condition:
        printerr("TORSO APPEARANCE FAIL: ",message);quit(1);return false
    checks+=1;return true

func make_actor(mesh: Mesh,skin: Skin) -> Node3D:
    var actor:=Node3D.new();var skeleton:=Skeleton3D.new();actor.add_child(skeleton)
    skeleton.add_bone("test-only-root");skeleton.set_bone_rest(0,Transform3D.IDENTITY)
    var torso:=MeshInstance3D.new();torso.name="TestOnlyTorso";torso.mesh=mesh;torso.skin=skin;torso.skeleton=NodePath("..")
    skeleton.add_child(torso);root.add_child(actor)
    return actor

func find_torso(node: Node) -> MeshInstance3D:
    if node is MeshInstance3D:return node
    for child in node.get_children():
        var found=find_torso(child)
        if found!=null:return found
    return null

func own_children(node: Node,owner: Node) -> void:
    for child in node.get_children():child.owner=owner;own_children(child,owner)

func check():
    var mode: String = OS.get_cmdline_user_args()[0]
    if mode=="runtime":
        if not require(not FileAccess.file_exists("res://test-input.json") and not FileAccess.file_exists("res://inputs/base-0.png") and not FileAccess.file_exists("res://badge43.png"),"Source PNGs leaked into isolated proof"):return
        var actor: Node3D = load("res://compiled-torso.scn").instantiate();root.add_child(actor)
        var torso=find_torso(actor);var original: ShaderMaterial=torso.get_surface_override_material(0)
        var appearance: Dictionary=actor.get_meta("test_only_appearance");var badge: Dictionary=actor.get_meta("test_only_badge")
        var controller=Appearance.new()
        var result: Dictionary=controller.apply_prepared_generation(torso,appearance,badge,original.get_shader_parameter("base_texture"),original.get_shader_parameter("wear_texture"),original.get_shader_parameter("badge_texture"),"test-only-body-badge-v1")
        if not require(result["ok"],str(result.get("error"))):return
        var material: ShaderMaterial=result["material"];var stamp=material.get_shader_parameter("badge_texture")
        if not require(controller.update_damage_visual(1)["ok"] and material.get_shader_parameter("badge_texture")==stamp,"Source-free damage replaced badge"):return
        var wrong: Dictionary=appearance.duplicate(true);wrong["albedo"]["pixel_sha256_rgba8"]="0".repeat(64)
        var rejected=Appearance.new().apply_prepared_generation(torso,wrong,badge,original.get_shader_parameter("base_texture"),original.get_shader_parameter("wear_texture"),original.get_shader_parameter("badge_texture"),"test-only-body-badge-v1")
        if not require(not rejected["ok"],"Tampered prepared texture accepted"):return
        controller.release();actor.free()
        print("TORSO APPEARANCE SOURCE-FREE PASS ",checks," synthetic checks; textures embedded in SCN, no source PNGs; GPU pixels unqualified");quit(0);return
    var inputs: Dictionary=JSON.parse_string(FileAccess.get_file_as_string("res://test-input.json"))
    var arrays: Array=[];arrays.resize(Mesh.ARRAY_MAX)
    arrays[Mesh.ARRAY_VERTEX]=PackedVector3Array([Vector3(-1,-1,0),Vector3(1,-1,0),Vector3(1,1,0),Vector3(-1,1,0)])
    arrays[Mesh.ARRAY_NORMAL]=PackedVector3Array([Vector3.BACK,Vector3.BACK,Vector3.BACK,Vector3.BACK])
    arrays[Mesh.ARRAY_TEX_UV]=PackedVector2Array([Vector2(0,0),Vector2(1,0),Vector2(1,1),Vector2(0,1)])
    arrays[Mesh.ARRAY_TEX_UV2]=arrays[Mesh.ARRAY_TEX_UV].duplicate()
    arrays[Mesh.ARRAY_INDEX]=PackedInt32Array([0,1,2,0,2,3])
    arrays[Mesh.ARRAY_BONES]=PackedInt32Array([0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0])
    arrays[Mesh.ARRAY_WEIGHTS]=PackedFloat32Array([1,0,0,0,1,0,0,0,1,0,0,0,1,0,0,0])
    var mesh:=ArrayMesh.new();mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
    var base:=StandardMaterial3D.new();mesh.surface_set_material(0,base)
    var skin:=Skin.new();skin.add_bind(0,Transform3D.IDENTITY)
    var first=make_actor(mesh,skin);var second=make_actor(mesh,skin)
    var torso=find_torso(first);var other=find_torso(second)
    var controller=Appearance.new();var peer=Appearance.new()
    var appearance: Dictionary=inputs["appearance42"];var badge: Dictionary=inputs["badge42"]
    if not require(not controller.apply_generation(torso,"res://",appearance,badge,"")["ok"],"Undeclared UV2 accepted"):return
    torso.material_override=base
    if not require(not controller.apply_generation(torso,"res://",appearance,badge,"test-only-body-badge-v1")["ok"] and torso.material_override==base,"Existing global override was hidden or changed"):return
    torso.material_override=null
    var result: Dictionary=controller.apply_generation(torso,"res://",appearance,badge,"test-only-body-badge-v1")
    if not require(result["ok"],str(result.get("error"))):return
    var other_result: Dictionary=peer.apply_generation(other,"res://",appearance,badge,"test-only-body-badge-v1")
    if not require(other_result["ok"] and other_result["material"]!=result["material"],"Material shared between actors"):return
    var material: ShaderMaterial=result["material"];var stamp=material.get_shader_parameter("badge_texture");var texture=material.get_shader_parameter("base_texture")
    var updated: Dictionary=controller.update_damage_visual(1)
    if not require(updated["ok"] and updated["receipt"]["serial_text"]=="#0042" and updated["receipt"]["seed"]=="test-only","Damage changed generation identity"):return
    if not require(material.get_shader_parameter("badge_texture")==stamp and material.get_shader_parameter("base_texture")==texture and other_result["material"].get_shader_parameter("damage_visual")==0.0,"Damage replaced textures or changed another instance"):return
    if not require(not controller.update_damage_visual(-.1)["ok"] and not controller.update_damage_visual(true)["ok"],"Invalid cosmetic damage accepted"):return
    if not require(not controller.apply_generation(torso,"res://",appearance,badge,"test-only-body-badge-v1")["ok"],"Implicit reuse of generation accepted"):return
    var invalid_arrays=arrays.duplicate(true);invalid_arrays[Mesh.ARRAY_TEX_UV2]=null
    var missing:=ArrayMesh.new();missing.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,invalid_arrays)
    var missing_actor=make_actor(missing,skin)
    if not require(not Appearance.new().apply_generation(find_torso(missing_actor),"res://",appearance,badge,"declared-but-missing")["ok"],"Declared but absent UV2 accepted"):return
    missing_actor.free()
    var next: Dictionary=controller.apply_generation(torso,"res://",inputs["appearance43"],inputs["badge43"],"test-only-body-badge-v1")
    if not require(next["ok"] and next["receipt"]["serial_text"]=="#0043","Explicit next generation failed"):return
    if not require(torso.mesh==mesh and torso.skin==skin and mesh.surface_get_material(0)==base and mesh.surface_get_arrays(0)[Mesh.ARRAY_WEIGHTS]==arrays[Mesh.ARRAY_WEIGHTS] and torso.get_parent().get_bone_rest(0)==Transform3D.IDENTITY,"Body geometry/skin/rest/material mutated"):return
    controller.release()
    if not require(torso.get_surface_override_material(0)==null and mesh.surface_get_material(0)==base,"Release did not restore original override"):return
    # Build one standalone, source-free TEST ONLY preset with embedded ImageTextures.
    result=controller.apply_generation(torso,"res://",inputs["appearance43"],inputs["badge43"],"test-only-body-badge-v1")
    if not require(result["ok"],"Final compile generation failed"):return
    first.set_meta("test_only_appearance",inputs["appearance43"]);first.set_meta("test_only_badge",inputs["badge43"])
    own_children(first,first)
    var packed:=PackedScene.new()
    if not require(packed.pack(first)==OK and ResourceSaver.save(packed,"res://compiled-torso.scn",ResourceSaver.FLAG_BUNDLE_RESOURCES|ResourceSaver.FLAG_COMPRESS)==OK,"Source-free scene could not be saved"):return
    controller.release();peer.release();first.free();second.free()
    print("TORSO APPEARANCE NATIVE PASS ",checks," synthetic checks; cosmetic shader data/lifecycle only, GPU pixels unqualified");quit(0)
