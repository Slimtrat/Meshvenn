extends SceneTree
const Adapter = preload("res://godot_module_adapter.gd")

func _initialize():call_deferred("check")

func require(condition: bool, message: String):
    if not condition:
        printerr("WORKSHOP GODOT FAIL: ",message)
        quit(1)
        assert(false,message)

func world_bounds(node: MeshInstance3D) -> AABB:
    var bounds := AABB();var first := true
    for surface in node.mesh.get_surface_count():
        var points: PackedVector3Array = node.mesh.surface_get_arrays(surface)[Mesh.ARRAY_VERTEX]
        for point in points:
            var world: Vector3 = node.global_transform*point
            if first:bounds=AABB(world,Vector3.ZERO);first=false
            else:bounds=bounds.expand(world)
    return bounds

func skinned_world_bounds(node: MeshInstance3D, skeleton: Skeleton3D) -> AABB:
    # MeshInstance transforms alone are not the displayed skinned surface.
    var bounds := AABB();var first := true
    for surface in node.mesh.get_surface_count():
        var arrays: Array = node.mesh.surface_get_arrays(surface)
        var points: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
        var joints: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
        var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
        for i in points.size():
            var p := Vector3.ZERO
            for k in 4:
                var weight: float = weights[i*4+k]
                if weight==0:continue
                var bind: int = joints[i*4+k]
                var bone: int = skeleton.find_bone(str(node.skin.get_bind_name(bind)))
                p+=(skeleton.get_bone_global_pose(bone)*node.skin.get_bind_pose(bind)*points[i])*weight
            p=skeleton.global_transform*p
            if first:bounds=AABB(p,Vector3.ZERO);first=false
            else:bounds=bounds.expand(p)
    return bounds

func check():
    var pack: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://pack.json"))
    var expected: Array = {"stytch-workshop-v1":[10,6],"stytch-gameplay-v1":[8,8],"stytch-body-v1":[4,0],"stytch-imagegen-harvest-v1":[1,0],"stytch-imagegen-character-set-v1":[4,0]}.get(pack.get("pack_id"),[])
    require(expected.size()==2,"Unknown module catalog")
    require(pack["modules"].size()==expected[0],"Incomplete module catalog")
    var reference_identity: String = pack["target"]["character_sha256"]
    if pack["target"].has("assembly_reference"):
        reference_identity=pack["target"]["assembly_reference"]["sha256"]
    require(FileAccess.get_sha256("res://reference.glb")==reference_identity,"Actual reference bytes do not match the declared source or derived preview")
    var avatar: Node3D = load("res://reference.glb").instantiate()
    root.add_child(avatar)
    var skeleton: Skeleton3D = Adapter._skeletons(avatar)[0]
    var rests: Array = []
    for i in skeleton.get_bone_count():rests.append(skeleton.get_bone_rest(i))
    var installed: Array = []
    for definition in pack["modules"]:
        var result: Dictionary = Adapter.mount_skinned(avatar,skeleton,"res://",pack,definition["id"],pack["target"]["character_sha256"])
        require(result["ok"],str(result.get("error")))
        require(load("res://texture_check.gd").verify(result["node"],definition),"Module texture pixels changed")
        installed.append(result)
        var meshes: Array = Adapter._meshes(result["node"])
        require(meshes.size()==1,"Unexpected surface count")
        require(meshes[0].get_node(meshes[0].skeleton)==skeleton,"Equipment retained another skeleton")
        require(meshes[0].skin.get_bind_count()==18,"A native bind disappeared")
        var template: Node3D = load("res://"+definition["skinned"]["file"]).instantiate()
        var template_mesh: MeshInstance3D = Adapter._meshes(template)[0]
        require(meshes[0].get_active_material(0)!=template_mesh.get_active_material(0),"Module materials are shared between characters")
        template.free()
    require(Adapter._skeletons(avatar).size()==1,"Duplicate native skeleton survived installation")
    var presence_count: int = 32 if pack["pack_id"]=="stytch-gameplay-v1" else (32 if pack["pack_id"]=="stytch-imagegen-character-set-v1" else 16)
    for mask in presence_count:
        var presence: Dictionary = {"body-core":bool(mask&16) if pack["pack_id"]=="stytch-gameplay-v1" else true,"left-arm":bool(mask&1),"right-arm":bool(mask&2),"left-leg":bool(mask&4),"right-leg":bool(mask&8)}
        if pack["pack_id"]=="stytch-imagegen-character-set-v1":presence["head"]=bool(mask&16)
        for module in installed:
            require(Adapter.apply_presence(module,presence)["ok"],"Presence frame rejected")
            require(module["node"].visible==presence[module["definition"]["owner_region"]],"Absent anatomy resurrected equipment")
    var child_count: int = avatar.get_child_count()
    require(not Adapter.mount_skinned(avatar,skeleton,"res://",pack,pack["modules"][0]["id"],pack["target"]["character_sha256"])["ok"],"Duplicate module accepted")
    require(not Adapter.mount_skinned(avatar,skeleton,"res://",pack,"unknown",pack["target"]["character_sha256"])["ok"],"Unknown module accepted")
    require(not Adapter.mount_skinned(avatar,skeleton,"res://",pack,pack["modules"][0]["id"],"foreign-character")["ok"],"Foreign asset accepted")
    require(avatar.get_child_count()==child_count,"Rejected installation leaked nodes")
    var static_count: int = 0
    for definition in pack["modules"]:
        if not definition.has("attachment"):continue
        var attachment: Node3D = load("res://"+definition["attachment"]["file"]).instantiate()
        require(Adapter._skeletons(attachment).is_empty() and Adapter._meshes(attachment).size()==1,"Static attachment contains a rig or body")
        if definition.get("socket_id")!=null:
            var sockets: Array = pack["target"]["sockets"].filter(func(s):return s["id"]==definition["socket_id"])
            require(sockets.size()==1,"Missing exact attachment socket")
            var socket: Dictionary = sockets[0];var q: Array = socket["rotation"]
            var shift: Array = socket["translation"];var scale: Array = socket["scale"]
            var anchor := BoneAttachment3D.new();anchor.bone_name=definition["parent_joint"];skeleton.add_child(anchor)
            var offset := Node3D.new();anchor.add_child(offset)
            offset.transform=Transform3D(Basis(Quaternion(q[0],q[1],q[2],q[3])).scaled(Vector3(scale[0],scale[1],scale[2])),Vector3(shift[0],shift[1],shift[2]))
            offset.add_child(attachment)
            await process_frame
            var actual: AABB = world_bounds(Adapter._meshes(attachment)[0])
            var selected: Dictionary = installed.filter(func(item):return item["definition"]["id"]==definition["id"])[0]
            var reference: AABB = skinned_world_bounds(Adapter._meshes(selected["node"])[0],skeleton)
            if actual.position.distance_to(reference.position)>=0.00005 or actual.end.distance_to(reference.end)>=0.00005:
                print("STATIC_MOUNT_DIAGNOSTIC ",definition["id"]," actual=",actual," reference=",reference," anchor=",anchor.global_transform," bone_rest=",skeleton.global_transform*skeleton.get_bone_global_rest(skeleton.find_bone(definition["parent_joint"])))
            require(actual.position.distance_to(reference.position)<0.00005 and actual.end.distance_to(reference.end)<0.00005,"Socket attachment placement/normalization differs")
            anchor.free()
        else:attachment.free()
        static_count+=1
    require(static_count==expected[1],"Static attachment variants are incomplete")
    for i in skeleton.get_bone_count():require(skeleton.get_bone_rest(i)==rests[i],"Original native rest changed")
    var forearm: int = skeleton.find_bone("forearm.L")
    skeleton.set_bone_pose_rotation(forearm,Quaternion(Vector3.RIGHT,PI/2))
    skeleton.force_update_all_bone_transforms()
    require(skeleton.get_bone_global_pose(forearm)!=skeleton.get_bone_global_rest(forearm),"Native control did not move")
    for module in installed:module["node"].free()
    require(Adapter._skeletons(avatar).size()==1 and skeleton.get_bone_count()==18,"Uninstall changed the native rig")
    var assembly: Dictionary = {}
    if pack["pack_id"] in ["stytch-body-v1","stytch-imagegen-harvest-v1","stytch-imagegen-character-set-v1"]:
        assembly=load("res://body_assembly_check.gd").exercise(avatar,skeleton,pack)
        require(assembly.get("ok",false),str(assembly.get("error")))
    print("WORKSHOP GODOT PASS: ",installed.size()," real GLBs on one native skeleton; ",installed.size()*presence_count," owner-presence checks.")
    var report: Dictionary = {"schema_version":1,"godot_version":Engine.get_version_info()["string"],"target_character_sha256":pack["target"]["character_sha256"],
        "skinned_modules":installed.size(),"static_attachments":static_count,"native_skeletons":1,"owner_presence_checks":installed.size()*presence_count,"native_rests_preserved":true,"module_texture_pixels_preserved":true}
    report["native_reference_sha256"]=reference_identity
    report["native_reference_route"]="derived-producer-preview" if pack["target"].has("assembly_reference") else "original-reference"
    if not assembly.is_empty():report["body_assembly"]=assembly
    report["module_artifacts"]={}
    for definition in pack["modules"]:
        var hashes: Dictionary = {}
        for kind in ["skinned","attachment","runtime_scene","runtime_attachment_scene"]:
            if definition.has(kind):hashes[kind]=definition[kind]["sha256"]
        report["module_artifacts"][definition["id"]]=hashes
    var report_file := FileAccess.open("res://godot-validation.json",FileAccess.WRITE)
    report_file.store_string(JSON.stringify(report,"  ")+"\n");report_file.close()
    avatar.free();quit(0)
