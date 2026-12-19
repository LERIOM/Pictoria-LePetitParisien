"""
OCR Arkindex (modèle LightOn, GPU de la ferme Pictoria) des zones de contexte des photos publiées.

Chaque zone (photo + légende + titre + début d'article, calculée par contexte_v2.py) devient un élément
« text_zone » enfant de sa page dans Arkindex ; LightOn la transcrit. Le texte obtenu sert de preuve
indépendante de Claude pour vérifier les citations des fiches (contexte_v2.py, sources_de).

  python code/ocr_arkindex.py lancer      crée les zones manquantes et lance LightOn
  python code/ocr_arkindex.py etat        état du traitement dans Arkindex
  python code/ocr_arkindex.py recuperer   récupère les transcriptions (contexte_v2/ocr_arkindex.json)

Pourquoi des zones et pas les pages entières : une page (3432 x 4800 px) ramenée aux 2048 px du modèle
devient illisible, et LightOn lit ~35 jetons/s sur l'unique GPU : les 338 pages en morceaux prendraient
~30 h. Les zones des 111 publications prennent ~1 h.
"""
import json
import os
import sys
import time

import requests
from PIL import Image

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
FICHES = os.path.join(RACINE, "contexte_v2", "fiches.json")
ETAT = os.path.join(RACINE, "contexte_v2", "ocr_arkindex.json")
BASE = "https://pictoria-doc.huma-num.fr/api/v1"
CORPUS = "3b552b87-800e-43b9-ab7f-f10ae3dea262"
LIGHTON = "518e5a1f-e3c0-4575-aaee-7f5aba7cb4db"                # LightOnOCR-3-4B (version du 17/12/2026)
CONFIGURATION = "5b13ddf6-e850-42c1-a815-fd08a3960547"          # transcription seule, image <= 2048 px
FERME = "23cd1738-cfac-4927-ae5d-7a3741708643"
PAR_TRAITEMENT = 60     # Arkindex coupe une tâche après 2 h ; une zone prend de 50 s à 3 min sur le GPU
FINIS = ("completed", "cancelled", "failed", "error", "stopped")


def session():
    s = requests.Session()
    s.headers["Authorization"] = "Token " + open(os.path.join(RACINE, ".arkindex_token")).read().strip()
    return s


def api(s, methode, chemin, **kw):
    for essai in range(4):
        r = s.request(methode, BASE + chemin, timeout=120, **kw)
        if r.status_code in (429, 502, 503, 504):
            time.sleep(5 * (essai + 1))
            continue
        if not r.ok:
            raise SystemExit(f"{methode} {chemin} -> {r.status_code} {r.text[:300]}")
        return r.json() if r.content else None
    raise SystemExit(f"{methode} {chemin} : serveur indisponible")


def charger(defaut):
    return json.load(open(ETAT)) if os.path.exists(ETAT) else defaut


def sauver(etat):
    json.dump(etat, open(ETAT, "w"), ensure_ascii=False, indent=1)


def pages_arkindex(s, date, cache):
    """Pages Arkindex d'un numéro : {numéro de page: id}. Prend le dossier « Le Petit Parisien <date> » créé
    par le pipeline (pages nommées 1, 2, 3, 4)."""
    if date not in cache:
        nom = f"Le Petit Parisien {date}"
        dossiers = [e for e in api(s, "GET", f"/corpus/{CORPUS}/elements/", params={"type": "folder", "name": nom})["results"]
                    if e["name"] == nom]
        for d in dossiers:
            pages = api(s, "GET", f"/elements/{d['id']}/children/", params={"type": "page", "page_size": 50})["results"]
            if pages and all(p["name"].isdigit() for p in pages):
                cache[date] = {int(p["name"]): p["id"] for p in pages}
                break
        else:
            cache[date] = {}    # ex. 8 octobre : seul existe l'import PDF de l'équipe, à d'autres dimensions
    return cache[date]


def lancer():
    s = session()
    etat = charger({"zones": {}})
    fiches = json.load(open(FICHES))
    if etat.get("process") and api(s, "GET", f"/process/{etat['process']}/")["state"] in ("unscheduled", "pending", "running"):
        raise SystemExit(f"un traitement tourne déjà : {etat['process']}")
    a_faire = [(k, f) for k, f in fiches.items() if k not in etat["zones"]]
    if not a_faire:
        print("toutes les zones existent déjà dans Arkindex")
    if a_faire:
        run = api(s, "POST", "/process/local/workers/create/",
                  json={"summary": "Zones de contexte des photos publiées (OCR LightOn)"})["id"]
        pages = {}
        for k, f in a_faire:
            date, n = f["date_publication"], f["page"]
            with Image.open(os.path.join(RACINE, "petit_parisien_1940", date, f"page_{n:02d}.jpg")) as im:
                W, H = im.size
            x0, y0, x1, y1 = f["zone"]
            x1, y1 = min(x1, W - 1), min(y1, H - 1)
            page = pages_arkindex(s, date, pages).get(n)
            if not page:
                print(f"  {k} : pas de page Arkindex au format du pipeline, zone non créée")
                continue
            cree = api(s, "POST", f"/element/{page}/children/bulk/", json={
                "worker_run_id": run, "elements": [{
                    "name": f"contexte {f['original'][10:16]} {f['illustration'].split('/')[1]}", "type": "text_zone",
                    "polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]}]})
            etat["zones"][k] = {"element": cree[0]["id"], "texte": None}
            sauver(etat)
        print(f"{sum(1 for k, _ in a_faire if k in etat['zones'])} zones créées dans Arkindex")
    ids = [z["element"] for z in etat["zones"].values() if not z.get("texte")]
    if not ids:
        return print("rien à transcrire")
    reste = len(ids) - PAR_TRAITEMENT
    ids = ids[:PAR_TRAITEMENT]
    if api(s, "GET", "/elements/selection/", params={"page_size": 1})["count"]:
        raise SystemExit("La sélection Arkindex n'est pas vide : vide-la avant de lancer.")
    for i in range(0, len(ids), 100):
        api(s, "POST", "/elements/selection/", json={"ids": ids[i:i + 100]})
    p = api(s, "POST", "/process/corpus/", json={"corpus": CORPUS, "mode": "workers", "selection": True,
                                                   "name": f"OCR LightOn : {len(ids)} zones de contexte des photos publiées"})
    api(s, "POST", f"/process/{p['id']}/workers/", json={"worker_version_id": LIGHTON, "configuration_id": CONFIGURATION,
                                                         "use_gpu": True})
    api(s, "POST", f"/process/{p['id']}/start/", json={"farm": FERME, "chunks": 1})
    etat["process"] = p["id"]
    sauver(etat)
    print(f"LightOn lancé sur {len(ids)} zones : https://pictoria-doc.huma-num.fr/process/{p['id']}")
    if reste > 0:
        print(f"  {reste} zones restantes : relancer « lancer » une fois ce traitement fini")


def etat_process():
    s, etat = session(), charger({})
    if not etat.get("process"):
        return print("aucun traitement lancé")
    p = api(s, "GET", f"/process/{etat['process']}/")
    faites = sum(1 for z in etat["zones"].values() if z.get("texte"))
    print(f"traitement {p['state']} (créé {p['created'][:16]}, fini {str(p.get('finished'))[:16]}) ; "
          f"{faites}/{len(etat['zones'])} transcriptions récupérées")
    return p["state"]


def recuperer():
    s, etat = session(), charger({"zones": {}})
    n = 0
    for z in etat["zones"].values():
        if z.get("texte"):
            continue
        tr = api(s, "GET", f"/element/{z['element']}/transcriptions/", params={"page_size": 10})["results"]
        lo = [t for t in tr if "LightOn" in json.dumps(t.get("worker_run") or {})] or tr
        if lo:
            z["texte"] = lo[0]["text"]
            n += 1
    sauver(etat)
    if etat.get("process") and api(s, "GET", f"/process/{etat['process']}/")["state"] in FINIS:
        api(s, "DELETE", "/elements/selection/", json={"corpus": CORPUS})   # vidée seulement une fois le traitement fini
    print(f"{n} transcriptions récupérées ; {sum(1 for z in etat['zones'].values() if not z.get('texte'))} manquantes")


if __name__ == "__main__":
    {"lancer": lancer, "etat": etat_process, "recuperer": recuperer}[sys.argv[1] if len(sys.argv) > 1 else "etat"]()
