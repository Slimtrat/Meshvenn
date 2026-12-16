class_name MeshvennPatchworkTorsoRuntime
extends RefCounted
## Autonomous Godot cosmetics. Caller owns lineage/body seed, serial and persistence.
## Material/tiling depend ONLY on typed body_seed+catalogue; generation changes badge only.
const CATALOG_CONTRACT = "meshvenn.patchwork.torso-catalog"
const APPEARANCE_CONTRACT = "meshvenn.patchwork.torso-instance"
const SELECTION_POLICY = "typed-body-seed-only-sha256-v1"
const OWNER_META = "meshvenn_patchwork_torso_owner_v1"
const DAMAGE_TRANSFER = "base-patina-plus-scaled-mask-v1"
const GLYPHS = {"0":["01110","10001","10011","10101","11001","10001","01110"],"1":["00100","01100","00100","00100","00100","00100","01110"],"2":["01110","10001","00001","00010","00100","01000","11111"],"3":["11110","00001","00001","01110","00001","00001","11110"],"4":["00010","00110","01010","10010","11111","00010","00010"],"5":["11111","10000","10000","11110","00001","00001","11110"],"6":["01110","10000","10000","11110","10001","10001","01110"],"7":["11111","00001","00010","00100","01000","01000","01000"],"8":["01110","10001","10001","01110","10001","10001","01110"],"9":["01110","10001","10001","01111","00001","00001","01110"],"#":["01010","01010","11111","01010","11111","01010","01010"]}
# Exact Pillow-compatible two-pixel rounded border rows; no font/system dependency.
const BORDER_TOP = [[],[],[1,14,14],[1,11,11],[0,9,13],[0,8,10],[0,7,9],[0,6,7],[0,5,6],[0,4,6],[0,4,5],[0,3,4],[0,3,4],[0,3,4],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3],[0,2,3]]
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
var _avatar: Node3D
var _torso: MeshInstance3D
var _material: ShaderMaterial
var _original_overrides: Array = []
var _bundle: Dictionary = {}
var _receipt: Dictionary = {}

static func _fail(message: String) -> Dictionary:return {"ok":false,"error":message}
static func _hash(data: PackedByteArray) -> String:
    var hash:=HashingContext.new();hash.start(HashingContext.HASH_SHA256);hash.update(data);return hash.finish().hex_encode()
static func _number(value) -> bool:return typeof(value) in [TYPE_INT,TYPE_FLOAT] and is_finite(float(value))
static func _damage(value) -> bool:return _number(value) and float(value)>=0 and float(value)<=1
static func _generation(value) -> bool:return typeof(value)==TYPE_INT and value>0
static func _seed(value) -> bool:return typeof(value)==TYPE_INT or typeof(value)==TYPE_STRING and not value.is_empty() and value.length()<=1024
static func _relative(value,suffix: String) -> bool:return typeof(value)==TYPE_STRING and not value.is_empty() and not value.is_absolute_path() and not ".." in value and not "\\" in value and not ":" in value and value.ends_with(suffix)
static func _serial(value: int) -> String:return "#"+str(value).pad_zeros(4)

static func _pixels(texture: Texture2D) -> Dictionary:
    if texture==null:return _fail("Missing decoded texture")
    var image: Image=texture.get_image()
    if image==null or image.is_empty():return _fail("Decoded texture has no readable pixels")
    if image.is_compressed() and image.decompress()!=OK:return _fail("Texture pixels cannot be decompressed")
    image.clear_mipmaps();image.convert(Image.FORMAT_RGBA8)
    return {"ok":true,"width":image.get_width(),"height":image.get_height(),"pixel_sha256_rgba8":_hash(image.get_data())}

static func _matches(texture: Texture2D,record: Dictionary) -> bool:
    var pixel: Dictionary=_pixels(texture)
    return pixel["ok"] and pixel["width"]==record.get("width") and pixel["height"]==record.get("height") and pixel["pixel_sha256_rgba8"]==record.get("pixel_sha256_rgba8")

static func _load_texture(directory: String,record: Dictionary) -> Dictionary:
    if not _relative(record.get("file"),".png"):return _fail("Relative catalogue PNG path required")
    var path: String=directory.path_join(record["file"])
    var texture: Texture2D
    var route: String
    if FileAccess.file_exists(path):
        if FileAccess.get_sha256(path)!=record.get("sha256"):return _fail("Catalogue PNG bytes changed")
        var image:=Image.new()
        if image.load_png_from_buffer(FileAccess.get_file_as_bytes(path))!=OK:return _fail("Catalogue PNG cannot be decoded")
        if image==null or image.is_empty():return _fail("Catalogue PNG cannot be decoded")
        texture=ImageTexture.create_from_image(image);route="raw-png-sha-and-pixels"
    else:
        if not ResourceLoader.exists(path,"Texture2D"):return _fail("Compiled catalogue texture missing")
        texture=ResourceLoader.load(path,"Texture2D",ResourceLoader.CACHE_MODE_IGNORE_DEEP);route="compiled-remap-pixels"
    if not _matches(texture,record):return _fail("Catalogue texture decoded pixels changed")
    return {"ok":true,"texture":texture,"route":route}

static func _catalog_valid(catalog: Dictionary) -> bool:
    if catalog.get("contract")!=CATALOG_CONTRACT or catalog.get("version")!=1 or catalog.get("selection_policy")!=SELECTION_POLICY or catalog.get("damage_transfer")!=DAMAGE_TRANSFER:return false
    if not catalog.get("catalog_id") is String or catalog["catalog_id"].is_empty() or catalog["catalog_id"].length()>128:return false
    if not catalog.get("textures") is Array or catalog["textures"].size()!=3 or not catalog.get("wear_mask") is Dictionary:return false
    var ids: Dictionary={}
    for record in catalog["textures"]:
        if not record is Dictionary or not record.get("id") is String or record["id"].is_empty() or ids.has(record["id"]) or not _damage(record.get("roughness")):return false
        ids[record["id"]]=true
        if not _image_record(record):return false
    return _image_record(catalog["wear_mask"])

static func _image_record(record: Dictionary) -> bool:
    if not _relative(record.get("file"),".png"):return false
    for key in ["sha256","pixel_sha256_rgba8"]:
        if not record.get(key) is String or record[key].length()!=64 or record[key].hex_decode().size()!=32:return false
    return _number(record.get("width")) and _number(record.get("height")) and record["width"]>0 and record["height"]>0 and float(record["width"])==floor(float(record["width"])) and float(record["height"])==floor(float(record["height"]))

static func load_catalog(pack_root: String,catalog_record: Dictionary) -> Dictionary:
    if not _relative(catalog_record.get("file"),".json"):return _fail("Explicit relative catalogue route required")
    var path: String=pack_root.path_join(catalog_record["file"])
    if not FileAccess.file_exists(path) or FileAccess.get_sha256(path)!=catalog_record.get("sha256"):return _fail("Catalogue bytes missing or changed")
    var catalog=JSON.parse_string(FileAccess.get_file_as_string(path))
    if not catalog is Dictionary or not _catalog_valid(catalog):return _fail("Unsupported runtime torso catalogue")
    if not catalog.get("textures") is Array or catalog["textures"].size()!=3:return _fail("Exactly three runtime materials required")
    var textures: Dictionary={};var routes: Dictionary={}
    for record in catalog["textures"]:
        if not record is Dictionary or not record.get("id") is String or textures.has(record["id"]) or not _damage(record.get("roughness")):return _fail("Invalid or duplicate material record")
        var loaded: Dictionary=_load_texture(path.get_base_dir(),record)
        if not loaded["ok"]:return loaded
        textures[record["id"]]=loaded["texture"];routes[record["id"]]=loaded["route"]
    var wear: Dictionary=_load_texture(path.get_base_dir(),catalog.get("wear_mask",{}))
    if not wear["ok"]:return wear
    routes["wear_mask"]=wear["route"]
    return {"ok":true,"catalog":catalog,"catalog_sha256":catalog_record["sha256"],"textures":textures,"wear_texture":wear["texture"],"texture_routes":routes}

static func prepare_appearance(catalog: Dictionary,body_seed,generation_number,damage_visual=0) -> Dictionary:
    if not _generation(generation_number):return _fail("An explicit positive integer generation_number is required")
    if not _seed(body_seed):return _fail("A typed integer or bounded nonempty string body_seed is required")
    if not _damage(damage_visual):return _fail("Finite cosmetic damage_visual in [0,1] required")
    if not _catalog_valid(catalog):return _fail("Unsupported body-seed catalogue")
    var canonical: String=JSON.stringify({"body_seed":{"type":"int" if typeof(body_seed)==TYPE_INT else "string","value":str(body_seed)},"catalog_id":catalog.get("catalog_id")},"",true,true)
    var digest: PackedByteArray=_hash(canonical.to_utf8_buffer()).hex_decode()
    var choice: int=0
    for index in 8:choice=(choice*256+int(digest[index]))%3
    var record: Dictionary=catalog["textures"][choice]
    var tile: float=2.+float(int(digest[8])%9)*.25
    return {"ok":true,"appearance":{"contract":APPEARANCE_CONTRACT,"version":1,"selection_policy":SELECTION_POLICY,"catalog_id":catalog["catalog_id"],"body_seed":body_seed,"body_seed_type":"int" if typeof(body_seed)==TYPE_INT else "string","selection_sha256":digest.hex_encode(),"appearance_id":str(catalog["catalog_id"])+":"+digest.hex_encode().left(16),"record_id":record["id"],"albedo":record.duplicate(true),"wear_mask":catalog["wear_mask"].duplicate(true),"roughness":record["roughness"],"uv_tiling":[tile,tile],"generation_number":generation_number,"serial_text":_serial(generation_number),"damage_visual":float(damage_visual),"damage_transfer":DAMAGE_TRANSFER,"cosmetic_only":true,"consumer_admission":false,"canonical_selection_json":canonical}}

static func create_badge(generation_number) -> Dictionary:
    if not _generation(generation_number):return _fail("An explicit positive integer generation_number is required")
    var text: String=_serial(generation_number)
    var text_width: int=(text.length()*6-1)*8
    var width: int=maxi(320,text_width+64)
    var height: int=96
    var image:=Image.create(width,height,false,Image.FORMAT_RGBA8)
    image.fill(Color8(243,233,209,255))
    var edge:=Color8(125,130,130,255)
    for y in 48:
        var row: Array=BORDER_TOP[y]
        if row.is_empty():continue
        for actual_y in [y,height-1-y]:
            if int(row[0])==1:image.fill_rect(Rect2i(int(row[1]),actual_y,width-int(row[1])-int(row[2]),1),edge)
            else:
                image.fill_rect(Rect2i(int(row[1]),actual_y,int(row[2])-int(row[1])+1,1),edge)
                image.fill_rect(Rect2i(width-1-int(row[2]),actual_y,int(row[2])-int(row[1])+1,1),edge)
    for x in range(20,width-20,13):
        for y in [10,height-11]:image.fill_rect(Rect2i(x,y,mini(x+5,width-20)-x+1,1),Color8(160,158,146,255))
    var left: int=(width-text_width)/2
    var top: int=(height-56)/2
    for index in text.length():
        var glyph: Array=GLYPHS[text[index]]
        for y in 7:
            for x in 5:
                if glyph[y][x]=="1":image.fill_rect(Rect2i(left+(index*6+x)*8,top+y*8,8,8),Color8(23,40,61,255))
    var texture:=ImageTexture.create_from_image(image)
    return {"ok":true,"texture":texture,"record":{"generation_number":generation_number,"serial_text":text,"width":width,"height":height,"pixel_sha256_rgba8":_hash(image.get_data()),"typography":"procedural-5x7-monospace","opaque":true,"generated_at_runtime":true}}

static func _owner_local_frame(avatar_root: Node3D,node: Node3D) -> Dictionary:
    # Local ancestry works both before and after SceneTree insertion. The owner
    # transform is deliberately excluded, just as rootGlobal^-1 * nodeGlobal.
    if node!=avatar_root and not avatar_root.is_ancestor_of(node):return _fail("Imported node lies outside avatar owner")
    var frame:=Transform3D.IDENTITY
    var current: Node=node
    while current!=avatar_root:
        if not current is Node3D:return _fail("Owner-local inheritance interrupted by a non-Node3D parent")
        if current.top_level:return _fail("Owner-local inheritance interrupted by top_level")
        if current.is_scale_disabled():return _fail("Owner-local inheritance interrupted by disabled scale inheritance")
        frame=current.transform*frame
        current=current.get_parent()
    return {"ok":true,"frame":frame}

static func validate_body_uv2(avatar_root: Node3D,torso: MeshInstance3D,contract: Dictionary) -> Dictionary:
    if not is_instance_valid(avatar_root) or not is_instance_valid(torso) or not avatar_root.is_ancestor_of(torso) or torso.mesh==null or torso.skin==null:return _fail("Actual imported torso and its avatar root/skin required")
    if contract.get("layout_id")!="meshvenn-torso-front-serial-v1" or contract.get("node_name")!=str(torso.name) or contract.get("coordinate_space")!="glTF-skinned-world-rest" or contract.get("v_origin")!="top" or contract.get("normalization")!="inherit-once":return _fail("Qualified UV2 projection contract required")
    var skeleton=torso.get_node_or_null(torso.skeleton)
    if not skeleton is Skeleton3D:return _fail("Original eighteen-joint native skin required")
    if skeleton!=avatar_root and not avatar_root.is_ancestor_of(skeleton):return _fail("Native Skeleton3D lies outside avatar owner")
    if skeleton.get_bone_count()!=18 or torso.skin.get_bind_count()!=18:return _fail("Original eighteen-joint native skin required")
    var skeleton_frame: Dictionary=_owner_local_frame(avatar_root,skeleton)
    if not skeleton_frame["ok"]:return skeleton_frame
    var torso_frame: Dictionary=_owner_local_frame(avatar_root,torso)
    if not torso_frame["ok"]:return torso_frame
    var frame: Transform3D=skeleton_frame["frame"]
    var palette: Array=[]
    for bind in torso.skin.get_bind_count():
        var name: String=str(torso.skin.get_bind_name(bind));var bone: int=skeleton.find_bone(name) if not name.is_empty() else torso.skin.get_bind_bone(bind)
        if bone<0 or bone>=18:return _fail("Native skin bind missing")
        palette.append(frame*skeleton.get_bone_global_rest(bone)*torso.skin.get_bind_pose(bind))
    var center: float=float(contract.get("center_x_m"));var center_y: float=float(contract.get("center_y_m"));var width: float=float(contract.get("width_m"));var height: float=float(contract.get("height_m"));var threshold: float=float(contract.get("front_face_normal_z_min"))
    if not is_equal_approx(width,.16) or not is_equal_approx(height,.054) or not is_equal_approx(center_y,1.245) or not is_equal_approx(threshold,.25):return _fail("Unexpected torso projection parameters")
    var count: int=0;var front: int=0;var masked: int=0;var coverage: bool=false;var maximum_error: float=0.;var max_weight_sum_error: float=0.
    for surface in torso.mesh.get_surface_count():
        var arrays: Array=torso.mesh.surface_get_arrays(surface)
        var vertices=arrays[Mesh.ARRAY_VERTEX];var uv2=arrays[Mesh.ARRAY_TEX_UV2];var bones=arrays[Mesh.ARRAY_BONES];var weights=arrays[Mesh.ARRAY_WEIGHTS];var indices=arrays[Mesh.ARRAY_INDEX]
        if vertices==null or uv2==null or bones==null or weights==null or indices==null or uv2.size()!=vertices.size() or bones.size()!=vertices.size()*4 or weights.size()!=vertices.size()*4 or indices.size()%3!=0:return _fail("Complete real UV2/skinned triangle arrays required")
        var rest: Array=[]
        for i in vertices.size():
            var point:=Vector3.ZERO;var total: float=0.
            if not is_finite(uv2[i].x) or not is_finite(uv2[i].y):return _fail("Nonfinite actual body UV2")
            for influence in 4:
                var weight: float=weights[i*4+influence];var bind: int=bones[i*4+influence]
                if not is_finite(weight) or weight<0 or bind<0 or bind>=palette.size():return _fail("Invalid body weights")
                point+=(palette[bind]*vertices[i])*weight;total+=weight
            max_weight_sum_error=maxf(max_weight_sum_error,absf(total-1.))
            if absf(total-1.)>1e-4:return _fail("Native body weights not normalized")
            # Importers may quantize the four weights with a sum slightly off 1.
            # Normalize only this reference-coordinate calculation; never arrays/skin.
            rest.append(point/total)
        for triangle in range(0,indices.size(),3):
            var ids: Array=[indices[triangle],indices[triangle+1],indices[triangle+2]]
            for id in ids:
                if id<0 or id>=rest.size():return _fail("Body triangle index invalid")
            # Godot triangle winding is clockwise; source glTF face is CCW.
            var normal: Vector3=(rest[ids[2]]-rest[ids[0]]).cross(rest[ids[1]]-rest[ids[0]]).normalized()
            var is_front: bool=normal.z>threshold
            for id in ids:
                var expected:=Vector2(.5+(rest[id].x-center)/width,.5-(rest[id].y-center_y)/height) if is_front else Vector2(2,2)
                var error: float=expected.distance_to(uv2[id]);maximum_error=maxf(maximum_error,error)
                if error>1e-4:return _fail("Actual body UV2 differs: normal=%s rest=%s actual=%s expected=%s"%[str(normal),str(rest[id]),str(uv2[id]),str(expected)])
            if is_front:
                front+=1
                var a: Vector2=uv2[ids[0]];var b: Vector2=uv2[ids[1]];var c: Vector2=uv2[ids[2]]
                if Geometry2D.is_point_in_polygon(Vector2(.5,.5),PackedVector2Array([a,b,c])):coverage=true
            else:masked+=1
        count+=vertices.size()
    if count!=int(contract.get("runtime_vertices")) or front!=int(contract.get("front_triangles")) or masked!=int(contract.get("masked_triangles")) or not coverage:return _fail("Qualified native torso counts or actual chest coverage changed")
    return {"ok":true,"vertices":count,"front_triangles":front,"masked_triangles":masked,"max_uv_error":maximum_error,"actual_chest_covered":coverage,"frame_route":"composed-owner-local-transforms","scene_tree_required":false,"max_weight_sum_error":max_weight_sum_error,"projection":"CPU diagnostic with normalized imported UNORM weights only; actual mesh/Skin arrays unchanged"}

func apply_generation(avatar_root: Node3D,torso: MeshInstance3D,uv2_contract: Dictionary,catalog_bundle: Dictionary,body_seed,generation_number,damage_visual=0) -> Dictionary:
    if not catalog_bundle.get("ok",false):return _fail("Load the explicit runtime catalogue first")
    var prepared: Dictionary=prepare_appearance(catalog_bundle.get("catalog",{}),body_seed,generation_number,damage_visual)
    if not prepared["ok"]:return prepared
    var qualification: Dictionary=validate_body_uv2(avatar_root,torso,uv2_contract)
    if not qualification["ok"]:return qualification
    if torso.material_override!=null:return _fail("Caller global material override owns this torso")
    if torso.has_meta(OWNER_META) and torso.get_meta(OWNER_META)!=get_instance_id():return _fail("Torso is already owned by another appearance controller")
    if is_instance_valid(_torso) and _torso!=torso:return _fail("Release the previous torso before binding a different actor")
    var appearance: Dictionary=prepared["appearance"]
    var albedo: Texture2D=catalog_bundle.get("textures",{}).get(appearance["record_id"])
    var wear: Texture2D=catalog_bundle.get("wear_texture")
    if not _matches(albedo,appearance["albedo"]) or not _matches(wear,appearance["wear_mask"]):return _fail("Prepared catalogue texture pixels changed")
    var badge: Dictionary=create_badge(generation_number)
    if not badge["ok"]:return badge
    var shader:=Shader.new();shader.code=SHADER_SOURCE
    var material:=ShaderMaterial.new();material.shader=shader
    material.set_shader_parameter("base_texture",albedo);material.set_shader_parameter("wear_texture",wear);material.set_shader_parameter("badge_texture",badge["texture"])
    material.set_shader_parameter("uv_tiling",Vector2(appearance["uv_tiling"][0],appearance["uv_tiling"][1]));material.set_shader_parameter("roughness_value",appearance["roughness"]);material.set_shader_parameter("damage_visual",float(damage_visual))
    if not is_instance_valid(_torso):
        _original_overrides=[]
        for surface in torso.mesh.get_surface_count():_original_overrides.append(torso.get_surface_override_material(surface))
    _avatar=avatar_root;_torso=torso;_material=material;_bundle=catalog_bundle;_receipt=appearance.duplicate(true)
    torso.set_meta(OWNER_META,get_instance_id())
    _receipt["badge"]=badge["record"];_receipt["uv2_qualification"]=qualification;_receipt["catalog_sha256"]=catalog_bundle["catalog_sha256"]
    for surface in torso.mesh.get_surface_count():torso.set_surface_override_material(surface,material)
    return {"ok":true,"material":material,"receipt":_receipt.duplicate(true)}

func _owns_torso() -> bool:
    return is_instance_valid(_torso) and _material!=null and _torso.get_meta(OWNER_META,0)==get_instance_id()

func update_generation_number(generation_number) -> Dictionary:
    if not _owns_torso():return _fail("Bind an explicit body before updating its generation badge")
    var badge: Dictionary=create_badge(generation_number)
    if not badge["ok"]:return badge
    # No counter, no reselection and no fresh base/wear texture is allocated here.
    _material.set_shader_parameter("badge_texture",badge["texture"])
    _receipt["generation_number"]=generation_number;_receipt["serial_text"]=badge["record"]["serial_text"];_receipt["badge"]=badge["record"]
    return {"ok":true,"material":_material,"receipt":_receipt.duplicate(true)}

func update_damage_visual(value) -> Dictionary:
    if not _owns_torso():return _fail("Torso appearance is not installed")
    if not _damage(value):return _fail("Finite cosmetic damage_visual in [0,1] required")
    _material.set_shader_parameter("damage_visual",float(value));_receipt["damage_visual"]=float(value)
    return {"ok":true,"material":_material,"receipt":_receipt.duplicate(true)}

func release() -> void:
    if _owns_torso():
        for surface in _original_overrides.size():_torso.set_surface_override_material(surface,_original_overrides[surface])
        _torso.remove_meta(OWNER_META)
    _avatar=null;_torso=null;_material=null;_original_overrides=[];_bundle={};_receipt={}
