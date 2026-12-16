# Atelier Stytch : tête, jambes et bras ImageGen → MeshVenn

Un ensemble articulé dans la même direction artistique : toile crème cousue, bois teal sculpté, miel, cuir et touches de laiton.

- **Tête Artisan** : yeux boutons, sourire cousu et coiffe de bois.
- **Jambe gauche Bottine** : chaussure lacée, semelle miel et mollet sculpté.
- **Jambe droite Sabot** : pied plus large, cuir et bois teal.
- **Bras-pince** : celui du premier pack ImageGen, repris sans redessiner sa forme.

Ouvrir **previews/index.html** pour comparer avec le mannequin d’origine. **complete-character.glb** contient le vrai personnage assemblé et son rig. **source.blend** contient les quatre modules éditables, le corps de référence intact et les régions de présentation. Chaque pièce est également disponible dans **skinned/** ; les scènes Godot compilées sont dans **runtime/**.

## Création et frontière du moteur

Les trois nouveaux modules ont été produits en parallèle : images générées avec l’outil ImageGen intégré, silhouettes alpha, reconstruction native MeshVenn puis surface, couleurs projetées et adaptation au rig existant. Les images originales, prompts exacts, recettes et preuves de génération sont conservés par pièce dans **input-assets/**. Aucune primitive n’a remplacé les dessins. Le moteur MeshVenn est inchangé ; les scripts d’auteur et de raccord restent dans l’extension indépendante.

Les quatre modules représentent **82 369 triangles**. Ils gardent les 18 articulations natives du mannequin 47BC, sa normalisation, son corps et ses poids d’origine. Les semelles des deux jambes sont placées au même niveau natif (0,089679308 m en Z Blender).

## Une tête réellement interchangeable

L’ancienne tête partageait le maillage du torse. Pour la présentation producteur, les faces natives sont réparties sans déplacer ni repondérer le source : tête au-dessus du col à 1,45 m, torse en dessous. Les faces d’origine sont conservées exactement ; les normales copiées subissent seulement le réencodage Blender documenté dans la preuve.

Le module de tête reprend **481 triangles du vrai col**, avec leurs poids et UV d’origine. Sa frontière basse suit donc le torse sans fente ; ses 27 points supérieurs, tous pondérés sur `head`, sont contenus dans la tête reconstruite avec une marge de 13,02 mm. La tête et le torse ont des visibilités indépendantes. Le retrait d’une pièce conserve la présence, l’absence et les matériaux/blessures du membre natif.

**reference-preview.glb** est cette référence de présentation dérivée, avec sa propre empreinte dans `target.assembly_reference`. Elle ne prétend pas avoir les mêmes octets que le GLB 47BC. Le GLB d’origine reste la cible de rig et reste intact. Un consumer 47BC sans découpe de tête ne reçoit pas cette capacité automatiquement.

## Contrôles

- 52 flexions source/GLB/réimport et profils de rig/rest inchangés.
- 21 poses tête/cou : correspondances des coutures natives, plus deux témoins volontairement faux (poids et décalage).
- Godot 4.7.1 : quatre remplacements sur un squelette, 32 états de présence incluant la tête, torse conservé.
- Même installation/retrait dans un PCK sans GLB source ; couleurs des cinq surfaces comparées aux pixels incorporés, avec témoin négatif.
- Réexport du fichier Blender archivé sans génération d’images ni accès au dépôt source.

Pour le chemin producteur de compilation, l’expansion automatique des bordures alpha de Godot est désactivée : elle modifierait les RGB du matériau opaque du col. Les images du module et les pixels du paquet restent ainsi identiques. C’est une politique explicite de ce harnais, pas une qualification implicite des imports Stytch.

## Réexport du fichier livré

Dans l’archive, conserver `source.blend`, `pack.json` et `reference-partition.json` ensemble :

```sh
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python authoring/character_set_author.py -- --from-blend source.blend --output /fresh/edited-set
```

Ce chemin réexporte les maillages réellement enregistrés ; les preuves et les identités de texture doivent ensuite être régénérées. Il refuse les modifications du corps ou du rig de référence.

Dans le dépôt complet, `scripts/qualify_character_set.py` reconstruit les sources d’images figées, assemble, déforme, compile et réexporte le set. La CI n’appelle pas ImageGen.

## État de livraison

Les caméras ImageGen restent nominales/non calibrées et les couleurs contiennent de l’éclairage généré. Des raccords de projection, notamment sur la coiffe, restent visibles. Les coutures, boutons et veinures ne sont pas tous du relief géométrique. `verification_status` reste `unknown`.

Ce nouveau set ne repointe aucun défaut/catalogue Stytch, ne transfère aucun ancien reçu et ne déclare ni gameplay, masse, collision, contact, LOD, performances ou acceptation artistique. La revue des droits consumer/broadcast reste distincte. La référence et les anciennes livraisons restent immuables.
