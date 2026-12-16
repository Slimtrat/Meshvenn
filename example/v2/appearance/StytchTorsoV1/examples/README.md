# Torse du héros patchwork — générations et patine

Ces cinq GLB sont des variantes dérivées explicites de la bibliothèque `StytchPatchworkLibraryV1`, sans modification de sa source. Ils conservent le même héros mixte : tête Céleste, bras/jambe Améthyste et bras/jambe Forge. Seul le torse reçoit la matière, son vrai numéro de génération et l'usure cosmétique.

- Génération42, seed`stytch`, toile nuit : dommages visuels0 /0.5 /1. Le numéro`#0042`, les textures d'entrée, UV0, positions, faces, poids et rig sont identiques.
- Génération43, seed`stytch` : cuir lie-de-vin, numéro`#0043`.
- Génération44, seed`canopy` : toile crème, numéro`#0044`.

Les matières sont obtenues par l'API déterministe normale, jamais forcées. Le nombre vient explicitement de l'appelant, pas de la version du modèle ni d'un compteur global. Le badge est rasterisé en5×7monospace et appliqué après l'usure pour conserver sa lisibilité.

`index.html` montre les vrais rendus des GLB réimportés. Le dossier`0042-clean` contient aussi le fichier Blender éditable autonome avec les images embarquées ; les autres sources Blender sont conservées seulement dans les sorties locales du producteur.

## Contrôles

Les vraies coordonnées`TEXCOORD_1` de chaque GLB sont comparées aux UV2 de la source(3665sommets, erreur max4.77e-7). Chaque GLB est également importé par le vrai`GLTFDocument`Godot4.7.1 : les tableaux`Mesh.ARRAY_TEX_UV2` sont complets, finis et variables(1205valeurs distinctes), avec quatre sommets dans la zone du numéro. Cette preuve lit les données importées, pas un indicateur JSON.

`wear-comparison.json` décode les cartes réellement embarquées dans les GLB : la patine modifie significativement le torse(ΔRGB8 moyen14.25à50%,24.32à100%), tout en conservant exactement2560pixels intérieurs du badge(écart maximal0). L'état0 reste pixel-identique au précédent bake sans usure. Les empreintes de génération, source et géométrie sont conservées.

Transfert visuel explicite`base-patina-plus-scaled-mask-v1` : `damage_visual*(0.25+0.75*clamp(mask.r*4,0,1))`. Les images originales du catalogue ne sont pas modifiées. C'est uniquement une patine de couleur, sans altération de géométrie ou relation imposée avec la santé du jeu.

Statutconsumer, physique/contacts, droits de diffusion et acceptation artistique restent séparés et inconnus. Les rendus sont des preuves visuelles Blender du vrai GLB ; le contrôleGodot porte sur ses données UV2, sans prétendre une qualificationGPUuniverselle.
