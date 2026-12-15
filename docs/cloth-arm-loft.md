# Visible native arm volume authoring

Continuation of [#103](https://github.com/Slimtrat/Meshvenn/issues/103). The user
found the earlier [BA96 depth-panel change](cloth-arm-roundness.md) nearly invisible.
Its frontal silhouette was intentionally almost unchanged. This separate variant
reshapes volumes and the frontal contour, rather than treating a better section
metric as proof of a visibly better character. The user preferred the new ECF4
shape direction in a matched static review.

## Source operation

`meshvenn_humanoid.loft.loft_arm_volumes` is a standard-library operation outside
the engine and the immutable-source weight loop. Explicit whole-face regions and
the frozen shoulder/elbow/wrist chain define eligibility. Rest cross sections
observe local radial directions; smooth loft radii follow the native chain,
with a rounded upper arm, elbow transition, forearm and wrist taper. The selected
blend is 0.85, with a seam fade and a 45 mm fade before each wrist. Radii are declared
stylization choices proportional to native segment lengths, not inferred ground truth.

Only exclusive arm Y/Z coordinates before the wrist can move. X, shared seams,
distal hands, body/head/legs, topology, full weights, UVs, rest rig and images stay
exact. The standalone source qualification recomputes these protections and tests
No Rebuild plus the real exported/imported GLB with the unchanged native limits.

Before generating the prototype, a new policy fixed 45 mm maximum 3D movement,
35 mm maximum frontal/Z movement and at least 10 mm observed frontal movement
on each arm, relative to 723A. This is intentional new source authoring. Earlier
20 mm depth-only, 100 mm 2DF→723A and LOD approximation budgets are not rewritten.
The composed displacement from older ancestors is not claimed to satisfy those
older authoring bounds.

## Measured visible change

Independent rendered arm-only masks use the authoritative modular region roles,
not positive-weight anatomy inference. The frontal orthographic camera, resolution,
lights and threshold are matched. The policy requires `1 - arm_silhouette_iou >= .08`.
ECF4 observes **0.0844954**, IoU **0.9155046**, with 10,309 reference and 10,570
candidate pixels. The symmetric difference detects changed contour even when
upper-arm widening and forearm narrowing partially cancel in total pixel area.
Whole-avatar silhouette and RGB differences are reported as intentional changes;
the depth-only 0.995 front-preservation gate remains on the older variants.

GLB `ecf4407bc1c4f37875b27f1ce1e9b1491058b98762b46e84c2e1930f48e6c633`;
packed source `79c953db5295057f24e91ba045562b3bb9cb52370c54490952db27780f71967f`.
The source retains 17,512 triangles, five regions, eight sockets and eighteen
native joints. Actual movement is 33.479 mm in 3D, 25.942 mm in the front plane.
Weights, rest matrices and embedded PBR maps remain unchanged. The source rig
therefore retains the existing binding contract; this does not select a consumer skin.

33 pure regressions, protected-source comparison, actual imported native profile
and packed-source export pass. Source/raw replay on the same 180 final-modifier
Walk snapshots stays within 2.411 µm. The snapshots are the old 2DF reference and
remain explicitly labelled reference-transform-only. Stytch has no newer 723A
consumer replay, and no older receipt is transferred to ECF4.

On that Walk, direct/geometric-normal angle worst per-frame arm p95 improves
22.881°→20.826°, mean p95 21.160°→19.286°. The summed negative-facing arm observations
increase 2459→3354; this relationship is not a certified triangle-inversion count.
Keep both results. No general beauty, all-pose deformation, contact or watertight
certificate follows from the visible change or a preferred static direction.

## Review and reproduction

[Labelled review](../example/v2/modular/StytchDummyClothLoft/previews/index.html)
shows 723A left and ECF4 right, with four static views, the explicit contour masks,
and fabric/clay clips containing 72 paired public-native frames at 24 fps. Both
use the same cameras, lights and poses. Rest normals are directly skinned; PBR
uses Blender UV-derived tangents, not a claimed exact Godot normal-map replay.
Private app images, matrices, dense buffers and code are not published.

Use Blender 5.2.1 with
`--background --factory-startup --disable-autoexec --python-exit-code 1`:

```text
blender [flags] --python scripts/author_cloth_arm_surface.py --
  --surface-policy arm-loft-v5 --output NEW_BUNDLE
blender [flags] --python scripts/qualify_cloth_arm_surface.py --
  --fixture NEW_BUNDLE --output NEW_QUALIFICATION
blender [flags] --python scripts/render_cloth_surface.py --
  --reference example/v2/modular/StytchDummyClothArms/character.glb
  --candidate NEW_BUNDLE/character.glb --volume-review --output NEW_RENDERS
blender [flags] --python scripts/render_cloth_motion.py --
  --reference example/v2/modular/StytchDummyClothArms/character.glb
  --candidate NEW_BUNDLE/character.glb --ffmpeg PATH_TO_FFMPEG --output NEW_MOTION
```

The local authorized reference replay uses `qualify_cloth_arm_walk.py` with
`--fixture`, `--capture PRIVATE_FINAL_SNAPSHOTS` and a fresh `--output`.
Read-only CI reopens old/new sources, checks export/native contracts, repeats the
actual contour measurement and generates a shorter 24-frame public motion clip.

ECF4 remains a new producer candidate. Final consumer art/rights, packaged/mobile
closure and physical admission are pending; no catalogue/default, pose, shader,
rig, weight or #100 proxy is changed in Stytch. #103 stays open.
