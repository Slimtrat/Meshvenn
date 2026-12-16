# Bibliothèque patchwork Stytch

Dix modules sur le même rig47BC, organisés en **cinq duos**. Une famille contient deux pièces ; une combinaison peut mélanger plusieurs familles. Aucun « set de quatre » ne sert de règle de bonus.

| Famille | Modules |
| --- | --- |
| Artisan | Tête coiffée + bras-pince bois/toile |
| Nomade | Bottine gauche + sabot droit |
| Céleste | Tête porcelaine + jambe gauche assortie |
| Forge | Bras droit acier/cuivre + jambe gauche assortie |
| Améthyste | Bras gauche + jambe droite de cristal violet |

`style_sets` décrit uniquement les membres d’une famille. Les valeurs `gameplay_bonus` restent `null`. Stytch décide des avantages, du cumul et des conditions liées à la présence ou aux blessures. Les noms, couleurs et dimensions ne créent aucune capacité.

## Ouvrir et combiner

- `previews/index.html` : cinq combinaisons réellement rendues depuis les GLB, avec compteurs de membres de famille.
- `hero-character.glb` : le héros patchwork de cinq régions, un seul rig natif.
- `source.blend` : bibliothèque éditable, dix candidats, seul le preset choisi est visible.
- `skinned/` : dix pièces individuelles, chacune avec le skin natif complet.
- `runtime/` : scènes Godot autonomes compilées avec leurs pixels de matériau conservés.

`presets` impose au plus **un remplacement par région**. La bibliothèque entière ne constitue pas un équipement simultané : deux têtes ou deux jambes gauches ne doivent jamais être superposées.

## Torses et identité

Le catalogue séparé [StytchTorsoV1](../../appearance/StytchTorsoV1/README.md) fournit trois textures générées et un masque d’usure. Une nouvelle génération reçoit une matière/échelle reproductibles selon son seed et son numéro explicite. Le numéro affiché est celui de la **génération**, par exemple `#0042`, jamais la version du moteur. Il reste lisible après l’usure.

```sh
python scripts/generate_dummy_variant.py --pack example/v2/modules/StytchPatchworkLibraryV1 --blender /trusted/blender --generation-number 42 --seed stytch --damage-visual 0.5 --output /fresh/generated-dummy
```

La commande produit un vrai GLB et un Blender dérivés avec leur propre identité, sans modifier la bibliothèque source. Le caller fournit le numéro positif ; le producteur n’invente aucun compteur global. L’usure cosmétique est un paramètre distinct de la santé gameplay.

## Provenance et contrôles

Les images, prompts exacts (outil ImageGen intégré), recettes et preuves de reconstruction se trouvent dans les packs sources voisins. `source_modules` lie chaque entrée à son origine. Les quatre pièces initiales et la référence de présentation sont copiées aux octets ; les six nouvelles pièces sont adaptées au même rig. Les têtes reprennent le vrai collier source avec ses poids pour conserver leur raccord.

Les contrôles portent sur les dix exports et leurs déformations, les deux coutures de cou, l’installation/retrait de dix pièces, les 32 états de présence et cinq presets. Le même contrôle tourne dans un PCK sans GLB source ; couleurs des douze surfaces, mauvaises empreintes, texture altérée, import périmé et région native manquante sont vérifiés.

La référence de présentation dérivée possède son propre SHA. Elle n’est pas assimilée au GLB47BC d’origine. Un consumer sans visibilité de tête indépendante ne reçoit pas cette fonction automatiquement.

## Limites conservées

Des raccords de projection et une petite ouverture à la hanche Forge restent visibles. Les caméras générées, la photométrie et l’acceptation artistique restent non qualifiées. Ce pack ne transfère aucun ancien reçu, n’active aucun défaut/catalogue Stytch et ne certifie ni collisions, contacts, masses, LOD, performances ou droits consumer/broadcast.
