"""
Tous les chiffres de la présentation, recalculés depuis les sorties du pipeline (presentation/chiffres.json).

Usage : .venv/bin/python presentation/chiffres.py
"""
import collections
import glob
import json
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "code"))
import alto_arkindex as A  # noqa: E402


def lire(*p, defaut=None):
    c = os.path.join(RACINE, *p)
    return json.load(open(c)) if os.path.exists(c) else defaut


def main():
    c = {}
    inv = A.lire_lot1()
    jpg = {os.path.basename(p) for p in glob.glob(os.path.join(RACINE, "LOT_1", "*.jpg"))}
    c["lignes_inventaire"] = len(inv)
    c["negatifs"] = len(jpg)
    c["inventaire_generique"] = sum(1 for x in inv if (x["description"] or "").strip() == "Prise de vue des photographes du Petit Parisien")
    c["inventaire_date"] = sum(1 for x in inv if x["date"])
    c["image_absente"] = [x["fichier"] for x in inv if x["fichier"] not in jpg]

    dates = sorted(os.listdir(os.path.join(RACINE, "petit_parisien_1940")))
    c["numeros"] = len([d for d in dates if d.startswith("1940")])
    c["pages"] = len(glob.glob(os.path.join(RACINE, "petit_parisien_1940", "1940-*", "page_*.jpg")))
    c["illustrations_decoupees"] = sum(len(lire("illustrations_arkindex", d, "index.json", defaut=[])) for d in dates)

    r = lire("similarite_out", "resultats.json")
    c["similarite"] = r["bilan"]
    c["dates_archivistes"] = {"datees": r["evaluation"]["originaux_dates_dans_la_periode"],
                              "bon_jour": r["evaluation"]["retrouves_le_bon_jour"]}

    fiches = lire("contexte_v2", "fiches.json")
    fi = [f["fiche"] for f in fiches.values()]
    c["fiches"] = {"total": len(fiches), "originaux": len({f["original"] for f in fiches.values()}),
                   "evenement": sum(1 for f in fi if f["evenement"]["valeur"]),
                   "lieu": sum(1 for f in fi if f["lieu"]["valeur"]),
                   "date": sum(1 for f in fi if f["date_evenement"]["valeur"]),
                   "personnes": sum(1 for f in fi if f["personnes"]),
                   "retires": sum(1 for f in fiches.values() if f["retires"]),
                   "contexte_article": sum(1 for f in fi if f.get("contexte_article")),
                   "controle_ocr_arkindex": sum(1 for f in fiches.values() if f.get("controle_ocr_arkindex")),
                   "cout": round(sum(f["cout_dollars"] for f in fiches.values()), 2)}

    ev = lire("tests", "reference", "evaluation_v2.json")["bilan"]
    tot = lambda champ, k: sum(ev[g][champ][k] for g in ev)
    c["reference"] = {
        "photos": sum(ev[g]["photos"] for g in ev),
        "affirmations_fausses": sum(ev[g]["affirmations_fausses"] for g in ev),
        "personnes_justes": sum(ev[g]["personnes_justes"] for g in ev),
        "personnes_ref": sum(ev[g]["personnes_ref"] for g in ev),
        "personnes_en_trop": sum(ev[g]["personnes_en_trop"] for g in ev),
        "cer_legende_test": ev["test"]["cer_legende_moyen"],
        **{f"{champ}_{k}": tot(champ, k) for champ in ("evenement", "lieu", "date") for k in ("correct", "vide_ok", "faux", "en_trop")}}

    o = lire("tests", "reference", "ocr_zones.json")["mesure"]
    c["ocr_legendes"] = {m: round(100 * sum(l[m] for l in o if m in l) / len([l for l in o if m in l]), 1)
                         for m in ("gallica", "lighton", "claude")}
    c["ocr_arkindex"] = lire("contexte_v2", "mesure_ocr_arkindex.json", defaut={})
    z = lire("contexte_v2", "ocr_arkindex.json", defaut={"zones": {}})["zones"]
    c["ocr_arkindex_zones"] = {"creees": len(z), "transcrites": sum(1 for v in z.values() if v.get("texte"))}

    vis = lire("contexte_v2", "descriptions_visuelles.json", defaut={})
    evv = lire("tests", "reference", "evaluation_visuelle.json", defaut={})
    c["visuel"] = {"decrits": len(vis), "alertes": sum(1 for v in vis.values() if v["alertes"]),
                   "cout": round(sum(v["cout_dollars"] for v in vis.values()), 2),
                   "reference_correct": sum(1 for v in evv.values() if v.get("juge", {}).get("verdict") == "correct"),
                   "reference_total": len(evv),
                   "avec_texte_lisible": sum(1 for v in vis.values() if v["texte_lisible"])}

    import excel_descriptions as X
    import openpyxl
    if os.path.exists(X.SORTIE):
        ws = openpyxl.load_workbook(X.SORTIE, read_only=True).active
        sources = collections.Counter()
        entetes = None
        for ligne in ws.iter_rows(min_row=11, values_only=True):
            if entetes is None:
                entetes = list(ligne)
                i = entetes.index("Source et fiabilité")
                continue
            s = ligne[i] or ""
            sources["journal" if s.startswith("Publiée") else "seance" if "voisin" in s else
                    "visuel" if "visuelle" in s else "absente" if "absente" in s else "vide" if not s else "autre"] += 1
        sources.pop("vide", None)
        c["excel"] = dict(sources)
        # exemples pour la diapositive du tableur : une ligne par niveau de source
        lignes = {}
        for ligne in ws.iter_rows(min_row=13, values_only=True):
            f = ligne[entetes.index("Nommage fichiers de lecture\n(JPEG)")] if "Nommage fichiers de lecture\n(JPEG)" in entetes else None
            if f:
                lignes[f[10:16]] = {"description": ligne[entetes.index("Description (Pictoria)")],
                                    "source": ligne[i], "lieu": ligne[entetes.index("Lieu de la prise de vue")],
                                    "date": ligne[entetes.index("Date de la prise de vue")]}
        visuel_seul = next(n for n in ("000199", "000075", "000292") if "visuelle seule" in (lignes[n]["source"] or ""))
        c["exemples"] = {"journal": {"no": "000380", **lignes["000380"]}, "seance": {"no": "000345", **lignes["000345"]},
                         "visuel": {"no": visuel_seul, **lignes[visuel_seul]}}
    vis345 = vis.get("FRAN_0568_000345_L")
    if vis345:
        c["visuel_345"] = vis345
    import subprocess
    sortie = subprocess.run([sys.executable, os.path.join(RACINE, "code", "pipeline.py")], cwd=RACINE, capture_output=True, text=True)
    c["pipeline"] = sortie.stdout.rstrip().splitlines()
    json.dump(c, open(os.path.join(RACINE, "presentation", "chiffres.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(c, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
