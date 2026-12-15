# Authored cloth arm sections

PR #104 delivered a source-faithful modular LOD. It did not clear the visible
wing-like arm panels in the real Stytch Walk. The new surface variant addresses
the source shape explicitly, outside the MeshVenn engine and consumer pose code.

The immutable 723A result is the parent of the separate
[local panel-curvature follow-up](cloth-arm-roundness.md); its additional
20 mm authoring policy is measured from 723A, with old source budgets retained.

The immutable reference is modular cloth `2df4fcf7…`, source `5cd525a3…`.
Native rest arm sections measured roughly 30–31 cm front/back depth for
12–14 cm height, with sampled depth/height ratios up to 2.64. On 180 actual Walk
poses, individual arm transforms are rigid to approximately 1e-6, joint anchor
gaps stay below 0.2 micrometres, and blend compression remains above 0.859.
These observations support a source-shape correction; they do not prove that
geometry is the only contributor to every shading crease.

## Explicit authoring policy

The standalone `meshvenn_humanoid.surface` helper uses frozen whole-face owners
and three native arm segments. It edits only the front/back Y coordinate of
vertices exclusively owned by an arm. X/Z, shared seams, body, head, legs,
topology, UVs, weights, native rest bones and material pixels are preserved.
Sampled sections bound depth relative to observed height. A shoulder fade starts
beyond the body seam. Optional curvature is activated on overly deep, flat side
panels, not on already coherent sections. Displacement is capped at 10 cm with
a 1 micrometre write margin, not by weakening the export/profile tolerances.

This is a new intentionally authored shape, not an approximation of the old
flattened shape. The existing LOD max5mm/p99 2mm policy is not reinterpreted.
The existing humanoid weight loop still forbids geometry edits. Its native
deformation limits and the consumer gates are unchanged.

The selected producer recipe for review is target ratio1.05, contour strength0.5.
Its maximum measured distal aspect is1.347, within the predeclared1.4 limit;
maximum vertex displacement is99.999mm. The first linear-only A0 variant remains
immutable and technically qualified, with visual limitations disclosed. A prior
1.10 section variant failed the1.4 aspect limit and was not promoted.

## Pipeline and checks

```text
blender --background --factory-startup --disable-autoexec --python-exit-code 1
  --python scripts/author_cloth_arm_surface.py -- --output NEW_DIRECTORY
blender [same flags] --python scripts/qualify_cloth_arm_surface.py --
  --fixture NEW_DIRECTORY --output NEW_QUALIFICATION_DIRECTORY
blender [same flags] --python scripts/qualify_cloth_arm_walk.py --
  --fixture NEW_DIRECTORY --capture PRIVATE_FINAL_WALK_SNAPSHOTS --output NEW_REPLAY_DIRECTORY
blender [same flags] --python scripts/render_cloth_surface.py --
  --reference example/v2/modular/StytchDummyCloth/character.glb
  --candidate NEW_DIRECTORY/character.glb --output NEW_RENDER_DIRECTORY
```

Authoring validates the original painted face layer before retiring it in the
disposable source copy. It explicitly rebinds the same face and landmark indices
to the new surface hash and recalculates socket transforms from those landmarks.
The existing source preparation, strict export and No Rebuild APIs are used.
No consumer repair, shader patch, collision proxy or replacement rig is added.

The public qualifier independently reopens both sources and verifies protected
positions, full skin rows, UVs, textures, materials, rest rig, topology and face
ownership, then runs No Rebuild and the native profile on the real GLB import.
The Walk qualifier checks all eighteen rests and source/raw posed positions for
all180 final snapshots. It uses `Bones` captured by the final modifier. Getters
after Godot IK restoration are not substituted for the displayed pose.
Reference transforms applied to a different source SHA are explicitly labelled
diagnostic and are not represented as a new consumer capture or admission.

Rendering uses direct LBS normals, not recomputed posed geometric normals.
Front silhouette preservation has its own0.995 gate; changed profile/posed
silhouettes and shading are reported as intentional changes. Private consumer
images, raw buffers and code are not published. Producer renders and numerical
input hashes are separate from app screenshots.

## Status

The native profile, 180 source/raw replays, protected-source comparisons, PBR
transport and No Rebuild pass locally. Actual Stytch replay, art review,
source-free packaging, mobile and rights admission are separate gates. No old
bundle or library ID is repointed. #103 stays open for remaining visual/product
qualification; collision-proxy schema and Jolt work remain #100.
