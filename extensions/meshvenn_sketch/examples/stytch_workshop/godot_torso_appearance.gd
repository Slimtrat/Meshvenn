class_name MeshvennTorsoAppearance
extends RefCounted
## Cosmetic instance adapter only. Caller allocates generation/seed and badge UV2.
## Body mesh, skin, original material resources and skeleton are never modified.
const CONTRACT = "meshvenn.sketch.torso-appearance-instance"
const SHADER_SOURCE = """
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;
uniform sampler2D base_texture : source_color, repeat_enable, filter_linear_mipmap;
uniform sampler2D wear_texture : repeat_enable, filter_linear_mipmap;
uniform sampler2D badge_texture : source_color, repeat_disable, filter_linear_mipmap;
uniform vec2 uv_tiling = vec2(3.0);
uniform float damage_visual : hint_range(0.0,1.0) = 0.0;
uniform float roughness_value : hint_range(0.0,1.0) = 0.8;
void fragment() {
    vec3 base = texture(base_texture,UV*uv_tiling).rgb;
    float wear = clamp(texture(wear_texture,UV*uv_tiling).r*4.0,0.0,1.0);
    float cosmetic_amount = damage_visual*(0.25+0.75*wear);
    vec3 worn = mix(base,base*0.45+vec3(0.17,0.14,0.12),cosmetic_amount);
    vec2 badge_uv = UV2;
    float inside = step(0.0,badge_uv.x)*step(badge_uv.x,1.0)*step(0.0,badge_uv.y)*step(badge_uv.y,1.0);
    vec4 badge = texture(badge_texture,clamp(badge_uv,vec2(0.0),vec2(1.0)));
    // Serial marking is composited after wear, independently from cosmetic damage.
    ALBEDO = mix(worn,badge.rgb,inside*badge.a);
    ROUGHNESS = roughness_value;
    METALLIC = 0.0;
}
"""
var _torso: MeshInstance3D
var _material: ShaderMaterial
var _original_overrides: Array = []
var _receipt: Dictionary = {}

func _failure(message: String) -> Dictionary:
    return {"ok":false,"error":message}

static func _number(value) -> bool:
    return typeof(value) in [TYPE_INT,TYPE_FLOAT] and is_finite(float(value))

static func _positive_integer(value) -> bool:
    return _number(value) and float(value)>0 and float(value)==float(int(value))

static func _damage(value) -> bool:
    return _number(value) and float(value)>=0 and float(value)<=1

static func _serial(value) -> String:
    return "#"+str(int(value)).pad_zeros(4)

static func _pixel_matches(texture: Texture2D,record: Dictionary) -> bool:
    if texture==null or not record.get("pixel_sha256_rgba8","") is String:return false
    var image: Image = texture.get_image()
    if image==null or image.get_width()!=record.get("width") or image.get_height()!=record.get("height"):return false
    if image.is_compressed() and image.decompress()!=OK:return false
    image.clear_mipmaps();image.convert(Image.FORMAT_RGBA8)
    var hash := HashingContext.new();hash.start(HashingContext.HASH_SHA256);hash.update(image.get_data())
    return hash.finish().hex_encode()==record["pixel_sha256_rgba8"]

static func _uv2_valid(torso: MeshInstance3D,layout: String) -> bool:
    if layout.is_empty() or torso.mesh==null or torso.mesh.get_surface_count()==0:return false
    for surface in torso.mesh.get_surface_count():
        var arrays: Array = torso.mesh.surface_get_arrays(surface)
        var vertices = arrays[Mesh.ARRAY_VERTEX]
        var uv2 = arrays[Mesh.ARRAY_TEX_UV2]
        if vertices==null or uv2==null or vertices.size()==0 or uv2.size()!=vertices.size():return false
        for point in uv2:
            if not is_finite(point.x) or not is_finite(point.y):return false
    return true

static func _file_texture(directory: String,record: Dictionary) -> Texture2D:
    var filename=record.get("file","")
    if not filename is String or filename.is_empty() or filename.is_absolute_path() or ".." in filename or "\\" in filename:return null
    var path: String = directory.path_join(filename)
    if not FileAccess.file_exists(path) or FileAccess.get_sha256(path)!=record.get("sha256"):return null
    var image := Image.load_from_file(path)
    if image==null or image.is_empty():return null
    return ImageTexture.create_from_image(image)

func apply_generation(torso: MeshInstance3D,directory: String,appearance: Dictionary,badge: Dictionary,uv2_layout_id: String) -> Dictionary:
    ## Raw-image route. Encoded PNG SHA and decoded pixels are both checked.
    var albedo := _file_texture(directory,appearance.get("albedo",{}))
    var wear := _file_texture(directory,appearance.get("wear_mask",{}))
    var serial := _file_texture(directory,badge)
    if albedo==null or wear==null or serial==null:return _failure("Appearance PNG bytes are missing or changed")
    return apply_prepared_generation(torso,appearance,badge,albedo,wear,serial,uv2_layout_id)

func apply_prepared_generation(torso: MeshInstance3D,appearance: Dictionary,badge: Dictionary,albedo: Texture2D,wear: Texture2D,serial: Texture2D,uv2_layout_id: String) -> Dictionary:
    ## Compiled-resource route: trusted caller supplies textures; exact decoded
    ## pixel receipts are checked without relying on raw PNG files at runtime.
    if not is_instance_valid(torso):return _failure("A torso MeshInstance3D is required")
    if torso.material_override!=null:return _failure("An existing global material override owns this torso")
    if appearance.get("contract")!=CONTRACT or appearance.get("version")!=1 or appearance.get("requires_body_uv2")!=true or appearance.get("cosmetic_only")!=true:
        return _failure("Unsupported cosmetic appearance record")
    if appearance.get("damage_transfer")!="base-patina-plus-scaled-mask-v1":return _failure("Unknown cosmetic wear transfer")
    var generation=appearance.get("generation_number")
    if not _positive_integer(generation) or not appearance.has("seed") or typeof(appearance["seed"]) not in [TYPE_INT,TYPE_STRING]:
        return _failure("Caller-owned generation_number and seed are required")
    if appearance.get("serial_text")!=_serial(generation) or badge.get("generation_number")!=generation or badge.get("serial_text")!=_serial(generation):
        return _failure("Serial badge belongs to another generation")
    if not _damage(appearance.get("damage_visual")) or not _damage(appearance.get("roughness")):
        return _failure("Finite cosmetic damage and roughness in [0,1] are required")
    var tiling=appearance.get("uv_tiling")
    if not tiling is Array or tiling.size()!=2 or not _number(tiling[0]) or not _number(tiling[1]) or float(tiling[0])<=0 or float(tiling[1])<=0:
        return _failure("Positive finite UV tiling is required")
    if not _uv2_valid(torso,uv2_layout_id):return _failure("Declared finite body badge UV2 is required")
    if is_instance_valid(_torso) and (_torso!=torso or _receipt.get("generation_number")==generation):
        return _failure("Use a new caller-owned generation number or release the old torso")
    if not _pixel_matches(albedo,appearance.get("albedo",{})) or not _pixel_matches(wear,appearance.get("wear_mask",{})) or not _pixel_matches(serial,badge):
        return _failure("Appearance texture pixels changed")
    var shader := Shader.new();shader.code=SHADER_SOURCE
    var material := ShaderMaterial.new();material.shader=shader
    material.set_shader_parameter("base_texture",albedo);material.set_shader_parameter("wear_texture",wear);material.set_shader_parameter("badge_texture",serial)
    material.set_shader_parameter("uv_tiling",Vector2(float(tiling[0]),float(tiling[1])))
    material.set_shader_parameter("damage_visual",float(appearance["damage_visual"]));material.set_shader_parameter("roughness_value",float(appearance["roughness"]))
    if not is_instance_valid(_torso):
        _original_overrides=[]
        for surface in torso.mesh.get_surface_count():_original_overrides.append(torso.get_surface_override_material(surface))
    _torso=torso;_material=material;_receipt=appearance.duplicate(true)
    _receipt["badge"]=badge.duplicate(true);_receipt["uv2_layout_id"]=uv2_layout_id
    for surface in torso.mesh.get_surface_count():torso.set_surface_override_material(surface,material)
    return {"ok":true,"material":material,"receipt":_receipt.duplicate(true)}

func update_damage_visual(value) -> Dictionary:
    if not is_instance_valid(_torso) or _material==null:return _failure("Appearance is not installed")
    if not _damage(value):return _failure("damage_visual must be finite and in [0,1]")
    _material.set_shader_parameter("damage_visual",float(value));_receipt["damage_visual"]=float(value)
    return {"ok":true,"receipt":_receipt.duplicate(true)}

func release() -> void:
    if is_instance_valid(_torso):
        for surface in _original_overrides.size():_torso.set_surface_override_material(surface,_original_overrides[surface])
    _torso=null;_material=null;_original_overrides=[];_receipt={}
