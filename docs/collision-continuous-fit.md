# Denser native-probe fitting without changing the source contract

Continuation of [#100](https://github.com/Slimtrat/Meshvenn/issues/100) and the
[bounded pose-envelope method](collision-pose-fit.md). This adds a separate
immutable sidecar, not an engine dependency or a consumer-selected profile.

## Frozen inputs and evaluation

The source is still GLB 58BB / Blender C02F, with the original 16 surface cohorts,
17 native bodies, helper, rests, weights, normalization and wire v1. The reference
is profile `28316d7b`; the new profile contains every reference proxy within the
existing 2 micrometre numerical allowance. It must pass
the original 1 mm owned-rest coverage, 40 mm rest excess, 2 micrometre transport,
130 active-plane and 256 convex-point limits. Masses are not authored here.

`scripts/collision_probe_sets.py` defines versioned discrete policies independently
of Blender or geometry imports. The policy data were frozen before generating and
evaluating this candidate:

| Policy | Count | SHA256 of canonical `{id, rotations}` rows |
| --- | ---: | --- |
| `native-grid6-chain20-40-60-v1` | 222 | `d4e982b4ddea074049c34a36f6ae24daf25552417678e345e1595ff935cb72bd` |
| `native-halton-chains-and-isolated-v1` | 69 | `aa829b683d104aa0ba0ef08f59640b2d57ef24e564ada91ee01bc1e7116eef0e` |

Training includes the exact original 22 probes, isolated six-degree samples,
18 paired arm-chain probes and 54 triple leg-chain probes. Fresh evaluation uses
different isolated angles, 28 deterministic Halton chain probes and three bilateral
combinations. All lie within the original native stress envelope. This is denser
discrete sampling, **not a continuous geometric certificate**.

The old 61 probes are exposed development data for this experiment. Comparison
retains 39 development rows alongside 222 training and 69 fresh rows; 16 of those
development poses repeat training poses, giving 314 distinct poses in 330 rows.
The fresh set has no exact rotation-signature overlap with training. The fitter
imports only training policy; it never reads fresh definitions or comparison
results. These fresh probes become exposed if their results inform later tuning.

The fitter preserves parent vertices while clipping against the original source
cohort, not an expanded reference cohort. A parent already near the 40 mm limit
needs a smaller clipping margin: each clipping plane retains all constraints with
1 micrometre clearance and still stays at least 10 micrometres inside 40 mm.
An incompatible constraint rejects instead of raising the limit. The default
original-22 recipe still reproduces 28316d7b byte-for-byte.

The first unquantized Windows/Linux drafts (`9e21ddb0` /`41c3af81`) differed on
two thighs because of tiny floating-point drift and unstable raw vertex ordering.
They remain preserved at PR revision `0cb00bd` and in retained trial outputs.
Version 2 canonically rounds surface offsets/points to six decimal places in
native units, merges duplicates, normalizes signed zero and sorts rounded points.
The combined offset/point rounding bound in rest is below 0.05 micrometres for
this source, within the existing 2 micrometre containment allowance. The helper
and old recipe are untouched. Both actual platform drafts canonicalize to the
same version-2 bytes. Portability was corrected after the initial comparison;
no fit parameters or pose policy were selected from those evaluation results.

## Measured result

New sidecar: `b5199e7312ba84724a65988bf65f9089efc0c45cf71079e6a122796fd355ff37`.
Maximum 224 convex points, rest excess 39.984931 mm, source/raw transport below
0.585 micrometres. Maximum body-volume ratio to 28316d7b is 1.039617 (right shin).
Two generations produce identical sidecar bytes. Cohort bytes and helper are unchanged.
Relative to the original d01 profile, the maximum volume ratio is now 1.544787
(right shin), so the small incremental increase does not imply a small total increase.

| Split | Previous profile ≤5 mm | New profile ≤5 mm | Previous/new maximum vertex gap |
| --- | ---: | ---: | --- |
| Training, 222 | 158 | 179 | 17.235 /17.234 mm |
| Exposed development, 39 | 29 | 30 | 17.288 /15.333 mm |
| Fresh evaluation, 69 | 44 | 53 | 16.830 /16.829 mm |

There is no observed per-probe regression above the unchanged 2 micrometre numerical
allowance. Twenty fresh probes improve by more than that allowance. For example,
`fresh-bilateral-2` improves from 10.637 to 4.837 mm, and `fresh-leg.R-2` from
9.437 to 3.175 mm. The old right-forearm 75-degree probe improves from 6.904 to
3.341 mm. Left/right 60-degree thigh probes remain about 9.93/9.62 mm.

The comparison requires no per-probe regression and a measurable fresh-probe gain.
It does not require the global maximum to fall: the existing shoulder witness
already imposes a 16.733 mm necessary lower bound. Overall 5 mm coverage is still
false: 68/330 rows fail, with source-bound conflicts above 5 mm on 29 rows. Bounds
are independently replayed against actual GLB skinning and all sixteen source
cohorts. A zero lower bound makes no positive feasibility claim. The five-millimetre
objective remains unchanged; no success label follows from partial improvement.

These observations concern source vertices on synthetic native probes. They do
not certify deformed triangle interiors, terrain, inertia, Jolt, contact or consumer
admission. The root collider and animated skin sweep remain consumer-owned. No
default, catalogue, rights or 723A receipt changes. #100 stays open.

## Reproduce

Use the [pinned Blender/SciPy tools](bone-local-collision-v1.md#reproduce) and fresh
output directories. Replace `[flags]` with
`--background --factory-startup --disable-autoexec --python-exit-code 1`.

```text
python -m unittest discover -s tests -p test_collision_probe_sets.py -v
blender [flags] --python scripts/author_collision_pose_fit.py --
  --reference example/v2/collision/StytchDollDistalChainsPoseFit
  --probe-set continuous222 --output NEW_BUNDLE --geometry-deps TOOL_DEPS
blender [flags] --python scripts/qualify_collision_proxies.py --
  --bundle NEW_BUNDLE --output REST_CHECK --geometry-deps TOOL_DEPS
blender [flags] --python scripts/qualify_collision_pose_fit.py --
  --reference example/v2/collision/StytchDollDistalChainsPoseFit
  --candidate NEW_BUNDLE --probe-set continuous-v1
  --output COMPARISON --geometry-deps TOOL_DEPS
```

Read-only CI runs the old recipes and source-bound forgery controls, the frozen
probe tests on Linux/Windows, all 330 comparison rows with fresh separation-witness
verification, and two regenerations checked against the exact published sidecar.
Three portability regressions cover the actual differing offsets, point ordering,
signed zero, duplicate vertices and the combined rounding bound.
Published [evidence bundle](../example/v2/collision/StytchDollDistalChainsContinuous/).
