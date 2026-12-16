# Autonomous torso appearance in Godot

`helpers/patchwork_torso_runtime.gd` runs entirely in Godot. It creates a new per-instance shader material and a procedural serial badge, using the three supplied image textures and cosmetic wear mask. No Blender, Python, native geometry library, external process or global counter is used at runtime.

## Caller-owned lifecycle

- Material and UV tiling are deterministic from the **typed body seed and catalogue only**. Integer `42` and string `"42"` are distinct seeds.
- The caller supplies a positive integer `generation_number`. `42` produces `#0042`; `10042` produces `#10042` without truncation.
- When the caller advances the same body's generation, call `update_generation_number(43)`: the selected textures, tiling and material instance remain unchanged.
- When the caller abandons that body, call `release()` and bind its new body with a new seed and number `1`. A new draw can naturally select the same one of the three materials.
- Persistence, death, abandonment, relics and gameplay remain consumer responsibilities. `damage_visual` is a separate finite cosmetic value in `[0,1]`; it is not game health.

## API

```gdscript
var runtime = MeshvennPatchworkTorsoRuntime.new()
var bundle = MeshvennPatchworkTorsoRuntime.load_catalog(pack_root, wrapper.catalog)
var installed = runtime.apply_generation(
    avatar_root, cloth_body_core, wrapper.uv2_contract,
    bundle, body_seed, generation_number, damage_visual)
# Check every result's `ok` field before continuing.
runtime.update_generation_number(next_generation_number)
runtime.update_damage_visual(0.5)
runtime.release()
```

`prepare_appearance(catalog, body_seed, generation_number, damage_visual=0)` provides the reproducible appearance record without allocating a material. `create_badge(generation_number)` returns its runtime `ImageTexture` and exact RGBA8 pixel receipt. `vectors.json` pins selection and badge oracles, including Unicode seeds and numbers larger than four digits.

Pass `runtime.json`'s **unchanged** `uv2_contract` directly. Application checks the actual imported mesh/skin arrays against the frozen whole-triangle front-face projection, including chest coverage; declaring a metadata flag alone is insufficient. The rest-coordinate diagnostic normalizes only the small imported UNORM weight-sum residual under a `1e-4` bound, without changing arrays or Skin. It reports that residual and the UV error explicitly. This check is not a universal GPU deformation proof.

`apply_generation` also supports factory/preflight use before `avatar_root` enters the SceneTree: apply, badge/wear updates and release need no temporary tree attachment. The skeleton reference frame is composed from local transforms up to, but excluding, the owner. It remains unchanged when that same owner is subsequently placed under translated, rotated or nonuniformly scaled ancestors. The skeleton must belong to that owner (or be the owner itself); an external skeleton is refused before frame calculation. A `top_level` node, disabled scale inheritance (`is_scale_disabled()`), or a non-`Node3D` parent strictly below the owner breaks the supported transform inheritance and is refused for both skeleton and torso paths. The owner itself may be `top_level`, since its own transform is excluded. No production path reads `global_transform`.

A torso may have one active appearance controller. Another controller is refused until release. Distinct actors receive distinct materials, even if they share a mesh resource and catalogue textures. `release()` restores that actor's previous surface overrides and clears ownership. Release the controller before intentionally replacing or removing its live actor. If an actor is destroyed first, reusing the controller captures the new actor's own overrides and never restores the old actor's materials onto it.

## Catalogue and compiled exports

`load_catalog(pack_root, wrapper.catalog)` checks the catalogue's exact bytes. When a source PNG is present, it checks encoded bytes **and** decoded RGBA8 pixels. In a source-free exported PCK it loads the explicit PNG route through Godot's imported `Texture2D` remap and checks dimensions and decoded pixel SHA instead. All three materials and the mask are verified. Preserve exact pixels during import, including disabling alpha-border correction; the qualification runner sets and checks this import route in its disposable project.

Images and their prompts are copied unchanged from `StytchTorsoV1`; this catalogue has new body-seed-only semantics and does not change the older archived catalogue. The shader applies wear using `base-patina-plus-scaled-mask-v1`, then overlays the badge. Geometry, native rests, inverse binds and weights remain untouched by the appearance helper.

Qualification covers headless imported data, deterministic selection, generated badge pixels, per-instance application/restoration and a real isolated source-free PCK. It does not establish GPU rendering on every device, artistic acceptance, physics/contact, gameplay capability, asset-specific distribution rights or Stytch admission/defaults.
