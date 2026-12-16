# Stytch utility modules V1

Eight original pieces for four gameplay intentions, fitted to the current public
58BB reference and its existing eight sockets. They add equipment without
replacing body regions, changing native skin weights, or promoting the separate
47BC visual candidate. The original doll remains unchanged.

[Open the visual catalogue](previews/index.html). Each card offers an isolated
view, a worn view and the rigid GLB. Teal enamel, aged brass, rubber and canvas
match the existing Workshop collection.

| Piece | Family / intended use | Existing socket | Owner |
| --- | --- | --- | --- |
| Salvage claw | Interaction / grasp and move | attach-left-arm | left-arm |
| Impact mallet | Interaction / strike and push | attach-right-arm | right-arm |
| Trail sole L | Locomotion / lightweight travel | attach-left-leg | left-leg |
| Anchor boot R | Locomotion / wider support | attach-right-leg | right-leg |
| Haul rack | Transport / bulky objects | attach-back | body-core |
| Loot basket | Transport / collected items | attach-backpack | body-core |
| Visor guard | Protection / front | attach-head | body-core |
| Dorsal shell | Protection / upper back | attach-wing | body-core |

These are geometric assets and design intentions. Stytch owns equipment IDs,
capabilities, balancing, mass, durability, loot, interaction and contact rules.
No gameplay bonus or catalogue activation is declared by this pack. The claw
has a fixed open shape; no finger animation or additional joint is introduced.

## Files and mounting

- `attachments/`: eight rigid GLBs, each one mesh and no skeleton or body.
  Vertices are already in the declared socket-local frame. Parent with identity
  to the existing native socket and inherit normalization exactly once.
- `runtime-rigid/`: eight bundled Godot 4.7.1 scenes for that rigid route, with
  source/character/module stamps and SHA256 records.
- `skinned/`, `runtime/`: eight alternate single-joint-weighted modules carrying
  the exact original eighteen-joint profile. The existing independent adapter
  binds them to one original skeleton; it removes the temporary imported rig.
- `source.blend`: editable module meshes, unchanged reference body/native rig and
  packed reference images. Its bytes and original reference snapshot are pinned.
- `pack.json`: stable asset IDs, owners, parent joints, socket frames, source and
  runtime hashes, measured rest bounds/dimensions in normalized glTF world metres.
- `consumer-intake.json`: explicit mount hints, compatibility and unimplemented
  gameplay intentions. One item per socket; owner presence controls visibility.
- `validation.json`, `godot-validation.json`: real source/raw/reimport pose,
  native mounting, stale/foreign cache and source-free PCK receipts.
- `visibility.json`: six matched module/body occlusion views. At least one
  view must expose 60% of the projected piece; packaging refuses a hidden module
  even when its native binding passes. This catches embedded visors/foot shells,
  without claiming all-pose penetration or artistic acceptance.
- `provenance.json`: original procedural module geometry/materials and the
  separately retained public reference source. New module geometry/materials
  use the repository GPL-3.0-or-later licence; no blanket grant over reference
  inputs or standalone/broadcast consumer distribution is inferred.

No automatic facing adjustment, legacy surface offset, second normalization,
second skeleton or body replacement is needed. Rigid socket placement is checked
against the native CPU-skinned rest surface, rather than a MeshInstance transform
alone. All geometry is made of closed components; this is not a union-volume,
watertight whole assembly, collision or load-bearing certificate.

Consumer mount names are integration hints. Their canonical frames must be
translated explicitly to the declared native socket frames by Stytch; the asset
harness is not a qualification of the private game's mount binder or gameplay.

The optional starter ZIP includes this pack under `Modules/` and the existing
animated door/loot chest under `Chamber/`, retaining both independent manifests.
The props keep their exact dimensions, open cavities, hinge nodes and clips.

## Generate, edit and qualify

Use Blender 5.2.1 with `--background --factory-startup --disable-autoexec
--python-exit-code 1`:

```text
blender [flags] --python extensions/meshvenn_sketch/examples/stytch_workshop/author.py --
  --catalog gameplay --output NEW_PACK
blender [flags] --python extensions/meshvenn_sketch/tests/blender_workshop_smoke.py -- --pack NEW_PACK
blender [flags] --python extensions/meshvenn_sketch/tests/blender_gameplay_visibility.py --
  --pack NEW_PACK --output NEW_VISIBILITY_CHECK
python scripts/run_workshop_godot.py --godot PATH_TO_GODOT --pack NEW_PACK --output NEW_NATIVE_CHECK
blender [flags] --python extensions/meshvenn_sketch/examples/stytch_workshop/render.py -- --pack NEW_PACK
python scripts/build_stytch_gameplay_pack.py --pack NEW_PACK --output NEW_MODULE_ZIP
python scripts/build_stytch_gameplay_pack.py --pack NEW_PACK --with-chamber --output NEW_STARTER_ZIP
```

All outputs must be fresh. Portable mesh re-export uses the packaged
`Source/author.py -- --from-blend source.blend --output NEW_PACK`, retaining the
saved meshes and frozen attachment declarations. Re-run qualification after an
edit; the builder refuses mismatched source/runtime/receipt fingerprints.

The native gates exercise eight skinned and eight rigid assets on one original
skeleton, all 32 owner-presence masks (256 checks), native rest preservation,
actual socket placement, nine foreign/stale cache controls, stale imports,
tampered imported scenes and failure exits for both stale runtime routes.
Source-free PCK tests load all eight rigid and skinned compiled scenes with no
authoring GLBs present. These are asset-harness checks; final consumer import,
gameplay, contacts/physics, mobile performance and artistic acceptance remain open.
