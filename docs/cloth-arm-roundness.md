# Local cloth panel curvature

Follow-up to [#103](https://github.com/Slimtrat/Meshvenn/issues/103) and the
[723A source surface](cloth-arm-surface.md). Engine code and the immutable-source
weight-regeneration loop are unchanged; this is explicit producer authoring in
the independent `meshvenn_humanoid` library.

## Geometry policy

The frozen input is 723A / source `342bd3de…`. Explicit whole-face regions and
native shoulder/elbow/wrist chains define eligible vertices. Whole shared seams,
all other regions and vertices at/beyond each wrist are protected. The local
operation changes only source Y; X/Z, faces, UVs, complete weight rows, rest bones,
material pixels and images stay exact. New rest normals follow the authored source;
posed normals are never recomputed to conceal shading errors.

Six-centimetre windows at roughly 25 mm spacing observe transverse centres and
2–98% height/depth extents. A section's p85 excess over its fitted unit ellipse
detects flattened panels. Activation is smooth from 0.05 to 0.25 excess. Geometry
is blended toward a smooth odd, monotone depth map, with a rounded transverse
profile, a body-seam fade and a 45 mm fade before each wrist. The selected strength
is 0.65. This is a declared stylization choice, not image ground truth.

The incremental displacement bound was fixed at **20 mm relative to 723A** before
the first trial; it is written before generation. The 1 micrometre write margin,
18,000-triangle cap, source/native/export limits, protected-position rule and
1.4 section-aspect limit are enforced. Each arm must reduce mean section excess
by at least 10%, independently recomputed from actual source positions using the
frozen parent section frames. The original LOD max5mm/p99 2mm approximation limits
and the old 100 mm 2DF→723A authoring bound are not rewritten. The composed path
can move farther than 100 mm from 2DF; no compliance with that older shape budget
is claimed for this new 723A-relative operation.

Three retained trials exposed a useful limitation of the metric: corner-only
clipping passed it but looked too subtle; shrink-only curvature reduced the metric
more while retaining shallow dents. The selected smooth section map also fills
those dents. Trial artifacts/reasons are recorded in the bundle's evidence; a
lower section score alone does not select a beautiful or consumer-admitted asset.

## Result and limits

BA96 GLB: `ba96ae99448886973ffe115228a4063af73d1cb01c4803f444cc679529c980f7`.
Packed source: `7613d77f5d4585b4856b8bf08e575c508be1e106ef613111570361631ed1a3eb`.

- 17,512 triangles; five regions, eight sockets, eighteen native joints.
- Maximum local movement 19.999 mm; protected positions/X/Z unchanged.
- Mean section excess: left 0.206279→0.123218 (40.3% reduction), right
  0.140583→0.106264 (24.4%). This score measures one chosen rest-shape property.
- Front silhouette IoU 0.999936 with matched material/camera/lights.
- Packed-source No Rebuild and the profile on the real GLB import pass.
- All 180 final-modifier reference Walk poses agree source/raw within 2.411 µm.

The replay uses the already supplied 2DF snapshots, whose native rests/parents
match this lineage. It is labelled reference-transform-only. Stytch confirmed on
15 December that no newer 723A consumer replay exists; neither 723A nor BA96
inherits a different identity's receipt. Private images, raw matrices, imported
buffers and code are not published. Only numerical replay evidence and hashes are.

Quality is not uniformly improved across diagnostics. On the same Walk, the worst
per-frame p95 angle between directly skinned normals and geometric normals changes
22.881°→23.310°. Mean p95 is 21.160°→21.830°; summed arm negative-facing observations
are 2459→2338 (maximum per frame 32→31). These counts measure a normal relationship,
not certified triangle inversion or anatomy. The visible folds still need review.

Original surface observations remain 24 nonmanifold edges, with no new boundary
or degenerate triangles. Rights, artistic acceptance, real consumer intake,
packaging/mobile and physical contacts remain separate. No #100 profile is created
or consumed and no skin/default is repointed. #103 stays open.

## Matched review

[Labelled viewer and videos](../example/v2/modular/StytchDummyClothRoundness/previews/index.html)
show 723A left and BA96 right. There are four static rest/elbow views and 72-frame
shoulder/elbow clips at 24 fps in clay and PBR. The public motion is synthetic
native probing, separate from the private Walk. Both assets use identical cameras,
lights and poses. Normals are direct LBS; clay isolates geometry. PBR uses Blender's
UV-derived tangent basis and is not an exact Godot normal-map shader replay.

## Reproduce

Use Blender 5.2.1 hardened flags:
`--background --factory-startup --disable-autoexec --python-exit-code 1`.

```text
PYTHONPATH=packages/meshvenn_humanoid/src python -m unittest discover -s packages/meshvenn_humanoid/tests
blender [flags] --python scripts/author_cloth_arm_surface.py --
  --surface-policy panel-roundness-v4 --output NEW_BUNDLE
blender [flags] --python scripts/qualify_cloth_arm_surface.py --
  --fixture NEW_BUNDLE --output NEW_QUALIFICATION
blender [flags] --python scripts/render_cloth_surface.py --
  --reference example/v2/modular/StytchDummyClothArms/character.glb
  --candidate NEW_BUNDLE/character.glb --output NEW_RENDERS
blender [flags] --python scripts/render_cloth_motion.py --
  --reference example/v2/modular/StytchDummyClothArms/character.glb
  --candidate NEW_BUNDLE/character.glb --ffmpeg PATH_TO_FFMPEG --output NEW_MOTION
```

For authorized local reference replay, use `qualify_cloth_arm_walk.py` with
`--fixture`, `--capture PRIVATE_FINAL_SNAPSHOTS` and a fresh `--output`.
The default older `depth-contour-v3` authoring path remains available.
Read-only CI reopens both old/new packed sources, checks native/export fidelity,
renders static comparisons and generates a shorter 24-frame public clay clip.
