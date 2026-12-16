extends SceneTree
## Inspect the mounted PCK, independently of torso metadata.
func _initialize():call_deferred("check")
func fail(message:String):
    push_error("PATCHWORK PCK INVENTORY FAIL: "+message);quit(1)
func files(path:String)->Array:
    var result:Array=[];var directory:=DirAccess.open(path)
    if directory==null:fail("Cannot enumerate mounted PCK");return []
    directory.include_hidden=true;directory.list_dir_begin();var entry=directory.get_next()
    while not entry.is_empty():
        if entry!="." and entry!="..":
            var full=path.path_join(entry)
            if directory.current_is_dir():result.append_array(files(full))
            else:result.append(full)
        entry=directory.get_next()
    directory.list_dir_end();return result
func check():
    var args=OS.get_cmdline_user_args()
    if args.size()!=1:fail("Pass output receipt");return
    var found=files("res://");var raw:Array=[];var compiled:int=0
    for path in found:
        if path.get_extension().to_lower() in ["glb","png","blend","dll","py"]:raw.append(path)
        if path.get_extension().to_lower() in ["ctex","scn"]:compiled+=1
    if not raw.is_empty():fail("Raw source present: "+str(raw));return
    if compiled<5:fail("Base scene and four compiled textures required");return
    if FileAccess.file_exists("res://character.glb"):fail("Raw base is readable");return
    if not ResourceLoader.exists("res://character.glb"):fail("Imported base remap unavailable");return
    for id in ["canvas-cream","canvas-night","leather-wine","wear-mask"]:
        var path="res://torso/inputs/"+id+".png"
        if FileAccess.file_exists(path):fail("Raw PNG is readable");return
        if not ResourceLoader.exists(path):fail("Compiled texture remap unavailable");return
    var report={"passed":true,"raw_glb_available":false,"raw_texture_sources_available":false,"compiled_resources":compiled,"packaged_files":found}
    var file=FileAccess.open(args[0],FileAccess.WRITE);file.store_string(JSON.stringify(report,"  ")+"\n");file.close()
    print("PATCHWORK PCK INVENTORY PASS");quit(0)
