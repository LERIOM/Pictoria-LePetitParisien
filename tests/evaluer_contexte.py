"""
Évalue les fiches de contexte_v2 contre la base de référence (tests/reference/descriptions_reference.json).

  python tests/evaluer_contexte.py           mesures automatiques + juge (Claude) sur les champs rédigés
  python tests/evaluer_contexte.py sans-juge mesures automatiques seulement (gratuit)

Mesures automatiques : erreurs de caractères sur la légende relue, date de l'événement, personnes.
Juge : événement, lieu, légende de cette photo, description (correct / partiel / manquant / faux…),
et liste des affirmations fausses de la description. Sortie : tests/reference/evaluation_v2.json
"""
import json
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "code"))
sys.path.insert(0, os.path.join(RACINE, "tests"))
import alto_arkindex as A  # noqa: E402
from ocr_zones import cer_meilleure_fenetre  # noqa: E402

REF = os.path.join(RACINE, "tests", "reference", "descriptions_reference.json")
FICHES = os.path.join(RACINE, "contexte_v2", "fiches.json")
SORTIE = os.path.join(RACINE, "tests", "reference", "evaluation_v2.json")
VERDICTS = ["correct", "partiel", "manquant", "vide_ok", "en_trop", "faux"]

SCHEMA_JUGE = {
    "type": "object", "additionalProperties": False,
    "required": ["evenement", "lieu", "legende_de_cette_photo", "description", "affirmations_fausses",
                 "affirmations_non_verifiables"],
    "properties": {
        **{c: {"type": "object", "additionalProperties": False, "required": ["verdict", "explication"],
               "properties": {"verdict": {"type": "string", "enum": VERDICTS}, "explication": {"type": "string"}}}
           for c in ("evenement", "lieu", "legende_de_cette_photo", "description")},
        "affirmations_fausses": {"type": "array", "items": {"type": "string"}},
        "affirmations_non_verifiables": {"type": "array", "items": {"type": "string"}},
    },
}

CONSIGNE_JUGE = """Tu compares une notice produite automatiquement à la notice de référence, rédigée et vérifiée à la main, de la même photographie. Juge le fond, pas la formulation.
Verdicts par champ :
- correct : même information (plus précise ou plus générale sans rien contredire, si l'essentiel y est) ;
- partiel : une partie juste, une partie importante manque ;
- manquant : vide alors que la référence a une valeur sûre ;
- vide_ok : vide, et la référence est vide ou incertaine ;
- en_trop : valeur donnée alors que la référence n'en a pas, sans la contredire ;
- faux : contredit la référence ou ses remarques.
Les remarques de la référence font foi (ce qui est incertain, ce qu'il ne faut pas affirmer).
Puis liste les affirmations de la description automatique qui sont fausses au regard de la référence (affirmations_fausses), et celles qui ne figurent pas dans la référence sans la contredire (affirmations_non_verifiables). Les détails purement visuels compatibles avec « ce qu'on voit » ne sont ni faux ni non vérifiables."""


def noms(personnes):
    """Noms de famille (dernier mot significatif) d'une liste de personnes."""
    out = set()
    for p in personnes:
        mots = [m for m in A.normaliser(p["nom"]) if len(m) >= 3 and m not in {"mme", "mmes", "mlle", "comte", "the"}]
        if mots:
            out.add(mots[-1])
    return out


def mesures_auto(r, f):
    p = f["fiche"]
    d_ref, d_v2 = r["date_evenement"], p["date_evenement"]["valeur"]
    if d_ref == d_v2:
        date = "correct" if d_ref else "vide_ok"
    elif d_v2 is None:
        date = "manquant"
    elif d_ref is None:
        date = "en_trop"
    else:
        date = "faux"
    nr, nv = noms(r["personnes"]), noms(p["personnes"])
    return {
        "cer_legende": cer_meilleure_fenetre(r["legende_imprimee"], " ".join(
            t for t in (f["lecture"].get("texte_dans_image"), f["lecture"].get("legende")) if t)),
        "date": date, "date_ref": d_ref, "date_v2": d_v2,
        "personnes_ref": sorted(nr), "personnes_v2": sorted(nv),
        "personnes_justes": len(nr & nv), "personnes_en_trop": sorted(nv - nr), "personnes_manquantes": sorted(nr - nv),
    }


def juger(client, couts, r, f):
    from contexte_v2 import appel
    ref = {k: r[k] for k in ("legende_de_cette_photo", "titre_article", "evenement", "lieu", "date_evenement",
                             "personnes", "description", "ce_qu_on_voit", "remarques")}
    p = f["fiche"]
    auto = {"legende_de_cette_photo": p["legende_de_cette_photo"], "titre_article": p["titre_article"],
            "evenement": p["evenement"]["valeur"], "lieu": p["lieu"]["valeur"],
            "date_evenement": p["date_evenement"]["valeur"], "personnes": p["personnes"],
            "description": p["description"]}
    return appel(client, couts, max_tokens=6000, system=CONSIGNE_JUGE,
                 output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA_JUGE}},
                 messages=[{"role": "user", "content": f"NOTICE DE RÉFÉRENCE :\n{json.dumps(ref, ensure_ascii=False, indent=1)}"
                                                       f"\n\nNOTICE AUTOMATIQUE :\n{json.dumps(auto, ensure_ascii=False, indent=1)}"}])


def main(avec_juge=True):
    ref = json.load(open(REF))
    fiches = {f["original"]: f for f in json.load(open(FICHES)).values()}
    ancien = json.load(open(SORTIE)) if os.path.exists(SORTIE) else {}
    client, couts = None, []
    if avec_juge:
        import anthropic
        client = anthropic.Anthropic()
    lignes = []
    for r in ref:
        f = fiches.get(r["original"])
        if not f:
            continue
        l = {"original": r["original"], "groupe": r["groupe"], **mesures_auto(r, f)}
        if avec_juge:
            l["juge"] = juger(client, couts, r, f)
        elif r["original"] in ancien.get("lignes", {}):
            l["juge"] = ancien["lignes"][r["original"]].get("juge")
        lignes.append(l)

    print(f"{'original':8} {'gr.':4} {'légende':>8} {'date':9} {'personnes':22} {'événement':9} {'lieu':9} {'descr.':9} faux")
    for l in lignes:
        j = l.get("juge") or {}
        v = lambda c: (j.get(c) or {}).get("verdict", "-")
        pers = f"{l['personnes_justes']}/{len(l['personnes_ref'])}" + (f" +{','.join(l['personnes_en_trop'])}" if l["personnes_en_trop"] else "")
        print(f"{l['original'][10:16]:8} {l['groupe']:4} {l['cer_legende']:>8.0%} {l['date']:9} {pers:22} {v('evenement'):9} {v('lieu'):9} "
              f"{v('description'):9} {len(j.get('affirmations_fausses', []))}")
    bilan = {}
    for g in ("dev", "test"):
        ls = [l for l in lignes if l["groupe"] == g]
        if not ls:
            continue
        compte = lambda c: {v: sum(1 for l in ls if ((l.get("juge") or {}).get(c) or {}).get("verdict") == v) for v in VERDICTS}
        bilan[g] = {
            "photos": len(ls),
            "cer_legende_moyen": round(sum(l["cer_legende"] for l in ls) / len(ls), 3),
            "date": {v: sum(1 for l in ls if l["date"] == v) for v in VERDICTS},
            "personnes_justes": sum(l["personnes_justes"] for l in ls),
            "personnes_ref": sum(len(l["personnes_ref"]) for l in ls),
            "personnes_en_trop": sum(len(l["personnes_en_trop"]) for l in ls),
            **{c: compte(c) for c in ("evenement", "lieu", "legende_de_cette_photo", "description")},
            "affirmations_fausses": sum(len((l.get("juge") or {}).get("affirmations_fausses", [])) for l in ls),
        }
        b = bilan[g]
        print(f"\n[{g}] {len(ls)} photos · légende {b['cer_legende_moyen']:.1%} de caractères faux · "
              f"personnes {b['personnes_justes']}/{b['personnes_ref']} (+{b['personnes_en_trop']} en trop) · "
              f"affirmations fausses {b['affirmations_fausses']}")
        for c in ("date", "evenement", "lieu", "legende_de_cette_photo", "description"):
            print(f"   {c:24}", " ".join(f"{v}={n}" for v, n in b[c].items() if n))
    json.dump({"bilan": bilan, "lignes": {l["original"]: l for l in lignes}, "cout_juge_dollars": round(sum(couts), 3)},
              open(SORTIE, "w"), ensure_ascii=False, indent=1)
    if couts:
        print(f"\njuge : {sum(couts):.2f} $")


if __name__ == "__main__":
    main(avec_juge="sans-juge" not in sys.argv)
