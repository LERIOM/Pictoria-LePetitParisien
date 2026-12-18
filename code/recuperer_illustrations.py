"""
Récupère depuis Arkindex les illustrations (éléments `figure`) d'un numéro, découpées
en résolution d'origine par le serveur d'images d'Arkindex, avec leur contexte.

Usage : python3 code/recuperer_illustrations.py 1940-10-09
        python3 code/recuperer_illustrations.py 1940-10-08 --local   numéro absent d'Arkindex au format du pipeline
                                                                (8 octobre, importé en PDF) : découpe locale
                                                                d'après l'ALTO Gallica et la page d'origine

Sortie : illustrations_arkindex/<date>/
  p<page>_<nom>.jpg   l'illustration découpée
  index.json          pour chaque image : élément Arkindex, page, polygone, légende et titre probables
"""
import json
import os
import sys

import requests

BASE = "https://pictoria-doc.huma-num.fr/api/v1"
FRONT = "https://pictoria-doc.huma-num.fr"
CORPUS = "3b552b87-800e-43b9-ab7f-f10ae3dea262"
SORTIE = "illustrations_arkindex"

s = requests.Session()
s.headers["Authorization"] = "Token " + open(".arkindex_token").read().strip()


def api(chemin, **params):
    r = s.get(BASE + chemin, params=params, timeout=120)
    r.raise_for_status()
    return r.json()


def tout(chemin, **params):
    page, out = 1, []
    while True:
        j = api(chemin, page=page, page_size=500, **params)
        out += j["results"]
        if not j.get("next"):
            return out
        page += 1


def main(jour):
    nom = f"Le Petit Parisien {jour}"
    dossiers = [e for e in api(f"/corpus/{CORPUS}/elements/", type="folder", name=nom)["results"] if e["name"] == nom]
    if not dossiers:
        sys.exit(f"Pas de dossier « {nom} » dans Arkindex : envoie d'abord le numéro (envoi_arkindex.py).")
    dossier = dossiers[0]["id"]
    pages = {p["id"]: p["name"] for p in tout(f"/elements/{dossier}/children/", type="page")}
    sortie = os.path.join(SORTIE, jour)
    os.makedirs(sortie, exist_ok=True)
    index = []
    for page_id, page_nom in sorted(pages.items(), key=lambda kv: int(kv[1])):
        for fig in tout(f"/elements/{page_id}/children/", type="figure", with_metadata="true"):
            meta = {m["name"]: m["value"] for m in (fig.get("metadata") or [])}
            fichier = f"p{int(page_nom)}_{fig['name']}.jpg"
            chemin = os.path.join(sortie, fichier)
            if not os.path.exists(chemin):
                r = requests.get(fig["zone"]["url"], timeout=120)
                r.raise_for_status()
                with open(chemin + ".part", "wb") as f:
                    f.write(r.content)
                os.replace(chemin + ".part", chemin)
            index.append({
                "fichier": fichier, "page": int(page_nom), "nom": fig["name"],
                "element": f"{FRONT}/element/{fig['id']}", "iiif": fig["zone"]["url"],
                "polygone": fig["zone"]["polygon"],
                "legende_probable": meta.get("Légende probable"), "titre_au_dessus": meta.get("Titre au-dessus"),
            })
    with open(os.path.join(sortie, "index.json"), "w") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print(f"{len(index)} illustrations -> {sortie}/ (index.json pour les légendes)")


def main_local(jour, sortie_racine=SORTIE):
    import glob
    from PIL import Image
    import alto_arkindex as A
    sortie = os.path.join(sortie_racine, jour)
    os.makedirs(sortie, exist_ok=True)
    index = []
    for chemin_alto in sorted(glob.glob(os.path.join("alto_1940", jour, "page_*.xml"))):
        n = int(os.path.basename(chemin_alto)[5:7])
        page = A.lire_page(chemin_alto)
        liens = A.relier(page, premiere_page=(n == 1))
        blocs = {b["id"]: b for b in page["blocs"]}
        with Image.open(os.path.join("petit_parisien_1940", jour, f"page_{n:02d}.jpg")) as im:
            for il in page["illustrations"]:
                lien = liens[il["id"]]
                nom = "bandeau-titre" if lien["role"] == "bandeau-titre" else il["id"].split("_")[-1]   # PAG_1_IL000002
                fichier = f"p{n}_{nom}.jpg"
                poly = A.polygone(il["rect"], im.width, im.height)
                chemin = os.path.join(sortie, fichier)
                if not os.path.exists(chemin):
                    im.crop((poly[0][0], poly[0][1], poly[2][0], poly[2][1])).save(chemin, "JPEG", quality=92)
                index.append({
                    "fichier": fichier, "page": n, "nom": nom, "element": None, "iiif": None, "polygone": poly,
                    "legende_probable": blocs[lien["legende"]]["texte"] if lien["legende"] else None,
                    "titre_au_dessus": blocs[lien["titre"]]["texte"] if lien["titre"] else None,
                    "source": "découpé localement depuis l'ALTO (numéro importé en PDF dans Arkindex)",
                })
    with open(os.path.join(sortie, "index.json"), "w") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print(f"{len(index)} illustrations découpées localement -> {sortie}/")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(f"Usage : python3 {sys.argv[0]} AAAA-MM-JJ [--local]")
    (main_local if "--local" in sys.argv else main)(args[0])
