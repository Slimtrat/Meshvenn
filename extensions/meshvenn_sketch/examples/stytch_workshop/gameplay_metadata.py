"""Finalize already qualified original module assets; never grant gameplay admission."""

import hashlib
import html
import json
import re
from pathlib import Path
from gameplay_delivery import verify


def finalize(folder, revision):
    folder = Path(folder)
    pack = verify(folder)
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Require an explicit authoring Git revision")
    write = lambda name, value: (folder / name).write_text(
        json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    original = pack.get("authoring_mode") == "procedural-generation"
    write(
        "provenance.json",
        dict(
            schema_version=1,
            pack_id=pack["pack_id"],
            authoring_revision=revision,
            module_geometry_and_materials=dict(
                origin=(
                    "Original deterministic MeshVenn procedural designs"
                    if original
                    else "Saved editable mesh re-export; edited input rights unassessed"
                ),
                external_image_inputs=[] if original else None,
                license="GPL-3.0-or-later" if original else None,
            ),
            reference_character=dict(
                sha256=pack["target"]["character_sha256"],
                source_sha256=pack["target"]["source_sha256"],
                role="Unchanged fit and native binding reference; not contained as a body in module GLBs",
                publication_authorization="Existing public complete-doll bundle authorization; consumer standalone/broadcast grant not inferred",
            ),
            editable_source=pack["editable_source"],
            consumer_distribution_review="pending",
            consumer_admission=False,
            physical_contact_qualified=False,
            visual_acceptance=False,
            assets={
                m["id"]: {
                    k: m[k]["sha256"]
                    for k in (
                        "skinned",
                        "attachment",
                        "runtime_scene",
                        "runtime_attachment_scene",
                    )
                }
                for m in pack["modules"]
            },
        ),
    )
    write(
        "consumer-intake.json",
        dict(
            schema_version=1,
            pack_id=pack["pack_id"],
            target_character_sha256=pack["target"]["character_sha256"],
            primary_route="Rigid attachment in the declared socket-local frame, with identity child transform; inherit native normalization exactly once",
            alternate_route="Existing native-skin adapter; exact original eighteen-joint profile required",
            replaces_body_regions=False,
            gameplay_rules=None,
            mass_or_collision_override=None,
            consumer_catalogue_activated=False,
            modules=[
                {
                    k: m[k]
                    for k in (
                        "id",
                        "label",
                        "family",
                        "owner_region",
                        "parent_joint",
                        "socket_id",
                        "consumer_mount",
                        "design_intent",
                        "compatibility",
                        "geometry",
                        "attachment",
                        "runtime_attachment_scene",
                    )
                }
                for m in pack["modules"]
            ],
            companion_props="example/v2/props/StytchChamberV1: unchanged door/chest manifests and hinge clips; optional starter ZIP includes both packs",
        ),
    )
    cards = []
    for m in pack["modules"]:
        id = m["id"]
        dims = " × ".join(str(round(v * 100, 1)) for v in m["geometry"]["dimensions_m"])
        cards.append(
            f"""<article><img src="{id}-detail.png" data-id="{id}" alt="{html.escape(m['label'])}"><div><small>{html.escape(m['family'])}</small><h2>{html.escape(m['label'])}</h2><p>{html.escape(m['design_intent']['role'])}</p><small>{dims} cm · {m['geometry']['triangles']} triangles</small><p><a href="../{m['attachment']['file']}" download>Télécharger le GLB</a></p></div></article>"""
        )
    page = (
        """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Stytch · modules utilitaires</title><style>:root{color-scheme:dark;font:16px system-ui;background:#18282c;color:#f0f3ee}body{max-width:1180px;margin:auto;padding:28px}h1{font-size:clamp(28px,5vw,46px);margin-bottom:10px}p{line-height:1.55;color:#c5d5d2}nav{display:flex;gap:12px;margin:24px 0}button{font:inherit;padding:10px 16px;border:1px solid #5c8e86;border-radius:8px;background:#234b46;color:inherit;cursor:pointer}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px}article{background:#24373b;border-radius:14px;overflow:hidden}article img{width:100%;display:block}article div{padding:16px}article h2{font-size:20px;margin:6px 0}small{color:#abc4ba}a{color:#9fe0c6}.wide{width:100%;border-radius:14px;margin:16px 0}</style><h1>Huit modules pour l’exploration et le loot</h1><p>Deux outils, deux équipements de pieds, deux pièces de portage et deux protections. Chaque pièce possède son point d’attache et une source Blender éditable.</p><nav><button id="details">Pièces seules</button><button id="worn">Voir portées</button></nav><section class="grid">"""
        + "".join(cards)
        + """</section><h2>Ensemble et vue arrière</h2><img class="wide" src="complete.png" alt="Les huit équipements sur la référence"><img class="wide" src="accessories-back.png" alt="Le panier et le harnais vus de dos"><p><a href="../source.blend" download>Source Blender complète</a> · <a href="../consumer-intake.json">Fiche d’intégration</a></p><p><small>La référence portée est le modèle Stytch actuellement ciblé, 58BB. Ce pack ne remplace pas le nouveau skin 47BC. Les rôles indiquent les usages visés ; effets, poids, collisions et activation du catalogue restent à intégrer et qualifier dans Stytch.</small></p><script>for(const [id,suffix] of [['details','-detail'],['worn','']])document.getElementById(id).onclick=()=>{for(const image of document.querySelectorAll('[data-id]'))image.src=image.dataset.id+suffix+'.png';};</script></html>"""
    )
    (folder / "previews/index.html").write_text(page, encoding="utf-8", newline="\n")
    files = {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((folder / "previews").iterdir())
        if p.is_file()
    }
    write("preview-files.json", dict(schema_version=1, files=files))
    return pack
