# Cloth dummy — native arm volumes

[Open the labelled before/after viewer](previews/index.html).
723A is on the left; ECF4 is on the right. The viewer includes rest/elbow views,
an arm-only frontal contour view and 72-frame native motion in fabric/clay.

- GLB: `ecf4407bc1c4f37875b27f1ce1e9b1491058b98762b46e84c2e1930f48e6c633`.
- Packed source: `79c953db5295057f24e91ba045562b3bb9cb52370c54490952db27780f71967f`.
- Parent: immutable 723A / source `342bd3de…`.
- Identity: `stytch-dummy-cloth-arms-v5` / `native-volume-loft-085`.
- 17,512 triangles, five regions, eight sockets and eighteen unchanged native joints.

[GLB](character.glb), [editable source](source.blend), [manifest](manifest.json),
[provenance](provenance.json), [source qualification](evidence/qualification.json),
[native render comparison](evidence/renders.json),
[reference Walk replay](evidence/walk-replay.json),
[method/reproduction](../../../../docs/cloth-arm-loft.md).

This changes actual Y/Z arm volumes around the existing joint chain: rounded
upper arms, a defined elbow transition and tapered forearms. X, hands beyond the
wrists, shared seams, other regions, topology, full skin rows, UVs, native rests
and three embedded PBR maps remain exact. The new source policy allows at most
45 mm 3D /35 mm frontal movement from 723A. Measured maxima are 33.479/25.942 mm.
Previous depth-only and LOD budgets retain their original scope.

Frontal arm silhouette symmetric difference is **8.45% of the union** (IoU 0.91550),
measured on independently rendered explicit arm regions with identical cameras.
This makes contour change testable; it is not an aesthetic score. The user judged
the earlier BA96 change nearly invisible and preferred this new shape direction.

33 pure regressions, real imported native profile, protected-source comparisons
and packed-source No Rebuild pass. All 180 original final-modifier Walk transforms
replay source/raw within 2.411 µm. These belong to 2DF and are applied as reference
transforms through verified identical native rests, not a new ECF4 consumer capture.

Normal diagnostics are mixed: worst per-frame arm p95 direct/geometric angle
improves 22.881°→20.826° and mean p95 21.160°→19.286°, while summed arm negative-
facing observations increase 2459→3354. Those observations are retained, not
relabelled as full deformation or artistic acceptance.

Normalization remains false/null/1; no asset animation or collision proxy is added.
Stytch new-identity intake, final art review, rights, catalogue/default,
source-free PCK/mobile, contact, inertia and Jolt remain separate. Earlier variants
and #100 collision profiles remain immutable. Private captures/matrices/buffers/code
are excluded; videos use public synthetic native poses. #103 stays open.

See [LICENSE-NOTICE](LICENSE-NOTICE.txt) and provenance for the retained declaration
and publication scope; no standalone/broadcast grant is inferred.
