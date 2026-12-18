"""
Toute la chaîne, des pages de Gallica au tableur des Archives nationales enrichi, en une commande.

  python code/pipeline.py                  état de chaque étape (rien n'est lancé)
  python code/pipeline.py lancer           lance, dans l'ordre, les étapes qui ne sont pas faites
  python code/pipeline.py lancer fiches    relance à partir d'une étape (et toutes les suivantes)

Chaque étape a un test « fait » sur ses fichiers de sortie : relancer ne refait que ce qui manque.

  1. pages          petit_parisien_1940.py tuiles      pages en résolution d'origine (Gallica, openapi.bnf.fr)
  2. alto           alto_1940.py                       OCR ALTO de Gallica avec les positions
  3. arkindex       envoi_arkindex.py <date>           un dossier par numéro dans Arkindex
  4. illustrations  recuperer_illustrations.py <date>  illustrations découpées (Arkindex, ou ALTO en local)
  5. similarite     similarite.py                      originaux LOT_1 retrouvés dans le journal (DINOv2 + SIFT)
  6. fiches         contexte_v2.py tout                fiche de contexte de chaque photo publiée (Claude)
  7. ocr_arkindex   ocr_arkindex.py lancer/recuperer   OCR LightOn des zones de contexte (GPU Arkindex)
  8. controle       contexte_v2.py recontroler         citations vérifiées avec l'OCR Arkindex en plus
  9. visuel         description_visuelle.py tout       description visuelle des négatifs non publiés (Claude)
 10. excel          excel_descriptions.py              tableur LOT_1 enrichi
Coût Claude d'une chaîne complète sur LOT_1 : ~18 $ (fiches) + ~7 $ (descriptions visuelles).
"""
import datetime as dt
import glob
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
PY = sys.executable
DEBUT, FIN = "1940-10-08", "1940-12-31"
SANS_DOSSIER_ARKINDEX = {"1940-10-08": "importé en PDF par l'équipe : illustrations découpées en local"}


def chemin(*p):
    return os.path.join(RACINE, *p)


def charger(*p, defaut=None):
    c = chemin(*p)
    return json.load(open(c)) if os.path.exists(c) else defaut


def dates():
    r = ET.parse(chemin("issues_1940.xml")).getroot()
    tout = ((dt.date(1940, 1, 1) + dt.timedelta(days=int(i.get("dayOfYear")) - 1)).isoformat() for i in r.iter("issue"))
    return sorted(d for d in tout if DEBUT <= d <= FIN)


def lancer_cmd(*args):
    print("  $", " ".join(os.path.relpath(a, RACINE) if a.startswith(RACINE) else a for a in args), flush=True)
    subprocess.run([PY, *args], cwd=RACINE, check=True)


# ---------------------------------------------------------------- tests « fait » : (fait ?, détail)

def etat_pages():
    manque = [d for d in dates() if not glob.glob(chemin("petit_parisien_1940", d, "page_*.jpg"))]
    return not manque, f"{len(dates()) - len(manque)}/{len(dates())} numéros"


def etat_alto():
    manque = [d for d in dates() if len(glob.glob(chemin("alto_1940", d, "page_*.xml")))
              < len(glob.glob(chemin("petit_parisien_1940", d, "page_*.jpg"))) or not glob.glob(chemin("alto_1940", d, "*.xml"))]
    return not manque, f"{len(dates()) - len(manque)}/{len(dates())} numéros"


def dossiers_arkindex():
    import ocr_arkindex as O
    s = O.session()
    noms, page = set(), 1
    while True:
        r = O.api(s, "GET", f"/corpus/{O.CORPUS}/elements/", params={"type": "folder", "top_level": "true",
                                                                       "page_size": 500, "page": page})
        noms |= {e["name"] for e in r["results"]}
        if not r.get("next"):
            return noms
        page += 1


def etat_arkindex():
    try:
        noms = dossiers_arkindex()
    except SystemExit as ex:
        return False, f"Arkindex injoignable ({ex})"
    manque = [d for d in dates() if f"Le Petit Parisien {d}" not in noms and d not in SANS_DOSSIER_ARKINDEX]
    return not manque, f"{len(dates()) - len(manque)}/{len(dates())} numéros (dont {len(SANS_DOSSIER_ARKINDEX)} en PDF)"


def etat_illustrations():
    manque = [d for d in dates() if not os.path.exists(chemin("illustrations_arkindex", d, "index.json"))]
    n = sum(len(charger("illustrations_arkindex", d, "index.json", defaut=[])) for d in dates())
    return not manque, f"{len(dates()) - len(manque)}/{len(dates())} numéros, {n} illustrations"


def etat_similarite():
    res = chemin("similarite_out", "resultats.json")
    if not os.path.exists(res):
        return False, "pas encore calculée"
    plus_recent = max(os.path.getmtime(p) for p in glob.glob(chemin("illustrations_arkindex", "*", "index.json")))
    b = charger("similarite_out", "resultats.json")["bilan"]
    a_jour = os.path.getmtime(res) >= plus_recent
    return a_jour, f"{b['originaux_retrouves']} originaux sur {b['originaux']} retrouvés, {b['paires_validees']} paires" + \
        ("" if a_jour else " (illustrations plus récentes : à refaire)")


def publications():
    res = charger("similarite_out", "resultats.json", defaut={"originaux": []})
    return {f"{o['id']}|{p['illustration']}" for o in res["originaux"] for p in o["publications"]}


def etat_fiches():
    f = charger("contexte_v2", "fiches.json", defaut={})
    manque = publications() - set(f)
    return not manque, f"{len(publications()) - len(manque)}/{len(publications())} fiches"


def etat_ocr_arkindex():
    e = charger("contexte_v2", "ocr_arkindex.json", defaut={"zones": {}})
    f = charger("contexte_v2", "fiches.json", defaut={})
    sans_page = [k for k in f if f[k]["date_publication"] in SANS_DOSSIER_ARKINDEX]
    faites = sum(1 for z in e["zones"].values() if z.get("texte"))
    attendues = len(f) - len(sans_page)
    return faites >= attendues and attendues > 0, f"{faites}/{attendues} zones transcrites" + \
        (f" ({len(sans_page)} du 8 octobre hors Arkindex)" if sans_page else "")


def etat_controle():
    f = charger("contexte_v2", "fiches.json", defaut={})
    e = charger("contexte_v2", "ocr_arkindex.json", defaut={"zones": {}})
    avec_ocr = {k for k, z in e["zones"].items() if z.get("texte")}
    manque = [k for k in avec_ocr if k in f and not f[k].get("controle_ocr_arkindex")]
    return not manque and bool(avec_ocr), f"{len(avec_ocr) - len(manque)}/{len(avec_ocr)} fiches contrôlées avec l'OCR Arkindex"


def etat_visuel():
    publies = {v["original"] for v in charger("contexte_v2", "fiches.json", defaut={}).values()}
    tous = {os.path.basename(p)[:-4] for p in glob.glob(chemin("LOT_1", "*.jpg"))}
    d = charger("contexte_v2", "descriptions_visuelles.json", defaut={})
    manque = (tous - publies) - set(d)
    return not manque, f"{len(tous - publies) - len(manque)}/{len(tous - publies)} négatifs non publiés décrits"


def etat_excel():
    import excel_descriptions as X
    if not os.path.exists(X.SORTIE):
        return False, "pas encore écrit"
    sources = [chemin("contexte_v2", "fiches.json"), chemin("contexte_v2", "descriptions_visuelles.json"),
               chemin("contexte_v2", "validations.json")]      # décisions de relecture (page /valider)
    a_jour = all(os.path.getmtime(X.SORTIE) >= os.path.getmtime(s) for s in sources if os.path.exists(s))
    return a_jour, os.path.relpath(X.SORTIE, RACINE) + ("" if a_jour else " (sources plus récentes : à refaire)")


# ---------------------------------------------------------------- actions

def faire_arkindex():
    noms = dossiers_arkindex()
    for d in dates():
        if f"Le Petit Parisien {d}" not in noms and d not in SANS_DOSSIER_ARKINDEX:
            lancer_cmd(chemin("code", "envoi_arkindex.py"), d)


def faire_illustrations():
    for d in dates():
        if not os.path.exists(chemin("illustrations_arkindex", d, "index.json")):
            lancer_cmd(chemin("code", "recuperer_illustrations.py"), d, *(["--local"] if d in SANS_DOSSIER_ARKINDEX else []))


def faire_ocr_arkindex():
    """Lance LightOn par lots (Arkindex coupe une tâche après 2 h), attend la fin de chaque lot (vérification
    toutes les 2 min), récupère le texte, et recommence tant qu'il manque des zones."""
    import ocr_arkindex as O
    s = O.session()

    def manquantes():
        return sum(1 for z in charger("contexte_v2", "ocr_arkindex.json", defaut={"zones": {}})["zones"].values()
                   if not z.get("texte"))

    lance_ici = None
    while True:
        e = charger("contexte_v2", "ocr_arkindex.json", defaut={})
        etat = O.api(s, "GET", f"/process/{e['process']}/")["state"] if e.get("process") else None
        if etat in O.FINIS:
            avant = manquantes()
            lancer_cmd(chemin("code", "ocr_arkindex.py"), "recuperer")
            if e["process"] == lance_ici and manquantes() == avant and not etat_ocr_arkindex()[0]:
                raise SystemExit(f"le traitement LightOn a fini en état « {etat} » sans rien transcrire : "
                                 f"voir https://pictoria-doc.huma-num.fr/process/{e['process']}")
        if etat_ocr_arkindex()[0]:
            return
        if etat not in ("unscheduled", "pending", "running"):
            lancer_cmd(chemin("code", "ocr_arkindex.py"), "lancer")
            lance_ici = charger("contexte_v2", "ocr_arkindex.json")["process"]
        print(f"  LightOn : {manquantes()} zones à transcrire, nouvelle vérification dans 2 min", flush=True)
        time.sleep(120)


ETAPES = [
    ("pages", etat_pages, lambda: lancer_cmd(chemin("code", "petit_parisien_1940.py"), "tuiles")),
    ("alto", etat_alto, lambda: lancer_cmd(chemin("code", "alto_1940.py"))),
    ("arkindex", etat_arkindex, faire_arkindex),
    ("illustrations", etat_illustrations, faire_illustrations),
    ("similarite", etat_similarite, lambda: lancer_cmd(chemin("code", "similarite.py"), "--planches")),
    ("fiches", etat_fiches, lambda: lancer_cmd(chemin("code", "contexte_v2.py"), "tout")),
    ("ocr_arkindex", etat_ocr_arkindex, faire_ocr_arkindex),
    ("controle", etat_controle, lambda: lancer_cmd(chemin("code", "contexte_v2.py"), "recontroler")),
    ("visuel", etat_visuel, lambda: lancer_cmd(chemin("code", "description_visuelle.py"), "tout")),
    ("excel", etat_excel, lambda: lancer_cmd(chemin("code", "excel_descriptions.py"))),
]


def afficher():
    for i, (nom, etat, _) in enumerate(ETAPES, 1):
        fait, detail = etat()
        print(f"{i:>2}. {'fait   ' if fait else 'à faire'}  {nom:<14} {detail}")


def lancer(depuis=None):
    noms = [e[0] for e in ETAPES]
    if depuis and depuis not in noms:
        raise SystemExit(f"étape inconnue « {depuis} » : {', '.join(noms)}")
    forcer = set(noms[noms.index(depuis):]) if depuis else set()
    for i, (nom, etat, faire) in enumerate(ETAPES, 1):
        fait, detail = etat()
        if fait and nom not in forcer:
            print(f"{i:>2}. {nom} : déjà fait ({detail})")
            continue
        print(f"{i:>2}. {nom} : en cours", flush=True)
        faire()
        print(f"    {nom} : {etat()[1]}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["lancer"]:
        lancer(sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        afficher()
