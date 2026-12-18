"""
Envoie un numéro du Petit Parisien dans le projet Arkindex de pictoria-doc.

Usage : python3 code/envoi_arkindex.py 1940-10-09 [--sans-alto]

Crée, signés par un worker run utilisateur (supprimables d'un coup avec DestroyWorkerResults) :
  dossier « Le Petit Parisien 1940-10-09 » (+ métadonnées date, ARK, lien Gallica)
    page 1..n : image en résolution d'origine envoyée sur le serveur d'images Arkindex
      figure          zones <Illustration> de l'ALTO Gallica (+ légende et titre probables en métadonnées)
      figure_caption  bloc de texte relié comme légende d'une illustration
      title           bloc court en capitales
      plain_text      autres blocs de texte
    chaque bloc porte sa transcription OCR (texte ALTO, confiance moyenne des mots)

Le jeton API est lu dans .arkindex_token (jamais affiché).
"""
import os
import sys

import requests
from PIL import Image

import alto_arkindex as A

BASE = "https://pictoria-doc.huma-num.fr/api/v1"
FRONT = "https://pictoria-doc.huma-num.fr"
CORPUS = "3b552b87-800e-43b9-ab7f-f10ae3dea262"   # Hackathon Le Petit Parisien
RESUME_RUN = "Import Petit Parisien 1940 : pages Gallica + zones et texte ALTO (script envoi_arkindex.py)"

s = requests.Session()
s.headers["Authorization"] = "Token " + open(".arkindex_token").read().strip()


def api(methode, chemin, **kw):
    r = s.request(methode, BASE + chemin, timeout=300, **kw)
    if not r.ok:
        raise RuntimeError(f"{methode} {chemin} -> HTTP {r.status_code} : {r.text[:500]}")
    return r.json() if r.content else None


def worker_run():
    page = 1
    while True:
        r = api("GET", "/process/local/workers/", params={"page": page, "page_size": 100})
        for w in r["results"]:
            if w.get("summary") == RESUME_RUN:
                return w["id"]
        if not r.get("next"):
            break
        page += 1
    return api("POST", "/process/local/workers/create/", json={"summary": RESUME_RUN})["id"]


def envoyer_image(chemin_local, chemin_serveur):
    img = api("POST", "/image/", json={"path": chemin_serveur})
    with open(chemin_local, "rb") as f:
        put = requests.put(img["s3_put_url"], data=f, timeout=600)
    if not put.ok:
        raise RuntimeError(f"envoi S3 de {chemin_local} -> HTTP {put.status_code} : {put.text[:300]}")
    img = api("PATCH", f"/image/{img['id']}/", json={"status": "checked"})
    if img.get("status") != "checked":
        raise RuntimeError(f"image {img['id']} non validée par Arkindex : {img.get('status')}")
    return img


def type_bloc(b, legendes):
    if b["id"] in legendes:
        return "figure_caption"
    return "title" if A.est_titre(b) else "plain_text"


def valide(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return max(xs) - min(xs) >= 2 and max(ys) - min(ys) >= 2


def main(jour, avec_alto=True):
    ark = A.numeros_connus().get(jour)
    if not ark:
        sys.exit(f"{jour} : numéro inconnu dans issues_1940.xml")
    pages = sorted(int(f[5:7]) for f in os.listdir(os.path.join(A.DOSSIER_IMAGES, jour)) if f.endswith(".jpg"))
    if not pages:
        sys.exit(f"{jour} : aucune image dans {A.DOSSIER_IMAGES}/{jour}")
    nom = f"Le Petit Parisien {jour}"
    deja = api("GET", f"/corpus/{CORPUS}/elements/", params={"type": "folder", "name": nom, "page_size": 10})
    if any(e["name"] == nom for e in deja["results"]):
        sys.exit(f"Le dossier « {nom} » existe déjà dans le projet : rien n'est envoyé.")

    run = worker_run()
    dossier = api("POST", "/elements/create/", json={"type": "folder", "name": nom, "corpus": CORPUS, "worker_run_id": run})
    api("POST", f"/element/{dossier['id']}/metadata/bulk/", json={"worker_run_id": run, "metadata_list": [
        {"type": "date", "name": "Date de parution", "value": jour},
        {"type": "reference", "name": "ARK", "value": f"ark:/12148/{ark}"},
        {"type": "url", "name": "Gallica", "value": f"https://gallica.bnf.fr/ark:/12148/{ark}"},
    ]})
    print(f"dossier {nom} : {FRONT}/element/{dossier['id']}")

    bilan = {"pages": 0, "figure": 0, "figure_caption": 0, "title": 0, "plain_text": 0, "transcriptions": 0}
    for n in pages:
        local = os.path.join(A.DOSSIER_IMAGES, jour, f"page_{n:02d}.jpg")
        with Image.open(local) as im:
            larg, haut = im.size
        img = envoyer_image(local, f"petit-parisien/{ark}/f{n}.jpg")
        if (img["width"], img["height"]) != (larg, haut):
            raise RuntimeError(f"page {n} : Arkindex voit {img['width']}x{img['height']}, fichier {larg}x{haut}")
        page = api("POST", "/elements/create/", json={"type": "page", "name": str(n), "corpus": CORPUS,
                                                       "parent": dossier["id"], "image": img["id"], "worker_run_id": run})
        bilan["pages"] += 1
        print(f"  page {n} : image {larg}x{haut} validée, {FRONT}/element/{page['id']}")

        alto = os.path.join(A.DOSSIER_ALTO, jour, f"page_{n:02d}.xml")
        if not avec_alto or not os.path.exists(alto):
            continue
        p = A.lire_page(alto)
        if (p["largeur"], p["hauteur"]) != (larg, haut):
            raise RuntimeError(f"page {n} : ALTO {p['largeur']}x{p['hauteur']} ≠ image {larg}x{haut}")
        liens = A.relier(p, premiere_page=(n == 1))
        legendes = {l["legende"] for l in liens.values() if l["legende"]}
        blocs = {b["id"]: b for b in p["blocs"]}

        a_creer = []   # (élément, objet ALTO)
        for il in p["illustrations"]:
            poly = A.polygone(il["rect"], larg, haut)
            if valide(poly):
                nom_il = "bandeau-titre" if liens[il["id"]]["role"] == "bandeau-titre" else il["id"].split("_")[-1]
                a_creer.append(({"name": nom_il, "type": "figure", "polygon": poly}, il))
        for b in p["blocs"]:
            poly = A.polygone(b["rect"], larg, haut)
            if valide(poly):
                a_creer.append(({"name": b["id"].split("_")[-1], "type": type_bloc(b, legendes), "polygon": poly}, b))

        crees = api("POST", f"/element/{page['id']}/children/bulk/",
                    json={"worker_run_id": run, "elements": [e for e, _ in a_creer]})
        ids = {obj["id"]: c["id"] for (_, obj), c in zip(a_creer, crees)}
        for e, _ in a_creer:
            bilan[e["type"]] += 1

        transcriptions = [{"element_id": ids[b["id"]], "text": b["texte"],
                           "confidence": min(1.0, max(0.0, b["confiance"] if b["confiance"] is not None else 0.5))}
                          for b in p["blocs"] if b["id"] in ids]
        for i in range(0, len(transcriptions), 500):
            api("POST", "/transcription/bulk/", json={"worker_run_id": run, "transcriptions": transcriptions[i:i + 500]})
        bilan["transcriptions"] += len(transcriptions)

        for il in p["illustrations"]:
            l = liens[il["id"]]
            meta = [{"type": "text", "name": libelle, "value": blocs[l[cle]]["texte"]}
                    for cle, libelle in (("legende", "Légende probable"), ("titre", "Titre au-dessus")) if l[cle]]
            if meta and il["id"] in ids:
                api("POST", f"/element/{ids[il['id']]}/metadata/bulk/", json={"worker_run_id": run, "metadata_list": meta})
        print(f"    {sum(1 for e, _ in a_creer if e['type'] == 'figure')} figures, {len(a_creer)} zones, "
              f"{len(transcriptions)} transcriptions")

    print("bilan:", bilan)
    print(f"worker run (pour tout supprimer si besoin) : {run}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(f"Usage : python3 {sys.argv[0]} AAAA-MM-JJ [--sans-alto]")
    main(args[0], avec_alto="--sans-alto" not in sys.argv)
