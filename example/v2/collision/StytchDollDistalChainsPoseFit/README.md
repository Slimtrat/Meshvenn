# Pose-informed rigid envelopes — bounded producer candidate

Source GLB remains `58bb85ca53f4bc437b7eb62777ea2d25aeb84aee7b46c4a53f837a507f89849b`.
This separate sidecar is
`28316d7bf53c007ee00e53995b9b26035d809d6029560e46e1b181dda234a8f0`.
The original [d01bd4b3 profile](../StytchDollDistalChains/) is unchanged.

- 17 native bodies, one proxy each; non-contact neck unchanged, root excluded.
- Maximum 218 convex points, under the existing 256-point bound.
- Face cohorts byte-identical; GLB/source/rig/weights/materials unchanged.
- Rest fitting passes the original 1 mm coverage /40 mm excess budgets.
- On 61 probes, maximum observed vertex gap improves from 56.581 to 17.288 mm.
  Includes 39 probes not used for fitting; no coverage regression observed.
- **Only 49/61 meet the 5 mm vertex target.** Overall acceptance remains false.
  Source-bound witnesses prove this target cannot be reached on some current
  probes without changing frozen assumptions. The shoulder bound is at least
  16.733 mm for any allowed convex volume union.

[Rest/transport qualification](qualification.json),
[dense same-input comparison](dense-comparison.json),
[separation witnesses](feasibility.json), [authoring](pose-authoring.json),
[receipt](delivery.json), [method and reproduction](../../../../docs/collision-pose-fit.md).

Body volume grows by up to 1.505 times; inertia/contacts need consumer testing.
These are sampled skin vertices, not every triangle interior or terrain contact.
No Jolt/physics/gameplay/catalog/default/rights admission or 723A receipt is
granted. Original source publication provenance remains the authority. #100 stays open.
