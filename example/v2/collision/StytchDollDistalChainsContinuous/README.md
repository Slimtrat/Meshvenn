# Denser pose fitting — bounded producer candidate

Source remains GLB `58bb85ca53f4bc437b7eb62777ea2d25aeb84aee7b46c4a53f837a507f89849b`.
New sidecar (profile version 2): `b5199e7312ba84724a65988bf65f9089efc0c45cf71079e6a122796fd355ff37`.
The [28316d7b predecessor](../StytchDollDistalChainsPoseFit/) and
[original d01bd4b3 profile](../StytchDollDistalChains/) remain unchanged.

- 17 native bodies, one proxy each; non-contact neck unchanged, root excluded.
- At most 224 convex points, under the existing 256-point limit.
- Original face cohorts, source mesh, rig, weights, images and budgets unchanged.
- Rest fitting passes the original 1 mm coverage /40 mm excess limits;
  maximum rest excess is 39.985 mm.
- Fitting uses 222 discrete native probes: isolated six-degree samples and
  multi-joint arm/leg chains, without consumer captures or gameplay poses.
- On **69 fresh probes**, 5 mm vertex coverage improves from **44/69 to 53/69**.
  Twenty fresh probes improve by more than 2 micrometres, with no observed
  per-probe regression. These probes never enter geometric fitting feedback.
  A portability-only rounding fix followed the initial evaluation, without
  tuning fit parameters against its results. This is no population-wide success estimate.
- Fresh-set maximum gap stays about **16.83 mm**. The aggregate maximum across
  all 330 comparison rows decreases only from **17.288 to 17.234 mm**.
  **Overall 5 mm acceptance remains false.**
- Body volume grows by up to **1.040 times relative to 28316d7b**, which already
  grew by up to 1.505 times relative to d01. The new maximum relative to d01 is
  **1.545 times**. No inertia/contact acceptance follows.

The original 61 probes are now exposed development data. Sixteen of the 39
additional development probes overlap the denser training grid; 330 rows are
314 distinct poses, not 330 independent unseen samples. Fresh probes do not
overlap the training set and never enter fitting feedback. Future tuning against
these results must mark the 69 probes as exposed too.

[Rest/transport qualification](qualification.json),
[independent comparison and replayed source-bound witnesses](dense-comparison.json),
[frozen probe definitions](frozen-probe-sets.json), [training inputs](training-probes.json),
[authoring](pose-authoring.json), [generation receipt](delivery.json),
[method and reproduction](../../../../docs/collision-continuous-fit.md).

Only sampled source vertices are measured; triangle interiors, terrain contact,
Jolt, gameplay, defaults, catalogue, rights and 723A admission remain outside this
delivery. #100 remains open. No consumer campaign has been requested or claimed.
