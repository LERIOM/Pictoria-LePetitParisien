"""
Télécharge Le Petit Parisien (oct.-déc. 1940) par les API officielles de Gallica
(passerelle openapi.bnf.fr, qui remplace les anciennes adresses gallica.bnf.fr).

Usage : python3 code/petit_parisien_1940.py MODE
  highres : images précalculées (~1024 px de large), le plus rapide
  iiif    : IIIF Image v3 plafonnée par la BnF à 1500 px par côté
  tuiles  : résolution d'origine, recomposée à partir de régions IIIF de 1500 px max
Dépendances : pip install requests pillow

Quotas respectés (par minute et par IP) :
https://api.bnf.fr/fr/conditions-dutilisation-et-quotas-des-api-gallica
  150 requêtes toutes API confondues ; 50 images précalculées ;
  100 requêtes IIIF Image v3 et 15 Mo transférés par IIIF Image v3.
"""
import collections
import io
import os
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import requests
from PIL import Image

ARK_TITRE = "ark:/12148/cb34419111x/date"   # Le Petit Parisien (Paris)
ANNEE = 1940
DEBUT, FIN = date(1940, 10, 1), date(1940, 12, 31)
SORTIE = "petit_parisien_1940"

API = "https://openapi.bnf.fr"
ISSUES = f"{API}/date/periodique/gallica/1.0.0/Issues"
PAGINATION = f"{API}/document/pagination/gallica/1.0.0/Pagination"
PRECALC = f"{API}/image/gallica/1.0.0/ark:/12148"
IIIF = f"{API}/image/iiif/gallica/1.0.0/image/v3/ark:/12148"
TUILE = 1500  # côté maximal servi par IIIF Image v3


class Limiteur:
    """Fenêtre glissante d'une minute sur le nombre de requêtes et le volume reçu."""

    def __init__(self, max_req, max_octets=None):
        self.max_req, self.max_octets = max_req, max_octets
        self.hist = collections.deque()  # (instant, octets)

    def attendre(self):
        while True:
            now = time.monotonic()
            while self.hist and now - self.hist[0][0] > 60:
                self.hist.popleft()
            vol = sum(o for _, o in self.hist)
            if len(self.hist) < self.max_req and (self.max_octets is None or vol < self.max_octets):
                return
            time.sleep(max(0.5, 60.5 - (now - self.hist[0][0])))

    def noter(self, octets):
        self.hist.append((time.monotonic(), octets))


# Marges sous les plafonds publiés
GLOBAL = Limiteur(120)
LIM_PRECALC = Limiteur(40)
LIM_IIIF = Limiteur(80, max_octets=12 * 1024 * 1024)

s = requests.Session()
s.headers["User-Agent"] = "petit-parisien-1940-import/1.0 (recherche, python-requests)"


def get(url, limiteurs=(), **kw):
    for essai in range(6):
        for lim in (GLOBAL, *limiteurs):
            lim.attendre()
        r = s.get(url, timeout=120, **kw)
        for lim in (GLOBAL, *limiteurs):
            lim.noter(len(r.content))
        if r.status_code == 200:
            return r
        attente = int(r.headers.get("Retry-After", 0) or 0) or 15 * (essai + 1)
        print(f"  HTTP {r.status_code} sur {url}, nouvel essai dans {attente} s")
        time.sleep(attente)
    r.raise_for_status()


def ecrire(chemin, donnees):
    tmp = chemin + ".part"
    with open(tmp, "wb") as f:
        f.write(donnees)
    os.replace(tmp, chemin)


def page_highres(ark, n, w, h):
    return get(f"{PRECALC}/{ark}/f{n}.highres", (LIM_PRECALC,)).content


def page_iiif(ark, n, w, h):
    return get(f"{IIIF}/{ark}/f{n}/full/!{TUILE},{TUILE}/0/default.jpg", (LIM_IIIF,)).content


def page_tuiles(ark, n, w, h):
    toile = None
    for y in range(0, h, TUILE):
        for x in range(0, w, TUILE):
            tw, th = min(TUILE, w - x), min(TUILE, h - y)
            r = get(f"{IIIF}/{ark}/f{n}/{x},{y},{tw},{th}/{tw},{th}/0/default.jpg", (LIM_IIIF,))
            tuile = Image.open(io.BytesIO(r.content))
            if tuile.size != (tw, th):
                raise RuntimeError(f"tuile {x},{y} de f{n} reçue en {tuile.size}, attendu {(tw, th)}")
            if toile is None:
                toile = Image.new(tuile.mode, (w, h), "white")
            toile.paste(tuile, (x, y))
    buf = io.BytesIO()
    toile.save(buf, "JPEG", quality=92)
    return buf.getvalue()


MODES = {"highres": page_highres, "iiif": page_iiif, "tuiles": page_tuiles}

if len(sys.argv) != 2 or sys.argv[1] not in MODES:
    sys.exit(f"Usage : python3 {sys.argv[0]} {{{'|'.join(MODES)}}}")
telecharger = MODES[sys.argv[1]]

# 1) Numéros parus entre DEBUT et FIN (API Issues)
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
print(f"{len(numeros)} numéros trouvés entre {DEBUT} et {FIN}, mode {sys.argv[1]}")

# 2) Pour chaque numéro : pagination (nombre de vues, dimensions) puis images
for jour, ark in numeros:
    dossier = os.path.join(SORTIE, jour.isoformat())
    os.makedirs(dossier, exist_ok=True)
    pag = ET.fromstring(get(PAGINATION, params={"ark": f"ark:/12148/{ark}"}).content)
    pages = [(int(p.findtext("ordre")), int(p.findtext("image_width")), int(p.findtext("image_height")))
             for p in pag.iter("page")]
    print(f"{jour} ({ark}) : {len(pages)} pages")
    for n, w, h in pages:
        chemin = os.path.join(dossier, f"page_{n:02d}.jpg")
        if os.path.exists(chemin):
            continue
        ecrire(chemin, telecharger(ark, n, w, h))
        print(f"  page {n} ok")
print("Terminé.")
