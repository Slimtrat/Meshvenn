# Duo Céleste — jambe gauche porcelaine

Jambe complète assortie à `StytchCelestialHeadV1`, identité de duo `celestial-v1` : ivoire/bleu nuit, constellations dorées, accents cyan. Aucun bonus ou capacité n'est inventé : `set_bonus` et `gameplay_stats` sont `null`.

L'image originale générée avec ImageGen intégré est conservée dans `inputs/`, son prompt exact dans `prompts.json`. Quatre vues nominales sont traitées par le moteur natif MeshVenn. Les repères propres à ce dessin sont hip/knee/ankle/sole910/520/185/0, dans `recipe.json` ; ils ne sont pas repris d'un ancien dessin.

`skinned/celestial-leg-l-v1.glb` contient un matériau,18binds natifs et les trois influences thigh.L/shin.L/foot.L. La cuisse, le tibia et le pied sont des coques natives fermées, raccordées au repos (3/3 vérifiées). 15 612triangles ; semelle mesurée0.0896793082356453m, exactement la base du dummy47BC. La source, son rig, ses poids et sa normalisation sont conservés.

Porcelaine artistique : rugosité0.25, métal0 et normales de source explicitement lissées, sans substitut de primitive ou patch du renderer. Les rendus réimportent le vrai GLB et incluent la flexion du genou. 12poses±45°/90° et réimport passent ; le témoin volontairement détaché est refusé.

Les caméras et photométrie restent inconnues, des raccords de projection demeurent visibles, `verification_status=unknown`. L'intégration Stytch, les contacts, collisions, masses, gameplay, droits consumer/broadcast et LOD restent distincts et nonqualifiés.
