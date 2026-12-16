extends RefCounted

static func verify(node: Node3D, definition: Dictionary) -> bool:
    if not definition.has("appearance"):return true
    var meshes: Array = load("res://godot_module_adapter.gd")._meshes(node)
    if meshes.size()!=1:return false
    var record: Dictionary = definition["appearance"]["albedo"]
    for surface in meshes[0].mesh.get_surface_count():
        var material = meshes[0].get_active_material(surface)
        if not material is BaseMaterial3D or material.albedo_texture==null:return false
        var image: Image = material.albedo_texture.get_image()
        if image==null or image.get_width()!=record["width"] or image.get_height()!=record["height"]:return false
        if image.is_compressed() and image.decompress()!=OK:return false
        image.clear_mipmaps();image.convert(Image.FORMAT_RGBA8)
        var hash := HashingContext.new();hash.start(HashingContext.HASH_SHA256);hash.update(image.get_data())
        if hash.finish().hex_encode()!=record["pixel_sha256_rgba8"]:return false
    return true
