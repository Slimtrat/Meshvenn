extends SceneTree
## Read actual GLB data through Godot's native GLTFDocument. No metadata UV2 claim.
func _initialize():call_deferred("check")

func fail(message: String):printerr("TORSO GLB UV2 FAIL: ",message);quit(1)

func meshes(node: Node) -> Array:
    var result: Array=[]
    if node is MeshInstance3D:result.append(node)
    for child in node.get_children():result.append_array(meshes(child))
    return result

func check():
    var arguments: PackedStringArray=OS.get_cmdline_user_args()
    if arguments.size()!=2:fail("Pass actual GLB and output report paths");return
    var document:=GLTFDocument.new();var state:=GLTFState.new()
    if document.append_from_file(arguments[0],state)!=OK:fail("Native GLTFDocument import failed");return
    var actor=document.generate_scene(state)
    if actor==null:fail("Native GLTFDocument scene missing");return
    root.add_child(actor)
    var matching: Array=meshes(actor).filter(func(node):return str(node.name)=="Cloth_body_core")
    if matching.size()!=1:actor.free();fail("Expected exactly one native torso node");return
    var torso: MeshInstance3D=matching[0];var total: int=0;var inside: int=0;var unique: Dictionary={}
    var surfaces: Array=[]
    for index in torso.mesh.get_surface_count():
        var arrays: Array=torso.mesh.surface_get_arrays(index)
        var vertices=arrays[Mesh.ARRAY_VERTEX];var uv2=arrays[Mesh.ARRAY_TEX_UV2]
        if uv2==null or vertices==null or uv2.size()!=vertices.size() or uv2.is_empty():actor.free();fail("Real imported torso surface has no complete UV2");return
        for point in uv2:
            if not is_finite(point.x) or not is_finite(point.y):actor.free();fail("Nonfinite imported UV2");return
            unique[str(point)]=true
            if point.x>=0 and point.x<=1 and point.y>=0 and point.y<=1:inside+=1
        surfaces.append({"surface":index,"vertices":vertices.size(),"uv2_values":uv2.size()});total+=vertices.size()
    if unique.size()<16 or inside==0:actor.free();fail("UV2 is constant or has no serial-zone support");return
    var report: Dictionary={"schema_version":1,"godot_version":Engine.get_version_info()["string"],"character_sha256":FileAccess.get_sha256(arguments[0]),"torso_node":"Cloth_body_core","uv2_present":true,"actual_imported_vertices":total,"unique_uv2_values":unique.size(),"serial_zone_vertices":inside,"surfaces":surfaces,"passed":true,"scope":"Actual native Godot GLTFDocument Mesh.ARRAY_TEX_UV2 from the derived GLB, complete finite varying arrays and serial-zone support. GPU rendering and consumer admission not inferred."}
    var file:=FileAccess.open(arguments[1],FileAccess.WRITE);file.store_string(JSON.stringify(report,"  ")+"\n");file.close()
    actor.free();print("TORSO GLB UV2 PASS ",total," real imported vertices, ",unique.size()," distinct UV2, ",inside," serial zone");quit(0)
