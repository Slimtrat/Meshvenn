# GLB reference examples V2

The [Stytch utility modules](modules/StytchGameplayV1/README.md) add eight original
socket-bound pieces with editable sources, rigid/skinned GLBs, source-free Godot
scenes and an optional starter ZIP with the Chamber door/chest. Their own gates
check source/native binding, owner presence, visual fit and portable delivery;
they do not change the upstream corpus or activate Stytch gameplay.

The separate [Stytch Chamber props](props/StytchChamberV1/README.md) add an authored
stone doorway and a hollow loot chest with rigid hinge animations and no skeleton.
Their own CI validates GLB/PBR delivery, closed geometry, native Godot pivots and
negative spaces. They are additional prop fixtures, outside the ten-file upstream
corpus and its existing reconstruction scores.

Ten open-content GLB files from [Khronos glTF Sample Assets](https://github.com/KhronosGroup/glTF-Sample-Assets), [three.js](https://github.com/mrdoob/three.js) and [Quaternius](https://quaternius.com/), pinned to exact upstream repository revisions in `manifest.json`. These are **reference assets for development and CI**, not part of the Blender extension package.

The geometry cases are Avocado, BarramundiFish, BoomBox and ToyCar. The rig cases are RiggedSimple, RiggedFigure, Fox, RobotExpressive, QuaterniusHuman and UAL1_Standard. ToyCar includes material extensions and cameras. Fox is a quadruped: it verifies explicit source-role adaptation, but remains excluded from Canonical Biped anatomical-fit scoring. RobotExpressive is the multi-mesh humanoid stress case with fourteen clips. QuaterniusHuman tests the Mixamo-compatible adapter with seven authored clips. UAL1 tests the Unreal-compatible adapter with 43 authored clips, including four fixed poses: A_TPose, Pistol_Aim_Down, Pistol_Aim_Neutral and Pistol_Aim_Up. The latter are independently checked against source keyframe data and must stay constant; all other clips must move. No Adobe Mixamo downloads or Epic Mannequin assets are redistributed.

The asset bytes, SHA-256 hashes and glTF structure are checked by `tests/test_v2_assets.py`. Blender CI imports all ten files and benchmarks the four static geometry assets. Each geometry source GLB is rendered into ten 2D views, which alone feed the native reconstruction. The report measures silhouette IoU (minimum 0.65), plus a symmetric 3D surface Chamfer and F-score (minimum 0.60 at a distance of 5% of the longest model extent). A shape-proportion error above 0.25 also fails CI. The 3D comparison centres each model and normalizes its longest dimension, but never rotates or ICP-aligns it. Empty input views score zero.

## Coherent humanoid reconstruction

RiggedFigure remains a compatibility baseline, not an anatomical style target: its source geometry is already box-shaped. The complete character benchmark also reconstructs **QuaterniusHuman and UAL1_Standard** from their isolated, unrigged rest meshes. The actual reference mesh, source weights and bones never enter reconstruction. Native-normalized projection cameras match the scanner's angle-dependent cube spans and inverse elevation convention, with an explicit camera basis at TOP/BOT to avoid pole roll ambiguity. The calibrated sheet occupies the full cells (no decorative inset) and uses 3000×1800 pixels so thin limbs are not undersampled. The old common-ortho preview renderer remains available; it is not a calibrated scanner input.

The new humanoid CI gates require one connected reconstructed surface, mean silhouette IoU ≥0.88, **every view** IoU ≥0.80, surface F-score ≥0.97, extent error ≤0.08, and mean/worst joint errors ≤0.04/0.09 model heights. Both assets must retain all authored clips through product Motion/Export and validated GLB reimport. A neutral three-quarter PNG previews the generated rest geometry, not the reference model.

Actual 128-voxel reconstructions (neutral material, not concept art):

![QuaterniusHuman organic reconstruction](previews/QuaterniusHumanOrganic.png)

![UAL1 organic reconstruction](previews/UAL1Organic.png)

In Blender, **Native Visual Hull → Surface Finish → Organic** enables bounded geometric anti-terracing before material projection and rigging. The faithful setting remains the default for existing files and hard-surface assets. The same refined coordinates feed the Blender mesh and native/BVH consumers. The `contour-taubin-v2` finish first fits native vertices to the continuous signed distances of the input silhouettes, applies 48 balanced Taubin pairs, and makes a quarter-strength final contour correction. It neither imports the reference GLB surface nor infers anatomy. Work is sparse in surface vertices, not a production-sized Python voxel volume. EDTs are sheet-local cached across the diagnostic profiles, with explicit limits of 32 views, 4,194,304 pixels per view and 16,777,216 pixels total; oversize inputs fail with a diagnostic.

The finish moves a vertex at most 0.75 voxel, preserves face connectivity and checks fan-triangle orientation/area on the exact float32 coordinates. Unsafe neighborhoods are attenuated locally instead of reducing the entire character's finish. Open/non-manifold edges and degenerate faces are pinned. Each closed component with a measurable signed volume is limited to 2% volume drift; unchecked components are explicitly reported, not credited with volume preservation. This is not a remesher or a global self-intersection certificate.

CI additionally requires at least 20% reduction in graph-Laplacian roughness and 50% reduction in mean first-order distance to the silhouette intersection, while retaining all existing geometry, rig and animation gates. The contour metric requires a measurable gradient on at least 95% of vertices before and after fitting; a flat field cannot claim a zero residual. At resolution 128 the two fixtures show 27–30% roughness reduction and 62–71% contour-residual reduction relative to the native unrefined surface. The preview PNGs above are rendered from those actual reconstructed GLBs. These diagnostics measure finish quality, not realistic facial detail or elimination of every visible band.

This finish suppresses voxel-scale terracing; it cannot turn cubic input proportions into human anatomy, infer hidden facial detail, or restore an absent limb. For a humanoid result the source views or source GLB must describe a humanoid. With an existing good GLB, the direct GLB-first preservation route keeps more detail than a pixel reconstruction.

The rig benchmark exports a rest-geometry GLB with zero skins/actions/groups, deletes all source objects, armature datablocks and actions, then runs that file through the product INPUT/GEOMETRY/RIG path. Only scoring retains reference joint positions and arm-region labels; the fitter cannot access the source rig or weights. UVs/materials survive the neutral export. CI keeps V1 as a baseline and gates V2 on three humanoids with explicit 17-role source correspondences:

| Unrigged input derived from | Maximum mean / worst joint error (model heights) | Maximum mean unrelated arm weight | Maximum six-leg-joint mean / worst error | Maximum mean unrelated leg weight |
| --- | --- | --- | --- | --- |
| RiggedFigure | 0.02 / 0.04 | 0.08 | 0.005 / 0.01 | 0.02 |
| QuaterniusHuman | 0.035 / 0.07 | 0.015 | 0.018 / 0.03 | 0.025 |
| UAL1_Standard | 0.04 / 0.09 | 0.02 | 0.025 / 0.04 | 0.10 |

The `--check-pose-quality` gate runs 16 isolated bilateral world-axis probes: shoulders ±60° around Y/Z, hips ±60° around X and ±35° around Y. Within a radius of 12% of model height around each fitted joint, it measures unique surface-edge length ratios. The nearest-rank p95 of `abs(log(posed_length / rest_length))` treats compression and stretch equally; the worst single edge is also gated. Coincident UV seams do not inflate samples, degenerate rest edges are excluded, and collapsed posed edges are retained. Budgets below are regression limits for these pinned fixtures, not universal suitability thresholds:

| Fixture | Worst-pose p95 / worst absolute log ratio | Maximum collapsed fraction (ratio < 0.25) | Maximum stretched fraction (ratio > 2) |
| --- | --- | --- | --- |
| RiggedFigure | 0.43 / 0.65 | 0 | 0 |
| QuaterniusHuman | 1.18 / 1.65 | 0.018 | 0.022 |
| UAL1_Standard | 0.40 / 1.95 | 0.002 | 0.002 |

The independent `--check-hinge-quality` gate adds 24 bilateral elbow/knee stress poses: forearms ±45°/±90° around world Y/Z, shins ±45°/±90° around world X. Its local edge measurements retain edges with at least one endpoint within 12% of height from the fitted joint, including transitions between vertex rings in coarse meshes. Edges with both endpoints outside are excluded. The original shoulder/hip edge selection and budgets remain unchanged.

| Fixture | Hinge worst-pose p95 / worst absolute log ratio | Maximum collapsed / stretched fractions |
| --- | --- | --- |
| RiggedFigure | 0.35 / 0.36 | 0 / 0 |
| QuaterniusHuman | 0.39 / 0.58 | 0 / 0 |
| UAL1_Standard | 0.395 / 0.63 | 0 / 0 |

All 24 poses must pass on both generated and reimported rigs, with the same localized-movement and matching-probe tolerances as the shoulder/hip suite. V2 smoothly suppresses nonadjacent influences near elbows/knees and broadens the adjacent-bone distance kernel there; only an available region can supply a hinge prior, overlapping priors select one neighbourhood, and the ambiguous midline keeps its fallback. Linear GLB skinning still compresses deep bends: zero edges below a length ratio of 0.25 does not mean zero compression or preserved volume. The ± stress directions are not anatomical range-of-motion certification.

The independent `--check-combined-quality` gate adds 36 parent-first world-axis stress poses (80 joint observations): 32 bilateral signed shoulder+elbow or hip+knee combinations, plus four same-side arm+leg combinations. Cases include coplanar bends, cross-plane bends, opposing rotations and partial bends. Each joint is measured separately using the existing root/hinge edge selectors; one bad joint cannot disappear in a pooled mean. Every active limb must move at least 0.01 heights and every inactive limb at most 0.0005, including the other limb family in single-chain cases. All cases, joints and four limb responses must exist, be finite and agree with the recomputed worst-case summary.

| Fixture | Combined worst-pose p95 / worst absolute log ratio | Maximum collapsed / stretched fractions |
| --- | --- | --- |
| RiggedFigure | 0.56 / 0.67 | 0 / 0 |
| QuaterniusHuman | 0.90 / 1.18 | 0 / 0.022 |
| UAL1_Standard | 0.40 / 1.30 | 0 / 0.002 |

These are separate regression budgets for the new stress set, not relaxed isolated-pose budgets. In addition to per-joint metrics (0.005 tolerance, exact edge counts) and per-limb movement (0.0001 heights), reimport must reproduce each sampled posed position within 0.0001 heights. A deterministic rest-position reference deduplicates seams and samples globally and near eight joints, up to 80 vertices. Reimport matches the same rest positions, independent of vertex ordering; missing samples or changed references fail. This sampled fidelity check does not certify every vertex or the surface between samples. Full pose bases and rotation modes are restored on success or failure, and invalid multi-bone requests fail before mutation.

V2 transfers distant shin/foot score mass to the corresponding thigh near the hip, preserving the pre-pruning leg-chain total and leaving raw arm/axial scores unchanged. The fade is capped by femur length so short limbs retain knee influences. This targets combined-bend hip artifacts hidden by isolated thigh rotations. Against the previous hinge-blend revision, RiggedFigure's combined worst p95 decreases from 0.6594 to 0.5347. The other fixtures do not improve uniformly: Human's worst edge changes from 1.1323 to 1.1359; UAL1 has one of 761 hip edges above ratio 2 in its worst stretched-fraction case (0.001314), previously zero in this combined set. These limitations remain visible and bounded; none of the 40 isolated-pose budgets changed. V1 and default AUTO routing are unchanged; V2 remains opt-in.

Every probe also requires mean motion of its source-labelled limb of at least 0.01 model heights and mean opposite-limb motion at most 0.0005. Both generated and reimported rigs must pass. Matching world-axis probes must retain displacement within 0.0001 heights, edge counts exactly, and individual edge-summary measurements within 0.005; this avoids dependence on importer-specific bone rolls. Pose basis/modes are restored even on diagnostic failure. The score does not measure volume loss, triangle intersections, collisions, anatomical correctness or motions outside the tested poses. Wider V2 shoulder/hip transitions reduce abrupt weight changes; this does not eliminate all compression. V1 remains an ungated pose-quality baseline, and default routing is unchanged.

Each V2 case also requires 100% skin coverage, at most four normalized influences, localized arm and leg deformation before/after reimport and fail-before-publish export fidelity. Limb-region labels come only from confident source weights (at least 70% on that limb's descendants); mean and worst leakage are reported, and only the mean is gated. V2 measures independent arm trajectories and local depth, ignores duplicate UV-seam positions and binds regions using fitted joints. Dense non-humanoid blocks are rejected cleanly, and an injected post-binding failure verifies rollback of user data. Fox remains a quadruped preservation fixture, never a successful canonical biped fit.

Lower-body fitting uses closed triangle/plane sections, not vertex density. Foot-to-leg narrowing and a calf/thigh narrowing or supported centreline bend provide ankle/knee cues. A 0.95 femur/tibia length prior estimates hip height from those cues, with a surface-consistency check and bilateral agreement; this is not anatomical inference. Missing topology, open sections, featureless legs and conflicting hips explicitly fall back. Observations within 1% of height retain stable anchors; the report separates observed cues from applied anchors, and arm confidence from leg evidence. The pelvis retains its canonical height unless bilateral hip estimates require raising it; other axial heights remain priors. These three V2 fixtures must expose bilateral cues, so silently reverting to fixed heights cannot satisfy CI. V1's new leg measurements are diagnostic unless the explicit leg-gate flags are supplied; it keeps its existing acceptance behavior.

The Motion smoke builds a fresh Canonical Biped V2 target, retargets RiggedFigure's real source action across 17 semantic roles, requires non-constant bone and vertex motion, routes the result through GLB Export V1, and verifies the action after reimport. RiggedSimple is an explicit clean-rejection fixture: its two generic bones are insufficient for the canonical profile and must not leak imported data or mutate the target.

### Dense sole observations and optional pelvis height

The Motion benchmark now runs all 51 clips in both rotation-only (default) and `--preserve-pelvis-height` modes. Sole patches are frozen before source rig deletion: distinct rest positions within 0.02 model heights of the rest floor and with at least 70% source weight on that foot or its descendants. Rest-position matching retains the same surface points after normalization and GLB reordering, averages coincident seam vertices and fails on missing or ambiguous positions. The fitter never receives these labels. Each integer frame observes the evaluated skin's patch centroid and minimum Z, relative to a **fixed rest-mesh floor**, not a moving floor fitted to each pose. The three fixtures contain 6/6, 57/57 and 40/40 unique left/right probes, respectively. Reimport must preserve both aggregates within 0.0001 heights at every observed instant, including flight and non-locomotion clips: 11,022 paired sole observations per mode. This does not certify every vertex or the surface between frames.

Contact windows are inferred **only from the source**, using minimum Z in [-0.015, 0.01] heights, centroid vertical speed at most 0.15 heights/second and contiguous duration of at least 0.08 seconds. They are near-ground proxies, not authored contact labels. Horizontal drift removes the source window's least-squares treadmill velocity from both trajectories. Fitting a new velocity to the target would conceal added sliding and is forbidden; source curvature and rolling-foot effects remain visible. The seven explicitly labelled locomotion clips are Human `Run`/`Walk` and UAL1 `Crouch_Fwd_Loop`, `Jog_Fwd_Loop`, `Sprint_Loop`, `Walk_Formal_Loop`, `Walk_Loop`. Human `Run` and UAL1 `Sprint_Loop` have **no qualifying windows**, and UAL1 `Jog_Fwd_Loop` has left-foot coverage only. They cannot be reported as bilateral contact successes. Four clips have bilateral coverage. Exact source window counts and per-clip worst penetration/hover/drift regression ceilings live in `scripts/glb_v2_contact_metrics.py`; an unmeasured metric is null, never a passing zero. These ceilings deliberately expose existing deficiencies, not acceptable production foot-contact targets.

`Preserve Pelvis Height` transfers world-Z pelvis displacement normalized by source/target rest-mesh heights. Root remains in place, horizontal translation is still discarded and no IK is applied. Independent observations gate height transfer within 0.00001 heights at integer samples and 0.003 at half samples; the latter bounds the existing integer-frame LINEAR bake of a source curve (Human `Jump` currently differs by 0.002729 heights). Exported height must independently match the baked target within 0.0001 heights at integer and half samples, allowing the exporter's numerical/curve optimization tolerance; source-to-reimport bounds are consequently 0.0001/0.0031. All prior rotation and export gates remain unchanged. The option is exposed in the Motion card and runtime metadata, defaults to false and is included in partial-bake, invalid-configuration and missing-height rollback checks.

This removes an observed loss of crouch height, but **does not solve contacts**. In UAL1 `Crouch_Fwd_Loop`, worst target hover in source windows falls from 0.233666 to 0.001616 heights, while penetration rises from zero to 0.042121. Human `Walk` hover falls from 0.035266 to 0.000340, but penetration rises from 0.011588 to 0.032158. Horizontal drift is unchanged by the vertical-only correction; UAL1 crouch still has about 0.316 heights of source-velocity-detrended drift (source itself about 0.304). Both modes are independently bounded in CI. Resolving penetration/sliding requires a separate contact-aware pose solve, not weakening rotation-transfer fidelity or claiming these proxies certify physics.

The separate `benchmark_motion_v2.py` gates all **51 authored clips** from RiggedFigure (1), QuaterniusHuman (7) and UAL1 (43) on freshly fitted V2 targets. Each target starts with a zero-skin GLB through INPUT/GEOMETRY/RIG; source rigs/actions are deleted before fitting. The external animation is loaded only by MOTION. Scoring retains independent source observations, not a rig passed to the fitter. At **60 Hz**, each clip has up to nine matching integer-frame samples and eight half-frame samples across all 17 roles. Quaternion sign and magnitude do not affect the angular error. Missing/duplicate clips, roles, sample instants or changed bake timing fail; the worst role/sample is reported instead of a pooled mean.

Generated and reimported rigs must preserve world-rest bone rotation deltas within **0.05° at integer frames and 3° at half frames**, and root translation from rest within **0.00001 model heights**. The baked target and its reimport must additionally agree within 0.05° at both integer and half frames. Every moving clip must vary by at least 0.1°; the four explicitly labelled UAL1 fixed poses must stay within 0.05° temporal variation. EXPORT also runs its unchanged fail-before-publish checks for skin, sampled deformed geometry, hierarchy and duration. GLB float32 times can land just below an integer on reimport: fidelity keeps original sample spacing after independently checking imported duration, never a separately rounded clip end. The canonical ACTIONS route keeps its original instants; the source-preservation NLA route additionally aligns the exported strip origin with the source Action origin (for example 1..31 versus 0..30).

The Motion bake updates parent matrices before solving child rotations, handles both legacy and layered Action curves with LINEAR interpolation, and resets uncovered source channels between clips. An injected failure during the second of seven clips must restore the user's Action slot, NLA flag, pose modes/bases and fractional timeline, with no leaked imported/baked objects or actions. Sampling frequency is the scene FPS; the benchmark's 60 Hz profile does **not** change the user's default FPS. At 24 Hz, rapid motions can have larger between-frame approximation errors; `--fps 24 --diagnostic-only` records those without claiming the 60 Hz gate passes. These checks certify sampled rotation transfer, not anatomical range, bone translations/scales, animated object transforms, foot contacts/sliding, collisions, volume preservation or every instant of a continuous animation. The full 2D reconstruction tests keep their existing independent geometry/rig gates and RiggedFigure Motion smoke.

The character end-to-end case closes the gap between those separate benchmarks: it exports a structurally verified unrigged rest mesh, renders ten views, reconstructs the mesh from pixels, generates a fresh canonical rig, retargets the real source action through the Motion stage, publishes it through GLB Export V1, and verifies the skin plus animation after reimport. Its shared geometry gates are IoU 0.65, surface F-score 0.85 and maximum normalized extent error 0.25. The V1 joint gates remain 0.10 mean / 0.16 worst; the V2 A/B gates are 0.08 / 0.14. The intermediate GLB must contain exactly zero armatures, animations and vertex groups.

The direct GLB-first gate is independent from image reconstruction. AUTO preserves RiggedFigure, Fox and RobotExpressive (1, 3 and 14 clips), including the robot's morph animation. Canonicalization remains explicit for supported humanoids; Fox is rejected by Canonical Biped. RiggedSimple falls back to geometry-only with explicit rig/animation-loss warnings; ToyCar is static. Every AUTO case enables fail-before-publish export-reimport validation and publishes separate completeness and export-fidelity results. The latter checks rest geometry, five matching samples per clip, normalized skin weights, hierarchy, durations, morph count and sampled PBR materials/textures. No reimport evidence means no fidelity score. Rig/Motion do not penalize a deliberately static route, and completeness never hides a degraded route's losses. UI timeline frames are restored; source GLBs cannot be overwritten even with the overwrite option enabled.

AUTO also preserves QuaterniusHuman and UAL1_Standard without losing their clips. Both direct preservation and AUTO are exercised by V2 CI, and AUTO runs against the built extension package too. Their profile labels certify this sampled preservation route, not canonical retargeting or imports into Adobe/Epic products. Pure tests bind every E2E profile to actual skin-joint names from its checked-in fixture.

These surface and joint metrics measure real 3D output, but do not certify hidden interiors or watertight volume. The separate Motion rotation gate is not anatomical or contact-quality certification.

### Opt-in contact-aware IK

`Contact IK` additionally requires `Preserve Pelvis Height`; both remain off by default. MOTION infers source windows only after fitting the unrigged target, and selects its own target soles from generated leg-chain weights (at least 70%, bottom 0.02 rest heights). It never receives source labels from the benchmark. An analytic two-link solve preserves bone lengths and the FK knee bend plane, counter-rotates the foot to retain its world orientation, and iterates against the evaluated sole centroid/minimum Z up to eight times. The desired XY path is the **source relative displacement anchored to the uncorrected target FK sole at window start**, not an invented stationary world foot. The floor goal is `max(source minimum Z, 0.002)` heights: an explicit small skin clearance limits between-key geometric sag without changing the source detector or relaxing test thresholds. Corrections fade over 0.08 seconds, crossfading overlapping halos without joining separate windows. No inferred window/halo means no leg correction. No live constraints, physics, collision guarantee, stretched limbs, pelvis change or root motion are introduced.

`benchmark_contact_ik_v2.py` gates this mode separately at 60 Hz; the original rotation-only and height-preserving gates remain unchanged. All 51 clips must retain their names/timing, upper-body/foot rotations (0.05° integer, 3° half-frame), inactive thigh/shin rotations (0.05°), fixed root and transferred pelvis height. The five locomotion clips with measurable source windows must keep worst integer penetration below 0.00002 heights, half-frame penetration below 0.001, hover below 0.012 and added source-relative XY path error below 0.005. Source curvature/sliding is retained and is **not** a quality pass for absolute world locking. RiggedFigure's gesture, Human `Run` and UAL1 `Sprint_Loop` have no qualifying locomotion contacts; those contact scores stay null. Jog still has single-foot coverage only. Independent source-labelled patches observe every integer and half frame across every clip (21,942 sole observations), and exported aggregates must match the baked target within 0.0001 heights; all 17 export rotations must match within 0.05° at the sparse integer/half-frame probes. The existing fail-before-publish export validation also remains enabled.

On Blender 5.2.1, worst sampled integer and half-frame penetration is zero in the five measured locomotion clips, before and after reimport. Human `Walk`'s extra source-relative XY error falls from 0.026076 to 0.00000834 heights; UAL1 crouch from 0.041260 to 0.003699. This does not remove the source's own drift: crouch still has about 0.305 heights of source-velocity-detrended drift. Some non-locomotion poses/transitions cannot reach their goals: the current Human/UAL1 outputs explicitly report 14/32 limited solve samples and worst residuals about 0.0194/0.0188 heights. Every corrected frame reports its window blend, reach error, final skin residual and convergence status, rather than claiming all clips have certified contacts. Unsupported target transforms, constraints/drivers/inheritance, missing sole patches or changing topology fail cleanly; a real mid-solve injected failure verifies restoration of the user's Action slot, NLA, pose and fractional timeline without leaked data. These are sampled flat-floor controls, not certification of all continuous poses, lower frame rates, arbitrary external rigs or ragdoll/physics behavior.

## Visual quality controls

Organic retains continuous silhouette fitting and the balanced Taubin pass, then
adds six bounded Laplacian micro-finish passes of strength 0.1. The finish is
reported separately as `micro_finish`; the final float32 face/0.75-voxel movement
guards and per-closed-component 2% volume guard remain authoritative. Faithful
and Organic without contour views are unchanged. This softens residual voxel
bands; it does not infer anatomy, repair non-manifold junctions or create fingers.

The humanoid 128 CI cases now also require triangle-distance F-score >= 0.88 at
1% of the independently normalized longest extent. The existing point-sample
F-score at 5%, silhouettes, rig, skin and all animation roundtrips remain gated.
Reports include exact-triangle BVH distances at 0.5%, 1% and 2%, signed geometric
normal comparisons and exact-position-welded topology incidents. These are
scoring-only source comparisons, never reconstruction inputs. A connected mesh
is not necessarily manifold; intersection freedom is not certified.

Projected color now filters coverage-associated linear RGB, returning straight
RGB and retaining filtered alpha as confidence for the opaque material. Transparent
black or colored mattes cannot darken the silhouette border. Blender RNA storage
is distinguished from file alpha labels: loaded color PNG16/EXR float buffers are
associated linear data, while color PNG8 byte buffers need sRGB decoding before
filtering. Raw `rgba`/`sample_bilinear` remain unchanged. Unsupported encodings,
packed channels and invalid covered colors fail at MATERIAL before UV/material
mutation. Tests use actual PNG8, PNG16 and EXR inputs and shader/GLB roundtrips,
not only manually constructed buffers. This certifies transport/filtering, not
complete spatial texture recovery or arbitrary PBR materials.

## Licensing and attribution

Each model has its own license; the repository's code license does not replace it. The original license notices are linked below. Keep these credits when redistributing the V2 examples:

| Model | License | Credit and original notice |
| --- | --- | --- |
| Avocado | CC0-1.0 | [Microsoft](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/c6a6bd13ab2b3c685c7903d03561b8a9392f38b8/Models/Avocado/README.md) |
| BarramundiFish | CC0-1.0 | [Microsoft](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/c6a6bd13ab2b3c685c7903d03561b8a9392f38b8/Models/BarramundiFish/README.md) |
| BoomBox | CC0-1.0 | [Microsoft](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/c6a6bd13ab2b3c685c7903d03561b8a9392f38b8/Models/BoomBox/README.md) |
| ToyCar | CC0-1.0 | [Guido Odendahl and Eric Chadwick](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/c6a6bd13ab2b3c685c7903d03561b8a9392f38b8/Models/ToyCar/README.md) |
| RiggedSimple | CC-BY-4.0 | [Cesium](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/c6a6bd13ab2b3c685c7903d03561b8a9392f38b8/Models/RiggedSimple/README.md) |
| RiggedFigure | CC-BY-4.0 | [Cesium](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/c6a6bd13ab2b3c685c7903d03561b8a9392f38b8/Models/RiggedFigure/README.md) |
| Fox | CC0-1.0 (model), CC-BY-4.0 (rig, animation, conversion) | [PixelMannen, tomkranis, AsoboStudio and scurest](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/c6a6bd13ab2b3c685c7903d03561b8a9392f38b8/Models/Fox/README.md) |
| RobotExpressive | CC0-1.0 | [Tomás Laulhé and Don McCurdy](https://github.com/mrdoob/three.js/blob/b924f0cad4058dc4dde71445c796980c3cd5b5ed/examples/models/gltf/RobotExpressive/README.md) |
| QuaterniusHuman | CC0-1.0 | Quaternius (model, rig, animations); Jatin Rana (glTF conversion). [Upstream model notice](https://github.com/rana-jatin/avatar-stage/blob/142459752be51221af80c0c2df418bfbb66f1e5e/demo/public/models/MODEL_LICENSE.md) |
| UAL1_Standard | CC0-1.0 | [Quaternius Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html); bytes pinned from the [public mirror](https://github.com/NafisRayan/Animate-Rigged-Humanoid-No-Blender/tree/5821923af517ac5fdc82505faa92a0d575fc1b1a/Universal%20Animation%20Library%5BStandard%5D) |

## Reproduce the benchmark

With Blender and the native library available:

Append `--check-pose-quality --check-hinge-quality --check-combined-quality` to each V2 rig command below to enforce the fixture-specific 16+24+36 pose budgets and sampled deformation fidelity as CI does. Rig-only tests do not require the native reconstruction library.

```sh
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_glb_v2.py -- --asset avocado --output output/v2-benchmark
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_rig_v2.py -- --output output/v2-rig
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_rig_v2.py -- --implementation canonical-biped-v2 --require-observed-leg-cues --check-leg-deformation --max-mean-leg-joint-error 0.005 --max-leg-joint-error 0.01 --max-leg-unrelated-weight 0.02 --output output/v2-rig-canonical-v2
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_rig_v2.py -- --implementation canonical-biped-v2 --asset quaternius_human --max-mean-joint-error 0.035 --max-joint-error 0.07 --max-arm-unrelated-weight 0.015 --require-observed-leg-cues --check-leg-deformation --max-mean-leg-joint-error 0.018 --max-leg-joint-error 0.03 --max-leg-unrelated-weight 0.025 --output output/v2-rig-human
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_rig_v2.py -- --implementation canonical-biped-v2 --asset quaternius_ual1 --max-mean-joint-error 0.04 --max-joint-error 0.09 --max-arm-unrelated-weight 0.02 --require-observed-leg-cues --check-leg-deformation --max-mean-leg-joint-error 0.025 --max-leg-joint-error 0.04 --max-leg-unrelated-weight 0.10 --output output/v2-rig-ual1
blender --background --factory-startup --python-exit-code 1 --python tests/blender_glb_export_smoke.py -- --package-root . --output output/v2-export
blender --background --factory-startup --python-exit-code 1 --python tests/blender_motion_smoke.py -- --output output/v2-motion
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_motion_v2.py -- --asset rigged_figure --fps 60 --output output/v2-motion-figure
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_motion_v2.py -- --asset quaternius_human --fps 60 --output output/v2-motion-human
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_motion_v2.py -- --asset quaternius_ual1 --fps 60 --output output/v2-motion-ual1
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_motion_v2.py -- --asset quaternius_ual1 --fps 60 --preserve-pelvis-height --output output/v2-motion-ual1-pelvis
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_contact_ik_v2.py -- --asset quaternius_human --output output/v2-contact-ik-human
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_contact_ik_v2.py -- --asset quaternius_ual1 --output output/v2-contact-ik-ual1
blender --background --factory-startup --python-exit-code 1 --python tests/blender_glb_first_pipeline_smoke.py -- --package-root . --input example/v2/assets/RiggedFigure.glb --static-input example/v2/assets/ToyCar.glb --unsupported-input example/v2/assets/RiggedSimple.glb --output output/v2-glb-first
blender --background --factory-startup --python-exit-code 1 --python tests/blender_glb_first_pipeline_smoke.py -- --package-root . --input example/v2/assets/RobotExpressive.glb --expected-profile threejs-robot-expressive-v1 --expected-animations 14 --output output/v2-glb-first-robot
blender --background --factory-startup --python-exit-code 1 --python tests/blender_glb_first_pipeline_smoke.py -- --package-root . --input example/v2/assets/Fox.glb --expected-profile khronos-fox-v1 --expected-animations 3 --output output/v2-glb-first-fox
blender --background --factory-startup --python-exit-code 1 --python tests/blender_glb_auto_route_smoke.py -- --package-root . --input example/v2/assets/QuaterniusHuman.glb --expected-route preserve-source --expected-profile mixamo-humanoid-v1 --expected-animations 7 --output output/v2-auto-mixamo
blender --background --factory-startup --python-exit-code 1 --python tests/blender_glb_auto_route_smoke.py -- --package-root . --input example/v2/assets/UAL1_Standard.glb --expected-route preserve-source --expected-profile unreal-mannequin-v1 --expected-animations 43 --static-clip A_TPose --static-clip Pistol_Aim_Down --static-clip Pistol_Aim_Neutral --static-clip Pistol_Aim_Up --output output/v2-auto-unreal
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_character_v2.py -- --asset rigged_figure --rig-implementation canonical-biped-v1 --surface-refinement none --resolution 48 --output output/v2-character
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_character_v2.py -- --asset rigged_figure --surface-refinement none --resolution 48 --output output/v2-character-canonical-v2
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_character_v2.py -- --asset quaternius_human --resolution 128 --surface-refinement organic --require-connected --preview --min-iou 0.88 --min-view-iou 0.80 --min-surface-fscore 0.97 --max-extent-error 0.08 --max-mean-joint-error 0.04 --max-joint-error 0.09 --output output/v2-character-human
blender --background --factory-startup --python-exit-code 1 --python scripts/benchmark_character_v2.py -- --asset quaternius_ual1 --resolution 128 --surface-refinement organic --require-connected --preview --min-iou 0.88 --min-view-iou 0.80 --min-surface-fscore 0.97 --max-extent-error 0.08 --max-mean-joint-error 0.04 --max-joint-error 0.09 --output output/v2-character-ual1
```

The geometry output contains source and reconstructed sheets, the generated GLB, and `report.json` with both silhouette and 3D surface measurements. Export, Rig, Motion and character outputs contain their own reports plus GLB artifacts. GLB Export V1 records container structure, byte size and SHA-256; the character artifact includes the retargeted source action verified after reimport. CI thresholds are regression gates, not a claim that silhouettes fully recover an object's 3D shape, that every external renderer reproduces Blender exactly, or that this rig and retarget profile are production-ready for every character.
# Modular character export

The opt-in V1 region/socket contract and reproducible native V2 fixture are described
in [the contract documentation](../../docs/modular-character-v1.md). The packed
editable source and hash-linked GLB/manifest live in `modular/UAL1/`. Upstream Blender
fidelity and downstream Godot/Stytch acceptance are separate gates.

The [actual Stytch workshop doll](modular/StytchDoll/README.md) is a separate
owner-authorized native-source bundle: five explicit regions, eight native-local
sockets, 18 unchanged joints, 14,252 triangles and **zero clips**. It exercises
face editing, portable packed images, static catalogue initialization and No Rebuild
without replacing geometry or weights. Its original two-view appearance remains
unqualified (56.02% neutral fallback); do not substitute the UAL1 preview/animation
evidence for this doll. Dedicated CI artifacts show its actual GLB and pose probes.

A distinct [authored skin candidate](modular/StytchDollAuthoredSkin/README.md)
intentionally corrects axial/attachment weights without changing geometry,
textures, rest joints, regions or sockets. All nineteen exact Stytch poses improve
the frozen torso metrics and preserve native/raw/reimport fidelity. This does not
replace the original: shoulder/neck folds and Stytch visual acceptance remain
unqualified. Its source, GLB, matrix provenance and own Blender renders are pinned.

The subsequent [shoulder-origin candidate](modular/StytchDollShoulderAligned/README.md)
explicitly translates the two upper-arm rest origins onto observed closed
attachment rings, retaining surface, weights, axes, native names and authored
contract. Nineteen clearly labelled rest-relative **derived** poses gate bilateral
shoulder improvements and strict fidelity; they are not captures of that new rig.
Its editable source, portable authoring bytes, GLB and own paired renders are
pinned separately. Stytch selected-artifact replay and visual acceptance are
still required, with no replacement of prior candidates or expansion of scope.
The subsequent [actual consumer capture review](poses/StytchDollShoulderAligned/README.md)
now supplies nineteen fresh selected-asset probes, strict source/raw/reimport
evidence and clean front/back own renders. These are separate from the earlier
derived poses; technical replay passes without claiming artistic acceptance.

A separately selectable [distal-chain candidate](modular/StytchDollDistalChains/README.md)
then removes small foreign influences from 597 distant limb vertices, preserving
body/interfaces, rest joints, surface and atlas. Eight isolated root rotations
eliminate up to 15.50 mm of unintended leg drift; 32 articulation controls bound
the remaining tradeoff, and all nineteen unchanged captured matrices retain
source/raw/reimport fidelity. It is not a new consumer capture or a full fold fix;
its source, GLB and sixteen own comparison renders are pinned separately.

The [captured articulation inventory](poses/StytchDollShoulderAligned/ARTICULATION.md)
then records which joints actually rotate while present. Both elbows remain
unexercised in the nineteen captured poses; inherited shoulder movement and
hidden-leg rotations do not earn joint credit. CI and future replay summaries
publish this gap separately from successful transport and artistic acceptance.

The subsequent [actual distal-skin replay](poses/StytchDollDistalChains/README.md)
now binds nineteen production captures and four visible 45/90-degree elbow probes
to the exact selected distal-chain GLB. Strict transport and frozen source-edge
measurements accompany own Blender views. Separate Hop/Walk/held inventories
retain the remaining action-family gaps; visual acceptance is still unqualified.

Its geometry uses the unchanged neutral silhouettes; a separate calibrated
source-color/emission path feeds UV Bake V2 (512², 2 samples/axis). The packed
source retains those color images and truthful stage selections. Re-export with
**Export Authored Source (No Rebuild)**; regenerate/rebake through the documented
CLI, not the ordinary Generate button. Appearance evidence includes actual
fallback counts and a non-primary color GLB/shader roundtrip with sRGB storage;
it is not a general texture-quality certification. V2 previews show six states of
the final reimported GLB with SHA/run/attempt, separating modular 64 evidence from
geometry 128 and the folded legacy output. Automatic write-enabled publishing
uses only trusted main-branch code after integration; the initial PR exposes
summary and attempt-suffixed benchmark/preview artifacts.

- [Whole-limb Stytch replacements](modules/StytchBodyV1/README.md): four articulated arms/legs with actual install/remove visibility; distinct from utility accessories.

- [Atelier Bourgeon V3](modules/StytchBodyV3/README.md): stylized whole limbs produced by the native MeshVenn surface API on the latest 47BC dummy; includes explicit input profiles and visible-attachment gates.
