# Bone-local collision sidecars v1

Refs [#100](https://github.com/Slimtrat/Meshvenn/issues/100).
This is the producer contract and a rest-fit-qualified profile, not a new selected
Stytch physical profile. Source geometry, weights, native bones, materials and old
bundles remain unchanged. MeshVenn's engine has no new dependency or default.

The independent `meshvenn-collision` library validates JSON and source identity.
Repository adapters author shapes from an exact editable source and exported GLB.
Stytch keeps its body mapping, masses/inertias, friction, joints, solver, gameplay,
native decoder, packaging and final acceptance.

## Wire schema

All fields are required; unknown fields reject. Top-level fields are:

| Field | Meaning |
| --- | --- |
| `contract`, `version` | `meshvenn.bone-local-collision`, integer `1` |
| `profile_id`, `profile_version` | Bounded source profile identity and positive integer version |
| `source` | Actual selected GLB SHA-256, native rig ID/version, full normalization and native rest fingerprint |
| `frame` | Exact frame below; no inferred units or alternate convention |
| `absence_policy` | Explicit absent-versus-attached policy below |
| `excluded_bones` | Named native joints outside simulation; `root` for the supplied profile |
| `proxies` | One shape per declared physical bone; no duplicates or compounds |
| `authoring` | Source Blend SHA, frozen face-ownership file SHA and named recipe |

`source` contains exactly `asset_sha256`, `rig_id`, `rig_version`,
`normalization` and `joint_rest_sha256`. `normalization` retains the upstream
`meshvenn-height-v1` convention, Boolean `normalized_height`, `target_height`
and positive `scale`. Disabled normalization requires null target and scale one.
The decoder compares these with actual selected source metadata, not one another.

```json
{
  "space": "gltf-native-joint-local",
  "length_space": "native-rig-units",
  "matrix_layout": "basis-columns-then-origin-3x4",
  "normalization_applied": false
}
```

Twelve transform values are X column xyz, Y column xyz, Z column xyz, origin xyz;
the implicit last row is `0 0 0 1`. The basis is finite, right-handed, unit-scale
and orthonormal. The shape is transformed by this offset, then by the selected
native bone. These are native glTF joint axes, not Blender world axes, canonical
reference-body axes or the consumer's presentation/facing convention.

**Normalization is applied exactly once** to offset origins, dimensions and
points. The supplied 58BB GLB carries its scale in the shared rig ancestor. Its
mesh accessors and inverse binds also encode the matching export transformation;
source fitting explicitly verifies this relationship. Do not treat raw mesh
accessor positions as native bone units, or scale the local basis itself.

Each proxy contains exactly `bone`, `region`, `role`, `bone_local_transform`
and `shape`. `role` is `surface` or `non-contact-helper`; membership is checked
against the source profile's explicit declarations, not inferred from weights.

| Shape | Exact representation |
| --- | --- |
| sphere | `{"kind":"sphere","radius": positive}` |
| box | `{"kind":"box","size":[positive X, positive Y, positive Z]}`; full dimensions |
| capsule | `{"kind":"capsule","radius":positive,"height":positive}`; local Y, total height including both caps, height >= 2 radius |
| convex | `{"kind":"convex","points":[[x,y,z], ...]}`; 4..256 finite unique points spanning positive 3D volume |

Convex geometry is a point-cloud shape whose hull is constructed by a geometry
tool. It is not an arbitrary supplied triangle mesh. Source qualification uses
Qhull for the hull, checks positive volume and closed hull adjacency/Euler
topology, and measures the actual exported points. Tiny tessellation faces are
not treated as authored skin topology or transported as collision triangles.
The library independently checks noncoplanarity in double and native float32.
Primitive dimensions must also remain positive after native float32 conversion.

`absence_policy` is exactly:

```json
{"missing_region":"disable-owned-proxies","broken_attached_region":"retain-owned-proxies"}
```

A removed limb loses all three owned bodies; its rig joints may still exist for
rendering. An attached broken limb retains its bodies. The unweighted `neck`
declares a real capsule inertia shape as `non-contact-helper`: simulation and
mass remain consumer-owned, environment contact/support must be disabled.
Hands and feet retain `surface` participation. A missing helper is not invented
from skin, and no replacement skeleton is created.

## Identities and source adapter

The sidecar stores the original GLB SHA. A separate `delivery.json` stores
the sidecar byte SHA, avoiding circular hashes or mutation of the original GLB.
Callers must select the expected SHA from trusted provenance before loading.
The library bounds the sidecar to 2 MiB and the selected GLB to 256 MiB before
hashing, validates actual sidecar AND GLB bytes, then exact metadata against
`SourceSnapshot`. The snapshot's bone/region/helper/exclusion mapping is supplied
by the source adapter, never copied from unverified artifact claims.

`joint_rest_sha256` uses portable binary records in skin-joint order:

1. UTF-8 name length as uint32 little-endian, name bytes, parent skin index as
   int32 little-endian (`-1` for the native root, excluding the scale ancestor).
2. Byte `M` plus sixteen little-endian float32 glTF matrix components if the
   node declares a matrix; otherwise byte `T` plus ten float32 components:
   translation xyz, rotation xyzw, scale xyz, with glTF defaults filled in.
3. After all joint records, append each inverse-bind accessor row as sixteen
   float32 values in its original column-major glTF order.

No matrix decomposition or platform-dependent JSON float formatting is hashed.
Rig normalization is checked separately and also pinned by the whole GLB SHA.
The provided source is `canonical-biped-v2`, integer rig version `2`.
Stytch must map this explicitly to its imported visual profile
`meshvenn.canonical-biped` / string `2`, without relabelling the GLB.

## Authoring and qualification

The source recipe freezes whole-polygon ownership inside the existing five
authored regions. It assigns polygon centroids to the nearest declared native
segment in that region, excludes the neck helper and records every face owner.
Once frozen, qualification replays those indices and validates their anatomy.
No positive-influence threshold defines ownership or builds a hull.

Qhull intersects 98 outer support planes, then adds measured source-hull support
planes up to 130 total. This bounds a simple polytope to at most 256 vertices.
All owned source vertices are retained as fit constraints. A fixed `1e-5` native
unit allowance handles numerical support. Only coincident numerical corners are
deduplicated; native point order is canonical. No randomized Qhull joggling is
used. Repeat export byte determinism is checked in CI with pinned tools; published
receipts identify exact bytes rather than assuming a regenerated platform hash.

Blender source, weights, UVs, native rests and material pixels are compared before
and after. The independent qualifier verifies raw GLB correspondence, source
anatomy, native unit frames, actual shape hull topology, full rest coverage,
maximum outer excess against the exact convex source cohort, 22 isolated/compound
pose transports, complete-body union coverage and four absent-limb selections.
The open source-surface distance is reported separately from hull excess: an
implicit rigid cap across an open cohort boundary is not itself outside its hull.

Producer gates are frozen in `scripts/collision_source.py`: owned-rest gap <=1mm,
outer hull excess <=40mm, source/raw pose transport <=2 micrometres, <=256 points.
Bent coverage is a separate observation and explicitly reports whether the 5mm
skin-coverage target passes. **The current profile fails that bent-coverage target.**
These are geometric observations, not terrain contacts, passive-limb behavior,
inertia, grounded IK entry or Jolt acceptance. #100 stays open for that work.

The first profile needs no Blender file to load its sidecar. This does not claim
a source-free Godot PCK, an imported-resource closure or mobile qualification.
The consumer decoder must bind its imported-source receipt and verify packaged
sidecar bytes explicitly. No production profile is selected by this delivery.

## Reproduce

Authoring uses Blender 5.2.1 / Python 3.13 and SciPy 1.16.3. Install SciPy into a
separate tool directory (Blender supplies NumPy), then use fresh output directories:

```text
python3.13 -m pip install --no-deps --target TOOL_DEPS scipy==1.16.3
blender --background --factory-startup --disable-autoexec --python-exit-code 1
  --python scripts/author_collision_proxies.py -- --output NEW_BUNDLE --geometry-deps TOOL_DEPS
blender [same flags] --python scripts/qualify_collision_proxies.py --
  --bundle NEW_BUNDLE --output NEW_EVIDENCE --geometry-deps TOOL_DEPS
```

The consumer library installs separately with `pip install packages/meshvenn_collision`.
It has zero runtime dependencies. Geometry-tool references:
[SciPy HalfspaceIntersection](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.HalfspaceIntersection.html),
[SciPy ConvexHull](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.ConvexHull.html).
