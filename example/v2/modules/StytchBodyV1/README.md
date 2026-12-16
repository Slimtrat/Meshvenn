# Stytch whole-limb modules V1

Four complete native-chain replacements, distinct from utility accessories:
`salvage-arm-l`, `impact-arm-r`, `trail-leg-l`, `anchor-leg-r`.
[Compare original and replaced limbs](previews/index.html).

Each skinned GLB replaces exactly one complete left/right arm or leg, including
its hand or foot. It uses all three existing native bones of that chain. There
is no rigid socket route, extra joint, hidden source limb or body skin edit.
Original public character 58BB, original eighteen-bone rest/bind profile and
normalization remain unchanged. Other character variants are not admitted.

`pack.json` pins source/runtime hashes, `replaces_region`, native chain and measured
rest dimensions. `runtime/*.scn` loads without authoring GLBs in the official PCK.
`source.blend` is editable and retains the unchanged reference body and images.
`consumer-intake.json` separates replacements from equipment and gameplay policy.

## Actual installation and removal

The independent `godot_body_assembly.gd` controller wraps the existing verified
skin adapter. Bind it to the original avatar, native skeleton, actual character
SHA256 and explicit original meshes for the four regions. It snapshots current
native presence from those original meshes. `install(id)` hides the matching
original only after successful native binding. `set_presence(frame)` accepts all
four explicit boolean region states atomically. `remove(id)` restores visibility
only when the native region is currently present. `release()` removes owned
replacements and preserves original meshes and materials.

No mesh, wound material, health, durability or native-presence state is regenerated.
An absent original does not regrow. Rejected/duplicate/foreign installations do not
hide or leak a limb. Caller must forward current native presence and manage the
controller lifecycle. Actual Core injuries and gameplay are consumer work; these
asset tests do not claim Stytch integration or activation.

## Reproduce and qualify

Use Blender 5.2.1 with background/factory-startup/disable-autoexec/python-exit-code 1:

```text
blender [flags] --python extensions/meshvenn_sketch/examples/stytch_workshop/author.py -- --catalog body --output NEW_PACK
blender [flags] --python extensions/meshvenn_sketch/tests/blender_workshop_smoke.py -- --pack NEW_PACK
blender [flags] --python extensions/meshvenn_sketch/tests/blender_gameplay_visibility.py -- --pack NEW_PACK --output NEW_VISIBILITY
python scripts/run_workshop_godot.py --godot PATH_TO_GODOT --pack NEW_PACK --output NEW_NATIVE
blender [flags] --python extensions/meshvenn_sketch/examples/stytch_workshop/render.py -- --pack NEW_PACK
python scripts/build_stytch_body_pack.py --pack NEW_PACK --output NEW_BODY_ZIP
python scripts/build_stytch_body_pack.py --pack NEW_PACK --with-starter --output NEW_STARTER_ZIP
```

All outputs must be fresh. Portable `Source/author.py --from-blend` re-exports
saved meshes; it does not regenerate them from a catalogue. Requalify after edits.
New saved-mesh inputs need their own provenance; do not assert original procedural
rights for arbitrary edits. The builder preserves qualified provenance by default.

Producer gates: 48 source/raw/reimport joint probes, one original skeleton,
64 region-presence combinations, real install/remove cycles and mutation of a
TEST ONLY hidden wound material, preserved native absence, negative actions,
stale/imported/runtime rejection, and the same actions from source-free PCK.
Six-view visibility hides the replaced native region; it is not an all-pose
penetration, physical clearance or artistic certificate.

The starter V2 ZIP includes these four replacements under BodyModules/, eight
separate accessories under Equipment/, and the unchanged animated door and loot
chest under Chamber/. Stytch owns equipment decisions, gameplay IDs/stats,
compatibility with accessories, contacts, physics and catalogue activation.

Original procedural module geometry/materials use GPL-3.0-or-later. Retained
reference inputs have separate publication provenance. Consumer distribution,
standalone/broadcast rights, physical contacts and artistic acceptance remain
pending. Publication is not consumer admission.
