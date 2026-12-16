# Duo Céleste — tête porcelaine

Cette tête forme un duo cohérent avec `StytchCelestialLegV1` : porcelaine ivoire, bleu nuit, dorures de constellation, cyan. Identité commune `celestial-v1`. Les bonus et statistiques sont volontairement `null` : Stytch choisira ces règles.

Vrai GLB issu de cinq vues ImageGen nominales, reconstruit par les APIs natives MeshVenn. Les images originales et prompts exacts de l'outil intégré sont conservés dans `inputs/` et `prompts.json`. Les fichiers `celestial_head_*` sont des adapters nouveaux ; l'ancien lot cousu reste inchangé.

`skinned/celestial-head-imagegen-v1.glb`, un matériau,18binds natifs,100%head,22 296triangles. Le volume est adapté au dummy47BC sans altérer sa source, ses rests, poids ou normalisation. Les27points du haut du collier natif sont contenus avec marge>1mm ; le collier exact est ajouté séparément lors de l'assemblage.

L'illustration pilote la couleur et une carte dérivée de pixels cyan pilote une petite émission(0.35). Les normales du nouveau module sont explicitement lissées pour la porcelaine ; la géométrie native n'est pas remplacée. Rugosité0.25, métal0, coat0.32 sont des choix artistiques. Ce n'est pas une calibration physique. Les rendus `previews/` proviennent du vrai GLB réimporté.

12poses natives±45°/90° et réimport sont vérifiés dans `validation.json`. Les caméras restent nominales/noncalibrées, la fidélité des faces cachées et photométrie sont inconnues. Des raccords de projection restent visibles ; aucune admission artistique, consumer, physique, LOD ou droits de distribution/broadcast n'est déduite.
