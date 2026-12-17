"""
Récupère depuis Arkindex les illustrations (éléments `figure`) d'un numéro, découpées
en résolution d'origine par le serveur d'images d'Arkindex, avec leur contexte.

Usage : python3 recuperer_illustrations.py 1940-10-09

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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"Usage : python3 {sys.argv[0]} AAAA-MM-JJ")
    main(sys.argv[1])
