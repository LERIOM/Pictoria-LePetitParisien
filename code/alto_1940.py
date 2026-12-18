"""
Récupère l'OCR ALTO de Gallica pour Le Petit Parisien (oct.-déc. 1940), page par page,
par l'API officielle openapi.bnf.fr (RequestDigitalElement).

Usage : python3 code/alto_1940.py
Sortie : alto_1940/<date>/page_NN.xml, réencodés en UTF-8.

Les ALTO de Gallica se déclarent en ISO-8859-1 mais sont en UTF-8 : la déclaration
est corrigée pour qu'un parseur XML lise les accents correctement.
Les coordonnées sont en pixels de l'image d'origine (mêmes pages que le mode `tuiles`).

Quotas (par minute et par IP) : 6 requêtes ALTO, 150 toutes API confondues.
https://api.bnf.fr/fr/conditions-dutilisation-et-quotas-des-api-gallica
"""
import collections
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import requests

ARK_TITRE = "ark:/12148/cb34419111x/date"   # Le Petit Parisien (Paris)
ANNEE = 1940
DEBUT, FIN = date(1940, 10, 1), date(1940, 12, 31)
SORTIE = "alto_1940"

API = "https://openapi.bnf.fr"
ISSUES = f"{API}/date/periodique/gallica/1.0.0/Issues"
PAGINATION = f"{API}/document/pagination/gallica/1.0.0/Pagination"
ALTO = f"{API}/texte/ocr/gallica/1.0.0/RequestDigitalElement"


class Limiteur:
    """Fenêtre glissante d'une minute sur le nombre de requêtes."""

    def __init__(self, max_req):
        self.max_req = max_req
        self.hist = collections.deque()

    def attendre(self):
        while True:
            now = time.monotonic()
            while self.hist and now - self.hist[0] > 60:
                self.hist.popleft()
            if len(self.hist) < self.max_req:
                return
            time.sleep(max(0.5, 60.5 - (now - self.hist[0])))

    def noter(self):
        self.hist.append(time.monotonic())


# Marges sous les plafonds : le téléchargement des images tourne peut-être en même temps
GLOBAL = Limiteur(20)
LIM_ALTO = Limiteur(5)

s = requests.Session()
s.headers["User-Agent"] = "petit-parisien-1940-import/1.0 (recherche, python-requests)"


def get(url, limiteurs=(), **kw):
    for essai in range(6):
        for lim in (GLOBAL, *limiteurs):
            lim.attendre()
        r = s.get(url, timeout=120, **kw)
        for lim in (GLOBAL, *limiteurs):
            lim.noter()
        if r.status_code == 200:
            return r
        attente = int(r.headers.get("Retry-After", 0) or 0) or 20 * (essai + 1)
        print(f"  HTTP {r.status_code} sur {r.url}, nouvel essai dans {attente} s")
        time.sleep(attente)
    r.raise_for_status()


def alto_utf8(donnees):
    """Renvoie l'ALTO en UTF-8 avec une déclaration cohérente, ou lève une erreur si ce n'est pas un ALTO."""
    try:
        texte = donnees.decode("utf-8")
    except UnicodeDecodeError:
        texte = donnees.decode("iso-8859-1")   # vrai ISO-8859-1 : on le convertit
    texte = re.sub(r'^<\?xml[^>]*\?>', '<?xml version="1.0" encoding="UTF-8"?>', texte.lstrip("﻿"), count=1)
    racine = ET.fromstring(texte.encode("utf-8"))
    if not racine.tag.endswith("alto"):
        raise ValueError(f"réponse inattendue : <{racine.tag}>")
    return texte.encode("utf-8")


# 1) Numéros parus entre DEBUT et FIN
xml = get(ISSUES, params={"ark": ARK_TITRE, "date": ANNEE}).content
numeros = []
for issue in ET.fromstring(xml).iter("issue"):
    jour = date(ANNEE, 1, 1) + timedelta(days=int(issue.get("dayOfYear")) - 1)
    if DEBUT <= jour <= FIN:
        numeros.append((jour, issue.get("ark")))
# L'API Issues omet des numéros (ex. le 31/12/1940, jour 366) : on complète avec
# la liste enregistrée depuis le site Gallica, si elle est là.
if os.path.exists("issues_1940.xml"):
    connus = {j for j, _ in numeros}
    for issue in ET.parse("issues_1940.xml").getroot().iter("issue"):
        jour = date(ANNEE, 1, 1) + timedelta(days=int(issue.get("dayOfYear")) - 1)
        if DEBUT <= jour <= FIN and jour not in connus:
            numeros.append((jour, issue.get("ark")))
            print(f"  ajouté depuis issues_1940.xml : {jour} ({issue.get('ark')})")
    numeros.sort()
print(f"{len(numeros)} numéros trouvés entre {DEBUT} et {FIN}")

# 2) Pour chaque numéro : nombre de vues, puis un ALTO par vue
echecs = []
for jour, ark in numeros:
    dossier = os.path.join(SORTIE, jour.isoformat())
    os.makedirs(dossier, exist_ok=True)
    pag = ET.fromstring(get(PAGINATION, params={"ark": f"ark:/12148/{ark}"}).content)
    vues = [int(p.findtext("ordre")) for p in pag.iter("page")]
    print(f"{jour} ({ark}) : {len(vues)} vues")
    for n in vues:
        chemin = os.path.join(dossier, f"page_{n:02d}.xml")
        if os.path.exists(chemin):
            continue
        r = get(ALTO, (LIM_ALTO,), params={"O": ark, "E": "ALTO", "Deb": n})
        try:
            donnees = alto_utf8(r.content)
        except (ET.ParseError, ValueError) as e:
            print(f"  vue {n} : pas d'ALTO exploitable ({e})")
            echecs.append(f"{jour} vue {n}")
            continue
        with open(chemin + ".part", "wb") as f:
            f.write(donnees)
        os.replace(chemin + ".part", chemin)
        print(f"  vue {n} ok ({len(donnees) // 1024} Ko)")

print("Terminé." if not echecs else f"Terminé, {len(echecs)} vue(s) sans ALTO : {', '.join(echecs)}")
