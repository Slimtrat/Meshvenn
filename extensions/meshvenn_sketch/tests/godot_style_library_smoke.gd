extends SceneTree
## Real producer binding/presence tests. No gameplay or consumer admission.
const Adapter = preload("res://godot_module_adapter.gd")
const Assembly = preload("res://godot_body_assembly.gd")
const Colors = preload("res://texture_check.gd")
const REGIONS = ["left-arm", "right-arm", "left-leg", "right-leg", "head"]
const PACK_ID = "stytch-patchwork-library-v1"

var _error: String = ""
var _avatars: Array = []
var _pack: Dictionary
var _definitions: Dictionary = {}
var _runtime: bool = false
var _negative_actions: int = 0

func _initialize():call_deferred("_run")

func _require(condition: bool, message: String) -> bool:
    if not condition and _error.is_empty():_error=message
    return condition

func _frame(mask: int) -> Dictionary:
    return {"left-arm":bool(mask&1),"right-arm":bool(mask&2),"left-leg":bool(mask&4),"right-leg":bool(mask&8),"head":bool(mask&16),"body-core":true}

func _profile(skeleton: Skeleton3D) -> Array:
    var result: Array = []
    for i in skeleton.get_bone_count():
        result.append([skeleton.get_bone_name(i),skeleton.get_bone_parent(i),skeleton.get_bone_rest(i),
            skeleton.get_bone_pose_position(i),skeleton.get_bone_pose_rotation(i),skeleton.get_bone_pose_scale(i)])
    return result

func _actor() -> Dictionary:
    var resource = ResourceLoader.load("res://reference.glb","PackedScene",ResourceLoader.CACHE_MODE_IGNORE_DEEP)
    if not _require(resource is PackedScene,"Derived native reference is unavailable"):return {}
    var avatar: Node3D = resource.instantiate()
    root.add_child(avatar);_avatars.append(avatar)
    var skeletons: Array = Adapter._skeletons(avatar)
    if not _require(skeletons.size()==1 and skeletons[0].get_bone_count()==18,"One original eighteen-bone skeleton is required"):return {}
    var skeleton: Skeleton3D = skeletons[0]
    var regions: Dictionary = {};var torso: MeshInstance3D
    for region in REGIONS+["body-core"]:
        var expected: String = _pack["target"]["region_nodes"][region]
        var matches: Array = Adapter._meshes(skeleton).filter(func(m):return str(m.name)==expected)
        if not _require(matches.size()==1,"Missing or ambiguous native region: "+str(region)):return {}
        var mesh: MeshInstance3D = matches[0]
        if not _require(mesh.skin!=null and mesh.skin.get_bind_count()==18 and mesh.get_node_or_null(mesh.skeleton)==skeleton,"Native region lost skin: "+str(region)):return {}
        if region=="body-core":torso=mesh
        else:regions[region]=mesh
    if not _require(is_instance_valid(torso) and torso.visible,"The native torso must start visible"):return {}
    return {"avatar":avatar,"skeleton":skeleton,"regions":regions,"torso":torso,"profile":_profile(skeleton),"children":avatar.get_child_count()}

func _unchanged(context: Dictionary) -> bool:
    return _require(Adapter._skeletons(context["avatar"]).size()==1 and _profile(context["skeleton"])==context["profile"],"Native names/parents/rests/poses changed")

func _binding(node: Node3D, definition: Dictionary, context: Dictionary) -> bool:
    var meshes: Array = Adapter._meshes(node)
    if not _require(meshes.size()==1,"A module introduced another body mesh"):return false
    var mesh: MeshInstance3D = meshes[0]
    if not _require(mesh.get_node_or_null(mesh.skeleton)==context["skeleton"] and mesh.skin!=null and mesh.skin.get_bind_count()==18,"Module did not reuse the original native skeleton"):return false
    var seen: Array = []
    for i in mesh.skin.get_bind_count():
        var name: String = str(mesh.skin.get_bind_name(i))
        if not _require(not name in seen and context["skeleton"].find_bone(name)>=0,"Named native binds disappeared or duplicated"):return false
        seen.append(name)
    if not _require(Colors.verify(node,definition),"Module texture pixels changed"):return false
    return _unchanged(context)

func _visibility(context: Dictionary, frame: Dictionary, installed: Dictionary) -> bool:
    if not _require(context["torso"].visible,"Presence or head replacement hid the native torso"):return false
    var owned: Dictionary = {}
    for item in installed.values():
        var region: String = item["definition"]["replaces_region"]
        owned[region]=true
        if not _require(is_instance_valid(item["node"]) and item["node"].visible==frame[region],"Installed module resurrected absent anatomy"):return false
    for region in REGIONS:
        if not _require(context["regions"][region].visible==(frame[region] and not owned.has(region)),"Double member or wrong original native presence: "+str(region)):return false
    return true

func _controller(context: Dictionary, broken_regions: bool = false):
    var controller = Assembly.new()
    var regions: Dictionary = context["regions"].duplicate()
    if broken_regions:
        regions["head"].free()  # TEST ONLY: actual native region missing in this process.
        regions.erase("head")
    var result: Dictionary = controller.bind(context["avatar"],context["skeleton"],"res://",_pack,regions,_pack["target"]["character_sha256"])
    if not _require(result.get("ok",false),str(result.get("error","Assembly bind failed"))):return null
    return controller

func _schema() -> bool:
    if not _require(_pack.get("pack_id")==PACK_ID and _pack.get("contract")=="meshvenn.sketch.module-pack" and _pack.get("version")==1,"Unsupported style library"):return false
    if not _require(_pack.get("modules",[]).size()==10,"The library must contain exactly ten modules"):return false
    for definition in _pack["modules"]:
        var id: String = definition["id"]
        if not _require(not _definitions.has(id) and definition["category"]=="replacement" and definition["owner_region"]==definition["replaces_region"] and definition["replaces_region"] in REGIONS,"Duplicate or invalid whole module"):return false
        _definitions[id]=definition
    if not _require(Assembly.region_ids(_pack).size()==5 and "head" in Assembly.region_ids(_pack),"Library assembly needs five independent native regions"):return false
    if not _require(_pack["target"]["region_nodes"]["head"]!=_pack["target"]["region_nodes"]["body-core"],"Head aliases the torso"):return false
    var assigned: Array = [];var set_ids: Array = []
    if not _require(_pack.get("style_sets",[]).size()==5,"Exactly five style duos required"):return false
    for style in _pack["style_sets"]:
        if not _require(not style["set_id"] in set_ids and style.has("gameplay_bonus") and style["gameplay_bonus"]==null and style["module_ids"].size()==2,"Style sets must be distinct exact duos without producer gameplay bonuses"):return false
        set_ids.append(style["set_id"])
        var regions: Array = []
        for id in style["module_ids"]:
            if not _require(_definitions.has(id) and not id in assigned,"A style duo references missing or repeated modules"):return false
            var region: String = _definitions[id]["replaces_region"]
            if not _require(not region in regions,"A duo cannot occupy the same body region twice"):return false
            regions.append(region);assigned.append(id)
    if not _require(assigned.size()==10,"The five duos do not cover the ten modules"):return false
    if not _require(_pack.get("presets",[]).size()==5,"Exactly five review presets required"):return false
    var preset_ids: Array = []
    for preset in _pack["presets"]:
        var members: Array = preset["module_ids"]
        if not _require(not preset["id"] in preset_ids and members.size()>=2 and members.size()<=5,"Preset needs two through five distinct-region modules"):return false
        preset_ids.append(preset["id"]);var regions: Array = []
        for id in members:
            if not _require(_definitions.has(id),"Preset references an unknown module"):return false
            var region: String = _definitions[id]["replaces_region"]
            if not _require(not region in regions,"Preset doubles a native member"):return false
            regions.append(region)
    return _require(_pack.get("default_preset","") in preset_ids,"Missing explicit default review preset")

func _individuals(arguments: PackedStringArray) -> Dictionary:
    var context: Dictionary = _actor()
    if context.is_empty():return {}
    var count: int = 0;var frames: int = 0;var color_checks: int = 0
    for definition in _pack["modules"]:
        for region in REGIONS:context["regions"][region].visible=true
        var controller = _controller(context,arguments.has("--negative-region"))
        if controller==null:return {}
        var result: Dictionary = controller.install(definition["id"])
        if not _require(result.get("ok",false),str(result.get("error","Module install failed"))):return {}
        if not _binding(result["node"],definition,context):return {}
        color_checks+=1
        var children: int = context["avatar"].get_child_count()
        var members: int = controller.installed.size()
        var duplicate: Dictionary = controller.install(definition["id"])
        if not _require(not duplicate.get("ok",false) and context["avatar"].get_child_count()==children and controller.installed.size()==members,"Duplicate install changed the actor"):return {}
        _negative_actions+=1
        var broken: Dictionary = _frame(31);broken.erase("head")
        if not _require(not controller.set_presence(broken).get("ok",false),"Missing explicit native head presence was accepted"):return {}
        _negative_actions+=1
        for mask in 32:
            var frame: Dictionary = _frame(mask)
            if not _require(controller.set_presence(frame).get("ok",false),"Valid native presence frame rejected"):return {}
            if not _visibility(context,frame,controller.installed):return {}
            frames+=1
        var owner: String = definition["owner_region"]
        var wound := StandardMaterial3D.new();wound.albedo_color=Color(.6,.1,.1)
        context["regions"][owner].set_surface_override_material(0,wound)
        var absent: Dictionary = _frame(31);absent[owner]=false
        if not _require(controller.set_presence(absent).get("ok",false),"Owned absence frame rejected"):return {}
        if not _require(controller.remove(definition["id"]).get("ok",false),"Uninstall failed"):return {}
        if not _require(not context["regions"][owner].visible and context["regions"][owner].get_active_material(0)==wound,"Uninstall healed or regrew the original"):return {}
        controller.release()
        if not _require(context["avatar"].get_child_count()==context["children"],"Individual uninstall leaked nodes"):return {}
        if not _unchanged(context):return {}
        count+=1
    context["avatar"].free();_avatars.erase(context["avatar"])
    return {"modules":count,"presence_checks":frames,"install_remove_cycles":count,"color_checks":color_checks,"original_state_preserved":true,"torso_visibility_preserved":true}

func _presets() -> Dictionary:
    var reports: Array = [];var checks: int = 0;var installs: int = 0;var frame_count: int = 0;var negative_count: int = 0
    for preset in _pack["presets"]:
        var context: Dictionary = _actor()
        if context.is_empty():return {}
        var controller = _controller(context)
        if controller==null:return {}
        var selected: Dictionary = {}
        for id in preset["module_ids"]:
            var definition: Dictionary = _definitions[id]
            var result: Dictionary = controller.install(id)
            if not _require(result.get("ok",false),str(result.get("error","Preset install failed"))):return {}
            if not _binding(result["node"],definition,context):return {}
            selected[definition["replaces_region"]]=id;installs+=1
        var alternate: String = ""
        for definition in _pack["modules"]:
            if selected.has(definition["replaces_region"]) and not definition["id"] in preset["module_ids"]:
                alternate=definition["id"];break
        if not _require(not alternate.is_empty(),"Preset has no tested conflicting regional alternative"):return {}
        var children: int = context["avatar"].get_child_count();var installed_count: int = controller.installed.size()
        if not _require(not controller.install(alternate).get("ok",false) and context["avatar"].get_child_count()==children and controller.installed.size()==installed_count,"A second module owning the same region changed the preset"):return {}
        negative_count+=1;_negative_actions+=1
        var wound_region: String = "head" if selected.has("head") else str(selected.keys()[0])
        var wound := StandardMaterial3D.new();wound.albedo_color=Color(.7,.2,.1)
        context["regions"][wound_region].set_surface_override_material(0,wound)
        for mask in 32:
            var frame: Dictionary = _frame(mask)
            if not _require(controller.set_presence(frame).get("ok",false),"Preset rejected a native presence frame"):return {}
            if not _visibility(context,frame,controller.installed):return {}
            checks+=controller.installed.size();frame_count+=1
        var final_frame: Dictionary = _frame(0)
        if not _require(controller.set_presence(final_frame).get("ok",false),"Final absent anatomy frame rejected"):return {}
        for id in preset["module_ids"]:
            if not _require(controller.remove(id).get("ok",false),"Preset uninstall failed"):return {}
        if not _visibility(context,final_frame,controller.installed):return {}
        if not _require(context["regions"][wound_region].get_active_material(0)==wound,"Preset removal healed a hidden original"):return {}
        controller.release()
        if not _require(context["avatar"].get_child_count()==context["children"],"Preset removal leaked nodes"):return {}
        if not _unchanged(context):return {}
        reports.append({"id":preset["id"],"modules":preset["module_ids"],"regions":selected.keys(),"presence_frames":32,"owner_presence_checks":preset["module_ids"].size()*32,"original_state_preserved":true,"torso_visibility_preserved":true,"same_region_conflict_rejected":true})
        context["avatar"].free();_avatars.erase(context["avatar"])
    return {"ok":true,"preset_count":reports.size(),"presence_frames":frame_count,"mask_checks":checks,"install_remove_cycles":installs,"negative_actions":negative_count,"presets":reports,"original_state_preserved":true,"torso_visibility_preserved":true}

func _run():
    var arguments: PackedStringArray = OS.get_cmdline_user_args()
    _runtime=arguments.has("--runtime")
    var report_index: int = arguments.find("--report")
    if report_index<0 or report_index+1>=arguments.size():printerr("STYLE LIBRARY FAIL: Explicit report path required");quit(1);return
    var report_path: String = arguments[report_index+1]
    var payload = JSON.parse_string(FileAccess.get_file_as_string("res://pack.json"))
    if not payload is Dictionary:printerr("STYLE LIBRARY FAIL: Missing library manifest");quit(1);return
    _pack=payload
    if arguments.has("--negative-cache"):_pack["modules"][0]["runtime_scene"]["sha256"]="0".repeat(64)
    if arguments.has("--negative-texture"):
        var appearance: Dictionary = _pack["modules"][0]["appearance"]
        if appearance.has("surface_albedo"):appearance["surface_albedo"][0]["texture"]["pixel_sha256_rgba8"]="0".repeat(64)
        else:appearance["albedo"]["pixel_sha256_rgba8"]="0".repeat(64)
    if not _schema():_finish_failure();return
    if not _require(not _runtime or not FileAccess.file_exists("res://reference.glb"),"Reference source GLB leaked into PCK"):_finish_failure();return
    for definition in _pack["modules"]:
        if not _require(not _runtime or not FileAccess.file_exists("res://"+definition["skinned"]["file"]),"Module source GLB leaked into PCK"):_finish_failure();return
    var reference: Dictionary = _pack["target"]["assembly_reference"]
    var actual_reference_sha: String = str(reference["sha256"]) if _runtime else FileAccess.get_sha256("res://reference.glb")
    if not _require(reference["consumer_admission"]==false and reference["source_character_sha256"]==_pack["target"]["character_sha256"] and actual_reference_sha==reference["sha256"],"Derived reference identity changed"):_finish_failure();return
    var individual: Dictionary = _individuals(arguments)
    if individual.is_empty():_finish_failure();return
    var presets: Dictionary = _presets()
    if presets.is_empty():_finish_failure();return
    var artifacts: Dictionary = {}
    for definition in _pack["modules"]:artifacts[definition["id"]]={"skinned":definition["skinned"]["sha256"],"runtime_scene":definition["runtime_scene"]["sha256"]}
    var report: Dictionary = {"schema_version":1,"verification_status":"unknown","consumer_admission":false,"godot_version":Engine.get_version_info()["string"],"target_character_sha256":_pack["target"]["character_sha256"],
        "native_reference_route":"derived-producer-preview","native_reference_sha256":actual_reference_sha,"native_reference_source_bytes_available":not _runtime,"native_reference_remap_available":ResourceLoader.exists("res://reference.glb"),
        "skinned_modules":individual["modules"],"static_attachments":0,"native_skeletons":1,"owner_presence_checks":individual["presence_checks"],"individual_install_remove_cycles":individual["install_remove_cycles"],"individual_color_checks":individual["color_checks"],
        "style_sets_verified":_pack["style_sets"].size(),"exact_duo_sizes":[2,2,2,2,2],"module_artifacts":artifacts,"body_assembly":presets,"negative_actions":_negative_actions,
        "native_rests_preserved":true,"module_texture_pixels_preserved":true,"original_state_preserved":true,"torso_visibility_preserved":true,"source_free_pck":_runtime,"source_glbs_available":not _runtime,
        "scope":"Producer install/remove, native bind/profile, exact material pixels and explicit 32-state anatomical presence; no consumer/gameplay/contact or universal pose certification"}
    var file := FileAccess.open(report_path,FileAccess.WRITE)
    if file==null:_error="Cannot write explicit report path";_finish_failure();return
    file.store_string(JSON.stringify(report,"  ")+"\n");file.close()
    print("STYLE LIBRARY ","SOURCE-FREE PCK" if _runtime else "NATIVE"," PASS: ",individual["modules"]," modules; ",individual["presence_checks"]," individual presence checks; ",presets["preset_count"]," presets; ",presets["presence_frames"]," preset frames")
    quit(0)

func _finish_failure():
    for avatar in _avatars:
        if is_instance_valid(avatar):avatar.free()
    _avatars.clear()
    printerr("STYLE LIBRARY FAIL: ",_error)
    quit(1)
