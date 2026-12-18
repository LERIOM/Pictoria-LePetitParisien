"""
Écrit les descriptions des photos dans une copie du tableur des originaux (LOT_1).

Usage : .venv/bin/python code/excel_descriptions.py

Entrées  : LOT_1/*compl*.xlsx (tableur des Archives nationales, version « compléments légendes »)
           contexte_v2/fiches.json (fiches vérifiées, une par publication)
           similarite_out/resultats.json + empreintes_originaux.npy (appariements, clustering)
Sortie   : LOT_1/FRAN_RCL_0568_Petit_Parisien_11AR_lot1_descriptions.xlsx
           Les tableurs d'origine ne sont pas modifiés.

Niveaux de source, écrits dans la colonne « Source et fiabilité » (et en couleur, case par case) :
  - publié     : la photo est dans le journal ; chaque fait est cité et vérifié (contexte_v2.py).
  - même séance: négatif non publié, voisin (écart de numéro <= 2) et visuellement proche
                 (cosinus >= 0,7) d'un négatif publié. On recopie seulement le titre du reportage
                 dans le journal, le lieu et la date, marqués « à valider ». Ni les noms ni l'événement
                 de la fiche voisine : ils décrivent souvent la photo publiée, pas la séance
                 (ex. 123-128 : d'autres joueurs que celui du n° 122). Contrôle : 16 sur 18 justes (89 %).
  - visuel     : négatif non publié ; description de ce qui se voit (description_visuelle.py), sans nom,
                 lieu ni date. Testée sur les 20 photos de référence : 20 justes sur 20.
Les colonnes déjà remplies par les archivistes ne sont jamais écrasées.

Relecture (page /valider de suivi.py, décisions dans contexte_v2/validations.json) :
  - validé  : la proposition est gardée telle quelle ; « à valider » disparaît des lignes de séance.
  - corrigé : les champs modifiés remplacent la proposition, sur fond mauve.
  - rejeté  : toutes les colonnes Pictoria sont vidées (rien de faux ne reste) ; seul le commentaire reste.
"""
import collections
import datetime as dt
import glob
import json
import os
import xml.etree.ElementTree as ET
from copy import copy

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
SORTIE = os.path.join(RACINE, "LOT_1", "FRAN_RCL_0568_Petit_Parisien_11AR_lot1_descriptions.xlsx")
ECART, SEUIL = 2, 0.7          # clustering validé par tests/test_clustering.py
LIGNE_ENTETE = 11

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
FOND_JOURNAL = PatternFill("solid", fgColor="FFF4D6")   # complété depuis le journal
FOND_SEANCE = PatternFill("solid", fgColor="E3ECF7")    # déduit de la séance, à valider
FOND_VISUEL = PatternFill("solid", fgColor="E6F2E6")    # vu sur le négatif (description visuelle)
CHAMPS = {"lieu": "Lieu", "date_evenement": "Date", "evenement": "Événement", "personnes": "Personnes"}
FOND_CORRIGE = PatternFill("solid", fgColor="F1E4F3")   # corrigé à la relecture (page /valider)
FONDS = {"journal": FOND_JOURNAL, "seance": FOND_SEANCE, "visuel": FOND_VISUEL, "corrige": FOND_CORRIGE}
VALIDATIONS = os.path.join(RACINE, "contexte_v2", "validations.json")   # décisions des relecteurs (validation.py)
STATUTS = {"valide": "Validé", "corrige": "Corrigé", "rejete": "Rejeté"}
CORRIGEABLES = ("description", "evenement", "lieu", "date", "personnes")

COLONNES = [   # clé, en-tête, largeur
    ("description", "Description (Pictoria)", 60),
    ("ce_qu_on_voit", "Ce qu'on voit sur le négatif", 60),
    ("texte_lisible", "Texte lisible sur le négatif", 25),
    ("evenement", "Événement", 40),
    ("lieu", "Lieu de la prise de vue", 30),
    ("date", "Date de la prise de vue", 18),
    ("personnes", "Personnes identifiées", 35),
    ("publications", "Publication dans Le Petit Parisien", 30),
    ("lien", "Lien Gallica", 22),
    ("citations", "Citations du journal (preuves)", 60),
    ("contexte", "Contexte de l'article (non attribué à la photo)", 40),
    ("source", "Source et fiabilité", 40),
    ("relecture", "Relecture Pictoria", 14),
    ("relu_par", "Relu par", 18),
    ("date_relecture", "Date de relecture", 16),
    ("commentaire_relecture", "Commentaire de relecture", 40),
    ("doutes", "Doutes / à vérifier", 45),
]


def date_fr(iso):
    if not iso:
        return ""
    try:
        d = dt.date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def arks():
    r = ET.parse(os.path.join(RACINE, "issues_1940.xml")).getroot()
    return {(dt.date(1940, 1, 1) + dt.timedelta(days=int(i.get("dayOfYear")) - 1)).isoformat(): i.get("ark")
            for i in r.iter("issue")}


def groupes_seances(originaux):
    """Composantes connexes : numéros proches ET images proches (mêmes règles que tests/test_clustering.py)."""
    ids = [o["id"] for o in originaux]
    num = np.array([int(i[10:16]) for i in ids])
    E = np.load(os.path.join(RACINE, "similarite_out", "empreintes_originaux.npy")).astype(np.float32)[:, 0]
    E /= np.linalg.norm(E, axis=1, keepdims=True)
    parent = list(range(len(ids)))

    def racine(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i in range(len(ids)):
        for j in range(i + 1, min(len(ids), i + 1 + ECART + 2)):
            if abs(num[i] - num[j]) <= ECART and float(E[i] @ E[j]) >= SEUIL:
                parent[racine(i)] = racine(j)
    g = collections.defaultdict(list)
    for i in range(len(ids)):
        g[racine(i)].append(ids[i])
    return {i: membres for membres in g.values() if len(membres) > 1 for i in membres}


def valeur(champ):
    return (champ or {}).get("valeur") if isinstance(champ, dict) else None


def resume_fiches(fiches, ark_de):
    """Fusionne les fiches d'un même original (plusieurs publications possibles)."""
    fiches = sorted(fiches, key=lambda x: (x["date_publication"], x["page"]))
    f0 = fiches[0]["fiche"]
    personnes, citations, contexte, doutes = {}, {}, {}, []
    publications, liens = [], []
    for x in fiches:
        f = x["fiche"]
        publications.append(f"{date_fr(x['date_publication'])}, page {x['page']}"
                            + (f" : « {f['legende_de_cette_photo']} »" if f.get("legende_de_cette_photo") else ""))
        ark = ark_de.get(x["date_publication"])
        if ark:
            liens.append(f"https://gallica.bnf.fr/ark:/12148/{ark}/f{x['page']}.item")
        for p in f.get("personnes") or []:
            personnes.setdefault(p["nom"], p.get("role"))
            if p.get("preuve"):
                citations[f"Personnes : « {p['preuve']} »"] = 1
        for nom, champ in (("Événement", "evenement"), ("Lieu", "lieu"), ("Date", "date_evenement")):
            c = f.get(champ) or {}
            if c.get("valeur") and c.get("preuve"):
                citations[f"{nom} : « {c['preuve']} »"] = 1
        for c in f.get("contexte_article") or []:
            v = date_fr(c["valeur"]) if c["champ"].startswith("date") else c["valeur"]
            contexte[f"{CHAMPS.get(c['champ'], c['champ'])} : {v} (« {c['preuve']} »)"] = 1
        if f.get("doutes"):
            doutes.append(f["doutes"])
        doutes += x.get("alertes") or []
        doutes += [f"Retiré car non prouvé : {r['champ']} « {r['valeur']} » ({r['raison']})"
                   for r in x.get("retires") or []]
    return {
        "description": f0.get("description"),
        "ce_qu_on_voit": f0.get("ce_qu_on_voit"),
        "evenement": valeur(f0.get("evenement")),
        "lieu": valeur(f0.get("lieu")),
        "date": date_fr(valeur(f0.get("date_evenement"))),
        "personnes": "\n".join(f"{n} : {r}" if r else n for n, r in personnes.items()),
        "publications": "\n".join(publications),
        "lien": liens[0] if liens else None,
        "citations": "\n".join(citations),
        "contexte": "\n".join(contexte),
        "doutes": "\n".join(dict.fromkeys(doutes)),
        # pour remplir les colonnes des archivistes si elles sont vides
        "date_parution": dt.datetime.fromisoformat(fiches[0]["date_publication"]),
        "titre": fiches[0]["fiche"].get("titre_article"),
        "legende": fiches[0]["fiche"].get("legende_de_cette_photo"),
    }


def source_inventaire():
    return [p for p in glob.glob(os.path.join(RACINE, "LOT_1", "*.xlsx")) if "compl" in p.lower()][0]


_inventaire = {}


def lignes_inventaire():
    """Lignes du tableur des Archives (une par négatif), lues sans le modifier ; relues seulement s'il a changé."""
    chemin = source_inventaire()
    cle = (chemin, os.path.getmtime(chemin))
    if _inventaire.get("cle") != cle:
        wb = openpyxl.load_workbook(chemin, read_only=True)
        ws = wb.active
        entete = [str(c or "").split("\n")[0].strip()
                  for c in next(ws.iter_rows(min_row=LIGNE_ENTETE, max_row=LIGNE_ENTETE, values_only=True))]
        i = {h: k for k, h in enumerate(entete)}
        lignes = []
        for r, row in enumerate(ws.iter_rows(min_row=LIGNE_ENTETE + 2, values_only=True), LIGNE_ENTETE + 2):
            fichier = row[i["Nommage fichiers de lecture"]] if len(row) > i["Nommage fichiers de lecture"] else None
            if not fichier or not str(fichier).endswith(".jpg"):
                continue
            date = row[i["Date de parution"]]
            lignes.append({"ligne": r, "fichier": str(fichier), "original": str(fichier)[:-4],
                           "cote": row[i["Cote"]], "piece": row[i["Pièce"]], "intitule": row[i["Intitulé / Description"]],
                           "date_parution": date.date().isoformat() if isinstance(date, dt.datetime) else date,
                           "titre": row[i["Titre de l'article"]], "legende": row[i["Légende de l'image"]]})
        wb.close()
        _inventaire.update(cle=cle, lignes=lignes)
    return _inventaire["lignes"]


def entrees():
    """Tout ce qui sert à proposer une description : fiches du journal, séances, descriptions visuelles."""
    resultats = json.load(open(os.path.join(RACINE, "similarite_out", "resultats.json")))
    toutes = json.load(open(os.path.join(RACINE, "contexte_v2", "fiches.json")))
    fiches = collections.defaultdict(list)
    for x in toutes.values():
        fiches[x["original"]].append(x)
    ark_de = arks()
    return {
        "fiches": fiches,
        "resumes": {o: resume_fiches(v, ark_de) for o, v in fiches.items()},
        "seance": groupes_seances(resultats["originaux"]),
        "visuel": json.load(open(os.path.join(RACINE, "contexte_v2", "descriptions_visuelles.json"))),
        "avec_ocr": {x["original"] for x in toutes.values() if x.get("controle_ocr_arkindex")},
        "images": {os.path.basename(p) for p in glob.glob(os.path.join(RACINE, "LOT_1", "*.jpg"))},
    }


def proposition(fichier, E):
    """Ce que Pictoria propose pour une ligne du tableur, avant relecture.
    Renvoie (valeurs, fonds, niveau, extra) : fonds[colonne] vaut journal, seance ou visuel ;
    niveau vaut journal, seance, visuel, absente ou aucune ; extra donne le voisin (séance) ou les
    valeurs des colonnes des archivistes (journal)."""
    orig = fichier[:-4]
    n = int(orig[10:16])
    v, fond, extra = {}, {}, {}
    if orig in E["resumes"]:
        s = E["resumes"][orig]
        for cle in ("description", "evenement", "lieu", "date", "personnes", "publications", "lien", "citations",
                    "contexte", "doutes"):
            v[cle], fond[cle] = s[cle], "journal"
        v["ce_qu_on_voit"], fond["ce_qu_on_voit"] = s["ce_qu_on_voit"], "visuel"
        ocr = "OCR Arkindex LightOn, OCR Gallica, lecture Claude" if orig in E["avec_ocr"] else "OCR Gallica, lecture Claude"
        v["source"] = f"Publiée dans Le Petit Parisien : chaque fait est cité et vérifié dans le journal ({ocr})"
        extra["archivistes"] = {"date_parution": s["date_parution"], "titre": s["titre"], "legende": s["legende"]}
        return v, fond, "journal", extra
    if fichier not in E["images"]:
        v["source"] = "Image absente du dossier LOT_1 livré : rien à décrire"
        return v, fond, "absente", extra
    d = E["visuel"].get(orig)
    if d:
        v["description"] = d["intitule"].rstrip(".") + "."
        v["ce_qu_on_voit"], v["texte_lisible"] = d["ce_qu_on_voit"], "\n".join(d["texte_lisible"])
        v["doutes"] = "\n".join(([d["incertitudes"]] if d.get("incertitudes") else []) + d["alertes"])
        for cle in ("description", "ce_qu_on_voit", "texte_lisible"):
            fond[cle] = "visuel"
    voisins = [o for o in E["seance"].get(orig, []) if o in E["resumes"]]
    if voisins:
        o = min(voisins, key=lambda o: (abs(int(o[10:16]) - n), o))
        s = E["resumes"][o]
        no, publie = int(o[10:16]), s["publications"].split(",")[0]
        reportage = f"publié pour l'article « {s['titre']} »" if s["titre"] else "publié"
        v["description"] = (f"Même séance probable que le négatif n° {no}, {reportage} (Le Petit Parisien du "
                            f"{publie}), à valider." + (f" Sur ce négatif : {v['description'][0].lower()}"
                                                        f"{v['description'][1:]}" if v.get("description") else ""))
        fond["description"] = "seance"
        v["lieu"], v["date"] = s["lieu"], s["date"]
        fond["lieu"] = fond["date"] = "seance"
        v["source"] = (f"Non publiée. Lieu, date et reportage déduits du négatif voisin n° {no} (même séance "
                       "probable) : à valider. Le reste est vu sur le négatif.")
        v["doutes"] = "\n".join(filter(None, [v.get("doutes"), "Ni noms, ni légende, ni événement recopiés du "
                                               "voisin : ils décrivent la photo publiée, pas forcément celle-ci."]))
        extra["voisin"] = o
        return v, fond, "seance", extra
    v["source"] = "Non publiée dans Le Petit Parisien (8 oct.-31 déc. 1940) : description visuelle seule"
    return v, fond, ("visuel" if d else "aucune"), extra


def lire_validations():
    try:
        return json.load(open(VALIDATIONS)) if os.path.exists(VALIDATIONS) else {}
    except ValueError:          # fichier en cours d'écriture
        return {}


def appliquer_relecture(v, fond, niveau, dec):
    """Reporte la décision d'un relecteur sur les valeurs proposées (sur place)."""
    if niveau in ("absente", "aucune"):
        return
    if not dec:
        v["relecture"] = "À relire"
        return
    statut = dec["statut"]
    revue = {"relecture": STATUTS[statut], "relu_par": dec.get("par"), "date_relecture": date_fr(dec.get("quand")),
             "commentaire_relecture": dec.get("commentaire")}
    if statut == "rejete":
        v.clear()
        fond.clear()
        v.update(revue, source="Description proposée rejetée à la relecture : rien n'est gardé")
        return
    v.update(revue)
    corrections = {k: x for k, x in (dec.get("corrections") or {}).items() if k in CORRIGEABLES}
    if niveau == "seance":
        if "description" not in corrections and v.get("description"):
            v["description"] = v["description"].replace(", à valider.", ".")
        v["source"] = v["source"].replace(" : à valider.", ".")
    for cle, x in corrections.items():
        v[cle] = x
        fond[cle] = "corrige"
    verbe = "validé" if statut == "valide" else "corrigé"
    v["source"] = f"{v['source'].rstrip('.')}. Relu et {verbe} par {dec.get('par')} le {date_fr(dec.get('quand'))}."


def main():
    wb = openpyxl.load_workbook(source_inventaire())
    ws = wb.active
    entete = {str(ws.cell(LIGNE_ENTETE, c).value or "").split("\n")[0].strip(): c
              for c in range(1, ws.max_column + 1)}
    c_fichier = entete["Nommage fichiers de lecture"]
    c_date, c_titre, c_legende = entete["Date de parution"], entete["Titre de l'article"], entete["Légende de l'image"]
    premiere = ws.max_column + 1

    # en-têtes des nouvelles colonnes, au style de l'en-tête existant
    modele = ws.cell(LIGNE_ENTETE, entete["Intitulé / Description"])
    for k, (_, titre, largeur) in enumerate(COLONNES):
        c = ws.cell(LIGNE_ENTETE, premiere + k, titre)
        c.font, c.fill, c.border, c.alignment = copy(modele.font), copy(modele.fill), copy(modele.border), copy(modele.alignment)
        ws.column_dimensions[openpyxl.utils.get_column_letter(premiere + k)].width = largeur
    note = ws.cell(LIGNE_ENTETE - 1, premiere,
                   f"Colonnes ajoutées par Pictoria le {date_fr(dt.date.today().isoformat())}. "
                   "Fond jaune : complété depuis Le Petit Parisien (fait cité et vérifié). "
                   "Fond bleu : déduit d'un négatif voisin de la même séance, à valider. "
                   "Fond vert : vu sur le négatif (description visuelle, sans nom, lieu ni date). "
                   "Fond mauve : corrigé à la relecture (voir la colonne « Relecture Pictoria »).")
    note.font = Font(italic=True)

    E = entrees()
    decisions = lire_validations()
    bilan = collections.Counter()
    for r in range(LIGNE_ENTETE + 2, ws.max_row + 1):
        fichier = ws.cell(r, c_fichier).value
        if not fichier or not str(fichier).endswith(".jpg"):
            continue
        v, fond, niveau, extra = proposition(fichier, E)
        dec = decisions.get(fichier[:-4])
        appliquer_relecture(v, fond, niveau, dec)
        bilan[{"journal": "publiés (journal)", "seance": "même séance (à valider) + visuel", "visuel": "visuel seul",
               "absente": "image absente", "aucune": "aucune description"}[niveau]] += 1
        if v.get("relecture"):
            bilan[f"relecture : {v['relecture'].lower()}"] += 1
        # colonnes des archivistes : on complète seulement les cases vides, et jamais depuis une fiche rejetée
        if niveau == "journal" and not (dec and dec["statut"] == "rejete"):
            a = extra["archivistes"]
            for col, val in ((c_date, a["date_parution"]), (c_titre, a["titre"]), (c_legende, a["legende"])):
                cell = ws.cell(r, col)
                if cell.value in (None, "") and val:
                    cell.value = val
                    cell.fill = FOND_JOURNAL
                    bilan["cases archivistes complétées"] += 1
        for k, (cle, _, _) in enumerate(COLONNES):
            val = v.get(cle)
            cell = ws.cell(r, premiere + k, val or None)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if cle == "lien" and val:
                cell.hyperlink = val
                cell.value = "Voir la page"
                cell.font = Font(color="0563C1", underline="single")
            if cle == "relecture" and val:
                cell.font = Font(bold=True)
            if val and cle in fond:
                cell.fill = FONDS[fond[cle]]

    if ws.auto_filter.ref:
        debut = ws.auto_filter.ref.split(":")[0]
        ws.auto_filter.ref = f"{debut}:{openpyxl.utils.get_column_letter(premiere + len(COLONNES) - 1)}{ws.max_row}"
    wb.save(SORTIE)
    print(os.path.relpath(SORTIE, RACINE))
    for k, v in bilan.items():
        print(f"  {k} : {v}")
    return dict(bilan)


if __name__ == "__main__":
    main()
