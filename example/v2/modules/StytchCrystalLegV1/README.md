# Améthyste — jambe droite

Cette pièce appartient au duo **amethyst-v1** : bras gauche `amethyst-arm-l-v1` + jambe droite `amethyst-leg-r-v1`. Deux vrais remplacements complets, combinables sur le rig47BC ; aucun bonus de set ni statistique de gameplay n'est posé par les assets.

La direction artistique est radicalement différente du bois/toile : minéral violet opaque, larges facettes courbes, veines rose/lavande et rares bagues argent. Les deux pièces partagent le même langage de formes et matériau. Le bras se termine par un poing fermé solide afin d'éviter les doigts fantômes ; la jambe possède une semelle continue large.

## Livrable

- `source.blend` : pièce éditable sur le corps/rig47BC préservé.
- `skinned/` : vrai GLB du module, un mesh/un matériau/un skin de18os ; trois os natifs influents.
- `inputs/`, `prompts.json`, `recipe.json` : image ImageGen originale, prompt exact et mode intégré utilisé.
- Atlas couleur embarqué et `appearance.albedo` avec empreinte des pixels RGBA8.
- `generation.json` et `reconstruction-masks/` : vraie reconstruction native à partir des silhouettes, pas de primitives remplaçant le dessin.
- `validation.json` :12flexions ±45°/90°, fidélité source/GLB/réimport et maillage fermé.
- `style-validation.json` :3volumes raccordés au repos, contrôle visuel seulement.
- `previews/` : rendus du GLB réellement réimporté, montage et flexion native90°.

Le matériau a une rugosité0.25, metallic0.18 et une faible émission0.08 : ce sont des choix artistiques explicites. La photométrie est inconnue, les images incluent déjà éclairage et veines lumineuses peintes. Les reflets restent sensibles aux petits reliefs de reconstruction ; lissage de maillage borné à1,5voxel et raccords de projection à revoir artistiquement.

La jambe est ajustée au datum de semelle natif0.0896793082356453m (BlenderZ/glTFY). Les unités, la normalisation, le corps, ses poids et les matrices de repos sont conservés. Le membre natif doit être masqué une seule fois à l'installation et retrouvé selon sa présence/blessures actuelles au retrait.

Caméras ImageGen nominales non calibrées ; vérification d'asset `unknown`. Aucune admission Stytch, activation catalogue/default, masse, collision, contact, capacité, bonus de combinaison ni LOD n'est inférée. Droits consumer/broadcast et acceptation artistique restent séparés.
