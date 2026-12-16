extends RefCounted
const Adapter = preload("res://godot_module_adapter.gd")
const Assembly = preload("res://godot_body_assembly.gd")

static func exercise(avatar: Node3D, skeleton: Skeleton3D, pack: Dictionary) -> Dictionary:
    var originals: Dictionary = {}
    var materials: Dictionary = {}
    var torso_name: String = pack["target"].get("region_nodes",{}).get("body-core","Doll_body_core")
    var torsos: Array = Adapter._meshes(skeleton).filter(func(m):return str(m.name)==torso_name)
    if torsos.size()!=1:return {"ok":false,"error":"Missing native torso"}
    var torso_visible: bool = torsos[0].visible
    for region in Assembly.region_ids(pack):
        var expected: String = pack["target"].get("region_nodes",{}).get(region,"Doll_"+region.replace("-","_"))
        var matches: Array = Adapter._meshes(skeleton).filter(func(m):return str(m.name)==expected)
        if matches.size()!=1:return {"ok":false,"error":"Missing original region "+expected}
        originals[region]=matches[0];materials[region]=matches[0].get_active_material(0)
    # TEST ONLY: an absent original must not regrow when a replacement is removed.
    var absent: String = pack["modules"][-1]["replaces_region"]
    originals[absent].visible=false
    var bad = Assembly.new()
    if bad.bind(avatar,skeleton,"res://",pack,originals,"foreign-character")["ok"]:return {"ok":false,"error":"Foreign body was accepted"}
    var ambiguous: Dictionary = originals.duplicate()
    ambiguous["left-leg"]=originals["left-arm"]
    if bad.bind(avatar,skeleton,"res://",pack,ambiguous,pack["target"]["character_sha256"])["ok"]:return {"ok":false,"error":"Ambiguous source regions accepted"}
    var swapped: Dictionary = originals.duplicate()
    swapped["left-arm"]=originals["right-arm"];swapped["right-arm"]=originals["left-arm"]
    if bad.bind(avatar,skeleton,"res://",pack,swapped,pack["target"]["character_sha256"])["ok"]:return {"ok":false,"error":"Swapped original regions accepted"}
    var controller = Assembly.new()
    var result: Dictionary = controller.bind(avatar,skeleton,"res://",pack,originals,pack["target"]["character_sha256"])
    if not result["ok"]:return result
    if controller.bind(avatar,skeleton,"res://",pack,originals,"foreign")["ok"]:return {"ok":false,"error":"Rebinding accepted"}
    for definition in pack["modules"]:
        result=controller.install(definition["id"])
        if not result["ok"]:return result
        if originals[definition["replaces_region"]].visible:return {"ok":false,"error":"Original limb is still visible"}
    var last: String = pack["modules"][-1]["id"]
    if not controller.remove(last)["ok"] or originals[absent].visible:return {"ok":false,"error":"Original absence was lost"}
    if not controller.install(last)["ok"]:return {"ok":false,"error":"Second install failed"}
    # TEST ONLY: a wound update while hidden must survive removal.
    var wound := StandardMaterial3D.new();wound.albedo_color=Color(0.6,0.1,0.1)
    originals["left-arm"].set_surface_override_material(0,wound);materials["left-arm"]=wound
    if "head" in Assembly.region_ids(pack):
        var head_wound := StandardMaterial3D.new();head_wound.albedo_color=Color(0.7,0.2,0.1)
        originals["head"].set_surface_override_material(0,head_wound);materials["head"]=head_wound
    var count: int = 0
    var head_present: bool = "head" in Assembly.region_ids(pack)
    for mask in (32 if head_present else 16):
        var presence: Dictionary = {"left-arm":bool(mask&1),"right-arm":bool(mask&2),"left-leg":bool(mask&4),"right-leg":bool(mask&8)}
        if head_present:presence["head"]=bool(mask&16)
        result=controller.set_presence(presence)
        if not result["ok"]:return result
        if torsos[0].visible!=torso_visible:return {"ok":false,"error":"Head replacement changed torso visibility"}
        for item in controller.installed.values():
            var region: String = item["definition"]["replaces_region"]
            if originals[region].visible or item["node"].visible!=presence[region]:return {"ok":false,"error":"Double limb or absent-region resurrection"}
            count+=1
    var child_count: int = avatar.get_child_count()
    if controller.install(pack["modules"][0]["id"])["ok"] or controller.install("unknown")["ok"] or controller.set_presence({"left-arm":true})["ok"] or controller.remove("unknown")["ok"]:
        return {"ok":false,"error":"Invalid assembly action was accepted"}
    if avatar.get_child_count()!=child_count:return {"ok":false,"error":"Rejected action changed the assembly"}
    var frame: Dictionary = {"left-arm":false,"right-arm":true,"left-leg":true,"right-leg":false}
    if head_present:frame["head"]=false
    if not controller.set_presence(frame)["ok"]:return {"ok":false,"error":"Final absence frame rejected"}
    for definition in pack["modules"]:
        var region: String = definition["replaces_region"]
        if not controller.remove(definition["id"])["ok"]:return {"ok":false,"error":"Uninstall failed"}
        if originals[region].visible!=frame[region] or originals[region].get_active_material(0)!=materials[region]:return {"ok":false,"error":"Uninstall healed or regrew the original"}
    controller.release()
    if Adapter._skeletons(avatar).size()!=1 or skeleton.get_bone_count()!=18:return {"ok":false,"error":"Assembly changed native rig"}
    return {"ok":true,"mask_checks":count,"install_remove_cycles":pack["modules"].size()+1,"negative_actions":8,"original_state_preserved":true,"torso_visibility_preserved":true}
