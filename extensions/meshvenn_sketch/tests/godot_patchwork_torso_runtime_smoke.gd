extends SceneTree
## Real imported base, autonomous cosmetics and source-free PCK regression checks.
const Runtime=preload("res://helpers/patchwork_torso_runtime.gd")
var checks: Array=[]
var failure: String=""
var actors: Array=[]
var base_path: String
var pack_root: String
var mode: String
var wrapper: Dictionary
var bundle: Dictionary
var uv_proof: Dictionary

func _initialize():call_deferred("_run")
func _check(value: bool,label: String) -> bool:
    if not value:
        failure=label
        return false
    checks.append(label)
    return true
func _json(path: String):return JSON.parse_string(FileAccess.get_file_as_string(path))
func _find_torso(node: Node) -> MeshInstance3D:
    if node is MeshInstance3D and str(node.name)=="Cloth_body_core":return node
    for child in node.get_children():
        var result: MeshInstance3D=_find_torso(child)
        if result!=null:return result
    return null
func _actor() -> Node3D:
    var scene=ResourceLoader.load(base_path,"PackedScene",ResourceLoader.CACHE_MODE_REUSE)
    if not scene is PackedScene:return null
    var actor: Node3D=scene.instantiate()
    root.add_child(actor);actors.append(actor)
    return actor
func _mesh_fingerprint(torso: MeshInstance3D) -> String:
    var source: Array=[]
    for surface in torso.mesh.get_surface_count():source.append(torso.mesh.surface_get_arrays(surface))
    for bind in torso.skin.get_bind_count():source.append([torso.skin.get_bind_name(bind),torso.skin.get_bind_bone(bind),torso.skin.get_bind_pose(bind)])
    var skeleton: Skeleton3D=torso.get_node(torso.skeleton)
    for bone in skeleton.get_bone_count():source.append([skeleton.get_bone_name(bone),skeleton.get_bone_parent(bone),skeleton.get_bone_rest(bone)])
    return Runtime._hash(var_to_bytes(source))
func _copy_mesh_without_good_uv(torso: MeshInstance3D,missing: bool) -> ArrayMesh:
    var mesh:=ArrayMesh.new()
    for surface in torso.mesh.get_surface_count():
        var arrays: Array=torso.mesh.surface_get_arrays(surface).duplicate(true)
        if missing:arrays[Mesh.ARRAY_TEX_UV2]=null
        else:
            var uv: PackedVector2Array=arrays[Mesh.ARRAY_TEX_UV2]
            uv.fill(Vector2.ZERO);arrays[Mesh.ARRAY_TEX_UV2]=uv
        mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
    return mesh

func _verify() -> bool:
    if not _check(mode in ["raw","pck"],"explicit raw/PCK qualification mode"):return false
    wrapper=_json(pack_root.path_join("runtime.json"))
    if not _check(wrapper.get("contract")=="meshvenn.patchwork.runtime","explicit runtime wrapper"):return false
    if not _check(wrapper["uv2_contract"]==_json(pack_root.path_join(wrapper["base_manifest"]["file"]))["torso_uv2"],"frozen canonical UV2 contract used directly"):return false
    bundle=Runtime.load_catalog(pack_root,wrapper["catalog"])
    if not _check(bundle.get("ok",false),"catalogue bytes and all four decoded RGBA receipts: "+str(bundle.get("error",""))):return false
    var catalog: Dictionary=bundle["catalog"]
    var expected_route: String="raw-png-sha-and-pixels" if mode=="raw" else "compiled-remap-pixels"
    for route in bundle["texture_routes"].values():
        if not _check(route==expected_route,"texture verified using "+expected_route):return false
    if mode=="pck":
        if not _check(not FileAccess.file_exists(base_path),"PCK has no raw GLB source"):return false
        for record in catalog["textures"]+[catalog["wear_mask"]]:
            if not _check(not FileAccess.file_exists(pack_root.path_join("torso").path_join(record["file"])),"PCK has no raw PNG: "+record["file"]):return false
    var tampered: Dictionary=wrapper["catalog"].duplicate(true);tampered["sha256"]="0".repeat(64)
    if not _check(not Runtime.load_catalog(pack_root,tampered)["ok"],"changed catalogue SHA rejected"):return false
    var vectors: Dictionary=_json(pack_root.path_join(wrapper["vectors"]["file"]))
    if not _check(FileAccess.get_sha256(pack_root.path_join(wrapper["vectors"]["file"]))==wrapper["vectors"]["sha256"],"selection/badge fixtures pinned by wrapper"):return false
    var selection_materials: Dictionary={}
    for vector in vectors["selection_vectors"]:
        var seed=int(vector["body_seed_value"]) if vector["body_seed_type"]=="int" else str(vector["body_seed_value"])
        var result: Dictionary=Runtime.prepare_appearance(catalog,seed,int(vector["generation_number"]))
        if not _check(result["ok"],"typed seed fixture prepared"):return false
        var appearance: Dictionary=result["appearance"]
        for field in ["canonical_selection_json","selection_sha256","record_id","uv_tiling","serial_text"]:
            if not _check(appearance[field]==vector[field],"selection oracle "+field+" / "+str(seed)):return false
        selection_materials[appearance["record_id"]]=true
    if not _check(selection_materials.size()==3,"selection fixtures cover all three materials"):return false
    for vector in vectors["badge_vectors"]:
        var badge: Dictionary=Runtime.create_badge(int(vector["generation_number"]))
        if not _check(badge["ok"],"runtime badge prepared"):return false
        for field in ["serial_text","width","height","pixel_sha256_rgba8"]:
            if not _check(badge["record"][field]==vector[field],"exact raster oracle "+field+" / "+vector["serial_text"]):return false
        if not _check(Runtime._pixels(badge["texture"])["pixel_sha256_rgba8"]==vector["pixel_sha256_rgba8"],"actual generated badge pixels match oracle"):return false
    for invalid in [0,-1,true,null,42.0,"42"]:
        if not _check(not Runtime.prepare_appearance(catalog,"stytch",invalid)["ok"] and not Runtime.create_badge(invalid)["ok"],"invalid explicit generation rejected: "+str(invalid)):return false
    for invalid in [true,null,1.5,"",[]]:
        if not _check(not Runtime.prepare_appearance(catalog,invalid,42)["ok"],"invalid typed body seed rejected"):return false
    for invalid in [-.1,1.1,true,null,INF,NAN]:
        if not _check(not Runtime.prepare_appearance(catalog,"stytch",42,invalid)["ok"],"invalid cosmetic damage rejected"):return false
    var bad_catalog: Dictionary=catalog.duplicate(true);bad_catalog["version"]=2
    if not _check(not Runtime.prepare_appearance(bad_catalog,"stytch",42)["ok"],"unsupported public catalogue version rejected"):return false
    bad_catalog=catalog.duplicate(true);bad_catalog["textures"][0]="invalid"
    if not _check(not Runtime.prepare_appearance(bad_catalog,"stytch",42)["ok"],"malformed public catalogue record rejected without script error"):return false
    bad_catalog=catalog.duplicate(true);bad_catalog["wear_mask"]=null
    if not _check(not Runtime.prepare_appearance(bad_catalog,"stytch",42)["ok"],"malformed public wear record rejected"):return false
    var int_seed: Dictionary=Runtime.prepare_appearance(catalog,42,42)["appearance"]
    var str_seed: Dictionary=Runtime.prepare_appearance(catalog,"42",42)["appearance"]
    if not _check(int_seed["selection_sha256"]!=str_seed["selection_sha256"],"integer and string seeds remain distinct"):return false
    var first: Node3D=_actor();var second: Node3D=_actor()
    if not _check(first!=null and second!=null,"actual compiled GLB PackedScene instantiated twice"):return false
    var torso: MeshInstance3D=_find_torso(first);var peer: MeshInstance3D=_find_torso(second)
    if not _check(torso!=null and peer!=null,"actual Cloth_body_core regions found"):return false
    first.position=Vector3(3,2,-1)
    uv_proof=Runtime.validate_body_uv2(first,torso,wrapper["uv2_contract"])
    if not _check(uv_proof.get("ok",false),"actual UV2/rest/skin projection after actor placement: "+str(uv_proof.get("error",""))):return false
    var fingerprint: String=_mesh_fingerprint(torso)
    var original: Material=StandardMaterial3D.new();torso.set_surface_override_material(0,original)
    var controller=Runtime.new();var other=Runtime.new()
    var applied: Dictionary=controller.apply_generation(first,torso,wrapper["uv2_contract"],bundle,"stytch",42,0)
    if not _check(applied["ok"],"runtime shader applied to real imported torso"):return false
    var material: ShaderMaterial=applied["material"]
    var base_texture: Texture2D=material.get_shader_parameter("base_texture")
    var wear_texture: Texture2D=material.get_shader_parameter("wear_texture")
    var selected: Dictionary=applied["receipt"].duplicate(true)
    var changed: Dictionary=controller.update_generation_number(43)
    if not _check(changed["ok"] and changed["material"]==material and changed["receipt"]["serial_text"]=="#0043","death increments badge on the same material instance"):return false
    for key in ["selection_sha256","record_id","uv_tiling","body_seed","appearance_id"]:
        if not _check(changed["receipt"][key]==selected[key],"42 to 43 preserves body appearance: "+key):return false
    if not _check(material.get_shader_parameter("base_texture")==base_texture and material.get_shader_parameter("wear_texture")==wear_texture,"42 to 43 preserves exact base and wear Texture2D instances"):return false
    var badge_texture: Texture2D=material.get_shader_parameter("badge_texture")
    for damage in [.5,1.,0.]:
        var damage_result: Dictionary=controller.update_damage_visual(damage)
        if not _check(damage_result["ok"] and damage_result["material"]==material and material.get_shader_parameter("badge_texture")==badge_texture and material.get_shader_parameter("base_texture")==base_texture and material.get_shader_parameter("wear_texture")==wear_texture,"wear changes only the cosmetic uniform"):return false
        if not _check(damage_result["receipt"]["badge"]==changed["receipt"]["badge"] and float(material.get_shader_parameter("damage_visual"))==damage,"wear preserves exact badge receipt and selected textures"):return false
    if not _check(not controller.update_damage_visual(2)["ok"] and not controller.update_generation_number(0)["ok"],"installed controller rejects invalid updates"):return false
    var conflict=Runtime.new()
    if not _check(not conflict.apply_generation(first,torso,wrapper["uv2_contract"],bundle,"other",1)["ok"],"second controller cannot take an actively owned torso"):return false
    conflict.release()
    if not _check(torso.get_surface_override_material(0)==material,"rejected controller release leaves active owner intact"):return false
    var peer_applied: Dictionary=other.apply_generation(second,peer,wrapper["uv2_contract"],bundle,"new-body",1)
    if not _check(peer_applied["ok"] and peer_applied["material"]!=material and peer_applied["receipt"]["serial_text"]=="#0001" and peer_applied["receipt"]["selection_sha256"]!=selected["selection_sha256"],"new caller-owned body seed resets badge and has an independent material"):return false
    other.update_damage_visual(.75)
    if not _check(float(material.get_shader_parameter("damage_visual"))==0. and float(peer_applied["material"].get_shader_parameter("damage_visual"))==.75,"two actor materials update independently"):return false
    if not _check(_mesh_fingerprint(torso)==fingerprint,"application/serial/wear leave every mesh array, Skin and native rest unchanged"):return false
    controller.release();other.release()
    if not _check(torso.get_surface_override_material(0)==original and peer.get_surface_override_material(0)==null,"release restores each actor original overrides"):return false
    if not _check(not torso.has_meta(Runtime.OWNER_META) and not controller.update_damage_visual(.5)["ok"],"release clears ownership and refuses unbound updates"):return false
    var bad_bundle: Dictionary=bundle.duplicate(true)
    var pixel:=Image.create(1,1,false,Image.FORMAT_RGBA8);pixel.fill(Color.RED)
    bad_bundle["textures"][selected["record_id"]]=ImageTexture.create_from_image(pixel)
    if not _check(not controller.apply_generation(first,torso,wrapper["uv2_contract"],bad_bundle,"stytch",42)["ok"],"prepared texture pixel tampering rejected before application"):return false
    var original_mesh: Mesh=torso.mesh
    for missing in [true,false]:
        torso.mesh=_copy_mesh_without_good_uv(torso,missing)
        var invalid: Dictionary=controller.apply_generation(first,torso,wrapper["uv2_contract"],bundle,"stytch",42)
        torso.mesh=original_mesh
        if not _check(not invalid["ok"],"missing or unqualified real UV2 rejected"):return false
    var orphan: Node3D=_actor();var survivor: Node3D=_actor()
    var orphan_torso: MeshInstance3D=_find_torso(orphan);var survivor_torso: MeshInstance3D=_find_torso(survivor)
    var old_material: Material=StandardMaterial3D.new();var new_original: Material=StandardMaterial3D.new()
    orphan_torso.set_surface_override_material(0,old_material);survivor_torso.set_surface_override_material(0,new_original)
    var reusable=Runtime.new()
    if not _check(reusable.apply_generation(orphan,orphan_torso,wrapper["uv2_contract"],bundle,"stytch",42)["ok"],"first actor bound before caller destroys actor"):return false
    orphan.free()
    if not _check(reusable.apply_generation(survivor,survivor_torso,wrapper["uv2_contract"],bundle,"other",1)["ok"],"controller may bind a new actor after its previous actor is freed"):return false
    reusable.release()
    if not _check(survivor_torso.get_surface_override_material(0)==new_original and survivor_torso.get_surface_override_material(0)!=old_material,"freed actor state cannot contaminate the next actor restoration"):return false
    return true

func _run():
    var args: PackedStringArray=OS.get_cmdline_user_args()
    if args.size()!=4:print("PATCHWORK TORSO RUNTIME FAIL: expected base_resource_path root_pack_path raw|pck report_path");quit(1);return
    base_path=args[0];pack_root=args[1];mode=args[2]
    var passed: bool=_verify()
    for actor in actors:
        if is_instance_valid(actor):actor.free()
    actors.clear()
    if not passed:print("PATCHWORK TORSO RUNTIME FAIL: "+failure);quit(1);return
    var report: Dictionary={"contract":"meshvenn.patchwork.torso-runtime-validation","version":1,"passed":true,"mode":mode,"checks":checks,"check_count":checks.size(),"selection_policy":Runtime.SELECTION_POLICY,"damage_transfer":Runtime.DAMAGE_TRANSFER,"texture_routes":bundle["texture_routes"],"uv2_qualification":uv_proof,"raw_glb_available":FileAccess.file_exists(base_path),"generation_owner":"caller","body_seed_owner":"caller","external_processes":false,"gpu_rendering_qualified":false,"consumer_admission":false,"scope":"Headless actual imported mesh/skin/UV2 and source-free runtime application only"}
    var output:=FileAccess.open(args[3],FileAccess.WRITE)
    if output==null:print("PATCHWORK TORSO RUNTIME FAIL: cannot write receipt");quit(1);return
    output.store_string(JSON.stringify(report,"  ",true,true)+"\n");output.close()
    print("PATCHWORK TORSO RUNTIME PASS: "+str(checks.size())+" checks, "+mode);quit(0)
