extends RefCounted
## Independent visual assembly only. Caller supplies native region presence.
## Original meshes/materials are retained, never regenerated or healed.
const Adapter = preload("res://godot_module_adapter.gd")
const REGIONS = ["left-arm", "right-arm", "left-leg", "right-leg"]
var avatar: Node3D
var skeleton: Skeleton3D
var pack_root: String
var character_sha256: String
var pack: Dictionary
var originals: Dictionary = {}
var presence: Dictionary = {}
var installed: Dictionary = {}
var managed_regions: Array = []

static func region_ids(manifest: Dictionary) -> Array:
    if manifest.get("pack_id") in ["stytch-imagegen-character-set-v1","stytch-patchwork-library-v1"]:return REGIONS+["head"]
    return REGIONS.duplicate()


func bind(root: Node3D, rig: Skeleton3D, directory: String, manifest: Dictionary, regions: Dictionary, actual_character_sha256: String) -> Dictionary:
    if is_instance_valid(avatar):return {"ok":false,"error":"Assembly already bound"}
    if not is_instance_valid(root) or not is_instance_valid(rig) or not root.is_ancestor_of(rig):return {"ok":false,"error":"Original avatar and skeleton required"}
    if manifest.get("target",{}).get("character_sha256")!=actual_character_sha256:return {"ok":false,"error":"Foreign target character"}
    var requested: Array = region_ids(manifest)
    var seen: Array = []
    for region in requested:
        var mesh = regions.get(region)
        if not is_instance_valid(mesh) or not mesh is MeshInstance3D or not rig.is_ancestor_of(mesh) or mesh.skin==null or mesh.get_node_or_null(mesh.skeleton)!=rig or mesh in seen or str(mesh.name)!=manifest.get("target",{}).get("region_nodes",{}).get(region,"Doll_"+str(region).replace("-","_")):
            return {"ok":false,"error":"Unique original native region mesh required"}
        seen.append(mesh)
    avatar=root;skeleton=rig;pack_root=directory;character_sha256=actual_character_sha256;pack=manifest.duplicate(true);managed_regions=requested
    for region in managed_regions:
        originals[region]=regions[region];presence[region]=regions[region].visible
    return {"ok":true}

func _apply() -> void:
    for region in managed_regions:
        var replacement: bool = false
        for item in installed.values():
            if item["definition"]["replaces_region"]==region:
                replacement=true
                if is_instance_valid(item["node"]):item["node"].visible=presence[region]
        if is_instance_valid(originals[region]):originals[region].visible=presence[region] and not replacement

func install(module_id: String) -> Dictionary:
    if not is_instance_valid(avatar):return {"ok":false,"error":"Assembly is not bound"}
    var matches: Array = pack.get("modules",[]).filter(func(d):return d.get("id")==module_id)
    if matches.size()!=1:return {"ok":false,"error":"Unknown or duplicate replacement"}
    var definition: Dictionary = matches[0]
    var region = definition.get("replaces_region")
    if definition.get("category")!="replacement" or not region in managed_regions or definition.get("owner_region")!=region:
        return {"ok":false,"error":"A whole native region replacement is required"}
    var result: Dictionary = Adapter.mount_skinned(avatar,skeleton,pack_root,pack,module_id,character_sha256)
    if not result.get("ok",false):return result
    installed[module_id]=result
    _apply()
    return {"ok":true,"node":result["node"]}

func set_presence(frame: Dictionary) -> Dictionary:
    if not is_instance_valid(avatar):return {"ok":false,"error":"Assembly is not bound"}
    for region in managed_regions:
        if not frame.has(region) or typeof(frame[region])!=TYPE_BOOL:
            return {"ok":false,"error":"Explicit native presence for every managed region required"}
    for region in managed_regions:presence[region]=frame[region]
    _apply()
    return {"ok":true}

func remove(module_id: String) -> Dictionary:
    if not installed.has(module_id):return {"ok":false,"error":"Replacement is not installed"}
    var item: Dictionary = installed[module_id]
    if is_instance_valid(item["node"]):item["node"].free()
    installed.erase(module_id);_apply()
    return {"ok":true}

func release() -> void:
    for id in installed.keys():remove(id)
    originals.clear();presence.clear();pack.clear();managed_regions.clear();avatar=null;skeleton=null
