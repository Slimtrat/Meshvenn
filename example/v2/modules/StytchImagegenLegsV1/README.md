# Jambes ImageGen → MeshVenn : Bottine et Sabot

Deux vrais remplacements complets du nouveau dummy **47BC** : cuisse, genou, mollet et pied. La **Bottine gauche** reprend la toile crème lacée et la semelle miel ; le **Sabot droit** a une forme plus large en bois teal sculpté et une bride de cuir. Leur direction artistique suit le bras-pince ImageGen.

Les planches originales et leurs deux prompts exacts sont conservés dans `inputs/` et `prompts.json` ; outil ImageGen intégré, génération à partir de références, fond alpha demandé. Le Sabot conserve son alpha généré28..253 ; le masque utilise le seuil128, sans retoucher l'original.

## Fichiers

- `source.blend` : les deux jambes éditables, corps/rig/poids de référence inchangés.
- `skinned/trail-boot-l-imagegen-v1.glb` : gauche,18 472triangles.
- `skinned/anchor-sabot-r-imagegen-v1.glb` : droite,19 596triangles.
- Un matériau et un atlas2048×1024 par jambe, texture embarquée ; os natifs18 conservés, chaîne3os influente.
- `validation.json` :24flexions natives ±45°/90°, fidélité source/GLB/réimport et maillages fermés.
- `style-validation.json` : trois volumes raccordés par jambe au repos, contrôle visuel de raccordement uniquement.
- `generation.json`, `recipe.json`, `reconstruction-masks/` : vraies exécutions natives et empreintes des entrées.

## Reconstruire

Depuis le dépôt avec Python3.11+, Pillow, Blender5.2+ et la bibliothèque native construite pour la plateforme :

```sh
python extensions/meshvenn_sketch/examples/stytch_workshop/legs_views.py --sheet example/v2/modules/StytchImagegenLegsV1/inputs/boot-sheet-v1.png --output /fresh/boot --native-library /trusted/bpt_core.dll
python extensions/meshvenn_sketch/examples/stytch_workshop/legs_views.py --sheet example/v2/modules/StytchImagegenLegsV1/inputs/hoof-sheet-v1.png --output /fresh/hoof --native-library /trusted/bpt_core.dll
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python extensions/meshvenn_sketch/examples/stytch_workshop/legs_author.py -- --boot /fresh/boot --hoof /fresh/hoof --output /fresh/pack
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python extensions/meshvenn_sketch/examples/stytch_workshop/legs_validate.py -- --pack /fresh/pack
```

La géométrie vient des silhouettes de quatre vues nominales front/side/back/45. Les trois segments sont reconstruits dans MeshVenn via ses API publiques de volume et de surface ; pas de primitives utilisées à la place du dessin. Les pièces fermées se chevauchent au genou et à la cheville et portent chacune les poids de l'os natif correspondant. La boîte du pied est agrandie pour garder tout le bout de chaussure. Un lissage borné à1,5voxel adoucit les marches.

La semelle de chaque module est ajustée au datum de la source native, **0.0896793082356453m** en Blender Z/glTF Y. Cela indique le niveau géométrique au repos, pas une preuve d'appui, de collision ou de physique. `fit` déclare les échelles transversales et les déplacements de semelle. La normalisation native reste héritée une seule fois.

## Limites

Caméras ImageGen nominales et non calibrées ; vérification d'asset `unknown`. La vue45 sert au volume mais ses détails n'étant pas photométriquement identiques aux autres vues, seules les trois vues principales colorent la surface. Des raccords de projection, du grain et des coutures peuvent rester visibles ; tout le relief dessiné n'est pas géométrique.

Ce pack producteur n'active aucun catalogue/default Stytch, aucune capacité gameplay, masse, collision, contact ou LOD. Le membre natif correspondant doit être masqué une seule fois lors de son installation et retrouvé selon sa présence/blessures actuelles au retrait. Intégration/qualification consumer et droits consumer/broadcast restent distincts.
