# Owned shoulder and elbow skin authoring

Continuation of [#103](https://github.com/Slimtrat/Meshvenn/issues/103), after the
ECF4 volume direction in #109. Rest shape alone hid a concrete problem: on the
180 reference Walk poses, most new normal/facing disagreements were in the
shoulder attachment, not the elbow. The left/right shoulder surface-area p01
could fall to 0.048/0.071 of rest; worst per-pose normal/geometric-angle p95 was
68.1/48.3 degrees. These are local surface and shading observations, not a
certificate of inversion or an enclosed-volume measurement.

## Explicit extension operation

`meshvenn_humanoid.joint_weights.refine_arm_weights` is a standard-library,
opt-in authoring operation. It is not enabled in the engine or the unchanged
humanoid weight supervisor. It consumes explicit whole-face ownership and a
nearly straight native three-joint rest chain. It returns new rows, never edits
its inputs, and rejects missing anatomy, invalid skin rows or ambiguous support.

Inverse-edge-length graph diffusion smooths the shoulder's abrupt parent/arm
transition with fixed shared-boundary rows. Distal forearm/hand influences at
the shoulder remain exact: unrestricted diffusion initially looked smoother but
incorrectly carried elbow movement proximally. Only the free parent support is
normalized within the existing four-influence bound. A smooth longitudinal
upper-arm/forearm split spreads elbow flexion over an explicitly bounded span.

Geometry, topology, rest normals, UVs, colors, material pixels, PBR semantics,
native rests/hierarchy, shared seams, non-arm rows and distal hands remain fixed.
Only exclusive pre-wrist arm weights are eligible. No new bone, pose, shader,
corrective shape, renderer-normal repair or collision proxy is introduced.

## Bounded regeneration and rejection

`scripts/author_cloth_joint_weights.py` pins the ECF4 source and GLB SHA256.
Policy and its digest are saved before the first attempt. Each attempt starts
from the immutable parent, retaining the journal after measurement. The final
recipe tries elbow half-width fractions .68/.70/.71/.72 of the shorter native
segment, shoulder span .30 of the upper arm, and 64 diffusion iterations.

Native rigid-link, protected-point, radius, area and orientation limits are
unchanged. Independently owned face cohorts split each arm into shoulder,
upper arm, elbow, forearm and hand; they never infer anatomy from the edited
weights. On 72 public development poses, the shoulder area p01 must be at least
.30 and its worst normal-angle p95 at most .75 of the parent. Elbow area p01
must be at least .20 and improve by 25%; its normal angle cannot increase by
more than .1 degree. New facing observations cannot increase. Unknown, failed
or partially passing attempts cannot be selected. Passing attempts are ranked
by the worse elbow area p01, with deterministic tie breaking.

Earlier exploratory .60/.64/.68/.72 attempts selected nothing. Refining the
development recipe did not weaken a measurement limit. The final .71 candidate
passes; .68/.70 fail the left elbow improvement gate, and .72 is rejected by
native distal rigidity despite a smoother surface. The journal retains these
rejections. Development poses are exposed data, not held-out evidence.

Only after ranking, 60 separate public poses combine shoulder 5/30/55/70 degrees,
elbow 15/35/55/75/90 degrees and shoulder swing -20/0/20 degrees. They are not
used to rank candidates. Failure retains the candidate but selects nothing.
They are now exposed qualification data, not a future unseen holdout.

## Qualification and review

`qualify_cloth_joint_weights.py` independently compares protected source fields,
shared/distal rows and shoulder child influences without replaying the recipe.
It also verifies delivered GLB/source skin correspondence, fixed raw attributes,
the actual imported native profile, both finite cohorts, embedded materials and
packed-source No Rebuild. The result retains 17,512 triangles, five modular
regions, eight sockets and eighteen native joints, with normalization unchanged.

`qualify_cloth_arm_walk.py` checks source/raw agreement on all 180 exact
final-modifier reference poses. `diagnose_cloth_joint_walk.py` independently
rehashes those snapshots and checks native rest/local/global conventions before
writing spatial numeric observations. It uses `Bones`, never post-restoration
getters. These remain 2DF reference transforms applied to a producer candidate;
there is no new Stytch capture or transferred admission. Private images,
matrices, dense buffers and absolute capture paths are not published.

On that Walk, shoulder area p01 improves to .450/.491, worst normal-angle p95
to 19.3/22.1 degrees, and new facing-observation totals fall 922→46 /543→0.
Some findings remain. On the separate public probes, elbow area p01 improves
.217→.273 /.161→.279. Radius retention stays about .711: this is not a claim
that ordinary LBS preserves full volume at 90 degrees. Native rigidity errors
increase within the unchanged limits and remain visible in the receipts.

The paired fabric/clay clips use identical public native poses, cameras and
lights, with directly skinned rest normals. Blender UV-derived tangents are not
claimed to reproduce the Godot shader exactly. The unchanged rest shape can
make static comparisons uninformative; review the animated shoulders and elbows.

Run with Blender 5.2.1 using `--background --factory-startup --disable-autoexec
--python-exit-code 1`:

```text
blender [flags] --python scripts/author_cloth_joint_weights.py -- --output NEW_BUNDLE
blender [flags] --python scripts/qualify_cloth_joint_weights.py --
  --fixture NEW_BUNDLE --output NEW_QUALIFICATION
blender [flags] --python scripts/render_cloth_motion.py --
  --reference example/v2/modular/StytchDummyClothLoft/character.glb
  --candidate NEW_BUNDLE/character.glb --framing upper-body
  --ffmpeg PATH_TO_FFMPEG --output NEW_REVIEW
```

Read-only CI runs the pure API regressions, rigid/collapse/false-binding negative
controls, qualification of the shipped bundle, actual bounded regeneration and
qualification of the regenerated output, plus a matched public motion clip.

#103 remains open. This producer candidate does not change Stytch's catalogue,
default, resource/rights gates, physical envelope or #100 proxies. Final visual,
consumer, packaged/mobile and physical acceptance remain separate.
