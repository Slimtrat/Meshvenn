extends RefCounted

static func verify(node: Node3D, definition: Dictionary) -> bool:
    if not definition.has("appearance"):return true
    var meshes: Array = load("res://godot_module_adapter.gd")._meshes(node)
    if meshes.size()!=1:return false
    var per_surface: Dictionary = {}
    if definition["appearance"].has("surface_albedo"):
        for item in definition["appearance"]["surface_albedo"]:
            if per_surface.has(int(item["surface"])):return false
            per_surface[int(item["surface"])]=item["texture"]
        if per_surface.size()!=meshes[0].mesh.get_surface_count():return false
    for surface in meshes[0].mesh.get_surface_count():
        var record: Dictionary = per_surface.get(surface,definition["appearance"].get("albedo",{}))
        if record.is_empty():return false
        var material = meshes[0].get_active_material(surface)
        if not material is BaseMaterial3D or material.albedo_texture==null:return false
        var image: Image = material.albedo_texture.get_image()
        if image==null or image.get_width()!=record["width"] or image.get_height()!=record["height"]:
            print("TEXTURE DIMENSION MISMATCH ",definition["id"]," surface ",surface," actual ",image.get_size() if image!=null else Vector2i.ZERO," expected ",record["width"],"x",record["height"])
            return false
        if image.is_compressed() and image.decompress()!=OK:return false
        image.clear_mipmaps();image.convert(Image.FORMAT_RGBA8)
        var hash := HashingContext.new();hash.start(HashingContext.HASH_SHA256);hash.update(image.get_data())
        var actual_hash: String = hash.finish().hex_encode()
        if actual_hash!=record["pixel_sha256_rgba8"]:
            print("TEXTURE PIXEL MISMATCH ",definition["id"]," surface ",surface," actual ",actual_hash," expected ",record["pixel_sha256_rgba8"])
            return false
    return true
