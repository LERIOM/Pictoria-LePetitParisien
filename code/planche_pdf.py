"""
Planche PDF d'un original retrouvé dans Le Petit Parisien.

  page 1 : le négatif numérisé brut, la zone gardée par le journal (en rouge), la version restaurée,
           puis la page du journal et la photo telle qu'imprimée ;
  page 2 : la version restaurée en grand ;
  page 3 : la fiche de contexte (contexte_v2.py) avec ses citations.

  .venv/bin/python code/planche_pdf.py FRAN_0568_000380_L [autres originaux…]
Sortie : planches_pdf/<original>.pdf

La « version restaurée » est un traitement d'affichage : cadre noir et bord du film rognés, niveaux étirés,
contraste local doux (CLAHE), légère netteté. Rien n'est ajouté ni effacé dans l'image.
"""
import io
import json
import os
import sys
from xml.sax.saxutils import escape

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFile, ImageFilter
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

import contexte_v2 as C

ImageFile.LOAD_TRUNCATED_IMAGES = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
SORTIE = os.path.join(RACINE, "planches_pdf")

ENCRE, GRIS, FILET, ROUGE = HexColor("#1c1b19"), HexColor("#6e6a63"), HexColor("#d8d4cc"), HexColor("#c8262b")
LARG, HAUT = landscape(A4)
MARGE = 34


def polices():
    avenir = "/System/Library/Fonts/Avenir Next.ttc"
    bask = "/System/Library/Fonts/Supplemental/Baskerville.ttc"
    try:
        for nom, f, i in (("Sans", avenir, 7), ("Sans-Medium", avenir, 5), ("Sans-Demi", avenir, 2),
                          ("Serif", bask, 0), ("Serif-Italic", bask, 2), ("Serif-Semi", bask, 4)):
            pdfmetrics.registerFont(TTFont(nom, f, subfontIndex=i))
        return {"sans": "Sans", "sans_m": "Sans-Medium", "sans_d": "Sans-Demi",
                "serif": "Serif", "serif_i": "Serif-Italic", "serif_s": "Serif-Semi"}
    except Exception:                       # hors macOS : polices de base du PDF
        return {"sans": "Helvetica", "sans_m": "Helvetica", "sans_d": "Helvetica-Bold",
                "serif": "Times-Roman", "serif_i": "Times-Italic", "serif_s": "Times-Bold"}


# ---------------------------------------------------------------- images

def cadre(gris):
    """Rectangle de l'image dans le scan : cadre noir pur, puis bord sombre du film (3 % au plus)."""
    H, W = gris.shape
    p = cv2.resize(gris, (W // 8, H // 8), interpolation=cv2.INTER_AREA).astype(float)

    def bornes(v, n):
        nz = np.where(v > 2)[0]
        a, b = nz[0], nz[-1] + 1
        lim = int(0.03 * len(v))
        while a < nz[0] + lim and v[a] < 15:
            a += 1
        while b > nz[-1] + 1 - lim and v[b - 1] < 15:
            b -= 1
        m = 0.004 * len(v)
        return int((a + m) * n / len(v)), int((b - m) * n / len(v))
    y0, y1 = bornes(np.percentile(p, 90, axis=1), H)
    x0, x1 = bornes(np.percentile(p, 90, axis=0), W)
    return x0, y0, x1, y1


def restaurer(scan):
    gris = np.asarray(scan.convert("L"))
    x0, y0, x1, y1 = cadre(gris)
    c = gris[y0:y1, x0:x1].astype(np.float32)
    lo, hi = np.percentile(c, (0.3, 99.7))
    c = (255 * np.clip((c - lo) / (hi - lo), 0, 1) ** 0.95).astype(np.uint8)
    c = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8)).apply(c)
    return Image.fromarray(c).filter(ImageFilter.UnsharpMask(radius=2.2, percent=55, threshold=3))


def zone_gardee(scan, boite):
    """Le scan, assombri hors de la zone gardée par le journal, avec la zone tracée en rouge."""
    im = scan.convert("RGB")
    voile = Image.new("RGB", im.size, (0, 0, 0))
    masque = Image.new("L", im.size, 150)
    ImageDraw.Draw(masque).rectangle(boite, fill=0)
    im = Image.composite(voile, im, masque)
    ImageDraw.Draw(im).rectangle(boite, outline=(200, 38, 43), width=max(8, im.width // 260))
    return im


def lecteur(im, cote):
    im = im.copy()
    im.thumbnail((cote, cote), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=88)
    buf.seek(0)
    return ImageReader(buf), im.size


def poser(c, im, x, y, w, h, cote=1800, gauche=False):
    """Image dans la boîte (x, y en bas à gauche), proportions gardées, centrée ou calée en haut à gauche ;
    renvoie la boîte réelle."""
    r, (iw, ih) = lecteur(im, cote)
    f = min(w / iw, h / ih)
    dw, dh = iw * f, ih * f
    px, py = (x, y + h - dh) if gauche else (x + (w - dw) / 2, y + (h - dh) / 2)
    c.drawImage(r, px, py, dw, dh)
    return px, py, dw, dh


# ---------------------------------------------------------------- texte

def para(c, texte, style, x, y_haut, largeur):
    """Paragraphe posé sous y_haut ; renvoie le y du bas."""
    p = Paragraph(texte, style)
    _, h = p.wrap(largeur, 1000)
    p.drawOn(c, x, y_haut - h)
    return y_haut - h


def styles(P):
    return {
        "chapeau": ParagraphStyle("chapeau", fontName=P["sans_m"], fontSize=8.5, leading=11, textColor=GRIS),
        "titre": ParagraphStyle("titre", fontName=P["serif"], fontSize=21, leading=25, textColor=ENCRE),
        "sous": ParagraphStyle("sous", fontName=P["sans"], fontSize=10, leading=13, textColor=GRIS),
        "num": ParagraphStyle("num", fontName=P["sans_d"], fontSize=9.5, leading=12, textColor=ENCRE),
        "expl": ParagraphStyle("expl", fontName=P["sans"], fontSize=8, leading=10.5, textColor=GRIS),
        "lib": ParagraphStyle("lib", fontName=P["sans_m"], fontSize=8, leading=10, textColor=GRIS),
        "val": ParagraphStyle("val", fontName=P["serif"], fontSize=11, leading=14.5, textColor=ENCRE),
        "cite": ParagraphStyle("cite", fontName=P["serif_i"], fontSize=9, leading=12, textColor=GRIS),
        "pied": ParagraphStyle("pied", fontName=P["sans"], fontSize=7.5, leading=10, textColor=GRIS),
    }


def pied(c, S, texte, numero):
    para(c, texte, S["pied"], MARGE, MARGE - 6, LARG - 2 * MARGE - 40)
    c.setFont(S["pied"].fontName, 7.5)
    c.setFillColor(GRIS)
    c.drawRightString(LARG - MARGE, MARGE - 15, f"{numero} / 3")


# ---------------------------------------------------------------- planche

def planche(original_id):
    originaux, ills = C.charger_resultats()
    o = originaux[original_id]
    pub = o["publications"][0]
    ill = ills[pub["illustration"]]
    cand = next(x for x in ill["candidats"] if x["original"] == original_id and x["valide"])
    fiches = json.load(open(os.path.join(RACINE, "contexte_v2", "fiches.json")))
    f = fiches.get(f"{original_id}|{pub['illustration']}")
    fi = f["fiche"] if f else None

    scan = Image.open(os.path.join(RACINE, o["fichier"]))
    scan.load()
    propre = restaurer(scan)
    gardee = zone_gardee(scan, cand["recadrage_pixels_original"])
    imprimee = Image.open(os.path.join(RACINE, ill["fichier"]))
    zone = os.path.join(C.SORTIE, "zones", f"{C.cle_publication(original_id, pub['illustration'])}.jpg")
    zone = Image.open(zone) if os.path.exists(zone) else None

    P = polices()
    S = styles(P)
    os.makedirs(SORTIE, exist_ok=True)
    chemin = os.path.join(SORTIE, f"{original_id}.pdf")
    c = canvas.Canvas(chemin, pagesize=(LARG, HAUT))
    titre = escape((fi and (fi["legende_de_cette_photo"] or fi["evenement"]["valeur"])) or o.get("legende") or original_id)
    titre = titre.replace("(Photo P. P.)", "").strip()
    c.setTitle(f"{original_id} : {titre}")
    publie = f"Publiée dans <i>Le Petit Parisien</i> du {C.date_fr(pub['date'])}, page {pub['page']}"
    note = ("Négatif : Archives nationales, fonds 11AR. Journal : Gallica (BnF). Zone gardée par le journal retrouvée "
            "automatiquement par appariement d'images (similarite.py). Version restaurée : traitement d'affichage, "
            "rien n'est ajouté ni effacé.")

    # ---- page 1 : brut | zone gardée | restauré, puis le journal
    y = HAUT - MARGE
    y = para(c, f"Négatif {original_id}, Archives nationales (fonds 11AR)", S["chapeau"], MARGE, y, LARG - 2 * MARGE)
    y = para(c, titre, S["titre"], MARGE, y - 4, LARG - 2 * MARGE)
    y = para(c, publie, S["sous"], MARGE, y - 3, LARG - 2 * MARGE)
    gouttiere = 16
    w3 = (LARG - 2 * MARGE - 2 * gouttiere) / 3
    h3 = min(w3 / (scan.width / scan.height), 250)
    yb = y - 16 - h3
    panneaux = [
        (scan.convert("RGB"), "1  Le négatif numérisé",
         "Le scan tel qu'il est conservé : cadre noir, bord du film, numéro manuscrit."),
        (gardee, "2  Ce que le journal a gardé",
         f"En rouge, la partie de la photo imprimée dans le journal, retrouvée par appariement "
         f"({cand['points_communs']} points communs)."),
        (propre, "3  Version restaurée",
         "Cadre rogné, niveaux étirés, contraste local doux et légère netteté. Rien n'est ajouté ni effacé."),
    ]
    for i, (im, num, expl) in enumerate(panneaux):
        x = MARGE + i * (w3 + gouttiere)
        poser(c, im, x, yb, w3, h3, 1600)
        yt = para(c, num, S["num"], x, yb - 7, w3)
        para(c, expl, S["expl"], x, yt - 2, w3)
    # le journal : zone de la page et photo imprimée
    yj_haut = yb - 62
    c.setStrokeColor(FILET)
    c.setLineWidth(0.6)
    c.line(MARGE, yj_haut + 8, LARG - MARGE, yj_haut + 8)
    bas = MARGE + 40                        # place pour les légendes au-dessus du pied de page
    hj = yj_haut - bas
    x = MARGE
    if zone is not None:
        bx, by, bw, bh = poser(c, zone, x, bas, w3, hj, 1400, gauche=True)
        para(c, f"La page du {C.date_fr(pub['date'])} autour de la photo, encadrée en rouge", S["expl"], bx, by - 4,
             max(bw, 110))
        x = bx + max(bw, 110) + gouttiere
    bx, by, bw, bh = poser(c, imprimee, x, bas, w3, hj, 1400, gauche=True)
    para(c, "La photo telle qu'imprimée", S["expl"], bx, by - 4, max(bw, 110))
    x = bx + max(bw, 110) + gouttiere
    if fi:
        xl, wl = max(x, MARGE + 2 * (w3 + gouttiere)), LARG - MARGE - max(x, MARGE + 2 * (w3 + gouttiere))
        yv = para(c, "Légende imprimée", S["lib"], xl, yj_haut, wl)
        yv = para(c, escape(f["lecture"].get("legende") or fi["legende_de_cette_photo"] or "—"), S["val"], xl, yv - 2, wl)
        if fi["titre_article"]:
            yv = para(c, "Titre de l'article", S["lib"], xl, yv - 9, wl)
            para(c, escape(fi["titre_article"]), S["val"], xl, yv - 2, wl)
    pied(c, S, note, 1)
    c.showPage()

    # ---- page 2 : la version restaurée en grand
    y = para(c, titre, S["sous"], MARGE, HAUT - MARGE, LARG - 2 * MARGE)
    poser(c, propre, MARGE, MARGE + 16, LARG - 2 * MARGE, y - 10 - MARGE - 16, 3000)
    pied(c, S, f"Version restaurée du négatif {original_id} (traitement d'affichage). " + publie + ".", 2)
    c.showPage()

    # ---- page 3 : la fiche
    y = HAUT - MARGE
    y = para(c, "Fiche de contexte", S["chapeau"], MARGE, y, LARG - 2 * MARGE)
    y = para(c, titre, S["titre"], MARGE, y - 4, LARG - 2 * MARGE)
    y = para(c, publie, S["sous"], MARGE, y - 3, LARG - 2 * MARGE) - 18
    wg = 240
    poser(c, imprimee, MARGE, y - 200, wg, 200, 1200)
    poser(c, propre, MARGE, y - 200 - 14 - 170, wg, 170, 1200)
    xd, wd = MARGE + wg + 28, LARG - 2 * MARGE - wg - 28
    if not fi:
        para(c, "Pas encore de fiche : lancer contexte_v2.py.", S["val"], xd, y, wd)
    else:
        def champ(libelle, valeur, citation=None, yy=None):
            yy = para(c, libelle, S["lib"], xd, yy, wd)
            yy = para(c, escape(valeur) if valeur else "<font color='#9a958c'>non établi par le journal</font>",
                      S["val"], xd, yy - 1, wd)
            if citation:
                yy = para(c, f"« {escape(citation)} »", S["cite"], xd, yy - 1, wd)
            return yy - 8
        d = fi["date_evenement"]
        date = f"{C.date_fr(d['valeur'])} (« {d['base']} »)" if d["valeur"] and d.get("base") else (C.date_fr(d["valeur"]) if d["valeur"] else None)
        y = champ("Description", fi["description"], None, y)
        y = champ("Événement", fi["evenement"]["valeur"], fi["evenement"]["valeur"] and fi["evenement"]["preuve"], y)
        y = champ("Lieu de la prise de vue", fi["lieu"]["valeur"], fi["lieu"]["valeur"] and fi["lieu"]["preuve"], y)
        y = champ("Date de la prise de vue", date, d["valeur"] and d["preuve"], y)
        pers = "; ".join(p["nom"] + (f" ({p['role']})" if p.get("role") else "") for p in fi["personnes"])
        y = champ("Personnes nommées par la légende", pers or None,
                  " / ".join(dict.fromkeys(p["preuve"] for p in fi["personnes"])) or None, y)
        for x in fi.get("contexte_article", []):
            lib = {"lieu": "lieu", "date_evenement": "date"}.get(x["champ"], x["champ"])
            val = C.date_fr(x["valeur"]) if x["champ"] == "date_evenement" else x["valeur"]
            y = champ(f"Contexte de l'article, non attribué à la photo ({lib})", val, x["preuve"], y)
        y = champ("Avant : notice de l'inventaire", o.get("description") or o.get("legende"), None, y)
    pied(c, S, "Fiche produite par contexte_v2.py : chaque fait est appuyé par une citation du journal, vérifiée "
               "automatiquement ; ce qui n'est pas prouvé est laissé vide. À valider par un archiviste.", 3)
    c.save()
    return chemin


if __name__ == "__main__":
    for a in sys.argv[1:] or ["FRAN_0568_000380_L"]:
        print(planche(a))
