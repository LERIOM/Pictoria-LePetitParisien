"""
Images techniques de la présentation : correspondances SIFT entre le journal et les négatifs, candidats DINOv2,
carte des 401 négatifs par ressemblance (séances).

Usage : .venv/bin/python presentation/correspondances.py      (appelé aussi par presentation/images.py)

Refait l'appariement de similarite.py sur quelques paires (mêmes réglages : RootSIFT, test de Lowe 0,8,
similitude estimée par RANSAC) pour dessiner les points communs ; écrit presentation/images/correspondances.json.
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFile, ImageFilter, ImageOps

ImageFile.LOAD_TRUNCATED_IMAGES = True   # un scan du lot est tronqué (comme dans images.py)

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "code"))
import similarite as S  # noqa: E402

SORTIE = os.path.join(RACINE, "presentation", "images")
RATIO, POINTS_MAX, COTE_SIFT, COTE_SIFT_IMPRIMEE = 0.8, 3000, 1200, 900     # réglages de similarite.py
ROUGE, BLEU, OCRE, VERT = (200, 38, 43), (54, 104, 190), (214, 150, 20), (94, 140, 97)


def resultats():
    return json.load(open(os.path.join(RACINE, "similarite_out", "resultats.json")))


def points_imprimee(fichier, cote=COTE_SIFT_IMPRIMEE):
    im = S.charger_imprimee(fichier)
    f = min(2.0, cote / max(im.size))
    im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    p, d = S.rootsift(cv2, np.asarray(im), POINTS_MAX, 0.02)
    return p / f, d                                   # pixels de l'illustration


def points_original(fichier):
    im, g = S.charger_original(fichier)
    f = COTE_SIFT / max(im.size)
    im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1))
    p, d = S.rootsift(cv2, np.asarray(im), POINTS_MAX, 0.03)
    s = g["echelle"] / f
    return p * s + np.float32(g["decalage"]), d, s * max(im.size)     # pixels du scan ; seuil RANSAC en pixels


def apparier(illustration, original, cote_imprimee=COTE_SIFT_IMPRIMEE):
    """Points communs (illustration, scan) retenus par RANSAC, et la similitude illustration -> scan."""
    cv2.setRNGSeed(0)
    pi, di = points_imprimee(illustration, cote_imprimee)
    po, do, cote = points_original(original)
    paires = cv2.BFMatcher(cv2.NORM_L2).knnMatch(di, do, k=2)
    bons = [m for m, n in (p for p in paires if len(p) == 2) if m.distance < RATIO * n.distance]
    src, dst = pi[[m.queryIdx for m in bons]], po[[m.trainIdx for m in bons]]
    M, masque = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=0.02 * cote, maxIters=4000)
    garde = masque.ravel().astype(bool)
    return src[garde], dst[garde], M


def scan(original, cote):
    im = Image.open(os.path.join(RACINE, "LOT_1", f"{original}.jpg"))
    W, H = im.size
    im.draft("L", (cote, cote))
    im = ImageOps.autocontrast(im.convert("L"), cutoff=0.5).convert("RGB")
    im.thumbnail((cote, cote), Image.LANCZOS)
    return im, im.width / W


def echantillon(n_total, n, graine=0):
    return np.random.default_rng(graine).choice(n_total, size=min(n, n_total), replace=False)


def traits(fond, a, b, couleur, largeur=3, rayon=6, alpha=170):
    calque = Image.new("RGBA", fond.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(calque)
    for (x0, y0), (x1, y1) in zip(a, b):
        d.line([(x0, y0), (x1, y1)], fill=couleur + (alpha,), width=largeur)
    for x, y in list(a) + list(b):
        d.ellipse([x - rayon, y - rayon, x + rayon, y + rayon], fill=couleur + (255,), outline=(255, 255, 255, 255), width=2)
    fond.alpha_composite(calque)


def enveloppe(d, points, couleur, largeur=6):
    if len(points) >= 3:
        h = cv2.convexHull(np.float32(points)).reshape(-1, 2)
        d.line([tuple(p) for p in h] + [tuple(h[0])], fill=couleur, width=largeur, joint="curve")


# ------------------------------------------------------------------ le montage aux vélos (13 octobre 1940)

def figure_montage(nom="montage_velos.jpg"):
    """Le montage au centre ; à gauche et à droite les trois négatifs retrouvés, reliés par leurs points communs."""
    ill = next(i for i in resultats()["illustrations"] if i["id"] == "1940-10-13/p1_IL000004")
    parties = [("FRAN_0568_000031_L", ROUGE, "gauche"), ("FRAN_0568_000029_L", BLEU, "haut"),
               ("FRAN_0568_000030_L", OCRE, "bas")]
    W, H, marge, ecart = 2900, 1240, 20, 90
    montage = Image.open(os.path.join(RACINE, ill["fichier"])).convert("RGB")
    fm = (H - 2 * marge) / montage.height
    montage = montage.resize((round(montage.width * fm), H - 2 * marge), Image.LANCZOS)
    cote_neg = (W - montage.width - 2 * marge - 2 * ecart)
    xm = marge + cote_neg // 2 + ecart
    fond = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    fond.paste(montage, (xm, marge))
    cadres, infos = {}, {}
    for orig, couleur, place in parties:
        im, f = scan(orig, cote_neg // 2)
        if place == "gauche":
            x, y = marge, (H - im.height) // 2
        else:
            x = xm + montage.width + ecart
            y = marge if place == "haut" else H - marge - im.height
        fond.paste(im, (x, y))
        cadres[orig] = (x, y, im.width, im.height)
        a, b, _ = apparier(ill["fichier"], f"LOT_1/{orig}.jpg")
        k = echantillon(len(a), 28, graine=len(a))
        pa = a[k] * fm + [xm, marge]
        pb = b[k] * f + [x, y]
        traits(fond, pa, pb, couleur)
        enveloppe(ImageDraw.Draw(fond), a * fm + [xm, marge], couleur)
        infos[orig[10:16].lstrip("0")] = {"points": int(len(a)), "x": x / W, "y": y / H, "w": im.width / W, "h": im.height / H}
    fond.convert("RGB").save(os.path.join(SORTIE, nom), "JPEG", quality=88, optimize=True)
    return {"fichier": nom, "montage": {"x": xm / W, "w": montage.width / W}, "negatifs": infos, "ratio": W / H}


# ------------------------------------------------------------------ deux photos fondues en une (4 novembre 1940)

def figure_montage_deux(illustration="1940-11-04/p1_IL000002", haut="FRAN_0568_000347_L", bas="FRAN_0568_000350_L",
                        nom="montage_cross.jpg"):
    """Le montage à gauche, ses deux négatifs empilés à droite, reliés par leurs points communs. Pour le cross de
    Roissy-en-France, le journal a fondu deux photos sans bord visible : le peloton (n° 347) en haut, les vainqueurs
    portés en triomphe (n° 350) devant."""
    ill = next(i for i in resultats()["illustrations"] if i["id"] == illustration)
    W, H, marge, ecart, entre = 2900, 1300, 20, 160, 150
    montage = Image.open(os.path.join(RACINE, ill["fichier"])).convert("RGB")
    fm = (H - 2 * marge) / montage.height
    montage = montage.resize((round(montage.width * fm), H - 2 * marge), Image.LANCZOS)
    xm = marge
    x0 = xm + montage.width + ecart
    largeur, hauteur = W - marge - x0, (H - 2 * marge - entre) // 2
    negatifs = []
    for orig, couleur in ((haut, BLEU), (bas, ROUGE)):
        im, f = scan(orig, max(largeur, hauteur) * 2)
        r = min(largeur / im.width, hauteur / im.height)
        negatifs.append((orig, couleur, im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS), f * r))
    largeur = max(n[2].width for n in negatifs)
    W = x0 + largeur + marge                      # pas de marge blanche inutile à droite
    fond = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    fond.paste(montage, (xm, marge))
    infos = {}
    for k, (orig, couleur, im, f) in enumerate(negatifs):
        x = x0 + (largeur - im.width) // 2
        y = marge + k * (hauteur + entre) + (hauteur - im.height) // 2
        fond.paste(im, (x, y))
        a, b, _ = apparier(ill["fichier"], f"LOT_1/{orig}.jpg", cote_imprimee=1200)
        e = echantillon(len(a), 30, graine=len(a))
        traits(fond, a[e] * fm + [xm, marge], b[e] * f + [x, y], couleur)
        enveloppe(ImageDraw.Draw(fond), a * fm + [xm, marge], couleur)
        infos[orig[10:16].lstrip("0")] = {"points": int(len(a)), "x": x / W, "y": y / H, "w": im.width / W, "h": im.height / H}
    fond.convert("RGB").save(os.path.join(SORTIE, nom), "JPEG", quality=88, optimize=True)
    return {"fichier": nom, "montage": {"x": xm / W, "w": montage.width / W}, "negatifs": infos, "ratio": W / H}


# ------------------------------------------------------------------ une paire simple : n° 380

def figure_paire(illustration="1940-11-05/p1_IL000009", original="FRAN_0568_000380_L", nom="correspondance_380.jpg"):
    """Illustration à gauche, scan à droite, points communs reliés, cadre de l'illustration projeté en rouge."""
    ill = next(i for i in resultats()["illustrations"] if i["id"] == illustration)
    a, b, M = apparier(ill["fichier"], f"LOT_1/{original}.jpg")
    H, marge, ecart = 1100, 20, 160
    im_i = Image.open(os.path.join(RACINE, ill["fichier"])).convert("RGB")
    fi = (H - 2 * marge) / im_i.height
    im_i = im_i.resize((round(im_i.width * fi), H - 2 * marge), Image.LANCZOS)
    im_o, fo = scan(original, 1700)
    fo2 = (H - 2 * marge) / im_o.height
    im_o = im_o.resize((round(im_o.width * fo2), H - 2 * marge), Image.LANCZOS)
    fo *= fo2
    W = 2 * marge + im_i.width + ecart + im_o.width
    fond = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    xo = marge + im_i.width + ecart
    fond.paste(im_i, (marge, marge))
    fond.paste(im_o, (xo, marge))
    k = echantillon(len(a), 34, graine=1)
    traits(fond, a[k] * fi + [marge, marge], b[k] * fo + [xo, marge], BLEU)
    # cadre de l'illustration projeté sur le négatif : la partie gardée par le journal
    w, h = Image.open(os.path.join(RACINE, ill["fichier"])).size
    coins = np.float32([[0, 0], [w, 0], [w, h], [0, h]]) @ M[:, :2].T + M[:, 2]
    p = [tuple(c * fo + [xo, marge]) for c in coins]
    ImageDraw.Draw(fond).line(p + [p[0]], fill=ROUGE, width=8)
    fond.convert("RGB").save(os.path.join(SORTIE, nom), "JPEG", quality=88, optimize=True)
    return {"fichier": nom, "points": int(len(a)), "ratio": W / H, "illustration_w": (marge + im_i.width) / W}


# ------------------------------------------------------------------ étage 1 : les 10 candidats DINOv2

def bande_candidats(illustration="1940-11-05/p1_IL000009", nom="candidats_380.jpg", n=6):
    ill = next(i for i in resultats()["illustrations"] if i["id"] == illustration)
    cands = sorted((c for c in ill["candidats"] if c["source"] == "illustration->original"), key=lambda c: c["rang_empreinte"])[:n]
    case, marge = 300, 14
    fond = Image.new("RGB", (n * (case + marge) - marge, case), "white")
    for k, c in enumerate(cands):
        im, _ = scan(c["original"], case - 24)
        x = k * (case + marge) + (case - im.width) // 2
        y = (case - im.height) // 2
        fond.paste(im, (x, y))
        if c["valide"]:
            ImageDraw.Draw(fond).rectangle([x - 9, y - 9, x + im.width + 8, y + im.height + 8], outline=ROUGE, width=9)
    fond.save(os.path.join(SORTIE, nom), "JPEG", quality=86, optimize=True)
    return {"fichier": nom, "scores": [c["score_empreinte"] for c in cands], "valides": [c["valide"] for c in cands],
            "numeros": [int(c["original"][10:16]) for c in cands], "points": [c.get("points_communs", 0) for c in cands]}


# ------------------------------------------------------------------ carte des 401 négatifs

def tsne(X, perplexite=12.0, iterations=900, graine=0):
    """t-SNE exact (Van der Maaten), suffisant pour 401 points."""
    n = len(X)
    somme = (X ** 2).sum(1)
    D = np.maximum(somme[:, None] + somme[None, :] - 2 * X @ X.T, 0)
    P = np.zeros((n, n))
    cible = np.log(perplexite)
    for i in range(n):
        Di = np.delete(D[i], i)
        bmin, bmax, beta = -np.inf, np.inf, 1.0
        for _ in range(60):
            Pi = np.exp(-(Di - Di.min()) * beta)
            s = Pi.sum()
            Hh = np.log(s) + beta * ((Di - Di.min()) * Pi).sum() / s
            if abs(Hh - cible) < 1e-5:
                break
            if Hh > cible:
                bmin, beta = beta, beta * 2 if bmax == np.inf else (beta + bmax) / 2
            else:
                bmax, beta = beta, beta / 2 if bmin == -np.inf else (beta + bmin) / 2
        P[i, np.arange(n) != i] = Pi / s
    P = P + P.T
    P = np.maximum(P / P.sum(), 1e-12)
    rng = np.random.default_rng(graine)
    Y = rng.normal(0, 1e-4, (n, 2))
    vitesse, gains = np.zeros_like(Y), np.ones_like(Y)
    for it in range(iterations):
        sy = (Y ** 2).sum(1)
        num = 1 / (1 + sy[:, None] + sy[None, :] - 2 * Y @ Y.T)
        np.fill_diagonal(num, 0)
        Q = np.maximum(num / num.sum(), 1e-12)
        PQ = (P * (12 if it < 100 else 1) - Q) * num
        dY = 4 * (PQ.sum(1)[:, None] * Y - PQ @ Y)
        gains = np.where((dY > 0) != (vitesse > 0), gains + 0.2, gains * 0.8).clip(0.01)
        vitesse = (0.5 if it < 250 else 0.8) * vitesse - 200 * gains * dY
        Y = Y + vitesse
        Y -= Y.mean(0)
    return Y


def carte(nom="carte_vectorielle.jpg", W=3000, H=1500, cote=100, marge=110):
    """L'espace des empreintes : chaque négatif devient un vecteur de 768 nombres (DINOv2), ramené à 2 dimensions
    (t-SNE) et posé à sa place, avec des axes ; les photos qui se ressemblent tombent côte à côte. Même couleur de
    cadre = même séance (numéros à 2 près et images proches, comme excel_descriptions.groupes_seances).
    Seules les photos publiées et celles rangées dans une séance sont affichées ; les autres restent un point gris."""
    import excel_descriptions as X
    r = resultats()
    ids = [o["id"] for o in r["originaux"]]
    brut = np.load(os.path.join(RACINE, "similarite_out", "empreintes_originaux.npy")).astype(np.float32)[:, 0]
    E = brut / np.linalg.norm(brut, axis=1, keepdims=True)
    Y = tsne(E)
    Y = (Y - Y.min(0)) / (Y.max(0) - Y.min(0))
    pos = {o: (marge + cote + Y[i, 0] * (W - 2 * marge - 2 * cote), H - marge - cote / 2 - Y[i, 1] * (H - 2 * marge - cote))
           for i, o in enumerate(ids)}
    groupes = X.groupes_seances(r["originaux"])
    palette = [BLEU, OCRE, VERT, (140, 80, 160), (30, 150, 150), (220, 110, 40), (90, 90, 90)]
    couleur_de, nombre = {}, 0
    for membres in sorted({tuple(sorted(v)) for v in groupes.values()}):
        for m in membres:
            couleur_de[m] = palette[nombre % len(palette)]
        nombre += 1
    fond = Image.new("RGB", (W, H), (250, 249, 246))
    d = ImageDraw.Draw(fond)
    for x in range(marge, W - 20, 120):                       # quadrillage léger : un espace, pas une grille d'images
        d.line([(x, 20), (x, H - marge)], fill=(232, 229, 223), width=2)
    for y in range(H - marge, 20, -120):
        d.line([(marge, y), (W - 20, y)], fill=(232, 229, 223), width=2)
    gris = (120, 116, 108)
    d.line([(marge, H - marge), (W - 30, H - marge)], fill=gris, width=5)          # axes
    d.polygon([(W - 30, H - marge), (W - 60, H - marge - 16), (W - 60, H - marge + 16)], fill=gris)
    d.line([(marge, H - marge), (marge, 30)], fill=gris, width=5)
    d.polygon([(marge, 30), (marge - 16, 60), (marge + 16, 60)], fill=gris)
    reperes = {"FRAN_0568_000344_L", "FRAN_0568_000345_L"}
    publies = {f["original"] for f in json.load(open(os.path.join(RACINE, "contexte_v2", "fiches.json"))).values()}
    montres = publies | set(couleur_de)
    for o in ids:
        if o not in montres:
            x, y = pos[o]
            d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(196, 191, 182))
    for o in sorted(montres, key=lambda o: pos[o][1]):        # de haut en bas : les vignettes du bas passent devant
        im, _ = S.charger_original(os.path.join("LOT_1", f"{o}.jpg"), cote=cote)
        im = ImageOps.autocontrast(im, cutoff=0.5).convert("RGB")
        x, y = int(pos[o][0] - im.width / 2), int(pos[o][1] - im.height / 2)
        cadre = (200, 38, 43) if o in reperes else couleur_de.get(o, (255, 255, 255))
        epaisseur = 7 if o in reperes else (5 if o in couleur_de else 3)
        d.rectangle([x - epaisseur, y - epaisseur, x + im.width + epaisseur - 1, y + im.height + epaisseur - 1], fill=cadre)
        fond.paste(im, (x, y))
    fond.save(os.path.join(SORTIE, nom), "JPEG", quality=86, optimize=True)
    i345 = ids.index("FRAN_0568_000345_L")
    return {"fichier": nom, "groupes": nombre, "negatifs_groupes": len(couleur_de), "affiches": len(montres),
            "publies": len(publies), "ratio": W / H, "dimensions": int(brut.shape[1]),
            "vecteur_345": [round(float(v), 3) for v in brut[i345, :4]],
            "cosinus_344_345": round(float(E[i345] @ E[ids.index("FRAN_0568_000344_L")]), 2),
            "reperes": {o[10:16].lstrip("0"): [pos[o][0] / W, pos[o][1] / H] for o in reperes}}


def tout():
    infos = {"montage": figure_montage(), "montage_cross": figure_montage_deux(), "paire_380": figure_paire(), "candidats_380": bande_candidats(), "carte": carte()}
    json.dump(infos, open(os.path.join(SORTIE, "correspondances.json"), "w"), indent=1, ensure_ascii=False)
    return infos


if __name__ == "__main__":
    print(json.dumps(tout(), indent=1, ensure_ascii=False))
