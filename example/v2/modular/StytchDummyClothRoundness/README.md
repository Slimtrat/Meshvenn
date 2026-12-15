# Cloth dummy — local arm curvature

**Retained experiment, not selected:** the user's review found the visible change
insufficient. Continue with the separate [native volume loft](../StytchDummyClothLoft/).
The immutable BA96 source and its measurements remain here for comparison.

[Open the labelled before/after viewer](previews/index.html).
Reference 723A is on the left; this BA96 variant is on the right.
The viewer includes matched rest/elbow images and two 72-frame native motion
clips, with fabric and diagnostic clay. These are producer renders.

| Delivery | Identity |
| --- | --- |
| GLB | `ba96ae99448886973ffe115228a4063af73d1cb01c4803f444cc679529c980f7` |
| Packed Blender source | `7613d77f5d4585b4856b8bf08e575c508be1e106ef613111570361631ed1a3eb` |
| Parent GLB | `723a2432e3d1cbc7ebe1a91a260cccd35064a030cda29ea1d3d268116498b24f` |
| Family/variant | `stytch-dummy-cloth-arms-v4` / `panel-roundness-065` |
| Structure | 17,512 triangles, five regions, eight sockets, eighteen native joints |

[GLB](character.glb), [editable source](source.blend), [manifest](manifest.json),
[authoring](authoring.json), [provenance](provenance.json),
[source qualification](evidence/qualification.json),
[reference-pose replay](evidence/walk-replay.json),
[method and reproduction](../../../../docs/cloth-arm-roundness.md).

Only front/back Y coordinates of exclusively arm-owned vertices before the wrists
are intentionally authored. A smooth local section map rounds detected panels
and fills shallow dents. Maximum incremental movement is 19.999 mm from 723A,
under a new 20 mm authoring policy fixed before the trials. The older 100 mm
2DF→723A policy and the original LOD error limits retain their original scope.

X/Z, hands beyond the wrists, shared seams, body, head and leg positions remain
exact. Topology, complete weights, UVs, native rest rig and the three embedded PBR
maps remain unchanged. The rest-section excess metric decreases by 40.3% on the
left and 24.4% on the right; this is a shape-authoring metric, not an anatomical
or aesthetic certificate. Front silhouette IoU is 0.99994.

Thirty-one pure regressions, independent source comparison, real imported native
profile and packed-source No Rebuild pass. All 180 original final-modifier Walk
transforms replay source/raw within 2.411 micrometres. The captures belong to 2DF;
723A and BA96 share its verified rests. This does **not** create a BA96 consumer
capture or transfer an earlier consumer receipt.

Some panels and pose folds remain. Direct-normal/geometric-normal agreement does
not improve uniformly: worst per-frame arm p95 changes from 22.881° to 23.310°
on the reference Walk. Keep this diagnostic alongside the roundness gain.
Topology observations remain 0 boundary edges, 0 degenerate triangles and
24 nonmanifold edges; no watertight or full surface certificate is granted.

Source normalization remains false/null/1; animations and collision proxies remain
absent from the asset. Stytch new-identity intake and art review are pending.
No catalogue/default, rights, PCK/mobile, contact, inertia or Jolt admission.
Older C5/D49/2DF/A0/723A and #100 collision profiles are independent and immutable.
Private app images, matrices, dense buffers and code are excluded. #103 stays open.

See [LICENSE-NOTICE](LICENSE-NOTICE.txt) and provenance: the prior repository
declaration is retained, with consumer rights review pending.
