# Native doll collision profile — producer review candidate

This separate sidecar targets the unchanged GLB
`58bb85ca53f4bc437b7eb62777ea2d25aeb84aee7b46c4a53f837a507f89849b`
at [the original delivery](../../modular/StytchDollDistalChains/).
Source Blend SHA is `c02f6e29fc215366f891e75f4179e519aeaaa665f5b4feac6c7a41d8d237ae33`.
No source/GLB/texture is copied, changed or repointed.

The profile has sixteen source-region-owned convex shapes and one explicit
non-contact neck capsule; the native root is excluded. It retains all seventeen
native physical body names, with one shape each and at most 214 convex points.
Native joint-local units and normalization are declared, not guessed.

- [Sidecar](collision-proxies.json), [exact-byte receipt](delivery.json),
  [frozen source face ownership](face-ownership.json), [budgets](budget.json).
- [Independent geometric evidence](qualification.json).
- [Schema, fitting, axes and reproduction](../../../../docs/bone-local-collision-v1.md).

The rest-fit and pose-transport gates pass: all owned rest vertices are covered
within 0.000208 mm; outer excess against the exact source cohort hull is below
14.935 mm; source/raw GLB transport on 22 probes is below 0.481 micrometres.
Four absent-limb variants retain fourteen bodies each, with no proxy for the
removed region. The source remains unchanged.

**Bent-skin coverage is still inadequate:** complete-body union gaps reach about
56.6 mm on the shoulder probe, and individual owner gaps are larger. The 5 mm
bent-coverage target is explicitly failed. The finite rigid volumes do not fully
cover all blended skin. No strict terrain-contact, inertia, passive-leg, Jolt,
gameplay, catalog, visual or rights admission is asserted. #100 stays open.

The file is usable for explicit decoder/geometry integration and analysis;
it must not replace the selected consumer profile automatically. 723A cloth
qualification is separate and receives no receipt from this 58BB profile.
Original source publication/provenance remains the authority for derived geometry.
This adds no new blanket license or Companion distribution grant.
