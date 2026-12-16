extends SceneTree
const Adapter = preload("res://godot_module_adapter.gd")
func _initialize():call_deferred("check")
func require(condition: bool, message: String) -> bool:
    if condition:return true
    printerr("WORKSHOP RUNTIME FAIL: ",message);quit(1);return false
func check():
    if not require(not FileAccess.file_exists("res://reference.glb"),"Reference GLB leaked into runtime PCK"):return
    var payload = JSON.parse_string(FileAccess.get_file_as_string("res://pack.json"))
    if not require(payload is Dictionary,"Missing runtime manifest"):return
    var pack: Dictionary = payload
    var arguments: PackedStringArray = OS.get_cmdline_user_args()
    if arguments.has("--negative-cache"):pack["modules"][0]["runtime_scene"]["sha256"]="0".repeat(64)
    if arguments.has("--negative-rigid-cache"):pack["modules"][0]["runtime_attachment_scene"]["sha256"]="0".repeat(64)
    if arguments.has("--negative-texture"):
        if pack["modules"][0]["appearance"].has("surface_albedo"):pack["modules"][0]["appearance"]["surface_albedo"][0]["texture"]["pixel_sha256_rgba8"]="0".repeat(64)
        else:pack["modules"][0]["appearance"]["albedo"]["pixel_sha256_rgba8"]="0".repeat(64)
    var reference = load("res://reference.glb")
    if not require(reference is PackedScene,"Reference imported scene is unavailable"):return
    var avatar: Node3D = reference.instantiate()
    root.add_child(avatar)
    if not require(Adapter._skeletons(avatar).size()==1,"Reference native skeleton is unavailable"):return
    var skeleton: Skeleton3D = Adapter._skeletons(avatar)[0]
    var rests: Array = []
    for i in skeleton.get_bone_count():rests.append(skeleton.get_bone_rest(i))
    var count: int = 0;var installed: Array = []
    var rigid_count: int = 0
    for definition in pack["modules"]:
        if not require(not FileAccess.file_exists("res://"+definition["skinned"]["file"]),"Module GLB leaked into runtime PCK"):return
        var result: Dictionary = Adapter.mount_skinned(avatar,skeleton,"res://",pack,definition["id"],pack["target"]["character_sha256"])
        if not require(result["ok"],str(result.get("error"))):return
        if not require(Adapter._meshes(result["node"])[0].get_node(Adapter._meshes(result["node"])[0].skeleton)==skeleton,"Wrong runtime skeleton"):return
        if not require(load("res://texture_check.gd").verify(result["node"],definition),"Module texture pixels changed"):return
        installed.append(result);count+=1
        if pack["pack_id"]=="stytch-gameplay-v1":
            if not require(not FileAccess.file_exists("res://"+definition["attachment"]["file"]),"Rigid source GLB leaked into runtime PCK"):return
            var record: Dictionary = definition["runtime_attachment_scene"]
            if not require(record["source_sha256"]==definition["attachment"]["sha256"] and FileAccess.get_sha256("res://"+record["file"])==record["sha256"],"Rigid runtime scene is stale"):return
            var rigid: Node3D = ResourceLoader.load("res://"+record["file"],"PackedScene",ResourceLoader.CACHE_MODE_IGNORE_DEEP).instantiate()
            if not require(Adapter._skeletons(rigid).is_empty() and Adapter._meshes(rigid).size()==1,"Rigid runtime scene contains a body or skeleton"):return
            if not require(rigid.get_meta("meshvenn_module_source_sha256","")==record["source_sha256"] and rigid.get_meta("meshvenn_module_id","")==definition["id"] and rigid.get_meta("meshvenn_target_character_sha256","")==pack["target"]["character_sha256"],"Rigid runtime identity differs"):return
            rigid.free();rigid_count+=1
    var expected: int = {"stytch-workshop-v1":10,"stytch-gameplay-v1":8,"stytch-body-v1":4,"stytch-imagegen-harvest-v1":1,"stytch-imagegen-character-set-v1":4}.get(pack.get("pack_id"),0)
    if not require(expected>0 and count==expected and Adapter._skeletons(avatar).size()==1,"Runtime module/rig count changed"):return
    var presence_count: int = 32 if pack["pack_id"]=="stytch-gameplay-v1" else (32 if pack["pack_id"]=="stytch-imagegen-character-set-v1" else 16)
    for mask in presence_count:
        var presence: Dictionary = {"body-core":bool(mask&16) if pack["pack_id"]=="stytch-gameplay-v1" else true,"left-arm":bool(mask&1),"right-arm":bool(mask&2),"left-leg":bool(mask&4),"right-leg":bool(mask&8)}
        if pack["pack_id"]=="stytch-imagegen-character-set-v1":presence["head"]=bool(mask&16)
        for module in installed:
            if not require(Adapter.apply_presence(module,presence)["ok"],"Runtime presence rejected"):return
            if not require(module["node"].visible==presence[module["definition"]["owner_region"]],"Runtime ownership changed"):return
    for i in skeleton.get_bone_count():
        if not require(skeleton.get_bone_rest(i)==rests[i],"Runtime native rest changed"):return
    for module in installed:module["node"].free()
    var assembly: Dictionary = {}
    if pack["pack_id"] in ["stytch-body-v1","stytch-imagegen-harvest-v1","stytch-imagegen-character-set-v1"]:
        assembly=load("res://body_assembly_check.gd").exercise(avatar,skeleton,pack)
        if not require(assembly.get("ok",false),str(assembly.get("error"))):return
    print("WORKSHOP SOURCE-FREE PCK PASS: ",count," modules on one existing skeleton, zero source GLBs available.")
    if not arguments.is_empty():
        var report: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(arguments[0]))
        if not assembly.is_empty():report["runtime_body_assembly"]=assembly
        report["runtime_texture_pixels_preserved"]=true
        report["source_free_pck"]=true;report["source_glbs_available"]=false;report["runtime_modules"]=count
        report["runtime_owner_presence_checks"]=count*presence_count;report["runtime_native_rests_preserved"]=true
        report["runtime_rigid_attachments"]=rigid_count
        var file := FileAccess.open(arguments[0],FileAccess.WRITE)
        file.store_string(JSON.stringify(report,"  ")+"\n");file.close()
    avatar.free();quit(0)
