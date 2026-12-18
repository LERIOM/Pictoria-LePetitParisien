"""
Prépare l'envoi des ALTO Gallica vers Arkindex et relie les illustrations à leur texte.

Usage :
  python3 code/alto_arkindex.py apercu      -> arkindex_apercu/<date>.json (ce qui serait envoyé) + bilan
  python3 code/alto_arkindex.py originaux   -> retrouve dans les ALTO les photos datées de LOT_1

Rien n'est envoyé à Arkindex : ce script produit les éléments, polygones, transcriptions
et métadonnées tels que les attendent les opérations CreateElements, CreateTranscriptions
et CreateMetaDataBulk, pour vérification avant l'import réel.
"""
import glob
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta
from difflib import SequenceMatcher

NS = "{http://bibnum.bnf.fr/ns/alto_prod}"
DOSSIER_ALTO = "alto_1940"
DOSSIER_IMAGES = "petit_parisien_1940"
DOSSIER_APERCU = "arkindex_apercu"

# Liens illustration -> texte, en pixels de la page d'origine (~3430 px de large)
ECART_LEGENDE = 140      # distance max entre le bord de l'illustration et sa légende
ECART_TITRE = 1400       # distance max au-dessus pour chercher un titre
RECOUVREMENT_MIN = 0.5   # part de la largeur commune requise pour être dans la même colonne


# ---------------------------------------------------------------- lecture ALTO

def rect(e):
    x, y = int(float(e.get("HPOS"))), int(float(e.get("VPOS")))
    return x, y, x + int(float(e.get("WIDTH"))), y + int(float(e.get("HEIGHT")))


def polygone(r, larg, haut):
    """Rectangle -> polygone fermé Arkindex, rogné aux bords de l'image."""
    x1, y1, x2, y2 = max(0, r[0]), max(0, r[1]), min(larg, r[2]), min(haut, r[3])
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2], [x1, y1]]


def texte_ligne(ligne):
    mots = []
    for s in ligne.iter(NS + "String"):
        sub = s.get("SUBS_TYPE")
        if sub == "HypPart1":
            mots.append(s.get("SUBS_CONTENT") or s.get("CONTENT"))
        elif sub != "HypPart2":   # la 2e moitié d'un mot coupé est déjà dans la 1re
            mots.append(s.get("CONTENT"))
    return " ".join(m for m in mots if m)


def lire_page(chemin):
    racine = ET.parse(chemin).getroot()
    page = racine.find(f".//{NS}Page")
    larg, haut = int(float(page.get("WIDTH"))), int(float(page.get("HEIGHT")))
    tailles = {st.get("ID"): float(st.get("FONTSIZE", 0)) for st in racine.iter(NS + "TextStyle")}
    illus = [{"id": il.get("ID"), "rect": rect(il)} for il in racine.iter(NS + "Illustration")]
    blocs = []
    for tb in racine.iter(NS + "TextBlock"):
        lignes = [texte_ligne(l) for l in tb.iter(NS + "TextLine")]
        texte = "\n".join(l for l in lignes if l)
        if not texte.strip():
            continue
        conf = [float(s.get("WC")) for s in tb.iter(NS + "String") if s.get("WC")]
        refs = (tb.get("STYLEREFS") or "").split()
        police = max((tailles.get(r, 0) for r in refs), default=0) or max(
            (tailles.get(s.get("STYLEREFS"), 0) for s in tb.iter(NS + "String")), default=0)
        blocs.append({"id": tb.get("ID"), "rect": rect(tb), "texte": texte, "police": police,
                      "confiance": round(sum(conf) / len(conf), 3) if conf else None})
    return {"largeur": larg, "hauteur": haut, "illustrations": illus, "blocs": blocs}


# ---------------------------------------------------------------- liens image <-> texte

def recouvrement_h(a, b):
    commun = min(a[2], b[2]) - max(a[0], b[0])
    return max(0, commun) / max(1, min(a[2] - a[0], b[2] - b[0]))


RENVOI = re.compile(r"(?i)^\W*(sui\w*|voir|voy\w*)\b.{0,15}\d\W*$")   # « Suite page 3 », même mal lu


def est_renvoi(b):
    t = b["texte"].replace("\n", " ").strip()
    return len(t) < 30 and bool(RENVOI.match(t))


def est_titre(b):
    """Bloc court majoritairement en capitales (les tailles de police des ALTO ne sont pas fiables)."""
    lettres = [c for c in b["texte"] if c.isalpha()]
    return (len(lettres) >= 6 and len(b["texte"].split()) <= 15
            and sum(c.isupper() for c in lettres) / len(lettres) >= 0.7)


def est_bandeau(il, page, premiere_page):
    """Titre du journal en haut de la une : pas une illustration de contenu."""
    x1, y1, x2, _ = il["rect"]
    return premiere_page and y1 < 0.05 * page["hauteur"] and (x2 - x1) > 0.5 * page["largeur"]


def relier(page, premiere_page=False):
    """Pour chaque illustration : légende probable (bloc le plus proche dessus ou dessous, hors titres et
    renvois) et titre (bloc en capitales le plus proche au-dessus, dans la même colonne)."""
    liens = {}
    for il in page["illustrations"]:
        if est_bandeau(il, page, premiere_page):
            liens[il["id"]] = {"role": "bandeau-titre", "legende": None, "titre": None, "texte_dans_image": []}
            continue
        r = il["rect"]
        proches, titres, dedans = [], [], []
        for b in page["blocs"]:
            br = b["rect"]
            if recouvrement_h(r, br) < RECOUVREMENT_MIN or est_renvoi(b):
                continue
            if br[1] >= r[1] and br[3] <= r[3]:
                dedans.append(b)
                continue
            ecart = br[1] - r[3] if br[1] >= r[3] else (r[1] - br[3] if br[3] <= r[1] else None)
            if ecart is None:
                continue
            if est_titre(b):
                if br[3] <= r[1] and ecart <= ECART_TITRE:
                    titres.append((ecart, b))
            elif ecart <= ECART_LEGENDE and len(b["texte"].split()) <= 80:
                proches.append((br[1] >= r[3], ecart, b))
        # La légende est d'abord cherchée sous l'image, sinon au-dessus
        dessous = [(e, b) for sous, e, b in proches if sous]
        dessus = [(e, b) for sous, e, b in proches if not sous]
        legende = min(dessous or dessus, key=lambda t: t[0])[1] if proches else None
        titre = min(titres, key=lambda t: t[0])[1] if titres else None
        liens[il["id"]] = {
            "role": "illustration",
            "legende": legende["id"] if legende else None,
            "titre": titre["id"] if titre else None,
            "texte_dans_image": [b["id"] for b in dedans],
        }
    return liens


# ---------------------------------------------------------------- aperçu Arkindex

def apercu_numero(jour):
    """Ce qui serait créé dans Arkindex pour un numéro (dossier -> pages -> zones)."""
    ark = numeros_connus().get(jour, "")
    numero = {
        "element": {"type": "numero", "name": jour},
        "metadonnees": [
            {"type": "date", "name": "Date de parution", "value": jour},
            {"type": "reference", "name": "ARK", "value": ark},
            {"type": "url", "name": "Gallica", "value": f"https://gallica.bnf.fr/ark:/12148/{ark}"},
        ],
        "pages": [],
    }
    for chemin in sorted(glob.glob(os.path.join(DOSSIER_ALTO, jour, "page_*.xml"))):
        n = int(re.search(r"page_(\d+)", chemin).group(1))
        p = lire_page(chemin)
        image = os.path.join(DOSSIER_IMAGES, jour, f"page_{n:02d}.jpg")
        blocs = {b["id"]: b for b in p["blocs"]}
        liens = relier(p, premiere_page=(n == 1))
        enfants, transcriptions, metadonnees = [], [], []
        for il in p["illustrations"]:
            nom = il["id"].split("_")[-1]
            l = liens[il["id"]]
            enfants.append({"name": nom, "type": "bandeau" if l["role"] == "bandeau-titre" else "illustration",
                            "polygon": polygone(il["rect"], p["largeur"], p["hauteur"])})
            for cle, libelle in (("legende", "Légende probable"), ("titre", "Titre au-dessus")):
                if l[cle]:
                    metadonnees.append({"element": nom, "type": "text", "name": libelle, "value": blocs[l[cle]]["texte"]})
        for b in p["blocs"]:
            nom = b["id"].split("_")[-1]
            enfants.append({"name": nom, "type": "text_block", "polygon": polygone(b["rect"], p["largeur"], p["hauteur"])})
            transcriptions.append({"element": nom, "text": b["texte"], "confidence": b["confiance"]})
        numero["pages"].append({
            "element": {"type": "page", "name": str(n)},
            "image": {"fichier": image, "present": os.path.exists(image), "taille_alto": [p["largeur"], p["hauteur"]]},
            "CreateElements": enfants,
            "CreateTranscriptions": transcriptions,
            "CreateMetaDataBulk": metadonnees,
            "liens": liens,
        })
    return numero


def commande_apercu():
    os.makedirs(DOSSIER_APERCU, exist_ok=True)
    total = {"numeros": 0, "pages": 0, "illustrations": 0, "blocs": 0, "legendes": 0, "titres": 0, "tailles_ko": 0}
    for jour in sorted(os.listdir(DOSSIER_ALTO)):
        if not glob.glob(os.path.join(DOSSIER_ALTO, jour, "page_*.xml")):
            continue
        num = apercu_numero(jour)
        with open(os.path.join(DOSSIER_APERCU, f"{jour}.json"), "w") as f:
            json.dump(num, f, ensure_ascii=False, indent=1)
        total["numeros"] += 1
        for pg in num["pages"]:
            total["pages"] += 1
            total["illustrations"] += sum(e["type"] == "illustration" for e in pg["CreateElements"])
            total["blocs"] += sum(e["type"] == "text_block" for e in pg["CreateElements"])
            total["legendes"] += sum(1 for l in pg["liens"].values() if l["legende"])
            total["titres"] += sum(1 for l in pg["liens"].values() if l["titre"])
            if pg["image"]["present"]:
                from PIL import Image
                with Image.open(pg["image"]["fichier"]) as im:
                    if list(im.size) != pg["image"]["taille_alto"]:
                        total["tailles_ko"] += 1
                        print(f"  taille différente : {pg['image']['fichier']} {im.size} vs ALTO {pg['image']['taille_alto']}")
    print(json.dumps(total, ensure_ascii=False))


# ---------------------------------------------------------------- vérité terrain LOT_1

def numeros_connus():
    """Date -> ARK, depuis la liste enregistrée sur Gallica."""
    if not hasattr(numeros_connus, "cache"):
        r = ET.parse("issues_1940.xml").getroot()
        numeros_connus.cache = {
            (date(1940, 1, 1) + timedelta(days=int(i.get("dayOfYear")) - 1)).isoformat(): i.get("ark")
            for i in r.iter("issue")}
    return numeros_connus.cache


def lire_lot1():
    """Lignes du tableur des originaux (stdlib, sans openpyxl)."""
    chemin = [p for p in glob.glob("LOT_1/*.xlsx") if "compl" in p.lower()] or glob.glob("LOT_1/*.xlsx")
    z = zipfile.ZipFile(chemin[0])
    m = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    chaines = ["".join(t.text or "" for t in si.iter(m + "t"))
               for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(m + "si")]
    lignes = []
    for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(m + "row"):
        d = {}
        for c in row.iter(m + "c"):
            v = c.find(m + "v")
            if v is not None:
                d[re.match(r"[A-Z]+", c.get("r")).group(0)] = chaines[int(v.text)] if c.get("t") == "s" else v.text
        lignes.append(d)
    i_entete = max(range(min(30, len(lignes))), key=lambda i: len(lignes[i]))
    entete = {v.split("\n")[0].strip(): k for k, v in lignes[i_entete].items()}
    photos = []
    for d in lignes[i_entete + 1:]:
        if not (d.get(entete["N°"]) or "").isdigit():
            continue
        brut = d.get(entete["Date de parution"])
        jour = None
        if brut and re.fullmatch(r"\d+(\.0)?", brut):
            jour = (date(1899, 12, 30) + timedelta(days=int(float(brut)))).isoformat()
        photos.append({"fichier": d.get(entete["Nommage fichiers de lecture"]), "date": jour, "date_brute": brut,
                       "titre": d.get(entete["Titre de l'article"]), "legende": d.get(entete["Légende de l'image"]),
                       "description": d.get(entete["Intitulé / Description"])})
    return photos


def normaliser(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t).split()


def similarite(cible, texte):
    """Meilleure correspondance de la cible dans le texte (fenêtre glissante, tolérante à l'OCR)."""
    c, t = normaliser(cible), normaliser(texte)
    if not c or not t:
        return 0.0
    # Filtre rapide : assez de mots en commun avant la comparaison fine
    if len(set(c) & set(t)) < 0.4 * len(set(c)):
        return 0.0
    cj, n = " ".join(c), len(c)
    return max(SequenceMatcher(None, cj, " ".join(t[i:i + n])).ratio() for i in range(max(1, len(t) - n + 1)))


def commande_originaux():
    photos = [p for p in lire_lot1() if p["date"] and (p["titre"] or p["legende"])]
    print(f"{len(photos)} originaux datés avec titre ou légende\n")
    resultats = []
    for ph in photos:
        pages = sorted(glob.glob(os.path.join(DOSSIER_ALTO, ph["date"], "page_*.xml")))
        if not pages:
            print(f"{ph['fichier']} ({ph['date']}) : ALTO pas encore téléchargé")
            continue
        meilleur = (0, None)
        for chemin in pages:
            p = lire_page(chemin)
            liens = relier(p, premiere_page=chemin.endswith("page_01.xml"))
            for b in p["blocs"]:
                for champ in ("legende", "titre"):
                    score = similarite(ph[champ], b["texte"]) if ph[champ] else 0
                    if score > meilleur[0]:
                        illus = [i for i, l in liens.items() if b["id"] in (l["legende"], l["titre"])]
                        meilleur = (score, (chemin, b, illus, champ))
        if meilleur[1] is None:
            print(f"{ph['fichier']} ({ph['date']}) : rien trouvé")
            continue
        score, (chemin, bloc, illus, champ) = meilleur
        resultats.append({"original": ph["fichier"], "date": ph["date"], "page": os.path.basename(chemin),
                          "score": round(score, 2), "champ": champ, "bloc": bloc["id"], "illustrations": illus})
        print(f"{ph['fichier']} ({ph['date']}) {champ} retrouvé à {score:.2f} -> {os.path.basename(chemin)} "
              f"bloc {bloc['id']}{' -> illustration ' + ', '.join(illus) if illus else ' (aucune illustration reliée)'}")
        print(f"   cherché : {ph[champ][:90]}")
        print(f"   trouvé  : {bloc['texte'][:90].replace(chr(10), ' ')}")
    os.makedirs(DOSSIER_APERCU, exist_ok=True)
    with open(os.path.join(DOSSIER_APERCU, "originaux.json"), "w") as f:
        json.dump(resultats, f, ensure_ascii=False, indent=1)
    fiables = [r for r in resultats if r["score"] >= 0.85]
    print(f"\n{len(fiables)}/{len(photos)} retrouvés avec un score >= 0,85, "
          f"dont {sum(1 for r in fiables if r['illustrations'])} reliés à une illustration")


if __name__ == "__main__":
    commandes = {"apercu": commande_apercu, "originaux": commande_originaux}
    if len(sys.argv) != 2 or sys.argv[1] not in commandes:
        sys.exit(f"Usage : python3 {sys.argv[0]} {{{'|'.join(commandes)}}}")
    commandes[sys.argv[1]]()
