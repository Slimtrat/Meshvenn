"""Explicit producer provenance and visual review for whole-limb assets."""

import hashlib
import html
import json
from body_delivery import verify


def finalize(folder, revision):
    pack = verify(folder)

    def save(name, value):
        (folder / name).write_text(
            json.dumps(value, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )

    body3 = pack["pack_id"] == "stytch-body-v3"
    procedural = pack.get("authoring_mode") == "procedural-generation"
    save(
        "provenance.json",
        dict(
            schema_version=1,
            pack_id=pack["pack_id"],
            authoring_revision=revision,
            module_geometry_and_materials=dict(
                origin=(
                    (
                        "Original MeshVenn native surface extraction from drawn V3 profiles"
                        if body3
                        else "Original deterministic MeshVenn whole-limb designs"
                    )
                    if procedural
                    else "Saved edited meshes; input provenance requires review"
                ),
                external_image_inputs=[] if procedural else None,
                license="GPL-3.0-or-later" if procedural else None,
            ),
            reference_character=dict(
                sha256=pack["target"]["character_sha256"],
                source_sha256=pack["target"]["source_sha256"],
                publication_authorization="Previously authorized public complete-doll source; no consumer standalone/broadcast grant inferred",
            ),
            editable_source=pack["editable_source"],
            consumer_admission=False,
            consumer_distribution_review="pending",
            visual_acceptance=False,
            physical_contact_qualified=False,
            engine_generation=pack.get("engine_generation"),
            assets={
                m["id"]: {k: m[k]["sha256"] for k in ("skinned", "runtime_scene")}
                for m in pack["modules"]
            },
        ),
    )
    save(
        "consumer-intake.json",
        dict(
            schema_version=1,
            pack_id=pack["pack_id"],
            target_character_sha256=pack["target"]["character_sha256"],
            primary_route="Whole native-chain skin on the original eighteen-joint skeleton; not a rigid socket attachment",
            install="Hide exactly replaces_region once, retain original mesh/materials and its native presence",
            remove="Reveal the original native state only if currently present; never heal or regrow an absent limb",
            normalization="inherit-once",
            consumer_catalogue_activated=False,
            gameplay_rules=None,
            mass_or_collision_override=None,
            modules=pack["modules"],
        ),
    )
    cards = "".join(
        f'<article><h2>{html.escape(m["label"])}</h2><p>Remplace {m["replaces_region"]} : l’ancien membre est masque.</p><img src="{m["id"]}.png" alt="{m["label"]} monte sans ancien membre"><details><summary>Piece seule</summary><img src="{m["id"]}-detail.png" alt="Piece complete isolee"></details><a href="../{m["skinned"]["file"]}">GLB articule</a></article>'
        for m in pack["modules"]
    )
    page = (
        '<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Membres Stytch — remplacements complets</title><style>body{margin:0 auto;max-width:1300px;padding:24px;background:#172329;color:#eef6f5;font:17px system-ui}a{color:#8fddcd}img{width:100%;border-radius:14px}.compare,.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:22px}article,figure{margin:0;padding:16px;background:#24363d;border-radius:20px}p{line-height:1.55}small{display:block;margin-top:24px}</style><h1>De vrais membres interchangeables</h1><p>Deux bras et deux jambes complets, articules sur les os natifs. Chaque remplacement retire visuellement la region d’origine. Ce pack est distinct des huit accessoires.</p><div class="compare"><figure><img src="native.png" alt="Corps natif"><figcaption>Avant : membres natifs</figcaption></figure><figure><img src="complete.png" alt="Quatre membres remplaces"><figcaption>Apres : quatre remplacements, aucun ancien membre dessous</figcaption></figure></div><h2>Les quatre pieces</h2><div class="cards">'
        + cards
        + '</div><h2>Articulations</h2><img src="articulated.png" alt="Flexion native des quatre remplacements"><small>Reference 58BB inchangee. Montage/retrait, absence et conservation des materiaux verifies dans le harnais producteur, y compris sans GLB source. Integration, regles de jeu, blessures reelles, contacts/physique, droits consumer et acceptation artistique restent a qualifier dans Stytch.</small></html>'
    )
    if body3:
        generation = json.loads((folder / "engine-generation.json").read_bytes())
        drawings = folder / "drawings"
        drawings.mkdir(exist_ok=True)
        for call in generation["calls"]:
            # Illustrations of the exact profile samples supplied to the engine.
            sections = call["sections"]
            parts = []
            for field, center, offset in ((1, 3, 100), (2, 4, 300)):
                outline = [
                    (offset + (s[center] + s[field]) * 150, 220 - s[0] * 190)
                    for s in sections
                ] + [
                    (offset + (s[center] - s[field]) * 150, 220 - s[0] * 190)
                    for s in reversed(sections)
                ]
                coords = " ".join(f"{x:.3f},{y:.3f}" for x, y in outline)
                parts.append(
                    f'<polygon points="{coords}" fill="#358d86" stroke="#d5b66c" stroke-width="2"/>'
                )
            name = call["label"].replace("/", "--") + ".svg"
            (drawings / name).write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 250"><rect width="400" height="250" fill="#172329"/>'
                + "".join(parts)
                + '<text x="45" y="245" fill="white">profil frontal</text><text x="250" y="245" fill="white">profondeur</text></svg>',
                encoding="utf-8",
                newline="\n",
            )
        page = page.replace(
            "De vrais membres interchangeables",
            "V3 — Atelier Bourgeon sur le nouveau dummy",
        )
        page = page.replace(
            "Reference 58BB inchangee.",
            "Nouveau dummy 47BC, source et rig inchanges. Volumes principaux produits par 17 appels natifs MeshVenn geometry.mesh / surface-nets. Les profils sont des choix de dessin, pas une reconstruction certifiee de parties cachees.",
        )
        page = page.replace(
            "Avant : membres natifs", "Nouveau dummy 47BC : membres natifs"
        ).replace(
            "Apres : quatre remplacements, aucun ancien membre dessous",
            "V3 : quatre membres dessines et remplaces",
        )
        page = page.replace("</body>", "</body>")
        page = (
            page.removesuffix("</html>")
            + '<h2>Profils envoyes au moteur</h2><p>Illustrations des donnees exactes de engine-generation.json ; les recettes editables sont dans Source/body_v3_designs.py.</p><div class="cards">'
            + "".join(
                '<article><img src="../drawings/'
                + p.name
                + '" alt="Profil dessine"/><p>'
                + p.stem
                + "</p></article>"
                for p in sorted(drawings.glob("*.svg"))[:6]
            )
            + "</div></html>"
        )
    if body3:
        page = page.replace(
            "<h2>Les quatre pieces</h2>",
            '<h2>Quatre angles</h2><div class="cards">'
            + "".join(
                '<figure><img src="'
                + name
                + '.png" alt="'
                + label
                + '"><figcaption>'
                + label
                + "</figcaption></figure>"
                for name, label in (
                    ("front", "Face"),
                    ("side", "Profil"),
                    ("back", "Dos"),
                    ("complete", "Trois-quarts"),
                )
            )
            + "</div><h2>Les quatre pieces</h2>",
        )
    (folder / "previews/index.html").write_text(page, encoding="utf-8", newline="\n")
    save(
        "preview-files.json",
        dict(
            schema_version=1,
            files={
                p.relative_to(folder)
                .as_posix(): hashlib.sha256(p.read_bytes())
                .hexdigest()
                for p in sorted(
                    [
                        *(folder / "previews").iterdir(),
                        *((folder / "drawings").glob("*.svg") if body3 else []),
                    ]
                )
                if p.suffix in (".png", ".html", ".svg")
            },
        ),
    )
    return pack
