# Patchwork runtime base V2

A naked, modular humanoid for Godot: **six independently owned mesh regions, 17,512 triangles, one skin and the original eighteen-bone 47BC rig**. `character.glb` is not the pre-equipped Patchwork showcase character. No piece from the ten-module library is baked into this base.

The standalone Godot applicator selects a torso fabric and tiling from a caller-owned body seed, draws the exact generation badge at runtime, and applies cosmetic wear. It calls neither Blender nor Python nor the native geometry DLL.

## State belongs to the game

- **Death / next generation:** retain the same body seed. Update the caller-supplied generation number, for example 42 → 43. Material, tiling and loaded fabric/wear texture instances remain identical; the badge changes from `#0042` to `#0043`.
- **Abandon / new body:** the game chooses a new body seed and starts its number at 1 (`#0001`). Appearance selection is deterministic for the new typed seed. With three fabrics a material can repeat; there is no anti-repeat promise.
- Relics, rooms, deaths, generation allocation and persistence belong to Stytch. This producer has no global counter or free-gallery state.

Integer `42` and string `"42"` are distinct seeds. Material and tiling depend only on the typed body seed and catalog identity. The generation number drives only the badge. Positive generation numbers are not truncated to four digits: 10042 is `#10042`. Cosmetic wear is a separate `[0, 1]` input and does not change the seed, fabric, tiling, number, gameplay damage or stats.

## Files and identities

`manifest.json` is the frozen geometry/ownership manifest. `runtime.json` is a separate delivery wrapper pinning its exact SHA256, the base GLB, catalog, vectors, applicator and UV2 contract. Never add consumer state to the base manifest.

The base GLB is `2119c6100ac3e591b47163b87cb61d4a53cbc35712b03ce7ce55609f1604bcbb`; its base-manifest SHA256 is `f93929484e7f7cc75b669db6f09acded9ed71031131dea8ad7643156b32aff37`.

Optional equipment comes from **`stytch-patchwork-library-v1`**, external pack-manifest SHA256 `d2b14cec6fe7015a5c37af5182b1447329b72aa2ea593527b0b0482956d5e14f`. That large library is deliberately not duplicated here. Import the naked base first, then admit and attach the separate pieces through the consumer's validated replacement contract. A replacement masks its native region exactly once; consumer presence, injuries and reversibility remain separate responsibilities. This bundle grants no equipment stats or set bonuses.

| Region | Actual mesh node |
| --- | --- |
| body-core | Cloth_body_core |
| head | Cloth_head |
| left-arm | Cloth_left_arm |
| right-arm | Cloth_right_arm |
| left-leg | Cloth_left_leg |
| right-leg | Cloth_right_leg |

The existing native `meshvenn.modular-character` V1 contract is embedded at `asset.extras.meshvenn_modular_character`. Its explicit bindings resolve to these real GLB nodes. `attach-head` is owned by the independent `head` region and remains attached to the original `head` bone. No consumer should infer ownership from a visible object name alone.

## Native region identity in V2

V2 adds `meshvenn_region_id` and `meshvenn_region_role` to `node.extras` on each of the six region nodes. Each string exactly matches that node's declared `spec.regions` entry. The existing native modular-character spec and bindings remain version 1; V2 is a new delivery identity, not a new rig or a rewritten engine contract.

The parent V1 base (`725100edc88a1b63276595e6e3f0b407b965deeff3d42ce111cf6a828a337c52`) has the same asset envelope but lacks these node tags. It is explicitly rejected by the V2 ABI gate. All 7,962,220 bytes of its BIN payload are preserved exactly, including UV2, geometry, skin and embedded textures. Other GLB JSON is also unchanged: only the twelve region tags are added. V1 and its historical archives remain immutable.

The torso catalog, vectors, four PNGs and detached-safe helper are byte-identical copies from the preceding V1 delivery. A metadata-only upgrade therefore does not redraw a body appearance or change its generation, material or tiling. Native V2 tests additionally reject missing IDs/roles, wrong values and swapped roles, while consumer admission remains separate.

## Godot integration

Copy the base, `manifest.json`, `runtime.json`, `torso/` and `helpers/` under one project resource directory. Import with Godot normally. For exact RGBA verification, import the four torso PNGs losslessly with `process/fix_alpha_border=false` and `process/premult_alpha=false`; the qualification runner sets and checks this policy. The loader accepts the original PNGs in an authoring project or their verified imported `Texture2D` resources in an exported PCK.

```gdscript
const TorsoRuntime = preload("res://patchwork/helpers/patchwork_torso_runtime.gd")
var pack_root = "res://patchwork"
var runtime = JSON.parse_string(FileAccess.get_file_as_string(pack_root + "/runtime.json"))
var scene = load(pack_root + "/character.glb") as PackedScene
var actor = scene.instantiate()
add_child(actor)
var torso = actor.find_child(runtime.uv2_contract.node_name, true, false) as MeshInstance3D
var textures = TorsoRuntime.load_catalog(pack_root, runtime.catalog)
assert(textures.ok)
var controller = TorsoRuntime.new()
# These values come from the game's saved body/lineage state.
var result = controller.apply_generation(actor, torso, runtime.uv2_contract,
    textures, "saved-body-seed", 42, 0.25)
assert(result.ok)
controller.update_generation_number(43)  # same body/fabric/tiling
controller.update_damage_visual(0.5)     # cosmetic wear only
# Before disposing/replacing this appearance:
controller.release()
```

Application and UV2 validation accept an imported actor before it enters the SceneTree, as well as an actor already attached to the game. The validation frame is the explicit avatar owner, composed from local transforms beneath that owner. Translated, rotated or scaled ancestors outside the owner do not affect this reference frame. The torso and its resolved Skeleton must belong to that same owner; an external Skeleton or unsupported transform inheritance is rejected. No temporary SceneTree attachment is required.

Keep the controller and texture bundle alive while this appearance is active. `release()` restores the original material overrides and clears the applicator's owned state; the game still owns the character node and imported resources. Check each returned `ok` result in production code.

The supplied UV2 contract is exactly `runtime.uv2_contract`, copied from the frozen base manifest. It declares `TEXCOORD_1`, the torso front serial rectangle (0.16 × 0.054 m), glTF rest-space mapping and `(2,2)` outside-mask UVs. UV2 mask seams duplicate 124 torso vertices. Geometry, UV0, normals, joints, weights and triangle topology remain bit-identical **at every triangle corner**; original buffer bytes remain an unchanged prefix. Vertex IDs/counts are therefore intentionally not a compatibility oracle. The original skeleton rests, inverse binds, scale and eighteen native bone names remain unchanged from 47BC through B289. There is no 58BB rig compatibility claim and no second normalization step.

## Qualification and regeneration

From the MeshVenn checkout, with Python/Pillow and Godot 4.7.1:

```text
python scripts/qualify_patchwork_runtime.py --godot /path/to/godot --output /fresh/qualification
python -m unittest discover -s extensions/meshvenn_sketch/tests -p "test_patchwork_runtime*.py"
python scripts/package_patchwork_runtime.py --output /fresh/stytch-patchwork-runtime-v1.zip
```

The runner reconstructs the expected base from SHA-pinned producer inputs, imports the actual GLB through `GLTFDocument`, compares live triangle-corner attributes/rests/inverse binds, checks real UV2 and ownership, and rejects eleven genuine negative inputs. It applies the torso in the source project, exports a real PCK, starts that PCK in an empty directory, verifies compiled scene/texture remaps and repeats the appearance checks with raw GLB/PNG files absent. `godot-validation.json` records the exact identities and bounded results. The separate `patchwork-runtime-proof.pck` contains test scripts and is **test-only**, not a production Stytch package.

`python scripts/build_patchwork_runtime_v2.py --output /fresh/base` regenerates geometry/metadata without Blender or a native DLL. It requires the exact published B289 preview, partition and 47BC source paths recorded in `manifest.json`; those existing assets remain external dependencies. The archive's `regeneration/` directory preserves the producer and qualification code as reviewable source; run regeneration from the matching MeshVenn checkout, rather than treating this archive as an independently vendored copy of the entire engine.

`SHA256SUMS` covers every archived payload. The archive contains this new naked base, torso catalog/three fabrics/wear mask, standalone helper, provenance, documentation and producer evidence. It contains no Blender scene, geometry DLL, executable or duplicate library modules.

## Limits and rights

These are **headless producer proofs**, not GPU rendering, visual acceptance, arbitrary-pose skinning, physics/contact, gameplay, consumer admission or default-catalog qualification. Generated RGB contains illumination; tileability, photometric calibration and physical material fidelity remain unknown. Runtime cosmetic wear does not certify damage or physics behavior.

Repository code retains its existing GPL license. Asset-specific provenance and publication permissions retain their original scope; this delivery creates no additional standalone mascot, broadcast or consumer rights and transfers no receipt from another variant. `verification_status` remains `unknown`, consumer admission/default remain false, and gameplay bonuses remain null.
