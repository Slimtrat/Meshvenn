# Torses patchwork : matière, numéro de génération et usure

Trois textures de matière générées avec l’outil ImageGen intégré : toile écrue, toile nuit et cuir bordeaux. Un masque d’usure généré séparément permet de faire vieillir chaque matière sans redessiner son identité. Originaux et prompts exacts sont conservés dans `inputs/` et `prompts.json`.

[Ouvrir les vrais exemples GLB](examples/index.html) : génération **#0042** propre, usée à50% et usée à100%, puis générations43 et44 avec deux autres matières. Le marquage vient d’une typographie procédurale exacte, pas de texte inventé par ImageGen.

## Nouvelle génération

```sh
python scripts/generate_dummy_variant.py --pack example/v2/modules/StytchPatchworkLibraryV1 --blender /trusted/blender --generation-number 42 --seed stytch --damage-visual 0.5 --output /fresh/dummy-0042
```

La commande produit un vrai `character.glb`, un Blender éditable et une preuve `generation.json`. Le template est contrôlé contre son SHA puis contre son snapshot avant tout bake. Corps, positions, UV0, poids et rig sont conservés. Une seconde UV porte le badge sur l’avant du torse ; son export réel est vérifié.

Le caller doit fournir un **numéro positif de génération**, un seed et un dossier neuf. Affichage décimal avec quatre chiffres minimum : `#0042`, `#10042` sans troncature. Le producteur ne crée aucun compteur global et n’imprime pas la version du moteur. Le choix de matière et de tiling est reproductible pour le même catalogue, seed et numéro ; un catalogue court peut naturellement sélectionner deux fois la même matière.

## Usure indépendante

`damage_visual` vaut0à1 :0propre,1patine maximale. La version déclarée du transfert combine une patine générale avec les zones du masque ; elle est identique dans le bake et le shader Godot. Le badge est composé **après** cette usure. Les comparaisons des fichiers exportés mesurent l’évolution des pixels et la conservation du numéro.

Cette valeur est cosmétique. Elle ne modifie ni santé, blessures, physique ou capacités. Le consumer décide s’il la relie à son état gameplay. Mettre à jour l’usure conserve la matière, le seed et le badge de cette génération.

## Adaptateur Godot distinct du moteur

`torso_appearance.prepare_appearance(...)` vérifie les PNG et prépare la matière. `render_serial_badge(...)` produit la typographie. `godot_torso_appearance.gd` applique un matériau propre à l’instance, exige un UV2 déclaré et présent, peut utiliser les images sources ou des textures compilées contrôlées par leurs pixels, puis restaure les matériaux d’origine à sa libération.

Le chemin compilé a été testé en scène autonome sans PNG sources ; c’est une preuve du helper, distincte du PCK complet de la bibliothèque et d’une admission dans Stytch. Un mesh arbitraire sans disposition UV2 qualifiée ne reçoit pas automatiquement un marquage bien placé.

## Limites

Les motifs ont été demandés raccordables ; la continuité de leurs bords et leur photométrie ne sont pas certifiées. L’usure représente couleur/patine/fibres, pas de nouvelles déchirures physiques ou de trous dans le corps. Les variantes portent leurs propres identités et ne modifient pas les assets de référence. Droits consumer/broadcast, intégration Stytch et qualification physique restent séparés.
