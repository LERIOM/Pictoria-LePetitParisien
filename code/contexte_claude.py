"""
Mise en contexte des illustrations appariées par l'API Claude, avec citations obligatoires.

Usage : .venv/bin/python code/contexte_claude.py [--dates 1940-10-13,1940-10-14,1940-10-19] [--sortie contexte_test]
Lit similarite_out/resultats.json, alto_1940/, petit_parisien_1940/, illustrations_arkindex/.
Identifiants API : ceux du SDK (`ant auth login` ou ANTHROPIC_API_KEY).

Pour chaque illustration reliée à au moins un original :
  - les 4 pages du numéro sont données comme documents « en blocs » (un bloc ALTO = un bloc citable) ;
    l'article et sa suite éventuelle (« Suite page 3 ») sont donc dans ce que Claude lit ;
  - Claude voit la page (illustration entourée en rouge) et l'illustration découpée (zones des originaux) ;
  - il répond par rubriques ; tout ce qui vient du journal doit être une citation exacte, renvoyée par l'API
    avec la page et le numéro de bloc. Le texte non cité hors de la rubrique IMAGE est signalé.
Sortie : <sortie>/resultats.json (rubriques, citations avec position sur la page, contrôle, coût).
"""
import argparse
import base64
import io
import json
import os
import re
import sys
import time

import anthropic
from PIL import Image, ImageDraw, ImageFile, ImageFont

import alto_arkindex as A

ImageFile.LOAD_TRUNCATED_IMAGES = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
MODELE = "claude-opus-5-5"
PRIX = {"input": 4.0, "cache_write": 5.0, "cache_read": 0.20, "output": 20.0}   # $ par million de tokens
RUBRIQUES = ["LÉGENDE", "ARTICLE", "SUITE", "CONTEXTE", "PAR ORIGINAL", "IMAGE", "CONFIANCE"]

SYSTEME = """Tu aides des archivistes à documenter des photographies publiées dans Le Petit Parisien en 1940.
Tu reçois le texte OCR de toutes les pages d'un numéro (documents citables, un bloc par zone de texte ; l'OCR contient
des fautes), l'image de la page où la photo est publiée (photo entourée en rouge), la photo découpée et, pour chaque
original d'archives apparié, sa zone dans la photo et sa fiche d'inventaire.

Règle absolue : tout ce que tu affirmes sur le sujet de la photo (événement, lieu, date, personnes) doit être une
citation exacte du journal. N'écris rien de factuel que tu ne cites pas. Si le journal ne dit rien de sûr sur cette
photo, écris AUCUN. Ne déduis pas de noms, de lieux ou de dates de l'image seule. La fiche d'inventaire sert seulement
à t'aider à reconnaître la photo : ne la recopie pas.

Réponds exactement avec ces rubriques, dans cet ordre, une par ligne :
LÉGENDE : la légende imprimée de cette photo (citation), ou AUCUNE
ARTICLE : le titre de l'article auquel la photo se rattache (citation), ou AUCUN
SUITE : si l'article continue sur une autre page, le début de la suite (citation), ou AUCUNE
CONTEXTE : 1 à 4 puces « - » ; chaque puce est une citation du journal utile pour comprendre la photo
PAR ORIGINAL : une puce par zone (« - A : » puis la partie de légende qui décrit cette zone, en citation, ou AUCUNE)
IMAGE : une phrase décrivant seulement ce qu'on voit, sans nom propre ni date
CONFIANCE : haute, moyenne ou basse, et en quelques mots pourquoi"""


def b64_jpeg(im, cote):
    im = im.convert("RGB")
    im.thumbnail((cote, cote))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.standard_b64encode(buf.getvalue()).decode()


def documents_numero(jour):
    """Un document par page ; renvoie aussi la position de chaque bloc pour retrouver les citations."""
    docs, blocs = [], []
    pages = sorted(int(f[5:7]) for f in os.listdir(os.path.join(RACINE, "alto_1940", jour)) if f.endswith(".xml"))
    for n in pages:
        p = A.lire_page(os.path.join(RACINE, "alto_1940", jour, f"page_{n:02d}.xml"))
        bs = [b for b in p["blocs"] if b["texte"].strip()]
        docs.append({"type": "document", "title": f"Le Petit Parisien du {jour}, page {n}",
                     "source": {"type": "content", "content": [{"type": "text", "text": b["texte"]} for b in bs]},
                     "citations": {"enabled": True}})
        blocs.append([{"id": b["id"], "rect": [round(b["rect"][0] / p["largeur"], 4), round(b["rect"][1] / p["hauteur"], 4),
                                                round(b["rect"][2] / p["largeur"], 4), round(b["rect"][3] / p["hauteur"], 4)]}
                      for b in bs])
    docs[-1]["cache_control"] = {"type": "ephemeral"}   # le numéro entier est réutilisé pour chaque photo
    return docs, blocs, pages


def images(ill):
    """Page avec l'illustration entourée, et illustration découpée avec les zones des originaux (A, B…)."""
    page = Image.open(os.path.join(RACINE, "petit_parisien_1940", ill["date"], f"page_{ill['page']:02d}.jpg")).convert("RGB")
    poly = ill["polygone_page"]
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    ImageDraw.Draw(page).rectangle([min(xs), min(ys), max(xs), max(ys)], outline=(230, 30, 30), width=18)
    crop = Image.open(os.path.join(RACINE, ill["fichier"])).convert("RGB")
    d = ImageDraw.Draw(crop)
    font = ImageFont.load_default(size=max(24, crop.width // 18))
    zones = []
    for k, t in enumerate(o for o in ill["originaux_trouves"] if not o["variante_de"]):
        lettre = chr(65 + k)
        x0, y0, x1, y1 = t["zone_dans_illustration"]
        box = [x0 * crop.width, y0 * crop.height, x1 * crop.width, y1 * crop.height]
        d.rectangle(box, outline=(30, 90, 220), width=max(4, crop.width // 150))
        d.text((box[0] + 8, box[1] + 4), lettre, fill=(30, 90, 220), font=font)
        zones.append((lettre, t))
    return page, crop, zones


def question(ill, zones, fiches):
    lignes = [f"La photo est publiée page {ill['page']} du numéro du {ill['date']} (entourée en rouge sur l'image de la page)."]
    for lettre, t in zones:
        f = fiches[t["original"]]
        fiche = "; ".join(f"{k} : {v}" for k, v in (("titre d'article", f.get("titre_article")), ("légende", f.get("legende")),
                                                     ("description", f.get("description"))) if v)
        lignes.append(f"Zone {lettre} = original {t['original']}" + (" (photo dans un montage)" if t["montage_probable"] else "")
                      + (f". Fiche d'inventaire : {fiche}" if fiche else ""))
    lignes.append("Réponds avec les rubriques demandées.")
    return "\n".join(lignes)


def analyser(reponse, blocs):
    """Découpe la réponse en rubriques ; garde les citations (page, bloc, position) et le texte non cité."""
    segments, texte = [], ""
    for b in reponse.content:
        if b.type != "text":
            continue
        cites = []
        for c in (b.citations or []):
            if c.type != "content_block_location":
                continue
            page = c.document_index
            for k in range(c.start_block_index, c.end_block_index):
                if page < len(blocs) and k < len(blocs[page]):
                    cites.append({"page_index": page, "bloc": k, "id": blocs[page][k]["id"], "rect": blocs[page][k]["rect"],
                                  "texte": c.cited_text})
        segments.append((len(texte), len(texte) + len(b.text), b.text, cites))
        texte += b.text
    motif = re.compile(r"^\s*(" + "|".join(map(re.escape, RUBRIQUES)) + r")\s*:", re.M)
    reperes = [(m.start(), m.end(), m.group(1)) for m in motif.finditer(texte)]
    rubriques = {}
    for k, (debut, fin_titre, nom) in enumerate(reperes):
        fin = reperes[k + 1][0] if k + 1 < len(reperes) else len(texte)
        contenu = texte[fin_titre:fin].strip()
        cites, non_cite = [], []
        for a, b, t, cs in segments:
            lo, hi = max(a, fin_titre), min(b, fin)
            if lo >= hi:
                continue
            if cs:
                cites += cs
            else:
                non_cite.append(texte[lo:hi])
        reste = re.sub(r"(?i)\b(aucune?|zone)\b|^[\s\-–•:]+|\s[A-Z]\s*:|[«»\"“”()\-–•:;,.]", " ", " ".join(non_cite))
        mots = [m for m in reste.split() if len(m) > 2]
        rubriques[nom] = {"texte": contenu, "citations": cites,
                          "aucun": bool(re.match(r"(?i)^aucune?\b", contenu)),
                          "mots_non_cites": len(mots) if nom not in ("IMAGE", "CONFIANCE") else 0}
    return texte, rubriques


def cout(u):
    return round((u.input_tokens * PRIX["input"] + (u.cache_creation_input_tokens or 0) * PRIX["cache_write"]
                  + (u.cache_read_input_tokens or 0) * PRIX["cache_read"] + u.output_tokens * PRIX["output"]) / 1e6, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dates", default="1940-10-13,1940-10-14,1940-10-19")
    ap.add_argument("--sortie", default="contexte_test")
    ap.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    args = ap.parse_args()
    os.chdir(RACINE)
    r = json.load(open("similarite_out/resultats.json"))
    fiches = {o["id"]: o for o in r["originaux"]}
    dates = args.dates.split(",")
    cibles = [i for i in r["illustrations"] if i["date"] in dates and i["originaux_trouves"]]
    print(f"{len(cibles)} illustrations à mettre en contexte ({', '.join(dates)})", flush=True)
    client = anthropic.Anthropic()
    os.makedirs(args.sortie, exist_ok=True)
    resultats, total = [], 0.0
    for jour in dates:
        docs, blocs, pages = documents_numero(jour)
        for ill in (i for i in cibles if i["date"] == jour):
            page, crop, zones = images(ill)
            contenu = docs + [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64_jpeg(page, 1568)}},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64_jpeg(crop, 1200)}},
                {"type": "text", "text": question(ill, zones, fiches)},
            ]
            debut = time.time()
            rep = client.beta.messages.create(
                model=MODELE, max_tokens=8000, system=SYSTEME, output_config={"effort": args.effort},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                messages=[{"role": "user", "content": contenu}])
            if rep.stop_reason == "refusal":
                print(f"  {ill['id']} : refus ({rep.stop_details})", flush=True)
                continue
            texte, rubriques = analyser(rep, blocs)
            c = cout(rep.usage)
            total += c
            resultats.append({
                "illustration": ill["id"], "date": jour, "page": ill["page"], "pages_numero": pages, "image": ill["fichier"],
                "polygone_page": ill["polygone_page"], "zones": [{"lettre": l, "original": t["original"],
                                                                  "zone": t["zone_dans_illustration"]} for l, t in zones],
                "heuristique": {"legende": ill.get("legende_probable"), "titre": ill.get("titre_au_dessus")},
                "reponse": texte, "rubriques": rubriques, "modele": rep.model,
                "usage": {"input": rep.usage.input_tokens, "cache_write": rep.usage.cache_creation_input_tokens,
                          "cache_read": rep.usage.cache_read_input_tokens, "output": rep.usage.output_tokens},
                "cout_dollars": c, "secondes": round(time.time() - debut, 1)})
            nc = sum(v["mots_non_cites"] for v in rubriques.values())
            print(f"  {ill['id']} : {len(rubriques)} rubriques, {nc} mots non cités, {c:.3f} $, {time.time() - debut:.0f} s", flush=True)
            json.dump(resultats, open(os.path.join(args.sortie, "resultats.json"), "w"), ensure_ascii=False, indent=1)
    print(f"Terminé : {len(resultats)} illustrations, {total:.2f} $ au total", flush=True)


if __name__ == "__main__":
    main()
