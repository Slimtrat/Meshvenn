# ImageGen → MeshVenn : bras-pince bois et toile

Un vrai remplacement du bras gauche du nouveau dummy **47BC**. La géométrie vient des silhouettes alpha générées ; elle n'est pas dessinée en cylindres ou en profils codés. Le moteur MeshVenn réalise la reconstruction et la surface. L'orchestration et l'adaptation Stytch restent dans l'extension indépendante.

Ouvrir **previews/index.html**, puis **source.blend** pour éditer la pièce. Le GLB articulé est dans **skinned/** ; la scène Godot compilée dans **runtime/**. Les images originales sont dans **inputs/**, sans retouche. **prompts.json** contient les deux prompts exacts et le mode ImageGen intégré utilisé. **recipe.json** fige les images et les correspondances.

## Chemin de création

1. ImageGen génère une planche avant/dessus/arrière puis une vue nominale à 45°.
2. L'extension extrait les silhouettes, aligne les axes et conserve l'échelle isotrope.
3. MeshVenn reconstruit cinq volumes : haut du bras, avant-bras, paume, deux doigts. La correspondance explicite des deux doigts évite les quatre doigts fantômes qu'une intersection globale avant/dessus produit.
4. MeshVenn extrait la surface native ; un lissage borné à 1,5 voxel adoucit les marches. Les couleurs proviennent des quatre images projetées dans un atlas.
5. Le membre est adapté aux trois articulations existantes du nouveau dummy. Le raccord d'épaule est élargi par un ajustement déclaré ; les formes articulées restent rigides par segment pour éviter l'écrasement du coude.

**25 140 triangles**, une surface matérielle, un skin natif de 18 os dont trois influencent le module. Le corps, ses poids, ses matrices de repos et sa normalisation sont conservés. Le bras natif est masqué lors de l'installation ; son retrait conserve sa présence ou son absence et ses matériaux/blessures. Aucun accessoire ajouté par-dessus l'ancien bras.

## Reproduire depuis le dépôt

Python 3.11+ avec Pillow, Blender 5.2+, Godot standard 4.7.1 et la bibliothèque native construite depuis ce checkout :

```sh
python extensions/meshvenn_sketch/examples/stytch_workshop/imagegen_views.py --inputs example/v2/modules/StytchImagegenHarvestV1/inputs --output /fresh/reconstruction --native-library /trusted/bpt_core.dll
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python extensions/meshvenn_sketch/examples/stytch_workshop/imagegen_author.py -- --reconstruction /fresh/reconstruction --output /fresh/pack
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python extensions/meshvenn_sketch/tests/blender_workshop_smoke.py -- --pack /fresh/pack --compare-pack example/v2/modules/StytchImagegenHarvestV1
python scripts/run_workshop_godot.py --godot /trusted/godot --pack /fresh/pack --output /fresh/godot-proof
```

La génération d'images n'est pas rejouée en CI : les entrées sont figées, la reconstruction est rejouable. Les dossiers de sortie doivent être nouveaux. Sous Linux, utiliser la bibliothèque native `.so` construite localement.

## Modifier le fichier livré

Dans l'archive, ouvrir `source.blend`, modifier le maillage du module, garder les os et le corps de référence intacts. Réexporter le maillage enregistré sans recalculer la forme depuis les images :

```sh
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python authoring/imagegen_author.py -- --from-blend source.blend --output /fresh/edited-pack
```

Ce chemin réexporte le maillage réellement enregistré. Toute modification crée une nouvelle identité et doit repasser ses contrôles. Une modification de texture impose aussi de renouveler son identité de pixels ; une ancienne preuve sera refusée.

## Contrôles et limites

Les preuves incluent 12 flexions natives ±45°/90°, fidélité source/GLB/réimport, cinq volumes raccordés au repos, visibilité sur six angles, installation/retrait, 16 états de présence et paquet Godot sans GLB source. Les pixels de couleur sont comparés exactement après compilation et dans ce paquet ; une empreinte volontairement fausse est refusée.

Les caméras demandées à ImageGen restent **nominales, non calibrées**. La fidélité des faces cachées, la couleur physique et la qualité artistique restent à revoir ; des raccords de projection sont encore visibles. Les coutures et veinures visibles dans l'image ne sont pas toutes du relief géométrique. `verification_status` reste `unknown`.

Ce bundle distinct ne remplace aucun défaut Stytch et ne transfère aucun reçu des anciens dummies ou modules. Pas de masse, collision, capacité de gameplay, preuve de contact, LOD ou admission Stytch. La revue des droits consumer/broadcast reste séparée ; aucune licence nouvelle des images n'est déduite automatiquement.
