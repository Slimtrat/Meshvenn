# Stytch Atelier Bourgeon — V3

Four stylized whole-limb replacements, drawn around the latest public dummy
**47BC** (`StytchDummyClothJoints`), rather than the old 58BB reference.
[Open the visual comparison](previews/index.html).

- Bourgeon: tapered, swollen arm and rounded claw fingers.
- Tambour: curved forearm, mitten and integrated oversized mallet.
- Bottine: organic leg profile and expressive rounded boot.
- Sabot: broader boot and sole, with the same original native joint chain.

The main volumes come from 17 real `MeshvennEngine.execute("geometry.mesh", ...)`
calls with strict volume DTOs and native `surface-nets`, run in isolated CPython.
Front/depth profile samples are explicit design choices in
`Source/body_v3_designs.py`; `engine-generation.json` records those exact samples,
volume/native-library hashes and output mesh hashes. SVG files illustrate the
actual input samples; changing an SVG alone does not edit the recipe.
Small hinge pins, rings and leather connectors are decorative authored geometry.
Six bounded Taubin pairs and a radial fit to the authored section contours soften raster stair-stepping; movement stays within 1.5 voxel and the engine owns topology.
There is no primitive fallback when the native action fails.

This produces a different, deliberately more detailed family: <=12,000 triangles
per limb and <40,000 per pack, distinct from V1's <=6,000/<25,000 budgets.
Mobile performance and physics are not qualified by these authoring budgets.

## Reference and assembly

Exact character SHA256:
`47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0`.
Original Blender source:
`cfb09d64305b4cb15e817c3c3e9caa8bc12a2c34dbe2bb40f90556acd92d7267`.
The original body geometry, weights, maps and eighteen-joint rest/bind profile
remain unchanged. The source is already in its declared metre space; normalization
is inherited once. Region node identities (`Cloth_*`) are explicit in the manifest.

These are full native-chain replacements, including hands/feet, with no rigid
socket route. `godot_body_assembly.gd` hides exactly the replaced native region
only after a successful bind. Removal preserves current native presence and wound
materials; an absent original does not regrow. Caller forwards explicit presence
and owns gameplay policy. Actual Core injuries and gameplay are consumer work.
No Stytch catalogue or default is activated by publishing this candidate.

The visual attachment gate checks closed-component intersection/containment or
<=3mm rest proximity. It rejects detached claws, wrists and boots that can still
pass source/export fidelity. This is a visual assembly check, not a physical
contact, union-volume, all-pose penetration or artistic certificate.

## Reproduction

Use Blender 5.2.1 background/factory-startup/disable-autoexec/python-exit-code 1:

```text
blender [flags] --python extensions/meshvenn_sketch/examples/stytch_workshop/author.py -- --catalog body-v3 --native-library TRUSTED_LIBRARY --python-executable TRUSTED_CPYTHON --output NEW_PACK
blender [flags] --python extensions/meshvenn_sketch/tests/blender_workshop_smoke.py -- --pack NEW_PACK
blender [flags] --python extensions/meshvenn_sketch/tests/blender_body_style.py -- --pack NEW_PACK --output NEW_STYLE
blender [flags] --python extensions/meshvenn_sketch/tests/blender_gameplay_visibility.py -- --pack NEW_PACK --output NEW_VISIBILITY
python scripts/run_workshop_godot.py --godot TRUSTED_GODOT --pack NEW_PACK --output NEW_NATIVE
blender [flags] --python extensions/meshvenn_sketch/examples/stytch_workshop/render.py -- --pack NEW_PACK
python scripts/build_stytch_body_pack.py --pack NEW_PACK --output NEW_BODY_ZIP
python scripts/build_stytch_body_pack.py --pack NEW_PACK --with-starter --output NEW_STARTER_ZIP
```

All outputs must be fresh. Native host paths are trusted constructor configuration,
never action arguments or provider credentials. The engine core is unchanged;
this profile-to-volume adapter remains in the independent authoring extension.
Portable `Source/author.py --from-blend` re-exports saved geometry without the
engine or reference checkout; retained engine history is then labelled historical
input, not a claim that edited geometry was freshly extracted by the engine.
Requalify edited sources and review their provenance before release.

Starter V3 contains **Dummy/** (unchanged 47BC), **BodyModules/** and **Chamber/**
(existing animated door/chest). The old eight-piece equipment pack remains separate;
its 58BB sockets and fitting are not silently reused on this new reference.

Original generated module geometry/materials use GPL-3.0-or-later. Retained dummy
inputs have their own publication provenance. Consumer distribution/broadcast
rights, actual game integration, artistic and physical acceptance remain separate.
No older dummy, equipment or proxy receipts are transferred to this V3 candidate.
