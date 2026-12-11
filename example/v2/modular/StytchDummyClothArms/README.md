# Cloth dummy — curved arm source candidate

![Authored candidate](previews/candidate-front.png)

A new intentional source shape, not a LOD approximation of the flattened arm
volume. It keeps 17,512 triangles, five regions, eight sockets and eighteen
native joints. The original C5, D49, 2DF and A0 variants remain immutable.

- GLB SHA: `723a2432e3d1cbc7ebe1a91a260cccd35064a030cda29ea1d3d268116498b24f`.
- Source SHA: `342bd3dec7c097b909846298597e2f8d1857a27c8e55531063daa75bf1a890e6`.
- Identity: `stytch-dummy-cloth-arms-v3` / `rounded-contour-105-050`.
- [GLB](character.glb), [editable source](source.blend), [manifest](manifest.json),
  [authoring](authoring.json), [provenance](provenance.json), [evidence](evidence/).
- [Reproduction and scope](../../../../docs/cloth-arm-surface.md).

Only front/back depth of exclusively owned arm vertices is changed, with a
bounded contour correction of oversized flat side panels. Maximum displacement
is99.999mm within the frozen100mm source-authoring budget. The body, head,
legs and shared boundaries are position-identical; X/Z are unchanged exactly.
Weights, UVs, native rests, three embedded images and PBR semantics are retained.
Native deformation, protected-source comparisons and No Rebuild pass.

The 180 original final-modifier Walk transforms replay source/raw within
2.411 micrometres. These are **reference transforms**, not new consumer captures
or acceptance of a different SHA. Source front silhouette IoU is0.99639; side
and posed differences are intentional and reported, not hidden behind a LOD
fidelity claim. Existing topology observations remain0 boundary edges,
0 degenerate triangles and24 nonmanifold edges; no watertight certificate.

Stytch has received this exact candidate. Its full new-identity campaign and
art review remain pending. The prior **A0** candidate passed technical Stytch
tests but retained visible panels; that result is not transferred to **723A**.
There is no new catalog/default/rights/gameplay/physics admission. #103 stays
open; collision proxies remain #100. Private consumer images, poses and dense
buffers are not included. Previews here are producer renders of public native
rest/elbow probes.

See [LICENSE-NOTICE](LICENSE-NOTICE.txt): repository licence declaration is
retained, with explicit asset-family grant unrecorded and consumer rights review
pending. No new blanket distribution grant is asserted.
