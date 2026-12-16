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
func _actor(attach: bool=true) -> Node3D:
    var scene=ResourceLoader.load(base_path,"PackedScene",ResourceLoader.CACHE_MODE_REUSE)
    if not scene is PackedScene:return null
    var actor: Node3D=scene.instantiate()
    if attach:root.add_child(actor)
    actors.append(actor)
    return actor
func _mesh_fingerprint(torso: MeshInstance3D) -> String:
    var source: Array=[]
    for surface in torso.mesh.get_surface_count():source.append(torso.mesh.surface_get_arrays(surface))
    for bind in torso.skin.get_bind_count():source.append([torso.skin.get_bind_name(bind),torso.skin.get_bind_bone(bind),torso.skin.get_bind_pose(bind)])
    var skeleton: Skeleton3D=torso.get_node(torso.skeleton)
    for bone in skeleton.get_bone_count():source.append([skeleton.get_bone_name(bone),skeleton.get_bone_parent(bone),skeleton.get_bone_rest(bone)])
    return Runtime._hash(var_to_bytes(source))
func _scene_owners(node: Node) -> Array:
    var result: Array=[{"node":node,"owner":node.owner}]
    for child in node.get_children():result.append_array(_scene_owners(child))
    return result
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

func _verify_detached_lifecycle() -> bool:
    var actor: Node3D=_actor(false)
    if not _check(actor!=null and not actor.is_inside_tree(),"real runtime base instantiated without SceneTree insertion"):return false
    var torso: MeshInstance3D=_find_torso(actor)
    if not _check(torso!=null,"detached native torso found"):return false
    var skeleton: Skeleton3D=torso.get_node(torso.skeleton)
    var fingerprint: String=_mesh_fingerprint(torso)
    var initial: Material=StandardMaterial3D.new();torso.set_surface_override_material(0,initial)
    var controller=Runtime.new()
    var installed: Dictionary=controller.apply_generation(actor,torso,wrapper["uv2_contract"],bundle,"stytch",42)
    if not _check(installed["ok"],"apply succeeds before SceneTree insertion: "+str(installed.get("error",""))):return false
    var material: ShaderMaterial=installed["material"]
    var base_texture: Texture2D=material.get_shader_parameter("base_texture")
    var wear_texture: Texture2D=material.get_shader_parameter("wear_texture")
    var numbered: Dictionary=controller.update_generation_number(43)
    if not _check(numbered["ok"] and numbered["material"]==material and numbered["receipt"]["serial_text"]=="#0043" and numbered["receipt"]["selection_sha256"]==installed["receipt"]["selection_sha256"],"detached generation update preserves material and appearance"):return false
    var badge: Texture2D=material.get_shader_parameter("badge_texture")
    var worn: Dictionary=controller.update_damage_visual(.75)
    if not _check(worn["ok"] and worn["material"]==material and material.get_shader_parameter("base_texture")==base_texture and material.get_shader_parameter("wear_texture")==wear_texture and material.get_shader_parameter("badge_texture")==badge and float(material.get_shader_parameter("damage_visual"))==.75,"detached wear update preserves exact textures and badge"):return false
    controller.release()
    if not _check(not actor.is_inside_tree() and torso.get_surface_override_material(0)==initial and not torso.has_meta(Runtime.OWNER_META) and _mesh_fingerprint(torso)==fingerprint,"detached release restores material without tree entry or mesh/skin/rest changes"):return false
    var local_frame: Dictionary=Runtime._owner_local_frame(actor,skeleton)
    if not _check(local_frame["ok"],"detached owner-local skeleton frame composed"):return false
    if not _check(Runtime._owner_local_frame(skeleton,skeleton)["frame"]==Transform3D.IDENTITY,"Skeleton3D may itself be the reference owner"):return false
    var outer:=Node3D.new();outer.name="TransformOuter"
    outer.position=Vector3(2.4,-1.7,3.8);outer.rotation=Vector3(.3,-.4,.15);outer.scale=Vector3(1.7,.65,1.2)
    var inner:=Node3D.new();inner.name="TransformInner"
    inner.position=Vector3(-.8,2.1,-.4);inner.rotation=Vector3(-.2,.35,-.3);inner.scale=Vector3(.75,1.4,.85)
    root.add_child(outer);actors.append(outer);outer.add_child(inner)
    actor.position=Vector3(3,-.5,1.4);actor.rotation=Vector3(.1,-.23,.17);actor.scale=Vector3(.9,1.05,1.2)
    inner.add_child(actor)
    var attached_frame: Dictionary=Runtime._owner_local_frame(actor,skeleton)
    if not _check(attached_frame["ok"] and attached_frame["frame"]==local_frame["frame"],"owner-local frame is unchanged under two rotated nonuniformly scaled ancestors"):return false
    # Only this attached test reads world transforms; the production helper never does.
    var previous_formula: Transform3D=actor.global_transform.affine_inverse()*skeleton.global_transform
    if not _check(attached_frame["frame"].is_equal_approx(previous_formula),"attached local composition matches former global inverse formula"):return false
    var attached: Dictionary=controller.apply_generation(actor,torso,wrapper["uv2_contract"],bundle,"stytch",43,.75)
    if not _check(attached["ok"] and attached["receipt"]["selection_sha256"]==installed["receipt"]["selection_sha256"] and attached["receipt"]["uv2_qualification"]["max_uv_error"]==installed["receipt"]["uv2_qualification"]["max_uv_error"],"same avatar validates after attachment without source-frame drift"):return false
    var attached_badge: Dictionary=controller.update_generation_number(44)
    var attached_wear: Dictionary=controller.update_damage_visual(1.)
    if not _check(attached_badge["ok"] and attached_wear["ok"] and attached_badge["material"]==attached["material"] and attached_wear["material"]==attached["material"],"attached badge and wear updates retain the installed material"):return false
    controller.release()
    if not _check(torso.get_surface_override_material(0)==initial and _mesh_fingerprint(torso)==fingerprint,"attached release preserves exact original arrays and material"):return false
    # The owner's own world-inheritance policy is excluded from the reference frame.
    actor.top_level=true
    var owner_top: Dictionary=Runtime.validate_body_uv2(actor,torso,wrapper["uv2_contract"])
    actor.top_level=false
    if not _check(owner_top["ok"],"owner itself may be top_level because its transform is excluded"):return false
    inner.remove_child(actor)
    var harness:=Node3D.new();harness.name="DetachedOwnershipHarness";actors.append(harness);harness.add_child(actor)
    var donor: Node3D=_actor(false);harness.add_child(donor)
    var external: Skeleton3D=_find_torso(donor).get_node(_find_torso(donor).skeleton)
    var saved_skeleton: NodePath=torso.skeleton
    torso.skeleton=torso.get_path_to(external)
    if not _check(not torso.skeleton.is_absolute() and torso.get_node_or_null(torso.skeleton)==external and external.get_bone_count()==18 and not actor.is_ancestor_of(external),"relative NodePath resolves a real eighteen-bone Skeleton3D outside owner"):return false
    for attached_negative in [false,true]:
        if attached_negative:root.add_child(harness)
        var rejected: Dictionary=controller.apply_generation(actor,torso,wrapper["uv2_contract"],bundle,"stytch",44)
        if not _check(not rejected["ok"] and rejected["error"]=="Native Skeleton3D lies outside avatar owner" and torso.get_surface_override_material(0)==initial and not torso.has_meta(Runtime.OWNER_META),"external Skeleton3D rejected before frame calculation, material intact; attached="+str(attached_negative)):return false
    torso.skeleton=saved_skeleton
    root.remove_child(harness)
    if not _check(_mesh_fingerprint(torso)==fingerprint,"external-skeleton rejection leaves actual mesh, Skin and native rests intact"):return false
    skeleton.top_level=true
    var top_rejected: Dictionary=controller.apply_generation(actor,torso,wrapper["uv2_contract"],bundle,"stytch",44)
    skeleton.top_level=false
    if not _check(not top_rejected["ok"] and top_rejected["error"].contains("top_level") and torso.get_surface_override_material(0)==initial,"top_level skeleton below owner is refused cleanly"):return false
    torso.top_level=true
    var torso_top: Dictionary=controller.apply_generation(actor,torso,wrapper["uv2_contract"],bundle,"stytch",44)
    torso.top_level=false
    if not _check(not torso_top["ok"] and torso_top["error"].contains("top_level") and torso.get_surface_override_material(0)==initial,"top_level torso below owner is refused cleanly"):return false
    for scaled_node in [skeleton,torso]:
        scaled_node.set_disable_scale(true)
        var scale_rejected: Dictionary=controller.apply_generation(actor,torso,wrapper["uv2_contract"],bundle,"stytch",44)
        scaled_node.set_disable_scale(false)
        if not _check(not scale_rejected["ok"] and scale_rejected["error"].contains("disabled scale inheritance") and torso.get_surface_override_material(0)==initial,"disabled scale inheritance below owner is refused cleanly"):return false
    var parent: Node=skeleton.get_parent();var original_index: int=skeleton.get_index()
    var owners: Array=_scene_owners(skeleton)
    # This fixture temporarily reparents a PackedScene subtree. Clear its scene
    # ownership first, and restore it only after the original hierarchy is back.
    for entry in owners:entry["node"].owner=null
    var breaker:=Node.new();breaker.name="NonSpatialBreak"
    parent.remove_child(skeleton);parent.add_child(breaker);breaker.add_child(skeleton)
    var broken: Dictionary=controller.apply_generation(actor,torso,wrapper["uv2_contract"],bundle,"stytch",44)
    breaker.remove_child(skeleton);parent.remove_child(breaker);breaker.free();parent.add_child(skeleton);parent.move_child(skeleton,original_index)
    for entry in owners:entry["node"].owner=entry["owner"]
    for entry in owners:
        if not _check(entry["node"].owner==entry["owner"],"temporary nonspatial fixture restores PackedScene ownership"):return false
    if not _check(not broken["ok"] and broken["error"].contains("non-Node3D") and torso.get_surface_override_material(0)==initial and _mesh_fingerprint(torso)==fingerprint,"non-Node3D inheritance break is refused without mutations"):return false
    controller.release()
    return true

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
    if not _verify_detached_lifecycle():return false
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
