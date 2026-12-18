"""
Images de la présentation de fin de hackathon (presentation/images/), à partir des résultats du pipeline.

Usage : .venv/bin/python presentation/images.py
"""
import glob
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFile

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "code"))
import contexte_v2 as C  # noqa: E402
from planche_pdf import restaurer, zone_gardee  # noqa: E402

ImageFile.LOAD_TRUNCATED_IMAGES = True
SORTIE = os.path.join(RACINE, "presentation", "images")
ROUGE = (200, 38, 43)


def sauver(im, nom, cote=1800):
    im = im.convert("RGB") if im.mode not in ("RGB", "L") else im.copy()   # thumbnail() modifie l'image en place
    im.thumbnail((cote, cote), Image.LANCZOS)
    im.save(os.path.join(SORTIE, nom), "JPEG", quality=86, optimize=True)


def paire(original_id, prefixe):
    """Négatif brut, zone gardée par le journal en rouge, restauré, coupure imprimée."""
    originaux, ills = C.charger_resultats()
    o = originaux[original_id]
    pub = o["publications"][0]
    ill = ills[pub["illustration"]]
    cand = next(x for x in ill["candidats"] if x["original"] == original_id and x["valide"])
    with Image.open(os.path.join(RACINE, o["fichier"])) as scan:
        scan.load()
        sauver(scan, f"{prefixe}_brut.jpg")
        sauver(zone_gardee(scan, cand["recadrage_pixels_original"]), f"{prefixe}_zone.jpg")
        sauver(restaurer(scan), f"{prefixe}_restaure.jpg", 2400)
    with Image.open(os.path.join(RACINE, ill["fichier"])) as imp:
        sauver(imp, f"{prefixe}_journal.jpg", 1400)
    # la page du journal, l'illustration encadrée
    with Image.open(C.chemin_page(pub["date"], pub["page"])) as page:
        page = page.convert("RGB")
        x0, y0, x1, y1 = C.rect_illustration(ill)
        ImageDraw.Draw(page).rectangle([x0 - 10, y0 - 10, x1 + 10, y1 + 10], outline=ROUGE, width=22)
        sauver(page, f"{prefixe}_page.jpg", 1600)
    return {"points_communs": cand["points_communs"], "date": pub["date"], "page": pub["page"]}


def restaure(original_id, nom, cote=2400):
    with Image.open(os.path.join(RACINE, "LOT_1", f"{original_id}.jpg")) as scan:
        sauver(restaurer(scan), nom, cote)


def recadre(nom_source, nom, ratio, cx=0.5):
    """Découpe une image restaurée au rapport largeur/hauteur voulu, centrée en x sur cx (0 à 1)."""
    im = Image.open(os.path.join(SORTIE, nom_source))
    w = min(im.width, int(im.height * ratio))
    x0 = int(min(max(0, cx * im.width - w / 2), im.width - w))
    im.crop((x0, 0, x0 + w, im.height)).save(os.path.join(SORTIE, nom), "JPEG", quality=86, optimize=True)


def boite_page(original_id):
    """Position de l'illustration dans sa page, en fractions de la page (pour la flèche de la diapositive)."""
    originaux, ills = C.charger_resultats()
    pub = originaux[original_id]["publications"][0]
    with Image.open(C.chemin_page(pub["date"], pub["page"])) as page:
        W, H = page.size
    x0, y0, x1, y1 = C.rect_illustration(ills[pub["illustration"]])
    return [round(x0 / W, 4), round(y0 / H, 4), round(x1 / W, 4), round(y1 / H, 4)]


def bandes_page(date, page, ratio, cy, nom, boites=False):
    """Bande de page au rapport voulu, centrée en y sur cy ; avec boites=True, les illustrations vues par
    Arkindex sont encadrées."""
    with Image.open(C.chemin_page(date, page)) as im:
        im = im.convert("RGB")
        if boites:
            d = ImageDraw.Draw(im)
            for e in json.load(open(os.path.join(RACINE, "illustrations_arkindex", date, "index.json"))):
                if e["page"] == page and e["nom"] != "bandeau-titre":
                    xs, ys = [p[0] for p in e["polygone"]], [p[1] for p in e["polygone"]]
                    d.rectangle([min(xs), min(ys), max(xs), max(ys)], outline=ROUGE, width=16)
        h = int(im.width / ratio)
        y0 = int(min(max(0, cy * im.height - h / 2), im.height - h))
        sauver(im.crop((0, y0, im.width, y0 + h)), nom, 1400)


def mosaique(nom, colonnes=12, lignes=6, case=(300, 225)):
    """Les négatifs de LOT_1 en petit, dans l'ordre des numéros (un sur deux pour couvrir tout le lot)."""
    fichiers = sorted(glob.glob(os.path.join(RACINE, "LOT_1", "*.jpg")))
    pas = max(1, len(fichiers) // (colonnes * lignes))
    choix = fichiers[::pas][:colonnes * lignes]
    W, H = case
    m = Image.new("L", (colonnes * W, lignes * H), 20)
    for i, f in enumerate(choix):
        with Image.open(f) as im:
            im.draft("L", (W * 2, H * 2))
            im = im.convert("L")
            im.thumbnail((W * 2, H * 2))
            r = im.width / im.height
            if r > W / H:
                nw = int(im.height * W / H); im = im.crop(((im.width - nw) // 2, 0, (im.width + nw) // 2, im.height))
            else:
                nh = int(im.width * H / W); im = im.crop((0, (im.height - nh) // 2, im.width, (im.height + nh) // 2))
            m.paste(im.resize((W - 6, H - 6), Image.LANCZOS), ((i % colonnes) * W + 3, (i // colonnes) * H + 3))
    m.save(os.path.join(SORTIE, nom), "JPEG", quality=80, optimize=True)


def part_gardee():
    """Part de la photo (dans le cadre de la plaque) que le journal a imprimée, pour chaque publication retrouvée."""
    import statistics
    import numpy as np
    from planche_pdf import cadre
    _, ills = C.charger_resultats()
    parts, cadres = [], {}
    for ill in ills.values():
        for c in ill.get("candidats", []):
            if not c.get("valide"):
                continue
            o = c["original"]
            if o not in cadres:
                with Image.open(os.path.join(RACINE, "LOT_1", f"{o}.jpg")) as im:
                    cadres[o] = cadre(np.asarray(im.convert("L")))
            X0, Y0, X1, Y1 = cadres[o]
            x0, y0, x1, y1 = c["recadrage_pixels_original"]
            ix, iy = max(0, min(x1, X1) - max(x0, X0)), max(0, min(y1, Y1) - max(y0, Y0))
            parts.append(ix * iy / ((X1 - X0) * (Y1 - Y0)))
    return {"publications": len(parts), "mediane": round(statistics.median(parts), 3),
            "moins_de_moitie": sum(p < 0.5 for p in parts)}


def paires_montage(prefixes, nom, cote=(520, 390)):
    """Planche du jeu de données : pour chaque paire, l'image imprimée au-dessus du négatif restauré."""
    w, h = cote
    m = Image.new("RGB", (len(prefixes) * (w + 30) - 30, 2 * h + 30), "white")
    for i, p in enumerate(prefixes):
        for j, suffixe in enumerate(("journal", "restaure")):
            im = Image.open(os.path.join(SORTIE, f"{p}_{suffixe}.jpg")).convert("RGB")
            im.thumbnail((w, h), Image.LANCZOS)
            m.paste(im, (i * (w + 30) + (w - im.width) // 2, j * (h + 30) + (h - im.height) // 2))
    m.save(os.path.join(SORTIE, nom), "JPEG", quality=86, optimize=True)


def coupe(original_id, illustration_id, prefixe):
    """Une publication précise : l'image imprimée, et le négatif avec la partie gardée par le journal en rouge."""
    _, ills = C.charger_resultats()
    ill = ills[illustration_id]
    cand = next(x for x in ill["candidats"] if x["original"] == original_id and x["valide"])
    with Image.open(os.path.join(RACINE, "LOT_1", f"{original_id}.jpg")) as scan:
        scan.load()
        sauver(zone_gardee(scan, cand["recadrage_pixels_original"]), f"{prefixe}_zone.jpg")
    with Image.open(os.path.join(RACINE, ill["fichier"])) as imp:
        sauver(imp, f"{prefixe}_journal.jpg", 1400)


def listes():
    """Numéros des négatifs pour les grilles de la présentation : datés par les archivistes (tableur d'origine),
    publiés (fiches), même séance et image absente (tableur complété, colonne « Source et fiabilité »)."""
    import openpyxl

    def lignes(chemin):
        ws = openpyxl.load_workbook(chemin, read_only=True).active
        rangs = list(ws.iter_rows(min_row=11, values_only=True))
        entete = [str(c or "").split("\n")[0].strip() for c in rangs[0]]
        for r in rangs[2:]:
            d = dict(zip(entete, r))
            f = str(d.get("Nommage fichiers de lecture") or "")
            if f.startswith("FRAN_0568_"):
                yield int(f[10:16]), d
    origine = [p for p in glob.glob(os.path.join(RACINE, "LOT_1", "*.xlsx")) if "compl" in p.lower()][0]
    dates = [n for n, d in lignes(origine) if hasattr(d.get("Date de parution"), "year")]   # 330 : note « variante… »
    source = {n: str(d.get("Source et fiabilité") or "")
              for n, d in lignes(os.path.join(RACINE, "LOT_1", "FRAN_RCL_0568_Petit_Parisien_11AR_lot1_descriptions.xlsx"))}
    fiches = json.load(open(os.path.join(RACINE, "contexte_v2", "fiches.json")))
    return {"total": max(source), "dates_inventaire": sorted(dates),
            "publies": sorted({int(f["original"][10:16]) for f in fiches.values()}),
            "seance": sorted(n for n, s in source.items() if s.startswith("Non publiée. Lieu")),
            "absentes": sorted(n for n, s in source.items() if s.startswith("Image absente"))}


if __name__ == "__main__":
    os.makedirs(SORTIE, exist_ok=True)
    infos = {"380": paire("FRAN_0568_000380_L", "380"), "029": paire("FRAN_0568_000029_L", "029")}
    for o in ("278", "046", "122", "345"):
        restaure(f"FRAN_0568_000{o}_L", f"{o}_restaure.jpg")
    mosaique("mosaique.jpg")
    recadre("278_restaure.jpg", "titre_278.jpg", 6.73 / 7.5, cx=0.45)
    recadre("046_restaure.jpg", "fin_046.jpg", 6.73 / 7.5, cx=0.5)
    infos["380"]["boite_page"] = boite_page("FRAN_0568_000380_L")
    bandes_page("1940-11-05", 1, 3.343 / 2.0, 0.0, "gallica_haut.jpg")
    bandes_page("1940-11-05", 1, 3.343 / 2.0, 0.42, "arkindex_page.jpg", boites=True)
    # deck « plus de diapos, moins chargées » : exemples supplémentaires
    for o in ("199", "236", "344", "110", "290"):
        restaure(f"FRAN_0568_000{o}_L", f"{o}_restaure.jpg", 1800)
    with Image.open(os.path.join(RACINE, "contexte_v2", "zones", "FRAN_0568_000236_L__1940-10-26_p1_IL000004.jpg")) as z:
        sauver(z.crop((500, 695, 1500, 1300)), "236_montage.jpg", 1600)      # montage de 3 vues + légende
    infos["listes"] = listes()
    infos["recadrage"] = part_gardee()
    for o in ("236", "344"):
        infos[o] = paire(f"FRAN_0568_000{o}_L", o)
    paires_montage(["380", "029", "236", "344"], "paires.jpg")
    coupe("FRAN_0568_000044_L", "1940-10-22/p1_IL000004", "044")     # le journal ne garde que l'homme au bureau
    coupe("FRAN_0568_000020_L", "1940-10-11/p4_IL000005", "020")     # il garde le mur, pas l'homme qui regarde
    import correspondances
    infos["correspondances"] = correspondances.tout()
    json.dump(infos, open(os.path.join(SORTIE, "infos.json"), "w"), indent=1)
    print(json.dumps(infos), sorted(os.listdir(SORTIE)))
