# Tête Bouton sylvestre — ImageGen → MeshVenn

Tête complète en toile crème cousue, boutons bois miel et coiffe teal sculptée. Elle est reconstruite depuis les silhouettes alpha de deux images générées avec l'outil ImageGen intégré ; les originaux et prompts exacts sont conservés dans `inputs/` et `prompts.json`.

La planche contient quatre vues nominales front/profil/dos/45°, complétée par une vraie vue générée du 45° opposé pour arrondir la section. Le connecteur artificiel est exclu des masques à partir des 12% inférieurs de chaque silhouette : l'intégration doit conserver le vrai collier du dummy natif.

Le moteur MeshVenn reconstruit le volume natif, puis sa surface à résolution64. Un lissage borné à1,5voxel réduit les marches. La projection des couleurs utilise des secteurs de position stables : le frontal possède les deux yeux et le profil fournit sa partie neutre, pour empêcher la duplication des traits issus des vues générées approximatives. Le liseré et les raccords de projection restent visibles sur certains angles ; les veinures/boutons/coutures ne constituent pas tous un relief réel.

- `skinned/artisan-head-imagegen-v1.glb` : 18 680 triangles, un matériau,18joints natifs complets, poids100%head.
- `source.blend` : source éditable avec le corps/rig original conservé et masqué pour afficher la pièce seule.
- `projection-atlas.png` : couleurs réellement utilisées, avec identité exacte des pixels RGBA8 dans `pack.json`.
- `previews/` : vrais rendus du GLB réimporté, pas des concepts ImageGen.
- `validation.json` : douze rotations natives±45°/90° sur trois axes, source/rawGLB/réimport et shellfermé.
- `generation.json`/`reconstruction-masks/` : moteur natif, expériences, identités des masques, caméras nominales explicitement nonvérifiées.

La tête est ajustée uniquement par échelles globales déclarées : bounds BlenderX[-.22432349,.23630364],Y[-.22725304,.23324864],Z[1.43,1.94]. Les27points du haut du vrai collier natif sont testés à l'intérieur du blob fermé avec marge minimale >1mm. Ce test n'invente aucune primitive et ne modifie aucun os, poids, reste ou coordonnée du dummy47BC. L'assemblage doit greffer le collier natif exact ; le masque de remplacement de tête est distinct de body-core.

Les caméras restent nominales/noncalibrées, la fidélité cachée et photométrie sont inconnues. `verification_status=unknown`. Pas d'admission artistique, consumer, gameplay, contact, physique, LOD ou droits d'usage consumer/broadcast déduits.

## Reproduction

Depuis le checkout, avec Pillow, la DLL/.so native de ce moteur, Blender5.2 et un répertoire de sortie neuf :

```sh
python extensions/meshvenn_sketch/examples/stytch_workshop/head_views.py --inputs example/v2/modules/StytchImagegenHeadV1/inputs --output /fresh/head-reconstruction --native-library /trusted/bpt_core.dll
blender --background --threads 4 --factory-startup --disable-autoexec --python-exit-code 1 --python extensions/meshvenn_sketch/examples/stytch_workshop/head_author.py -- --reconstruction /fresh/head-reconstruction --output /fresh/head-pack
blender --background --threads 4 --factory-startup --disable-autoexec --python-exit-code 1 --python extensions/meshvenn_sketch/examples/stytch_workshop/head_validate.py -- --pack /fresh/head-pack
```
