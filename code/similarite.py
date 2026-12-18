"""
Similarité entre les illustrations du Petit Parisien (oct.-déc. 1940) et les photographies
originales des Archives nationales (LOT_1).

Usage :
  python code/similarite.py                      # tout le calcul, résultat dans similarite_out/resultats.json
  python code/similarite.py --dates 1940-10-13,1940-10-14 --modele facebook/dinov2-small   # essai rapide
  python code/similarite.py --planches           # ajoute des images côte à côte des paires validées

Entrées (chemins relatifs au dossier du script, modifiables par option) :
  illustrations_arkindex/<date>/*.jpg + index.json   illustrations découpées (recuperer_illustrations.py)
  LOT_1/*.jpg + LOT_1/*.xlsx                          originaux et leur tableur

Méthode, en deux étages :
  1. Empreintes DINOv2 : plusieurs vues par image (recadrages des originaux, fenêtres des illustrations
     pour les montages), similarité = meilleur cosinus entre vues ; on garde les K originaux les plus proches.
  2. Vérification géométrique : points SIFT (RootSIFT), appariement avec test de Lowe, transformation
     de similitude estimée par RANSAC. Assez de points cohérents = même photo ; la transformation donne
     la zone de l'original gardée par le journal (recadrage).

Sortie : similarite_out/resultats.json (voir le README pour le format), + appariements.csv.
"""
import argparse
import csv
import json
import math
import os
import sys
import time
from datetime import datetime

import numpy as np
from PIL import Image, ImageDraw, ImageFile, ImageFilter

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
sys.path.insert(0, os.path.join(RACINE, "code"))
import alto_arkindex as A  # noqa: E402  (lecture du tableur LOT_1)

MOYENNE = np.array([0.485, 0.456, 0.406], dtype=np.float32)
ECART = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def journal(*m):
    print(time.strftime("%H:%M:%S"), *m, flush=True)


# ------------------------------------------------------------------ inventaire

def score_photo(img_l):
    """Part de gris moyens après flou : élevée pour une photo tramée, basse pour un dessin au trait.
    Indicatif seulement (une grille de mots croisés peut tromper) : rien n'est écarté sur ce critère."""
    flou = np.asarray(img_l.filter(ImageFilter.GaussianBlur(2)), dtype=np.float32)
    return round(float(((flou > 60) & (flou < 200)).mean()), 3)


def inventaire(args):
    imprimees, dates = [], set(args.dates.split(",")) if args.dates else None
    for index in sorted(_glob(args.illustrations, "*", "index.json")):
        jour = os.path.basename(os.path.dirname(index))
        if dates and jour not in dates:
            continue
        for e in json.load(open(index)):
            if e["nom"] == "bandeau-titre":
                continue
            chemin = os.path.join(os.path.dirname(index), e["fichier"])
            with Image.open(chemin) as im:
                larg, haut = im.size
                photo = score_photo(im.convert("L"))
            if min(larg, haut) < args.taille_min or max(larg, haut) / max(1, min(larg, haut)) > 6:
                continue
            imprimees.append({
                "id": f"{jour}/{e['fichier'][:-4]}", "date": jour, "page": e["page"], "nom": e["nom"],
                "fichier": os.path.relpath(chemin, RACINE), "largeur": larg, "hauteur": haut,
                "score_photo": photo, "element_arkindex": e.get("element"), "iiif": e.get("iiif"),
                "polygone_page": e.get("polygone"), "legende_probable": e.get("legende_probable"),
                "titre_au_dessus": e.get("titre_au_dessus"),
            })
    if args.limite:
        imprimees = imprimees[:args.limite]

    meta = {}
    try:
        for p in A.lire_lot1():
            meta[p["fichier"]] = p
    except Exception as ex:  # tableur absent ou illisible : on continue sans métadonnées
        journal("tableur LOT_1 illisible :", ex)
    originaux, illisibles = [], []
    for chemin in sorted(_glob(args.originaux, "*.jpg")):
        nom = os.path.basename(chemin)
        tronque = False
        try:   # repère les JPEG abîmés (ex. FRAN_0568_000289_L.jpg, fin du fichier manquante)
            ImageFile.LOAD_TRUNCATED_IMAGES = False
            with Image.open(chemin) as im:
                im.draft("L", (400, 400)); im.load()
        except OSError:
            ImageFile.LOAD_TRUNCATED_IMAGES = True
            try:
                with Image.open(chemin) as im:
                    im.draft("L", (400, 400)); im.load()
                tronque = True
            except Exception as ex:
                illisibles.append({"fichier": os.path.relpath(chemin, RACINE), "erreur": str(ex)})
                continue
        finally:
            ImageFile.LOAD_TRUNCATED_IMAGES = True   # on décode ce qui est lisible
        m = meta.get(nom, {})
        originaux.append({"id": nom[:-4], "fichier": os.path.relpath(chemin, RACINE), "fichier_tronque": tronque,
                          "date_parution": m.get("date"), "date_brute": m.get("date_brute"),
                          "titre_article": m.get("titre"), "legende": m.get("legende"),
                          "description": m.get("description")})
    return imprimees, originaux, illisibles


def _glob(base, *motif):
    import glob
    return glob.glob(os.path.join(base if os.path.isabs(base) else os.path.join(RACINE, base), *motif))


# ------------------------------------------------------------------ prétraitement

def rogner_bord(g):
    """Enlève le cadre noir du négatif numérisé (au plus 15 % par côté)."""
    def bornes(v):
        idx = np.where(v > 45)[0]
        if not len(idx):
            return 0, len(v)
        a, b = idx[0], idx[-1] + 1
        return min(a, int(0.15 * len(v))), max(b, int(0.85 * len(v)))
    y0, y1 = bornes(g.mean(axis=1))
    x0, x1 = bornes(g.mean(axis=0))
    my, mx = int(0.01 * (y1 - y0)), int(0.01 * (x1 - x0))
    return g[y0 + my:y1 - my, x0 + mx:x1 - mx], (x0 + mx, y0 + my)


def charger_original(chemin, cote=1600):
    """Original en niveaux de gris, cadre noir enlevé, plus grand côté = `cote` px."""
    im = Image.open(os.path.join(RACINE, chemin))
    taille0 = im.size
    im.draft("L", (cote * 2, cote * 2))          # décodage JPEG réduit : beaucoup plus rapide
    g = np.asarray(im.convert("L"))
    echelle0 = taille0[0] / g.shape[1]
    g, (dx, dy) = rogner_bord(g)
    im = Image.fromarray(g)
    f = cote / max(im.size)
    im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    # passage coordonnées « image préparée » -> pixels de l'original
    return im, {"echelle": echelle0 / f, "decalage": [dx * echelle0, dy * echelle0], "taille_originale": list(taille0)}


def charger_imprimee(chemin):
    """Illustration en niveaux de gris, trame d'impression atténuée par un léger flou."""
    return Image.open(os.path.join(RACINE, chemin)).convert("L").filter(ImageFilter.GaussianBlur(1.6))


def vues(im, type_):
    w, h = im.size
    def boite(fx, fy, fw, fh):
        return im.crop((int(fx * w), int(fy * h), int((fx + fw) * w), int((fy + fh) * h)))
    if type_ == "original":   # le journal recadre : on prépare quelques recadrages plausibles
        return [im, boite(.1, .1, .8, .8), boite(.2, .2, .6, .6),
                boite(0, 0, .7, .7), boite(.3, 0, .7, .7), boite(0, .3, .7, .7), boite(.3, .3, .7, .7)]
    # Illustration : image entière + grille de fenêtres carrées qui suit sa forme (une zone peut être un
    # montage de plusieurs photos, parfois en longue bande). Deuxième taille, plus petite, pour les grandes zones.
    res = [im]
    tailles = [0.6] + ([0.4] if w * h > 1_000_000 else [])
    for frac in tailles:
        c = frac * min(w, h)
        for y in _positions(h, c):
            for x in _positions(w, c):
                res.append(im.crop((int(x), int(y), int(x + c), int(y + c))))
    if len(res) > VUES_MAX:   # on garde l'image entière et un échantillon régulier des fenêtres
        garde = np.linspace(1, len(res) - 1, VUES_MAX - 1).round().astype(int)
        res = [res[0]] + [res[k] for k in sorted(set(garde))]
    return res


VUES_MAX = 30


def _positions(longueur, cote, recouvrement=1 / 3):
    """Départs de fenêtres de taille `cote` couvrant `longueur`, avec un tiers de recouvrement."""
    if cote >= longueur:
        return [0]
    n = math.ceil((longueur - cote) / (cote * (1 - recouvrement))) + 1
    return [k * (longueur - cote) / (n - 1) for k in range(n)]


def tenseur(im, cote=224):
    w, h = im.size
    c = max(w, h)
    carre = Image.new("L", (c, c), int(np.median(np.asarray(im))))
    carre.paste(im, ((c - w) // 2, (c - h) // 2))
    a = np.asarray(carre.resize((cote, cote), Image.BICUBIC).convert("RGB"), dtype=np.float32) / 255.0
    return ((a - MOYENNE) / ECART).transpose(2, 0, 1)


# ------------------------------------------------------------------ étage 1 : empreintes DINOv2

def empreintes(liste, type_, args, modele, proc_device):
    import torch
    sortie, lot, cles = [], [], []
    def vider():
        if not lot:
            return
        x = torch.from_numpy(np.stack(lot)).to(proc_device)
        with torch.no_grad():
            h = modele(pixel_values=x).last_hidden_state
        cls = torch.nn.functional.normalize(h[:, 0], dim=-1)
        moy = torch.nn.functional.normalize(h[:, 1:].mean(1), dim=-1)
        f = torch.nn.functional.normalize(torch.cat([cls, moy], dim=-1), dim=-1).cpu().numpy().astype(np.float16)
        sortie.append(f)
        lot.clear()
    debut, nombre = time.time(), []
    for i, e in enumerate(liste):
        im = charger_original(e["fichier"])[0].filter(ImageFilter.GaussianBlur(1)) if type_ == "original" \
            else charger_imprimee(e["fichier"])
        vs = vues(im, type_)
        nombre.append(len(vs))
        for v in vs:
            lot.append(tenseur(v))
        if len(lot) >= args.lot:
            vider()
        if (i + 1) % 100 == 0:
            journal(f"  empreintes {type_} : {i + 1}/{len(liste)} ({time.time() - debut:.0f} s)")
    vider()
    # Toutes les vues à la suite, et pour chaque image l'indice de sa première vue
    return np.concatenate(sortie), np.concatenate([[0], np.cumsum(nombre)[:-1]]).astype(np.int64)


def calculer_empreintes(imprimees, originaux, args):
    import torch
    from transformers import AutoModel
    appareil = args.appareil or ("cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu")
    journal(f"modèle {args.modele} sur {appareil}")
    modele = AutoModel.from_pretrained(args.modele).to(appareil).eval()
    eo, debut_o = empreintes(originaux, "original", args, modele, appareil)
    eo = eo.reshape(len(originaux), 7, -1)          # 7 vues par original
    ei, debut_i = empreintes(imprimees, "imprimee", args, modele, appareil)
    return eo, ei, debut_i, appareil


def similarites(ei, debut_i, eo, bloc=2048):
    """S[i, o] = meilleur cosinus entre une vue de l'illustration i et une vue de l'original o.
    `ei` : toutes les vues des illustrations à la suite ; `debut_i[i]` : indice de la première vue de i."""
    no, vo, d = eo.shape
    O = eo.reshape(no * vo, d).astype(np.float32).T
    par_vue = np.empty((len(ei), no), dtype=np.float32)
    for a in range(0, len(ei), bloc):
        par_vue[a:a + bloc] = (ei[a:a + bloc].astype(np.float32) @ O).reshape(-1, no, vo).max(axis=2)
    return np.maximum.reduceat(par_vue, debut_i, axis=0)


# ------------------------------------------------------------------ étage 2 : vérification SIFT

def rootsift(cv2, img, n, contraste):
    sift = cv2.SIFT_create(nfeatures=n, contrastThreshold=contraste)
    kp, d = sift.detectAndCompute(img, None)
    if d is None or len(kp) < 4:
        return np.zeros((0, 2), np.float32), None
    d = d / (d.sum(axis=1, keepdims=True) + 1e-7)
    return np.float32([k.pt for k in kp]), np.sqrt(d).astype(np.float32)


def verifier(cv2, apparieur, pi, di, po, do, taille_o, taille_i, args):
    if di is None or do is None:
        return {"points_communs": 0}
    paires = apparieur.knnMatch(di, do, k=2)
    bons = [m for m, n in (p for p in paires if len(p) == 2) if m.distance < args.ratio * n.distance]
    if len(bons) < 4:
        return {"points_communs": 0, "bons_appariements": len(bons)}
    src = pi[[m.queryIdx for m in bons]]
    dst = po[[m.trainIdx for m in bons]]
    M, masque = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC,
                                            ransacReprojThreshold=0.02 * max(taille_o), maxIters=4000)
    if M is None:
        return {"points_communs": 0, "bons_appariements": len(bons)}
    inl = int(masque.sum())
    echelle = math.hypot(M[0, 0], M[1, 0])
    angle = math.degrees(math.atan2(M[1, 0], M[0, 0]))
    w, h = taille_i
    wo, ho = taille_o
    # Cadre de l'illustration projeté dans l'original. Il déborde de l'original quand l'illustration
    # est un montage (elle contient d'autres photos) : on garde la partie commune.
    coins = np.float32([[0, 0], [w, 0], [w, h], [0, h]]) @ M[:, :2].T + M[:, 2]
    bx0, by0 = coins.min(0) / [wo, ho]
    bx1, by1 = coins.max(0) / [wo, ho]
    x0, y0, x1, y1 = max(0, bx0), max(0, by0), min(1, bx1), min(1, by1)
    aire_commune = max(0, x1 - x0) * max(0, y1 - y0)
    # Et l'inverse : quelle partie de l'illustration l'original occupe (utile pour les montages)
    Mi = cv2.invertAffineTransform(M)
    ci = np.float32([[0, 0], [wo, 0], [wo, ho], [0, ho]]) @ Mi[:, :2].T + Mi[:, 2]
    zx0, zy0 = np.clip(ci.min(0) / [w, h], 0, 1)
    zx1, zy1 = np.clip(ci.max(0) / [w, h], 0, 1)
    # Garde-fous : au moins 2 % de l'original et 25 % de points cohérents (écarte les faux appariements
    # entre deux textes, ex. un titre de journal et une carte de famille manuscrite).
    plausible = (abs(angle) < 12 and aire_commune > 0.02 and (zx1 - zx0) * (zy1 - zy0) > 0.02
                 and inl / len(bons) >= 0.25)
    montage = (zx1 - zx0) * (zy1 - zy0) < 0.8   # l'original n'occupe qu'une partie de l'illustration
    return {"points_communs": inl, "bons_appariements": len(bons), "part_coherente": round(inl / len(bons), 3),
            "echelle": round(echelle, 4), "angle": round(angle, 2), "plausible": bool(plausible),
            "recadrage_relatif": [round(float(v), 4) for v in (x0, y0, x1, y1)],
            "zone_dans_illustration": [round(float(v), 4) for v in (zx0, zy0, zx1, zy1)],
            "montage_probable": bool(montage)}


def apparier(imprimees, originaux, S, eo, args):
    import cv2
    cv2.setNumThreads(max(1, os.cpu_count() or 1))
    journal("points SIFT des originaux…")
    po, do, tailles_o, geo = [], [], [], []
    for i, o in enumerate(originaux):
        im, g = charger_original(o["fichier"])
        f = args.cote_sift / max(im.size)
        im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1))
        p, d = rootsift(cv2, np.asarray(im), args.points_max, 0.03)
        po.append(p); do.append(d); tailles_o.append(im.size)
        g["echelle"] *= 1 / f
        geo.append(g)
        if (i + 1) % 100 == 0:
            journal(f"  {i + 1}/{len(originaux)} originaux")
    apparieur = cv2.BFMatcher(cv2.NORM_L2)

    def sift_imprimee(e):
        im = charger_imprimee(e["fichier"])
        f = min(2.0, args.cote_sift_imprimee / max(im.size))
        im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
        return (*rootsift(cv2, np.asarray(im), args.points_max, 0.02), im.size)

    def candidat(i, j, pi, di, taille_i, source):
        v = verifier(cv2, apparieur, pi, di, po[j], do[j], tailles_o[j], taille_i, args)
        valide = v.get("points_communs", 0) >= args.min_points and v.get("plausible", False)
        c = {"original": originaux[j]["id"], "source": source,
             "rang_empreinte": int((S[i] > S[i, j]).sum()) + 1,          # rang de l'original pour cette illustration
             "rang_inverse": int((S[:, j] > S[i, j]).sum()) + 1,         # rang de l'illustration pour cet original
             "score_empreinte": round(float(S[i, j]), 4), **v, "valide": valide}
        if valide:   # recadrage en pixels du fichier original (avant rognage du cadre noir)
            x0, y0, x1, y1 = v["recadrage_relatif"]
            (wo, ho), g = tailles_o[j], geo[j]
            s, (dx, dy) = g["echelle"], g["decalage"]
            c["recadrage_pixels_original"] = [round(dx + x0 * wo * s), round(dy + y0 * ho * s),
                                              round(dx + x1 * wo * s), round(dy + y1 * ho * s)]
        return c

    # Sens 1 : chaque illustration vérifie ses K originaux les plus proches
    journal(f"vérification : {args.k} originaux par illustration ({len(imprimees)} illustrations)…")
    candidats, verifie, debut = [[] for _ in imprimees], set(), time.time()
    for i, e in enumerate(imprimees):
        pi, di, taille = sift_imprimee(e)
        for j in np.argsort(-S[i])[:args.k]:
            candidats[i].append(candidat(i, j, pi, di, taille, "illustration->original"))
            verifie.add((i, int(j)))
        if (i + 1) % 100 == 0:
            ecoule = time.time() - debut
            journal(f"  {i + 1}/{len(imprimees)} ({ecoule:.0f} s, reste ~{ecoule / (i + 1) * (len(imprimees) - i - 1) / 60:.0f} min)")

    # Sens 2 : chaque original vérifie ses K' illustrations les plus proches (montages, rangs moyens)
    a_faire = {}
    for j in range(len(originaux)):
        for i in np.argsort(-S[:, j])[:args.k_inverse]:
            if (int(i), j) not in verifie:
                a_faire.setdefault(int(i), []).append(j)
    journal(f"vérification inverse : {sum(map(len, a_faire.values()))} paires de plus ({len(a_faire)} illustrations)…")
    for n, (i, js) in enumerate(a_faire.items()):
        pi, di, taille = sift_imprimee(imprimees[i])
        for j in js:
            candidats[i].append(candidat(i, j, pi, di, taille, "original->illustration"))
        if (n + 1) % 200 == 0:
            journal(f"  {n + 1}/{len(a_faire)}")

    # Synthèse par illustration. Variante = prise de vue quasi identique à un meilleur original trouvé
    # (empreintes des deux originaux très proches) ET même zone de l'illustration. Des photos différentes
    # d'un même événement (montages) restent distinctes : sur le mini-test elles sont entre 0,40 et 0,69.
    pleine = eo[:, 0].astype(np.float32)
    pleine /= np.linalg.norm(pleine, axis=1, keepdims=True)
    index_o = {o["id"]: j for j, o in enumerate(originaux)}
    proches = lambda a, b: float(pleine[index_o[a]] @ pleine[index_o[b]]) >= args.seuil_variante
    resultats = []
    for i, e in enumerate(imprimees):
        trouves = []
        for c in sorted((c for c in candidats[i] if c["valide"]), key=lambda c: -c["points_communs"]):
            base = next((t for t in trouves if t["variante_de"] is None and proches(t["original"], c["original"])
                         and iou(t["zone_dans_illustration"], c["zone_dans_illustration"]) > 0.5), None)
            trouves.append({"original": c["original"], "points_communs": c["points_communs"],
                            "score_empreinte": c["score_empreinte"], "recadrage_relatif": c["recadrage_relatif"],
                            "zone_dans_illustration": c["zone_dans_illustration"],
                            "montage_probable": c["montage_probable"], "source": c["source"],
                            "variante_de": base["original"] if base else None})
        principaux = [t for t in trouves if t["variante_de"] is None]
        resultats.append({**e, "candidats": sorted(candidats[i], key=lambda c: c["rang_empreinte"]),
                          "originaux_trouves": trouves,
                          "meilleur_original": principaux[0]["original"] if principaux else None,
                          "nombre_photos_identifiees": len(principaux)})
    return resultats


def iou(a, b):
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


# ------------------------------------------------------------------ évaluation

def evaluer(resultats, originaux, S, imprimees):
    """Vérité terrain partielle : originaux dont le tableur donne la date de parution (dans la période)."""
    dates_corpus = {e["date"] for e in imprimees}
    par_original = {}
    for r in resultats:
        for t in r["originaux_trouves"]:
            par_original.setdefault(t["original"], []).append(r)
    lignes = []
    for j, o in enumerate(originaux):
        if not o["date_parution"] or o["date_parution"] not in dates_corpus:
            continue
        trouves = par_original.get(o["id"], [])
        ordre = np.argsort(-S[:, j])
        rang_date = next((k + 1 for k, i in enumerate(ordre) if imprimees[i]["date"] == o["date_parution"]), None)
        lignes.append({"original": o["id"], "date_parution": o["date_parution"],
                       "trouve_le_bon_jour": any(r["date"] == o["date_parution"] for r in trouves),
                       "illustrations_validees": [r["id"] for r in trouves],
                       "rang_empreinte_premiere_illustration_du_bon_jour": rang_date})
    n = len(lignes)
    return {
        "originaux_dates_dans_la_periode": n,
        "retrouves_le_bon_jour": sum(l["trouve_le_bon_jour"] for l in lignes),
        "empreinte_bon_jour_en_1er": sum(1 for l in lignes if l["rang_empreinte_premiere_illustration_du_bon_jour"] == 1),
        "empreinte_bon_jour_dans_les_10": sum(1 for l in lignes if (l["rang_empreinte_premiere_illustration_du_bon_jour"] or 99) <= 10),
        "detail": lignes,
        "note": "Une photo peut avoir été publiée un autre jour que celui du tableur, ou pas dans cette période.",
    }


# ------------------------------------------------------------------ planches

def planches(resultats, originaux, dossier, maxi=300):
    os.makedirs(dossier, exist_ok=True)
    fichiers = {o["id"]: o["fichier"] for o in originaux}
    paires = sorted(((r, t) for r in resultats for t in r["originaux_trouves"]), key=lambda rt: -rt[1]["points_communs"])
    for r, t in paires[:maxi]:
        a = Image.open(os.path.join(RACINE, r["fichier"])).convert("RGB")
        if t.get("montage_probable"):   # partie de l'illustration occupée par cet original
            zx0, zy0, zx1, zy1 = t["zone_dans_illustration"]
            ImageDraw.Draw(a).rectangle([zx0 * a.width, zy0 * a.height, zx1 * a.width, zy1 * a.height],
                                        outline=(30, 90, 220), width=max(3, a.width // 150))
        b, _ = charger_original(fichiers[t["original"]], cote=1200)
        b = b.convert("RGB")
        x0, y0, x1, y1 = t["recadrage_relatif"]
        ImageDraw.Draw(b).rectangle([x0 * b.width, y0 * b.height, x1 * b.width, y1 * b.height], outline=(220, 30, 30), width=6)
        H = 500
        a = a.resize((max(1, round(a.width * H / a.height)), H))
        b = b.resize((max(1, round(b.width * H / b.height)), H))
        f = Image.new("RGB", (a.width + b.width + 20, H + 40), "white")
        f.paste(a, (0, 40)); f.paste(b, (a.width + 20, 40))
        ImageDraw.Draw(f).text((5, 10), f"{r['id']}  <->  {t['original']}  ({t['points_communs']} points)", fill="black")
        f.save(os.path.join(dossier, f"{r['id'].replace('/', '_')}__{t['original']}.jpg"), quality=85)


# ------------------------------------------------------------------ principal

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--illustrations", default="illustrations_arkindex")
    ap.add_argument("--originaux", default="LOT_1")
    ap.add_argument("--sortie", default="similarite_out")
    ap.add_argument("--modele", default="facebook/dinov2-small", help="ex. facebook/dinov2-base ou -large (plus lents)")
    ap.add_argument("--appareil", choices=["cpu", "cuda", "mps"], help="par défaut : cuda, sinon mps, sinon cpu")
    ap.add_argument("--k", type=int, default=10, help="originaux vérifiés par illustration")
    ap.add_argument("--k-inverse", type=int, default=10, help="illustrations vérifiées par original (sens inverse)")
    ap.add_argument("--seuil-variante", type=float, default=0.85, help="ressemblance entre deux originaux pour parler de variante")
    ap.add_argument("--min-points", type=int, default=12, help="points cohérents pour valider une paire")
    ap.add_argument("--ratio", type=float, default=0.8, help="test de Lowe")
    ap.add_argument("--points-max", type=int, default=3000, help="points SIFT par image")
    ap.add_argument("--cote-sift", type=int, default=1200, help="plus grand côté des originaux pour SIFT")
    ap.add_argument("--cote-sift-imprimee", type=int, default=900, help="plus grand côté visé des illustrations pour SIFT")
    ap.add_argument("--lot", type=int, default=32, help="taille de lot pour DINOv2")
    ap.add_argument("--taille-min", type=int, default=80, help="ignore les illustrations plus petites (px)")
    ap.add_argument("--dates", help="restreint aux numéros listés, ex. 1940-10-13,1940-10-14")
    ap.add_argument("--limite", type=int, help="n'utilise que les N premières illustrations (essai)")
    ap.add_argument("--planches", action="store_true", help="écrit des images côte à côte des paires validées")
    args = ap.parse_args()
    os.chdir(RACINE)
    sortie = os.path.join(RACINE, args.sortie)
    os.makedirs(sortie, exist_ok=True)
    debut = time.time()

    imprimees, originaux, illisibles = inventaire(args)
    if illisibles:
        journal(f"{len(illisibles)} original(aux) illisible(s), mis de côté : {[i['fichier'] for i in illisibles]}")
    journal(f"{len(imprimees)} illustrations, {len(originaux)} originaux")
    if not imprimees or not originaux:
        sys.exit("Rien à comparer : vérifie les dossiers --illustrations et --originaux.")

    eo, ei, debut_i, appareil = calculer_empreintes(imprimees, originaux, args)
    np.save(os.path.join(sortie, "empreintes_originaux.npy"), eo)
    np.save(os.path.join(sortie, "empreintes_illustrations.npy"), ei)
    np.save(os.path.join(sortie, "empreintes_illustrations_debut.npy"), debut_i)
    journal(f"{len(ei)} vues d'illustrations ({len(ei) / len(imprimees):.1f} par illustration)")
    S = similarites(ei, debut_i, eo)
    np.save(os.path.join(sortie, "similarites.npy"), S.astype(np.float16))

    resultats = apparier(imprimees, originaux, S, eo, args)
    evaluation = evaluer(resultats, originaux, S, imprimees)

    par_original = {}
    for r in resultats:
        for t in r["originaux_trouves"]:
            par_original.setdefault(t["original"], []).append(
                {"illustration": r["id"], "date": r["date"], "page": r["page"], "points_communs": t["points_communs"],
                 "recadrage_relatif": t["recadrage_relatif"], "zone_dans_illustration": t["zone_dans_illustration"],
                 "montage_probable": t["montage_probable"], "variante_de": t["variante_de"],
                 "element_arkindex": r["element_arkindex"]})
    sortie_json = {
        "genere_le": datetime.now().isoformat(timespec="seconds"),
        "duree_minutes": round((time.time() - debut) / 60, 1),
        "parametres": {**{k: v for k, v in vars(args).items()}, "appareil_utilise": appareil,
                       "vues_original": 7, "vues_illustration": "variable (image entière + fenêtres, 30 au plus)"},
        "fichiers_annexes": {"similarites": "similarites.npy (illustrations x originaux, même ordre que les listes)",
                             "empreintes_originaux": "empreintes_originaux.npy", "empreintes_illustrations": "empreintes_illustrations.npy"},
        "originaux_illisibles": illisibles,
        "originaux_tronques": [o["id"] for o in originaux if o["fichier_tronque"]],
        "bilan": {"illustrations": len(resultats), "originaux": len(originaux),
                  "illustrations_avec_original": sum(1 for r in resultats if r["originaux_trouves"]),
                  "originaux_retrouves": len(par_original),
                  "paires_validees": sum(len(r["originaux_trouves"]) for r in resultats),
                  "dont_variantes": sum(1 for r in resultats for t in r["originaux_trouves"] if t["variante_de"]),
                  "illustrations_montages": sum(1 for r in resultats if r["nombre_photos_identifiees"] > 1)},
        "evaluation": evaluation,
        "originaux": [{**o, "publications": par_original.get(o["id"], [])} for o in originaux],
        "illustrations": resultats,
    }
    with open(os.path.join(sortie, "resultats.json"), "w") as f:
        json.dump(sortie_json, f, ensure_ascii=False, indent=1)
    with open(os.path.join(sortie, "appariements.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["illustration", "date", "page", "original", "points_communs", "score_empreinte",
                    "variante_de", "montage_probable", "recadrage_relatif", "zone_dans_illustration",
                    "element_arkindex", "legende_probable"])
        for r in resultats:
            for t in r["originaux_trouves"]:
                w.writerow([r["id"], r["date"], r["page"], t["original"], t["points_communs"], t["score_empreinte"],
                            t["variante_de"] or "", int(t["montage_probable"]),
                            " ".join(map(str, t["recadrage_relatif"])), " ".join(map(str, t["zone_dans_illustration"])),
                            r["element_arkindex"] or "", (r["legende_probable"] or "").replace("\n", " ")[:200]])
    if args.planches:
        journal("planches…")
        planches(resultats, originaux, os.path.join(sortie, "planches"))
    b, ev = sortie_json["bilan"], evaluation
    journal(f"terminé en {sortie_json['duree_minutes']} min : {b['paires_validees']} paires validées, "
            f"{b['originaux_retrouves']} originaux retrouvés, {b['illustrations_avec_original']} illustrations reliées")
    journal(f"évaluation : {ev['retrouves_le_bon_jour']}/{ev['originaux_dates_dans_la_periode']} originaux datés "
            f"retrouvés le bon jour ; empreinte : bon jour en 1er {ev['empreinte_bon_jour_en_1er']}, "
            f"dans les 10 {ev['empreinte_bon_jour_dans_les_10']}")
    journal(f"résultat : {os.path.relpath(os.path.join(sortie, 'resultats.json'), RACINE)}")


if __name__ == "__main__":
    main()
