# MeshVenn Collision

Independent, opt-in contracts for source-authored bone-local collision shapes.
The installed library uses only Python's standard library. MeshVenn's engine,
Godot/Jolt, Blender and the humanoid weight loop do not depend on it.

```python
from meshvenn_collision import load_verified, select_present

# source is a SourceSnapshot from a trusted source adapter, not sidecar claims.
document = load_verified("collision-proxies.json", "character.glb",
                         artifact_sha256=selected_artifact_sha256, source=source)
remaining = select_present(document, source, {"body-core", "right-arm", "left-leg", "right-leg"})
```

`load_verified` checks actual selected GLB and sidecar bytes, then exact native
rig/rest/normalization identity against the adapter. No self-referential sidecar
hash is embedded in the sidecar. The delivery receipt pins the sidecar SHA.
JSON rejects duplicate/unknown fields, nonfinite geometry, mirrored/scaled frames,
duplicate/unknown/missing bones, incorrect anatomical roles and ambiguous units.
Convex point sets must retain a positive 3D volume in both double and float32.
Sphere, full-size box and total-height Y-axis capsule representations are explicit.
Their dimensions must remain positive in native float32. Input byte limits are
2 MiB for a sidecar and 256 MiB for a selected GLB, checked before hashing.

An absent region loses all its owned proxies. Broken but attached anatomy remains
present. A non-contact helper retains a valid inertia shape; the consumer controls
its mass and disables environment contact. Compound shapes are unsupported in v1.

Source authoring and geometric fit qualification are repository tools using
Blender and pinned SciPy/Qhull. Neither dependency ships in this library.
See [the wire contract](../../docs/bone-local-collision-v1.md) and
[the first profile](../../example/v2/collision/StytchDollDistalChains/README.md).
Loading without a Blender file is covered; Godot/PCK adaptation and physics
acceptance remain consumer responsibilities.

Pose-informed fitting and the pure `union_separation_bound` API can prove that
a requested coverage target conflicts with frozen source envelopes. A zero lower
bound does not establish coverage. This provides a bounded regeneration stop
signal; it does not alter source, thresholds or physics admission.
See [pose fitting and feasibility](../../docs/collision-pose-fit.md).
