"""
Comparaison d'OCR sur les zones de contexte (titre + légende + début d'article) des 20 photos de référence.

  python tests/ocr_zones.py zones        calcule les 20 zones (tests/reference/zones.json)
  python tests/ocr_zones.py arkindex     crée les zones dans Arkindex et lance LightOn sur le GPU de la ferme
  python tests/ocr_zones.py recuperer    récupère les transcriptions LightOn
  python tests/ocr_zones.py claude       transcription des mêmes zones par Claude (vision)
  python tests/ocr_zones.py mesurer      taux d'erreur de chaque moteur sur les légendes de référence
"""
import base64
import io
import json
import os
import sys
import time

from PIL import Image

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "code"))
import alto_arkindex as A  # noqa: E402

REF = os.path.join(RACINE, "tests", "reference", "descriptions_reference.json")
ZONES = os.path.join(RACINE, "tests", "reference", "zones.json")
SORTIE = os.path.join(RACINE, "tests", "reference", "ocr_zones.json")
BASE = "https://pictoria-doc.huma-num.fr/api/v1"
CORPUS = "3b552b87-800e-43b9-ab7f-f10ae3dea262"
LIGHTON = "518e5a1f-e3c0-4575-aaee-7f5aba7cb4db"           # LightOn (version du 17/12/2026)
CONF_SANS_DETECTION = "5b13ddf6-e850-42c1-a815-fd08a3960547"  # « Transcription without grounding » (nouvelle version)
FERME = "23cd1738-cfac-4927-ae5d-7a3741708643"


def session():
    import requests
    s = requests.Session()
    s.headers["Authorization"] = "Token " + open(os.path.join(RACINE, ".arkindex_token")).read().strip()
    return s


def api(s, m, chemin, **kw):
    r = s.request(m, BASE + chemin, timeout=120, **kw)
    if not r.ok:
        raise SystemExit(f"{m} {chemin} -> {r.status_code} {r.text[:300]}")
    return r.json() if r.content else None


def charger(f, defaut=None):
    return json.load(open(f)) if os.path.exists(f) else defaut


def zones():
    ref = json.load(open(REF))
    res = json.load(open(os.path.join(RACINE, "similarite_out", "resultats.json")))
    ills = {i["id"]: i for i in res["illustrations"]}
    out = []
    for r in ref:
        ill = ills[r["illustration"]]
        with Image.open(os.path.join(RACINE, "petit_parisien_1940", r["date_publication"], f"page_{r['page']:02d}.jpg")) as im:
            W, H = im.size
        xs, ys = [p[0] for p in ill["polygone_page"]], [p[1] for p in ill["polygone_page"]]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        bw, bh = x1 - x0, y1 - y0
        R = [int(max(0, x0 - 0.35 * bw)), int(max(0, y0 - 0.45 * bh)), int(min(W, x1 + 0.35 * bw)), int(min(H, y1 + 0.45 * bh))]
        out.append({"original": r["original"], "date": r["date_publication"], "page": r["page"], "zone": R})
    json.dump(out, open(ZONES, "w"), indent=1)
    print(len(out), "zones ->", ZONES)


def arkindex():
    s = session()
    zs = json.load(open(ZONES))
    run = api(s, "POST", "/process/local/workers/create/", json={"summary": "Zones de contexte des photos de référence (test OCR)"})["id"]
    ids = []
    for z in zs:
        nom = f"Le Petit Parisien {z['date']}"
        dossier = next(e for e in api(s, "GET", f"/corpus/{CORPUS}/elements/", params={"type": "folder", "name": nom})["results"] if e["name"] == nom)
        page = next(e for e in api(s, "GET", f"/elements/{dossier['id']}/children/", params={"type": "page", "page_size": 20})["results"]
                    if e["name"] == str(z["page"]))
        x0, y0, x1, y1 = z["zone"]
        cree = api(s, "POST", f"/element/{page['id']}/children/bulk/", json={"worker_run_id": run, "elements": [
            {"name": f"contexte {z['original'][10:16]}", "type": "text_zone", "polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]}]})
        z["element"] = cree[0]["id"]
        ids.append(cree[0]["id"])
    json.dump(zs, open(ZONES, "w"), indent=1)
    if api(s, "GET", "/elements/selection/", params={"page_size": 1})["count"]:
        raise SystemExit("La sélection Arkindex n'est pas vide : vide-la avant de lancer.")
    api(s, "POST", "/elements/selection/", json={"ids": ids})
    p = api(s, "POST", "/process/corpus/", json={"corpus": CORPUS, "name": "Test OCR LightOn — 20 zones de contexte", "mode": "workers", "selection": True})
    api(s, "POST", f"/process/{p['id']}/workers/", json={"worker_version_id": LIGHTON, "configuration_id": CONF_SANS_DETECTION, "use_gpu": True})
    api(s, "POST", f"/process/{p['id']}/start/", json={"farm": FERME, "chunks": 1})
    etat = charger(SORTIE, {})
    etat["lighton_process"] = p["id"]
    json.dump(etat, open(SORTIE, "w"), ensure_ascii=False, indent=1)
    print(f"{len(ids)} zones créées, process LightOn lancé : https://pictoria-doc.huma-num.fr/process/{p['id']}")


def recuperer():
    s = session()
    etat = charger(SORTIE, {})
    p = api(s, "GET", f"/process/{etat['lighton_process']}/")
    print("process :", p["state"])
    if p["state"] != "completed":
        return
    zs = json.load(open(ZONES))
    etat.setdefault("lighton", {})
    for z in zs:
        tr = api(s, "GET", f"/element/{z['element']}/transcriptions/", params={"page_size": 10})["results"]
        lo = [t for t in tr if "LightOn" in json.dumps((t.get("worker_run") or {}))]
        etat["lighton"][z["original"]] = (lo or tr or [{}])[0].get("text")
    json.dump(etat, open(SORTIE, "w"), ensure_ascii=False, indent=1)
    api(s, "DELETE", "/elements/selection/", json={"corpus": CORPUS})
    print(sum(1 for v in etat["lighton"].values() if v), "transcriptions LightOn récupérées ; sélection vidée")


def claude():
    import anthropic
    client = anthropic.Anthropic()
    zs = json.load(open(ZONES))
    etat = charger(SORTIE, {})
    etat.setdefault("claude", {})
    for z in zs:
        if z["original"] in etat["claude"]:
            continue
        with Image.open(os.path.join(RACINE, "petit_parisien_1940", z["date"], f"page_{z['page']:02d}.jpg")) as im:
            reg = im.convert("L").crop(z["zone"])
        reg.thumbnail((2000, 2000))
        buf = io.BytesIO(); reg.save(buf, "JPEG", quality=90)
        rep = client.messages.create(model="claude-opus-5-5", max_tokens=8000, output_config={"effort": "low"}, messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(buf.getvalue()).decode()}},
            {"type": "text", "text": "Transcris fidèlement tout le texte lisible de cette coupure de journal (1940), bloc par bloc, sans rien corriger ni résumer. Réponds seulement par la transcription."}]}])
        etat["claude"][z["original"]] = next((b.text for b in rep.content if b.type == "text"), "")
        json.dump(etat, open(SORTIE, "w"), ensure_ascii=False, indent=1)
        print(" ", z["original"], "ok")


def texte_gallica(z):
    p = A.lire_page(os.path.join(RACINE, "alto_1940", z["date"], f"page_{z['page']:02d}.xml"))
    R = z["zone"]
    bs = [b for b in p["blocs"] if b["rect"][0] >= R[0] - 5 and b["rect"][2] <= R[2] + 5 and b["rect"][1] >= R[1] - 5 and b["rect"][3] <= R[3] + 5]
    return "\n".join(b["texte"] for b in sorted(bs, key=lambda b: (b["rect"][1], b["rect"][0])))


def cer_meilleure_fenetre(ref, texte):
    """Taux d'erreur de caractères (sans casse ni tirets/puces) de la meilleure portion du texte qui correspond à la légende de référence."""
    import re
    import unicodedata
    def norm(t):
        t = unicodedata.normalize("NFC", (t or "")).replace("’", "'").replace("…", "...").lower()
        t = re.sub(r"[—–●■•«»\"]", " ", t)          # tirets, puces et guillemets : décoratifs
        return re.sub(r"\s+", " ", t).strip()
    r, t = norm(ref), norm(texte)
    if not r or not t:
        return 1.0
    def lev(a, b):
        prev = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            cur = [i]
            for j, y in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
            prev = cur
        return prev[-1]
    n, best = len(r), 1.0
    pas = max(1, n // 10)
    for debut in range(0, max(1, len(t) - n // 2), pas):
        for long in (int(n * 0.9), n, int(n * 1.1)):
            best = min(best, lev(r, t[debut:debut + long]) / n)
    return round(best, 3)


def mesurer():
    ref = {r["original"]: r for r in json.load(open(REF))}
    zs = json.load(open(ZONES))
    etat = charger(SORTIE, {})
    lignes = []
    for z in zs:
        g = ref[z["original"]]["legende_imprimee"]
        l = {"original": z["original"], "groupe": ref[z["original"]]["groupe"],
             "gallica": cer_meilleure_fenetre(g, texte_gallica(z))}
        for moteur in ("lighton", "claude"):
            if etat.get(moteur, {}).get(z["original"]):
                l[moteur] = cer_meilleure_fenetre(g, etat[moteur][z["original"]])
        lignes.append(l)
    etat["mesure"] = lignes
    json.dump(etat, open(SORTIE, "w"), ensure_ascii=False, indent=1)
    print(f"{'original':20} {'Gallica':>8} {'LightOn':>8} {'Claude':>8}   (caractères faux sur la légende)")
    for l in lignes:
        f = lambda k: f"{l[k]:.0%}" if k in l else "-"
        print(f"{l['original']:20} {f('gallica'):>8} {f('lighton'):>8} {f('claude'):>8}")
    for k in ("gallica", "lighton", "claude"):
        v = [l[k] for l in lignes if k in l]
        if v:
            print(f"moyenne {k}: {sum(v) / len(v):.1%} sur {len(v)} légendes ; médiane {sorted(v)[len(v) // 2]:.1%}")


if __name__ == "__main__":
    {"zones": zones, "arkindex": arkindex, "recuperer": recuperer, "claude": claude, "mesurer": mesurer}[sys.argv[1]]()
