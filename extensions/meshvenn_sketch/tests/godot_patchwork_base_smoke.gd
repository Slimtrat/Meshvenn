extends SceneTree
## Actual native import check. Metadata is tied to live nodes, skins and UV2 arrays.
var imported: Array=[]
var failed:bool=false
func _initialize():call_deferred("check")
func need(value:bool,message:String)->bool:
    if not value:
        failed=true;push_error("PATCHWORK BASE FAIL: "+message);quit(1)
    return value
func meshes(node:Node)->Array:
    var result:Array=[]
    if node is MeshInstance3D:result.append(node)
    for child in node.get_children():result.append_array(meshes(child))
    return result
func skeletons(node:Node)->Array:
    var result:Array=[]
    if node is Skeleton3D:result.append(node)
    for child in node.get_children():result.append_array(skeletons(child))
    return result
func actor(path:String)->Node3D:
    var doc:=GLTFDocument.new();var state:=GLTFState.new()
    if not need(doc.append_from_file(path,state)==OK,"Native GLTFDocument import failed"):return null
    var result=doc.generate_scene(state)
    if not need(result is Node3D,"Native scene is missing"):return null
    root.add_child(result);imported.append(result);return result
func document(path:String)->Dictionary:
    var bytes:PackedByteArray=FileAccess.get_file_as_bytes(path)
    if not need(bytes.size()>28 and bytes.slice(0,4).get_string_from_utf8()=="glTF","Invalid GLB"):return {}
    return JSON.parse_string(bytes.slice(20,20+bytes.decode_u32(12)).get_string_from_utf8())
func bind_name(mesh:MeshInstance3D,rig:Skeleton3D,index:int)->String:
    var name:String=str(mesh.skin.get_bind_name(index))
    if name.is_empty():name=str(rig.get_bone_name(mesh.skin.get_bind_bone(index)))
    return name
func corner_key(arrays:Array,index:int,mesh:MeshInstance3D,rig:Skeleton3D)->String:
    var p:Vector3=arrays[Mesh.ARRAY_VERTEX][index];var n:Vector3=arrays[Mesh.ARRAY_NORMAL][index]
    var uv:Vector2=arrays[Mesh.ARRAY_TEX_UV][index]
    var data:PackedByteArray=PackedFloat32Array([p.x,p.y,p.z,n.x,n.y,n.z,uv.x,uv.y]).to_byte_array()
    var bones=arrays[Mesh.ARRAY_BONES];var weights=arrays[Mesh.ARRAY_WEIGHTS]
    var stride:int=bones.size()/arrays[Mesh.ARRAY_VERTEX].size();var named:Array=[]
    for k in stride:
        var weight:float=weights[index*stride+k]
        if weight>0:named.append([bind_name(mesh,rig,bones[index*stride+k]),weight])
    named.sort_custom(func(a,b):return a[0]<b[0])
    for row in named:data.append_array(str(row[0]).to_utf8_buffer());data.append(0);data.append_array(PackedFloat32Array([row[1]]).to_byte_array())
    return data.hex_encode()
func triangle_keys(mesh:MeshInstance3D,rig:Skeleton3D)->Dictionary:
    var result:Dictionary={}
    for surface in mesh.mesh.get_surface_count():
        var arrays:Array=mesh.mesh.surface_get_arrays(surface);var indices=arrays[Mesh.ARRAY_INDEX]
        if not need(indices!=null and indices.size()%3==0,"Indexed triangles required"):return {}
        for start in range(0,indices.size(),3):
            var corners:Array=[]
            for k in 3:corners.append(corner_key(arrays,indices[start+k],mesh,rig))
            var rotations:Array=[]
            for k in 3:rotations.append(str(surface)+":"+"/".join([corners[k],corners[(k+1)%3],corners[(k+2)%3]]))
            rotations.sort();var key:String=rotations[0]
            result[key]=result.get(key,0)+1
    return result
func check():
    var args:PackedStringArray=OS.get_cmdline_user_args()
    if not need(args.size()==5,"Pass base GLB, manifest, B289 GLB, 47BC GLB and output report"):return
    var manifest:Dictionary=JSON.parse_string(FileAccess.get_file_as_string(args[1]))
    var json:Dictionary=document(args[0]);var meta:Dictionary=json.get("asset",{}).get("extras",{}).get("meshvenn_modular_character",{})
    if not need(meta==manifest["contract"],"Native v1 GLB envelope differs from manifest"):return
    var regions:Dictionary={}
    for region in meta["spec"]["regions"]:regions[region["id"]]=region["node_name"]
    if not need(regions=={"body-core":"Cloth_body_core","head":"Cloth_head","left-arm":"Cloth_left_arm","right-arm":"Cloth_right_arm","left-leg":"Cloth_left_leg","right-leg":"Cloth_right_leg"},"Six explicit source regions required"):return
    var require_tags:bool=manifest.get("pack_id")=="stytch-patchwork-runtime-v2"
    var tag_count:int=0
    if require_tags:
        for region in meta["spec"]["regions"]:
            var node_id:int=int(meta["bindings"]["region_nodes"][region["id"]])
            var extras:Dictionary=json["nodes"][node_id].get("extras",{})
            if not need(extras.get("meshvenn_region_id")==region["id"],"Native region ID tag missing or invalid: "+region["id"]):return
            if not need(extras.get("meshvenn_region_role")==region["role"],"Native region role tag missing or invalid: "+region["id"]):return
            tag_count+=2
    var new_actor:Node3D=actor(args[0]);var original:Node3D=actor(args[2]);var source47:Node3D=actor(args[3])
    if failed:return
    if not need(meshes(new_actor).size()==6 and skeletons(new_actor).size()==1,"Expected unequipped six-mesh body, not pre-equipped hero"):return
    var rig:Skeleton3D=skeletons(new_actor)[0];var previous:Skeleton3D=skeletons(original)[0];var old47:Skeleton3D=skeletons(source47)[0]
    if not need(rig.get_bone_count()==18 and previous.get_bone_count()==18 and old47.get_bone_count()==18,"Expected eighteen native 47BC bones"):return
    for i in rig.get_bone_count():
        var name:String=str(rig.get_bone_name(i));var a:int=previous.find_bone(name);var b:int=old47.find_bone(name)
        if not need(a>=0 and b>=0,"Missing original native bone"):return
        if not need(rig.get_bone_rest(i)==previous.get_bone_rest(a) and rig.get_bone_global_rest(i)==previous.get_bone_global_rest(a),"B289 native rest delta"):return
        if not need(rig.get_bone_rest(i)==old47.get_bone_rest(b) and rig.get_bone_global_rest(i)==old47.get_bone_global_rest(b),"47BC native rest delta"):return
    var old_meshes:Dictionary={}
    for mesh in meshes(original):old_meshes[str(mesh.name)]=mesh
    var tri_count:int=0;var uv_vertices:int=0;var inside:int=0;var unique:Dictionary={}
    for mesh in meshes(new_actor):
        var name:String=str(mesh.name)
        if not need(old_meshes.has(name),"Unexpected imported source region"):return
        var old:MeshInstance3D=old_meshes[name]
        if not need(mesh.skin!=null and mesh.skin.get_bind_count()==18,"Native bind count changed"):return
        var binds:Dictionary={}
        for i in old.skin.get_bind_count():binds[bind_name(old,previous,i)]=old.skin.get_bind_pose(i)
        for i in mesh.skin.get_bind_count():
            if not need(mesh.skin.get_bind_pose(i)==binds[bind_name(mesh,rig,i)],"Native inverse bind delta"):return
        var actual:Dictionary=triangle_keys(mesh,rig);var expected:Dictionary=triangle_keys(old,previous)
        if failed:return
        if not need(actual==expected,"Actual imported triangle-corner geometry, UV0 or skin values changed"):return
        for count in actual.values():tri_count+=int(count)
        if name==regions["body-core"]:
            for surface in mesh.mesh.get_surface_count():
                var arrays:Array=mesh.mesh.surface_get_arrays(surface);var uv2=arrays[Mesh.ARRAY_TEX_UV2];var vertices=arrays[Mesh.ARRAY_VERTEX]
                if not need(uv2!=null and uv2.size()==vertices.size() and uv2.size()>0,"Actual torso has no complete UV2"):return
                for point in uv2:
                    if not need(is_finite(point.x) and is_finite(point.y),"Nonfinite real UV2"):return
                    unique[str(point)]=true;uv_vertices+=1
                    if point.x>=0 and point.x<=1 and point.y>=0 and point.y<=1:inside+=1
    if not need(tri_count==17512,"Unequipped triangle budget changed"):return
    if not need(unique.size()>=16 and inside>0,"UV2 is constant or has no front serial support"):return
    var head_socket:Dictionary={}
    for socket in meta["spec"]["sockets"]:
        if socket["id"]=="attach-head":head_socket=socket
    if not need(head_socket.get("region_id")=="head" and head_socket.get("parent_bone")=="head","Head socket is still torso-owned"):return
    var bindings:Dictionary=meta["bindings"]
    for region in regions:
        var node:int=int(bindings["region_nodes"][region])
        if not need(json["nodes"][node]["name"]==regions[region],"Region binding does not name actual GLB node"):return
    if not need(bindings["sockets"]["attach-head"]["owner_region_node"]==bindings["region_nodes"]["head"],"Head socket owner is not the independent head node"):return
    var report:Dictionary={"schema_version":1,"passed":true,"character_sha256":FileAccess.get_sha256(args[0]),"native_meshes":6,"native_bones":18,"native_region_tags_verified":require_tags,"native_region_tag_count":tag_count,"triangles":tri_count,"native_triangle_corners_bit_exact":true,"native_rest_and_inverse_bind_zero_delta":true,"torso_uv2_vertices":uv_vertices,"torso_uv2_unique":unique.size(),"serial_zone_vertices":inside,"head_owner_verified":true,"verification_status":"unknown","consumer_admission":false,"scope":"Actual GLTFDocument triangle-corner values, binds/rests and live UV2 arrays; headless producer proof only, no GPU/physics/consumer admission"}
    var file:=FileAccess.open(args[4],FileAccess.WRITE);file.store_string(JSON.stringify(report,"  ")+"\n");file.close()
    for item in imported:item.free()
    print("PATCHWORK BASE NATIVE PASS: six meshes,17512 triangles,eighteen original binds and actual UV2")
    quit(0)
