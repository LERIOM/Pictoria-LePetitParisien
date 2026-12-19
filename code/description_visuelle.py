"""
Description visuelle des négatifs que le journal ne décrit pas (jamais publiés dans Le Petit Parisien).

Claude regarde le négatif restauré (cadre rogné, niveaux, contraste local : voir planche_pdf.restaurer) et décrit
seulement ce qui se voit. Aucun nom de personne, aucun lieu, aucune date, aucun événement, sauf s'ils sont
écrits lisiblement dans l'image (enseigne, affiche, plaque) : ils sont alors recopiés dans « texte_lisible ».
Contrôle en code : tout nom propre de la description absent du texte lisible est signalé « à vérifier ».

  python code/description_visuelle.py tout        tous les négatifs sans fiche du journal (saute ceux déjà faits)
Sortie : contexte_v2/descriptions_visuelles.json
"""
import concurrent.futures as cf
import base64
import glob
import io
import json
import os
import re
import sys
import threading
import unicodedata

from PIL import Image, ImageFile

import contexte_v2 as C
from planche_pdf import restaurer

ImageFile.LOAD_TRUNCATED_IMAGES = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
SORTIE = os.path.join(RACINE, "contexte_v2", "descriptions_visuelles.json")
verrou = threading.Lock()

SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["intitule", "ce_qu_on_voit", "texte_lisible", "incertitudes"],
          "properties": {
              "intitule": {"type": "string", "description": "Sujet visible en 12 mots au plus, sans nom propre."},
              "ce_qu_on_voit": {"type": "string", "description": "3 à 5 phrases : seulement ce qui est visible."},
              "texte_lisible": {"type": "array", "items": {"type": "string"},
                                "description": "Textes lisibles dans l'image, recopiés exactement ; [] si aucun."},
              "incertitudes": C.texte_ou_null("Ce qui est trop flou, abîmé ou ambigu pour être décrit ; null sinon.")}}

CONSIGNE = """Photographie de presse sur plaque de verre, reportage du Petit Parisien (Paris, octobre-novembre 1940). \
Elle n'a jamais été publiée : aucun texte ne la décrit. Décris-la pour un inventaire d'archives.

Règles :
- Décris seulement ce qui se voit : personnes (nombre, âge apparent, vêtements, gestes, position), objets, \
lieu (intérieur ou extérieur, type de lieu), cadrage, moment du jour si évident.
- N'identifie personne. N'écris aucun nom de personne, de lieu, d'événement, ni de date, même si tu crois les \
reconnaître, SAUF s'ils sont écrits lisiblement dans l'image : recopie alors le texte exact dans « texte_lisible » \
et cite-le entre guillemets dans la description.
- Pas de « probablement », « sans doute », « semble être » : ce qui n'est pas sûr va dans « incertitudes » ou n'est \
pas écrit.
- Reste au niveau de détail sûr : nombre exact de personnes jusqu'à 5, au-delà « une dizaine », « une \
vingtaine », « une foule » ; âge seulement enfant, adolescent, adulte ou personne âgée ; pas de main ni de bras \
précis (gauche, droit) ; pas de sens de déplacement ; ne dis qui tient quoi que si c'est évident. La position dans \
l'image (« à gauche de l'image ») est permise.
- Signale un numéro ou une inscription manuscrite sur la plaque. Ne décris pas les rayures et taches de la plaque, \
sauf si elles cachent une partie de la scène."""

# mots à majuscule qui ne sont pas des noms propres
COMMUNS = {"le", "la", "les", "un", "une", "des", "au", "aux", "a", "en", "sur", "dans", "de", "du", "il", "elle",
           "ils", "elles", "on", "ce", "cette", "ces", "deux", "trois", "quatre", "plusieurs", "derriere", "devant",
           "a gauche", "a droite", "au premier", "au fond", "l", "d", "pres", "vue", "scene", "interieur", "exterieur"}


def norm(t):
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def image_restauree(original_id, cote=1568):
    with Image.open(os.path.join(RACINE, "LOT_1", f"{original_id}.jpg")) as scan:
        im = restaurer(scan)
    im.thumbnail((cote, cote), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode()


def noms_non_lus(d):
    """Mots à majuscule en milieu de phrase, absents du texte lisible : identification possible à vérifier."""
    lisible = norm(" ".join(d["texte_lisible"]))
    texte = re.sub(r"«[^»]*»", " ", d["intitule"] + ". " + d["ce_qu_on_voit"])   # les citations sont déjà vérifiées
    suspects = []
    for m in re.finditer(r"(?<![.!?:]\s)(?<!^)\b([A-ZÀ-Ý][a-zà-ÿ'’-]{2,})", texte):
        mot = m.group(1)
        if norm(mot) not in COMMUNS and norm(mot) not in lisible:
            suspects.append(mot)
    citations = re.findall(r"«\s*([^»]+?)\s*»", d["ce_qu_on_voit"])
    absentes = [c for c in citations if norm(c)[:25] not in lisible]
    return list(dict.fromkeys(suspects)), absentes


def decrire(client, original_id):
    couts = []
    d = C.appel(client, couts, max_tokens=8000, output_config={"effort": "medium", "format": {
        "type": "json_schema", "schema": SCHEMA}}, messages=[{"role": "user", "content": [
            C.bloc_image(image_restauree(original_id)), {"type": "text", "text": CONSIGNE}]}])
    noms, citations = noms_non_lus(d)
    d["alertes"] = ([f"nom propre non lu dans l'image, à vérifier : {', '.join(noms)}"] if noms else []) + \
                   ([f"citation absente du texte lisible : {', '.join(citations)}"] if citations else [])
    d["cout_dollars"] = round(sum(couts), 4)
    return d


def charger(chemin):
    return json.load(open(chemin)) if os.path.exists(chemin) else {}


def en_parallele(fonction, elements, n=6):
    with cf.ThreadPoolExecutor(n) as ex:
        futurs = {ex.submit(fonction, e): e for e in elements}
        for f in cf.as_completed(futurs):
            try:
                yield futurs[f], f.result()
            except Exception as ex_:   # une erreur ne bloque pas le lot : relancer reprend les manquants
                print(f"  {futurs[f]} : erreur {ex_}")


def tout():
    import anthropic
    client = anthropic.Anthropic()
    publies = {f["original"] for f in json.load(open(os.path.join(RACINE, "contexte_v2", "fiches.json"))).values()}
    res = charger(SORTIE)
    a_faire = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(RACINE, "LOT_1", "*.jpg")))
    a_faire = [o for o in a_faire if o not in publies and o not in res]
    print(f"{len(a_faire)} négatifs à décrire")
    for i, (o, d) in enumerate(en_parallele(lambda o: decrire(client, o), a_faire), 1):
        with verrou:
            res[o] = d
            if i % 10 == 0 or i == len(a_faire):
                json.dump(res, open(SORTIE, "w"), ensure_ascii=False, indent=1)
                print(f"  {i}/{len(a_faire)}  {sum(r['cout_dollars'] for r in res.values()):.2f} $")
    json.dump(res, open(SORTIE, "w"), ensure_ascii=False, indent=1)
    print(f"{len(res)} descriptions ; alertes {sum(1 for r in res.values() if r['alertes'])} ; "
          f"{sum(r['cout_dollars'] for r in res.values()):.2f} $")


if __name__ == "__main__":
    {"tout": tout}[sys.argv[1] if len(sys.argv) > 1 else "tout"]()
