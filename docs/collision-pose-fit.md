# Pose-informed collision fitting and feasibility

Refs [#100](https://github.com/Slimtrat/Meshvenn/issues/100).
The original d01bd4b3 profile remains immutable. The new sidecar preserves GLB
58BB, Blender source, native rests, weights, images, frozen face cohorts and all
original producer budgets. The wire [contract remains v1](bone-local-collision-v1.md).

This document records the first pose-fit experiment. The separate
[denser-probe follow-up](collision-continuous-fit.md) keeps this profile immutable
and explicitly treats its 61 evaluation probes as exposed development data.

## Necessary geometric bound

A convex proxy whose rest vertices lie within distance `r` of its frozen convex
source cohort `H` lies entirely inside the convex envelope `H + r * ball`.
For a posed skin point `p`, let `A, t` map posed rig coordinates back to that
bone's frozen rest frame. Any supporting normal `n` gives this conservative bound:

```text
body_bound = max(0, (dot(n, A*p+t) - support(H,n) - r*length(n)) / length(transpose(A)*n))
union_bound = min(body_bound for ALL sixteen contact-capable surface bodies)
```

The standard-library `union_separation_bound` API normalizes directions, converts
native units once and deducts a fixed 2 micrometre numerical allowance. The
inverse-transpose term handles actual affine export errors without assuming an
exact rotation. The non-contact neck and excluded root provide no fake support.
This source-proxy union excludes a separately owned consumer root collider or
an animated skin sweep; it does not constrain those consumer mechanisms.
A zero lower bound does **not** certify coverage.

The source verifier replays actual GLB LBS for the named vertex and probe, checks
source/cohort/budget identities, then recomputes native frames, support values
and every body bound. Recorded points, matrices and distances are not trusted as
authority. Fourteen forged-witness cases reject, including omitted bodies, wrong
poses, NaN frames, substituted vertices and overclaimed bounds.

On the original 22 probes, both 90-degree shoulder probes are infeasible for the
5 mm objective under the fixed 40 mm rest budget. The right-shoulder witness
certifies at least **16.733 mm** gap for any allowed convex-proxy union, even with
an unlimited vertex budget. This is specific to these cohorts, source and public
synthetic native probes. It is not a statement about every humanoid, admissible
gameplay pose or alternative authoring contract. Changing those assumptions
invalidates the certificate. The tool reports the conflict instead of treating
repeated fitting or a higher tolerance as a successful regeneration.

## Bounded improvement

`scripts/author_collision_pose_fit.py` starts from every original proxy vertex,
so new rigid volumes must contain the old ones. It samples only the existing
22 public native training probes. Within each frozen anatomical region, it maps
uncovered posed points to the closest declared rest cohort in that same region.
Weights replay the unchanged skin; no influence threshold defines ownership.

Feedback points are projected within 37 mm of their original cohort. Qhull builds
supporting planes, then tangent planes clip excess against the original 40 mm
envelope with a conservative margin. Inactive planes are retired without changing
the solid. Active planes stay bounded to 130, convex points to 256, clipping to
128 iterations. Exhausted candidates reject with a retained report. Cohorts are
not expanded or relabelled to make a bigger shape appear faithful.

New sidecar:
`28316d7bf53c007ee00e53995b9b26035d809d6029560e46e1b181dda234a8f0`.
It has 17 bodies, unchanged helper geometry and at most 218 convex points.
Maximum rest excess is 39.984 mm, below the unchanged 40 mm gate. Maximum body
volume grows by 1.505 times. Masses remain consumer-owned; inertia/contact effects
need independent consumer testing.

## Independent evaluation

The original source/native/GLB qualifier runs without changed limits. The new
`qualify_collision_pose_fit.py` also checks reference-hull containment and
61 same-input probes for both profiles: 22 training and **39 held-out probes**,
with intermediate angles and new multi-joint combinations. Held-out probes never
enter authoring feedback. Replays check Blender/raw GLB transport and source authority.

Maximum observed source-vertex gap decreases from **56.581 to 17.288 mm**, with
no coverage regressions. Twenty of 22 training probes and 29 of 39 held-out probes
meet the 5 mm vertex target: **49/61**, not full success. Seven of the twelve
remaining failures have certified lower bounds above 5 mm. No positive feasibility
claim is made for the other five.

On the right-shoulder 90-degree probe, the observed gap is 17.235 mm versus the
16.733 mm lower bound. This is near that necessary bound for this probe, not a
proof of global fitter optimality.

These are source-vertex samples, not a continuous bound over triangle interiors,
terrain contact, Jolt, inertia, passive-leg or gameplay acceptance. Reports retain
`five_mm_vertex_coverage_passed=false` and consumer admission false. Regeneration
of the all-probe 5 mm objective reports `stop-constraint-conflict`; partial gains
must not hide the failed target. No default, rights or 723A receipt is transferred.

## Reproduce

Use the [same pinned Blender/SciPy tools](bone-local-collision-v1.md#reproduce)
and fresh output directories:

```text
blender [hardened background flags] --python scripts/audit_collision_feasibility.py --
  --output NEW_PROOF --geometry-deps TOOL_DEPS
blender [same flags] --python scripts/audit_collision_feasibility.py --
  --verify NEW_PROOF/feasibility.json --output VERIFIED --geometry-deps TOOL_DEPS
blender [same flags] --python scripts/author_collision_pose_fit.py --
  --output NEW_BUNDLE --geometry-deps TOOL_DEPS
blender [same flags] --python scripts/qualify_collision_proxies.py --
  --bundle NEW_BUNDLE --output REST_CHECK --geometry-deps TOOL_DEPS
blender [same flags] --python scripts/qualify_collision_pose_fit.py --
  --candidate NEW_BUNDLE --output DENSE_CHECK --geometry-deps TOOL_DEPS
```

CI verifies the published proof, rejects forgeries, qualifies actual published
geometry, regenerates twice and checks byte determinism, then rechecks the generated
profile against the original source gates. No engine dependency or physics activation.
