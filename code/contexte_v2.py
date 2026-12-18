"""
Méthode v2 : une fiche de contexte vérifiée pour chaque photo originale retrouvée dans Le Petit Parisien.

Pour chaque publication (original ↔ illustration du journal) :
  1. zone      découpe autour de l'illustration (photo + légende + titre + début d'article), agrandie pour
               ne couper aucun bloc de texte ALTO ; photo encadrée en rouge, vue du montage en bleu.
  2. lecture   Claude relit cette zone en haute résolution (re-OCR ciblé) : légende, titre, article,
               texte incrusté, renvois « voir page N ».
  3. fiche     Claude rédige la fiche (événement, lieu, date, personnes, description) à partir de la lecture,
               de l'OCR Gallica de la colonne et des pages de renvoi, de la photo originale et de la notice
               d'inventaire ; chaque fait est accompagné d'une citation exacte du texte imprimé.
  4. contrôle  en code : chaque citation doit se retrouver dans la lecture, l'OCR ou l'inventaire ; les noms
               doivent figurer dans leur citation ; « hier », « avant-hier », « dimanche » sont recalculés ;
               les noms propres de la description doivent venir des sources. Ce qui n'est pas prouvé est
               retiré de la fiche publiée et noté dans « retires ».

  python code/contexte_v2.py reference              les 20 photos de tests/reference
  python code/contexte_v2.py reference dev          seulement le groupe dev (ou test)
  python code/contexte_v2.py tout                   toutes les photos retrouvées (saute celles déjà faites)
  python code/contexte_v2.py FRAN_0568_000237_L …   des originaux précis
  python code/contexte_v2.py recontroler            rejoue seulement le contrôle (sans API)
  python code/contexte_v2.py bilan                  statistiques des fiches (sans API)
Sortie : contexte_v2/fiches.json, contexte_v2/zones/<original>__<illustration>.jpg
"""
import base64
import datetime as dt
import difflib
import io
import json
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFile
from rapidfuzz import fuzz

import alto_arkindex as A

ImageFile.LOAD_TRUNCATED_IMAGES = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
SORTIE = os.path.join(RACINE, "contexte_v2")
MODELE = "claude-opus-5-5"
PRIX = {"entree": 4.0, "sortie": 20.0, "cache_ecriture": 5.0, "cache_lecture": 0.2}   # $ par million de jetons
SEUIL_PREUVE = 0.8          # similarité floue minimale citation / source, calibrée sur 320 citations
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


# ---------------------------------------------------------------- données

def charger_resultats():
    res = json.load(open(os.path.join(RACINE, "similarite_out", "resultats.json")))
    return {o["id"]: o for o in res["originaux"]}, {i["id"]: i for i in res["illustrations"]}


def chemin_page(date, page):
    return os.path.join(RACINE, "petit_parisien_1940", date, f"page_{page:02d}.jpg")


def chemin_alto(date, page):
    return os.path.join(RACINE, "alto_1940", date, f"page_{page:02d}.xml")


def rect_illustration(ill):
    xs, ys = [p[0] for p in ill["polygone_page"]], [p[1] for p in ill["polygone_page"]]
    return min(xs), min(ys), max(xs), max(ys)


def texte_colonnes(blocs, largeur):
    """Texte de blocs ALTO dans l'ordre de lecture approximatif : colonne par colonne, de haut en bas."""
    col = largeur / 8
    return "\n".join(b["texte"] for b in sorted(blocs, key=lambda b: (round(b["rect"][0] / col), b["rect"][1])))


# ---------------------------------------------------------------- 1. zone

def zone_contexte(ill, page):
    x0, y0, x1, y1 = rect_illustration(ill)
    W, H = page["largeur"], page["hauteur"]
    bw, bh = x1 - x0, y1 - y0
    Z = [max(0, x0 - 0.35 * bw), max(0, y0 - max(0.45 * bh, 400)),
         min(W, x1 + 0.35 * bw), min(H, y1 + max(0.45 * bh, 500))]
    haut_max, bas_max = max(0, Z[1] - 1200), min(H, Z[3] + 1200)
    gauche_max, droite_max = max(0, Z[0] - 700), min(W, Z[2] + 700)
    for _ in range(2):                             # deux passes : un élargissement peut en couper d'autres
        for b in page["blocs"]:
            bx0, by0, bx1, by1 = b["rect"]
            dedans_h = (min(bx1, Z[2]) - max(bx0, Z[0])) >= 0.6 * max(1, bx1 - bx0)
            dedans_v = (min(by1, Z[3]) - max(by0, Z[1])) >= 0.6 * max(1, by1 - by0)
            if dedans_h and by0 < Z[3] < by1:      # bloc coupé par le bas de la zone
                Z[3] = min(bas_max, by1 + 20)
            if dedans_h and by0 < Z[1] < by1:      # bloc coupé par le haut
                Z[1] = max(haut_max, by0 - 20)
            if dedans_v and bx0 < Z[2] < bx1:      # titre ou article voisin coupé à droite
                Z[2] = min(droite_max, bx1 + 20)
            if dedans_v and bx0 < Z[0] < bx1:      # coupé à gauche
                Z[0] = max(gauche_max, bx0 - 20)
    return [int(v) for v in Z]


def image_zone(pub, ill, Z, chemin_jpg):
    with Image.open(chemin_page(pub["date"], pub["page"])) as im:
        reg = im.convert("RGB").crop(Z)
    d = ImageDraw.Draw(reg)
    x0, y0, x1, y1 = rect_illustration(ill)
    d.rectangle([x0 - Z[0], y0 - Z[1], x1 - Z[0], y1 - Z[1]], outline=(220, 0, 0), width=8)
    montage = pub.get("montage_probable") and pub.get("zone_dans_illustration")
    if montage:
        zx0, zy0, zx1, zy1 = pub["zone_dans_illustration"]
        w, h = x1 - x0, y1 - y0
        d.rectangle([x0 + zx0 * w - Z[0] + 14, y0 + zy0 * h - Z[1] + 14, x0 + zx1 * w - Z[0] - 14,
                     y0 + zy1 * h - Z[1] - 14], outline=(0, 80, 255), width=10)
    reg.thumbnail((2000, 2000))
    reg.save(chemin_jpg, "JPEG", quality=88)
    return bool(montage)


def b64(chemin, cote=None):
    if cote is None:
        return base64.standard_b64encode(open(chemin, "rb").read()).decode()
    with Image.open(chemin) as im:
        im = im.convert("RGB")
        im.thumbnail((cote, cote))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode()


def bloc_image(donnees):
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": donnees}}


# ---------------------------------------------------------------- appels Claude

def texte_ou_null(description):
    return {"anyOf": [{"type": "string"}, {"type": "null"}], "description": description}


SCHEMA_LECTURE = {
    "type": "object", "additionalProperties": False,
    "required": ["legende", "legende_de_cette_vue", "titre", "article", "texte_dans_image", "renvois"],
    "properties": {
        "legende": texte_ou_null("Légende imprimée de la photo encadrée en rouge, en entier, crédit compris."),
        "legende_de_cette_vue": texte_ou_null("La partie de la légende qui concerne la photo étudiée (la vue encadrée "
                                              "en bleu s'il y en a une, sinon la photo encadrée en rouge), mot pour mot. "
                                              "Si une légende commune décrit plusieurs photos (« De haut en bas », "
                                              "« À gauche »…), choisis la partie d'après la position de la photo dans "
                                              "la mise en page."),
        "titre": texte_ou_null("Titre, surtitre et sous-titres de l'article auquel la photo se rattache."),
        "article": texte_ou_null("Tout le texte de cet article visible dans la zone, dans l'ordre de lecture."),
        "texte_dans_image": texte_ou_null("Texte imprimé par-dessus la photo elle-même."),
        "renvois": {"type": "array", "items": {"type": "integer"},
                    "description": "Numéros de page des renvois (« voir page 3 », « suite page 2 »)."},
    },
}

PREUVE = texte_ou_null("Citation exacte du texte imprimé (lecture, OCR ou notice) qui établit la valeur.")
RATTACHEMENTS = ["legende", "titre", "texte_dans_image", "article_scene_photographiee", "article_contexte", "inventaire"]
RATTACHEMENT = {"anyOf": [{"type": "string", "enum": RATTACHEMENTS}, {"type": "null"}],
                "description": "D'où vient le lien entre cette valeur et la photo."}
SCHEMA_FICHE = {
    "type": "object", "additionalProperties": False,
    "required": ["legende_de_cette_photo", "titre_article", "evenement", "lieu", "date_evenement", "personnes",
                 "description", "ce_qu_on_voit", "doutes"],
    "properties": {
        "legende_de_cette_photo": texte_ou_null("Ce que la légende dit de cette photo-ci, texte propre."),
        "titre_article": texte_ou_null("Titre de l'article, texte propre."),
        "evenement": {"type": "object", "additionalProperties": False, "required": ["valeur", "preuve", "rattachement"],
                      "properties": {"valeur": texte_ou_null("Événement ou sujet que la photo illustre."), "preuve": PREUVE,
                                     "rattachement": RATTACHEMENT}},
        "lieu": {"type": "object", "additionalProperties": False, "required": ["valeur", "preuve", "rattachement"],
                 "properties": {"valeur": texte_ou_null("Lieu de la prise de vue."), "preuve": PREUVE,
                                "rattachement": RATTACHEMENT}},
        "date_evenement": {"type": "object", "additionalProperties": False,
                           "required": ["valeur", "base", "preuve", "rattachement"],
                           "properties": {"rattachement": RATTACHEMENT,
                               "valeur": {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]},
                               "base": texte_ou_null("Le mot du texte qui donne la date : « hier », « dimanche », "
                                                     "une date écrite…"),
                               "preuve": PREUVE}},
        "personnes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["nom", "role", "preuve"],
            "properties": {"nom": {"type": "string"}, "role": texte_ou_null("Rôle donné par le texte."),
                           "preuve": {"type": "string"}}}},
        "description": {"type": "string"},
        "ce_qu_on_voit": {"type": "string"},
        "doutes": texte_ou_null("Ce qui reste incertain."),
    },
}

CONSIGNE_FICHE = """Tu rédiges la notice documentaire d'une photographie originale (négatif du fonds du Petit Parisien, Archives nationales), à partir de sa publication dans Le Petit Parisien en 1940. Règle absolue : aucune information fausse. Mieux vaut un champ vide qu'une supposition.

- Chaque fait (événement, lieu, date, personne) doit être soutenu par une citation exacte du texte fourni : lecture de la zone, OCR Gallica ou notice d'inventaire. Copie la citation mot pour mot (tu peux corriger une faute d'OCR évidente). Sans citation, mets null.
- Montage de plusieurs photos : ne retiens que ce que le texte dit de LA vue qui correspond à l'original (encadrée en bleu). Ne transfère jamais à cette photo le lieu, la date ou les personnes d'une autre vue.
- Personnes : seulement celles que le texte désigne sur cette photo-ci. Ne nomme personne d'autre. Le rôle vient du texte.
- Date de l'événement : seulement si le texte la donne ou permet de la calculer (« hier » = veille du numéro, « avant-hier », « dimanche » = le dimanche précédant le numéro…). Indique le mot qui sert de base. La date du numéro n'est pas la date de l'événement ; sans indication, null.
- Lieu : le plus précis que le texte donne ; ajoute la ville seulement si elle est certaine.
- Date et lieu sont ceux de la PRISE DE VUE. Indique le rattachement : légende, titre ou texte incrusté de la photo ; « article_scene_photographiee » si l'article dit explicitement que la scène photographiée s'est passée là ou ce jour-là ; « article_contexte » si c'est seulement un fait raconté par l'article (une audience, une réunion…) sans que rien ne dise que la photo y a été prise. Un fait « article_contexte » ne sera pas attribué à la photo.
- Événement : l'événement ou le sujet que la photo illustre ; ce peut être le sujet de l'article (un match annoncé, une enquête, un procès).
- description : 1 à 3 phrases sobres en français, réutilisables telles quelles dans une notice : ce que montre la photo, l'événement, le lieu et la date prouvés, puis « Publiée dans Le Petit Parisien du <date>, page <n>. » Rien qui ne soit dans les champs prouvés ou visible sur l'original. Pas d'émotion, pas de « semble ». Ce qui n'est que le contexte de l'article s'écrit comme tel (« publiée pour illustrer l'article sur … ») et jamais comme un fait de la prise de vue.
- ce_qu_on_voit : description purement visuelle de l'ORIGINAL entier (pas du recadrage), sans identifier personne.
- Les textes OCR sont bruités : sers-t'en pour le contexte et pour les noms, corrige-les avec la lecture de la zone."""


def appel(client, couts, **kw):
    rep = client.beta.messages.create(model=MODELE, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                      **kw)
    if rep.stop_reason == "refusal":
        raise RuntimeError("refus du modèle")
    u = rep.usage
    couts.append((u.input_tokens * PRIX["entree"] + u.output_tokens * PRIX["sortie"]
                  + (u.cache_creation_input_tokens or 0) * PRIX["cache_ecriture"]
                  + (u.cache_read_input_tokens or 0) * PRIX["cache_lecture"]) / 1e6)
    return json.loads(next(b.text for b in rep.content if b.type == "text"))


def lire_zone(client, couts, pub, montage, chemin_zone):
    vue = " Dans ce montage, la vue qui nous intéresse est encadrée en bleu." if montage else ""
    return appel(client, couts, max_tokens=10000, output_config={"effort": "low", "format": {
        "type": "json_schema", "schema": SCHEMA_LECTURE}}, messages=[{"role": "user", "content": [
            bloc_image(b64(chemin_zone)),
            {"type": "text", "text": f"Zone de la page {pub['page']} du Petit Parisien du {pub['date']}. La photographie "
                                     f"étudiée est encadrée en rouge.{vue} Transcris exactement, sans corriger ni "
                                     "résumer. Mets null pour ce qui n'est pas visible."}]}])


def rediger_fiche(client, couts, pub, montage, chemin_zone, original, lecture, ocr_colonne, ocr_renvois, notice):
    contenu = [
        {"type": "text", "text": "Photographie originale (négatif numérisé) :"},
        bloc_image(b64(os.path.join(RACINE, original["fichier"]), 1568)),
        {"type": "text", "text": "Sa publication dans le journal (encadrée en rouge" + (", vue du montage en bleu)" if montage else ")") + " :"},
        bloc_image(b64(chemin_zone)),
        {"type": "text", "text": f"Numéro du {pub['date']} ({JOURS[dt.date.fromisoformat(pub['date']).weekday()]}), page {pub['page']}."
                                 f"\n\nLECTURE DE LA ZONE :\n{json.dumps(lecture, ensure_ascii=False, indent=1)}"
                                 f"\n\nNOTICE D'INVENTAIRE (Archives nationales) :\n{json.dumps(notice, ensure_ascii=False)}"
                                 f"\n\nOCR GALLICA DE LA COLONNE (bruité) :\n{ocr_colonne}"
                                 + "".join(f"\n\nOCR GALLICA DE LA PAGE {n} (renvoi, bruité) :\n{t}" for n, t in ocr_renvois.items())},
    ]
    return appel(client, couts, max_tokens=12000, system=CONSIGNE_FICHE, output_config={"effort": "medium", "format": {
        "type": "json_schema", "schema": SCHEMA_FICHE}}, messages=[{"role": "user", "content": contenu}])


# ---------------------------------------------------------------- 4. contrôle

GENERIQUES = {"paris", "france", "rue", "avenue", "place", "boulevard", "stade", "hippodrome", "hotel", "eglise",
              "cimetiere", "gare", "salle", "parc", "jardin", "pont", "porte", "palais", "quai", "seine", "dans",
              "pres", "devant", "une", "des", "les", "sur"}
MOTS_LIBRES = {"le", "la", "les", "un", "une", "des", "petit", "parisien", "publiee", "publie", "photo", "page",
               "il", "elle", "ils", "au", "aux", "du", "de", "en", "sur", "dans", "lors", "apres", "avant",
               "m", "mme", "mmes", "mlle", "mm", "ce", "cette", "ces", "on", "sous", "pres", "a", "et"}


def proche(mot, mots, seuil=0.8):
    return any(mot == m or (len(mot) > 4 and m[:1] == mot[:1] and difflib.SequenceMatcher(None, mot, m).ratio() >= seuil)
               for m in mots)


def date_attendue(base, date_numero):
    """Date déduite d'un mot relatif (« hier », « avant-hier », un jour de la semaine), sinon None."""
    b = (base or "").lower()
    d = dt.date.fromisoformat(date_numero)
    for fete, (mois, jour) in {"toussaint": (11, 1), "noël": (12, 25), "noel": (12, 25)}.items():
        if fete in b:                              # fêtes à date fixe
            return dt.date(d.year, mois, jour).isoformat()
    if "avant-hier" in b or "avant hier" in b:
        return (d - dt.timedelta(days=2)).isoformat()
    if re.search(r"\bhier\b", b):
        return (d - dt.timedelta(days=1)).isoformat()
    for i, j in enumerate(JOURS):
        if re.search(rf"\b{j}\b", b) and "prochain" not in b:
            ecart = (d.weekday() - i) % 7 or 7
            return (d - dt.timedelta(days=ecart)).isoformat()
    return None


def fragments(citation):
    """Morceaux d'une citation : le modèle colle parfois titre, légende et article (« ; », « / », « […] »)."""
    morceaux = re.split(r"\s*(?:;|/|\[…\]|\[\.\.\.\]|…|\.\.\.|\n|»\s*,?\s*«|\s—\s)\s*", citation or "")
    return [m for m in morceaux if len(A.normaliser(m)) >= 4] or ([citation] if citation else [])


def score_citation(citation, sources):
    """Score du morceau le moins bien retrouvé (comparaison floue par caractères, tolérante à l'OCR)."""
    if not citation:
        return 0.0
    textes = [" ".join(A.normaliser(t)) for t in sources if t]
    return min(max((fuzz.partial_ratio(" ".join(A.normaliser(m)), t) for t in textes), default=0)
               for m in fragments(citation)) / 100


def verifier_description(pub, retires, sources, date_numero):
    """Alertes sur la description : noms propres absents des sources, faits retirés repris, dates non prouvées."""
    alertes = []
    connus = set(A.normaliser(" ".join(sources))) | set(A.normaliser(json.dumps(
        {k: pub[k] for k in ("evenement", "lieu", "personnes", "titre_article", "legende_de_cette_photo")}, ensure_ascii=False)))
    phrase = pub["description"]
    inconnus = []
    for m in re.finditer(r"(?<![.!?]\s)(?<!^)\b([A-ZÉÈÀÂÎÔÛÇ][\wéèêëàâîïôöûüç'’-]{2,})", phrase):
        for mot in A.normaliser(m.group(1)):
            if mot not in MOTS_LIBRES and len(mot) >= 3 and not proche(mot, connus, 0.9):
                inconnus.append(m.group(1))
    if inconnus:
        alertes.append("noms propres absents du texte imprimé (lus sur la photo ?) : " + ", ".join(sorted(set(inconnus))))
    for r in retires:                              # la description ne doit pas réintroduire ce qui a été retiré
        mots = [m for m in A.normaliser(str(r["valeur"])) if len(m) >= 4 and m not in GENERIQUES and m not in MOTS_LIBRES]
        if mots and all(m in A.normaliser(phrase) for m in mots):
            alertes.append(f"la description reprend « {r['valeur']} », retiré de la fiche")
    dates_ok = {date_numero, pub["date_evenement"].get("valeur")}
    for m in re.finditer(r"(\d{1,2})(?:er)? (" + "|".join(MOIS) + r") 1940", phrase):
        iso = dt.date(1940, MOIS.index(m.group(2)) + 1, int(m.group(1))).isoformat()
        if iso not in dates_ok:
            alertes.append(f"la description cite le {m.group(0)}, date non prouvée")
    return alertes


def controler(fiche, sources, date_numero):
    """Retire de la fiche ce qui n'est pas prouvé ; renvoie (fiche publiée, retirés, alertes)."""
    pub, retires = json.loads(json.dumps(fiche)), []
    pub["contexte_article"] = []
    for champ in ("lieu", "date_evenement"):       # un simple fait de l'article n'est pas attribué à la photo
        v = pub[champ]
        if v.get("valeur") and v.get("rattachement") == "article_contexte":
            pub["contexte_article"].append({"champ": champ, "valeur": v["valeur"], "preuve": v.get("preuve")})
            v["valeur"] = None
    for champ in ("evenement", "lieu", "date_evenement"):
        v = pub[champ]
        if not v.get("valeur"):
            continue
        sc = score_citation(v.get("preuve"), sources)
        v["score_preuve"] = round(sc, 2)
        if sc < SEUIL_PREUVE:
            retires.append({"champ": champ, "valeur": v["valeur"], "preuve": v.get("preuve"), "raison": f"citation introuvable ({sc:.2f})"})
            v["valeur"] = None
    lieu = pub["lieu"]
    if lieu.get("valeur"):
        mots = [m for m in A.normaliser(lieu["valeur"]) if len(m) >= 4 and m not in GENERIQUES]
        if mots and not any(proche(m, A.normaliser(lieu["preuve"])) for m in mots):
            retires.append({"champ": "lieu", "valeur": lieu["valeur"], "preuve": lieu["preuve"], "raison": "le lieu n'est pas dans sa citation"})
            lieu["valeur"] = None
    d = pub["date_evenement"]
    alertes = []
    if d.get("valeur"):
        attendue = date_attendue(f"{d.get('base') or ''} {d.get('preuve') or ''}", date_numero)
        if attendue and attendue != d["valeur"]:
            retires.append({"champ": "date_evenement", "valeur": d["valeur"], "preuve": d.get("preuve"), "raison": f"le texte donne le {attendue}"})
            d["valeur"] = None
        elif not attendue and not re.search(r"\d", d.get("base") or ""):
            alertes.append(f"date {d['valeur']} sans mot relatif ni date écrite : à relire")
    gardees = []
    for p in pub["personnes"]:
        sc = score_citation(p.get("preuve"), sources)
        nom = [m for m in A.normaliser(p["nom"]) if len(m) >= 3 and m not in MOTS_LIBRES]
        dans_citation = any(proche(m, A.normaliser(p.get("preuve"))) for m in nom)   # le nom de famille suffit
        if sc >= SEUIL_PREUVE and dans_citation:
            p["score_preuve"] = round(sc, 2)
            gardees.append(p)
        else:
            retires.append({"champ": "personnes", "valeur": p["nom"], "preuve": p.get("preuve"),
                            "raison": "nom absent de sa citation" if not dans_citation else f"citation introuvable ({sc:.2f})"})
    pub["personnes"] = gardees
    return pub, retires, alertes + verifier_description(pub, retires, sources, date_numero)


# ---------------------------------------------------------------- finalisation

def cle_publication(original, illustration):
    return f"{original}__{illustration.replace('/', '_')}"


def ocr_arkindex(f):
    """Transcription LightOn (GPU Arkindex) de la zone de contexte, si ocr_arkindex.py l'a récupérée."""
    if not hasattr(ocr_arkindex, "cache"):
        c = os.path.join(SORTIE, "ocr_arkindex.json")
        ocr_arkindex.cache = json.load(open(c))["zones"] if os.path.exists(c) else {}
    return (ocr_arkindex.cache.get(f"{f['original']}|{f['illustration']}") or {}).get("texte")


def sources_de(f, notice, transcription=None):
    """Textes qui peuvent prouver une citation : lecture de la zone par Claude, OCR LightOn de la zone (Arkindex,
    indépendant de Claude), OCR Gallica de la page entière et des pages de renvoi, notice d'inventaire, et au besoin
    la transcription complète de la zone par Claude."""
    p = A.lire_page(chemin_alto(f["date_publication"], f["page"]))
    s = [json.dumps(f["lecture"], ensure_ascii=False), texte_colonnes(p["blocs"], p["largeur"])]
    if ocr_arkindex(f):
        s.insert(1, ocr_arkindex(f))
    for n in f["pages_renvoi"]:
        q = A.lire_page(chemin_alto(f["date_publication"], n))
        s.append(texte_colonnes(q["blocs"], q["largeur"]))
    s.append(json.dumps(notice, ensure_ascii=False))
    if transcription:
        s.append(transcription)
    return s


def transcrire_zone(client, couts, chemin_zone, cle):
    """Transcription complète de la zone, sans rien suggérer : sert à vérifier une citation que l'OCR a ratée."""
    cache = os.path.join(SORTIE, "transcriptions", f"{cle}.txt")
    if os.path.exists(cache):
        return open(cache).read()
    r = appel(client, couts, max_tokens=16000, output_config={"effort": "low", "format": {"type": "json_schema", "schema": {
        "type": "object", "additionalProperties": False, "required": ["texte"], "properties": {"texte": {"type": "string"}}}}},
        messages=[{"role": "user", "content": [bloc_image(b64(chemin_zone)), {"type": "text", "text":
            "Transcris exactement tout le texte imprimé lisible dans cette image de journal, bloc par bloc, sans corriger, "
            "résumer ni compléter."}]}])
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    open(cache, "w").write(r["texte"])
    return r["texte"]


def reecrire_description(client, couts, pub, date, page):
    champs = {k: pub.get(k) for k in ("legende_de_cette_photo", "titre_article", "ce_qu_on_voit", "contexte_article")}
    champs.update({k: pub[k]["valeur"] for k in ("evenement", "lieu", "date_evenement")})
    champs["personnes"] = [{"nom": p["nom"], "role": p.get("role")} for p in pub["personnes"]]
    r = appel(client, couts, max_tokens=4000, output_config={"effort": "low", "format": {"type": "json_schema", "schema": {
        "type": "object", "additionalProperties": False, "required": ["description"], "properties": {"description": {"type": "string"}}}}},
        messages=[{"role": "user", "content":
            "Écris la description d'une photographie d'archives en 2 phrases au plus, sobres, en français, en n'utilisant QUE "
            "les champs ci-dessous : n'ajoute aucun nom, lieu, date ni fait. De « ce_qu_on_voit », ne garde que le sujet "
            "principal en quelques mots. Les éléments de « contexte_article » ne sont pas des "
            "faits de la prise de vue : s'ils servent, écris « publiée pour illustrer l'article sur … ». Termine par "
            f"« Publiée dans Le Petit Parisien du {date_fr(date)}, page {page}. »\n\n{json.dumps(champs, ensure_ascii=False, indent=1)}"}])
    return r["description"]


def date_fr(iso):
    d = dt.date.fromisoformat(iso)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def finaliser(client, couts, f, original, ill):
    """Contrôle d'une fiche rédigée ; au besoin transcription complète de la zone et réécriture de la description."""
    cle = cle_publication(f["original"], f["illustration"])
    chemin_zone = os.path.join(SORTIE, "zones", f"{cle}.jpg")
    if not os.path.exists(chemin_zone):
        pub = next(p for p in original["publications"] if p["illustration"] == f["illustration"])
        os.makedirs(os.path.dirname(chemin_zone), exist_ok=True)
        image_zone(pub, ill, f["zone"], chemin_zone)
    notice = {k: original.get(k) for k in ("titre_article", "legende", "description", "date_parution") if original.get(k)}
    sources = sources_de(f, notice)
    pub, retires, alertes = controler(f["fiche_brute"], sources, f["date_publication"])
    f["transcription_complete"] = False
    if client and any(r["raison"].startswith("citation introuvable") for r in retires):
        sources = sources_de(f, notice, transcrire_zone(client, couts, chemin_zone, cle))
        pub, retires, alertes = controler(f["fiche_brute"], sources, f["date_publication"])
        f["transcription_complete"] = True
    f["description_reecrite"] = False
    if client and any(("reprend" in a or "date non prouvée" in a) for a in alertes):
        pub["description"] = reecrire_description(client, couts, pub, f["date_publication"], f["page"])
        alertes = [a for a in alertes if "reprend" not in a and "date non prouvée" not in a and "noms propres" not in a]
        alertes += verifier_description(pub, retires, sources, f["date_publication"])
        f["description_reecrite"] = True
    f["fiche"], f["retires"], f["alertes"] = pub, retires, alertes
    f["controle_ocr_arkindex"] = bool(ocr_arkindex(f))
    return f


# ---------------------------------------------------------------- orchestration

def traiter(client, original, pub, ill):
    page = A.lire_page(chemin_alto(pub["date"], pub["page"]))
    Z = zone_contexte(ill, page)
    os.makedirs(os.path.join(SORTIE, "zones"), exist_ok=True)
    chemin_zone = os.path.join(SORTIE, "zones", f"{cle_publication(original['id'], pub['illustration'])}.jpg")
    montage = image_zone(pub, ill, Z, chemin_zone)
    couts = []
    lecture = lire_zone(client, couts, pub, montage, chemin_zone)

    colonne = [b for b in page["blocs"] if (min(b["rect"][2], Z[2]) - max(b["rect"][0], Z[0])) >= 0.3 * max(1, b["rect"][2] - b["rect"][0])]
    ocr_colonne = texte_colonnes(colonne, page["largeur"])
    renvois = set(n for n in lecture.get("renvois") or [] if n != pub["page"])
    for b in colonne:
        m = re.search(r"(?i)(voir|suite)\W.{0,20}?page\s*(\d)", b["texte"].replace("\n", " "))
        if m and Z[1] <= b["rect"][1] <= Z[3]:
            renvois.add(int(m.group(2)))
    ocr_renvois = {}
    for n in sorted(renvois):
        if n != pub["page"] and os.path.exists(chemin_alto(pub["date"], n)):
            p = A.lire_page(chemin_alto(pub["date"], n))
            ocr_renvois[n] = texte_colonnes(p["blocs"], p["largeur"])
    notice = {k: original.get(k) for k in ("titre_article", "legende", "description", "date_parution") if original.get(k)}

    fiche = rediger_fiche(client, couts, pub, montage, chemin_zone, original, lecture, ocr_colonne, ocr_renvois, notice)
    f = {"original": original["id"], "illustration": pub["illustration"], "date_publication": pub["date"],
         "page": pub["page"], "montage": montage, "zone": Z, "pages_renvoi": sorted(ocr_renvois),
         "lecture": lecture, "fiche_brute": fiche}
    finaliser(client, couts, f, original, ill)
    f["cout_dollars"] = round(sum(couts), 4)
    return f


def recontroler():
    """Rejoue le contrôle (étape 4) sur les fiches déjà rédigées ; n'appelle l'API que pour transcrire une zone dont
    une citation est introuvable, ou réécrire une description qui reprend un fait retiré."""
    import anthropic
    originaux, ills = charger_resultats()
    chemin = os.path.join(SORTIE, "fiches.json")
    fiches = json.load(open(chemin))
    client, total = anthropic.Anthropic(), 0.0
    for f in fiches.values():
        couts = []
        finaliser(client, couts, f, originaux[f["original"]], ills[f["illustration"]])
        f["cout_dollars"] = round(f["cout_dollars"] + sum(couts), 4)
        total += sum(couts)
        if f["retires"] or f["alertes"] or couts:
            print(f"  {f['original']}  retirés {len(f['retires'])}  alertes {len(f['alertes'])}"
                  f"{'  transcription' if f['transcription_complete'] else ''}{'  description réécrite' if f['description_reecrite'] else ''}")
    json.dump(fiches, open(chemin, "w"), ensure_ascii=False, indent=1)
    print(f"recontrôle : {total:.2f} $")


def bilan():
    """Statistiques des fiches produites (sans API)."""
    from collections import Counter
    fiches = list(json.load(open(os.path.join(SORTIE, "fiches.json"))).values())
    n = len(fiches)
    rempli = lambda champ: sum(1 for f in fiches if f["fiche"][champ]["valeur"])
    print(f"{n} fiches · {len({f['original'] for f in fiches})} originaux · {sum(f['cout_dollars'] for f in fiches):.2f} $")
    print(f"  événement {rempli('evenement')} · lieu {rempli('lieu')} · date de prise de vue {rempli('date_evenement')} · "
          f"au moins une personne {sum(1 for f in fiches if f['fiche']['personnes'])} · "
          f"contexte d'article mis à part {sum(1 for f in fiches if f['fiche'].get('contexte_article'))}")
    raisons = Counter(re.sub(r" \(.*", "", r["raison"]) for f in fiches for r in f["retires"])
    print(f"  fiches avec un fait retiré : {sum(1 for f in fiches if f['retires'])} ({dict(raisons)})")
    print(f"  fiches avec une alerte : {sum(1 for f in fiches if f['alertes'])}")
    for f in fiches:
        for a in f["alertes"]:
            print(f"    {f['original']} : {a}")


def main(args):
    if args == ["recontroler"]:
        return recontroler()
    if args == ["bilan"]:
        return bilan()
    import anthropic
    originaux, ills = charger_resultats()
    taches = []
    if args and args[0] == "reference":
        ref = json.load(open(os.path.join(RACINE, "tests", "reference", "descriptions_reference.json")))
        groupe = args[1] if len(args) > 1 else None
        for r in ref:
            if groupe and r["groupe"] != groupe:
                continue
            o = originaux[r["original"]]
            taches.append((o, next(p for p in o["publications"] if p["illustration"] == r["illustration"])))
    elif args and args[0] == "tout":
        taches = [(o, p) for o in originaux.values() for p in o["publications"]]
    else:
        taches = [(originaux[a], originaux[a]["publications"][0]) for a in args]

    os.makedirs(SORTIE, exist_ok=True)
    chemin = os.path.join(SORTIE, "fiches.json")
    fiches = json.load(open(chemin)) if os.path.exists(chemin) else {}
    if args and args[0] == "tout":                 # ne refait pas les fiches déjà produites par cette version
        taches = [(o, p) for o, p in taches if "contexte_article" not in fiches.get(f"{o['id']}|{p['illustration']}", {}).get("fiche", {})]
        print(f"{len(taches)} fiches à produire")
    client = anthropic.Anthropic()
    total = 0.0
    for o, pub in taches:
        cle = f"{o['id']}|{pub['illustration']}"
        try:
            f = traiter(client, o, pub, ills[pub["illustration"]])
        except Exception as e:                                   # une photo en échec ne bloque pas les autres
            print(f"  {o['id']} : échec ({e})")
            continue
        fiches[cle] = f
        total += f["cout_dollars"]
        json.dump(fiches, open(chemin, "w"), ensure_ascii=False, indent=1)
        print(f"  {o['id']}  {f['cout_dollars']:.3f} $  retirés {len(f['retires'])}  alertes {len(f['alertes'])}")
    print(f"{len(taches)} fiches, {total:.2f} $ -> {chemin}")


if __name__ == "__main__":
    main(sys.argv[1:])
