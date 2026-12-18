"""
Page de suivi locale des traitements du projet Petit Parisien.

Usage : python3 code/suivi.py      puis ouvrir http://127.0.0.1:8765
La page se met à jour toute seule toutes les 5 secondes. Le jeton Arkindex reste côté serveur.
"""
import glob
import json
import os
import re
import time
import unicodedata
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import requests

import visionneuse
import visionneuse_contexte
import visionneuse_fiches

PORT = 8765
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
TOTAL_PAGES = 338
NUMEROS_ARKINDEX = 83          # tous sauf le 8/10, déjà importé en PDF dans le projet
BASE = "https://pictoria-doc.huma-num.fr/api/v1"
FRONT = "https://pictoria-doc.huma-num.fr"
# OCR Arkindex (LightOn) abandonné le 17/12 : l'ALTO Gallica donne déjà texte et positions.
# Mettre ici {"nom": "id de process"} pour suivre un process Arkindex.
PROCESS_LIGHTON = {}
_cache = {}


def chemin(*p):
    return os.path.join(RACINE, *p)


def compter(motif):
    return len(glob.glob(chemin(motif)))


def journal_envoi():
    """Lit envoi_arkindex_tout.log : numéros traités, en cours, erreurs, durée moyenne."""
    f = chemin("journaux", "envoi_arkindex_tout.log")
    if not os.path.exists(f):
        return {"etat": "absent"}
    blocs, courant = [], None
    for ligne in open(f, encoding="utf-8", errors="replace"):
        ligne = ligne.rstrip("\n")
        m = re.match(r"===== (\S+) (\d\d:\d\d:\d\d)", ligne)
        if m:
            courant = {"date": m.group(1), "debut": m.group(2), "lignes": []}
            blocs.append(courant)
        elif ligne.startswith("FIN"):
            courant = None
            blocs.append({"fin": ligne.split()[-1]})
        elif courant is not None:
            courant["lignes"].append(ligne)
    numeros = [b for b in blocs if "date" in b]
    fini = any("fin" in b for b in blocs)
    faits, erreurs = [], []
    for b in numeros:
        texte = "\n".join(b["lignes"])
        m = re.search(r"(\d+) illustrations ->", texte)
        if m:
            faits.append({"date": b["date"], "illustrations": int(m.group(1)),
                          "deja": "existe déjà" in texte,
                          "lien": (re.search(r"(https://\S+)", texte) or [None, None])[1]})
        elif b is not numeros[-1] or fini:
            erreurs.append({"date": b["date"], "detail": texte[-300:] or "aucune sortie"})
    en_cours = numeros[-1]["date"] if numeros and not fini and not re.search(r"illustrations ->", "\n".join(numeros[-1]["lignes"])) else None
    jour = datetime.now().strftime("%Y-%m-%d ")
    t = [datetime.strptime(jour + b["debut"], "%Y-%m-%d %H:%M:%S") for b in numeros]
    moyenne = (t[-1] - t[0]).total_seconds() / (len(t) - 1) if len(t) > 1 else None
    reste = max(0, NUMEROS_ARKINDEX - len(faits))
    return {"etat": "termine" if fini else "en_cours", "faits": len(faits), "total": NUMEROS_ARKINDEX,
            "en_cours": en_cours, "erreurs": erreurs, "derniers": faits[-6:][::-1],
            "moyenne_s": round(moyenne) if moyenne else None,
            "reste_min": round(reste * moyenne / 60) if moyenne and not fini else 0}


def lighton():
    """État des process LightOn sur Arkindex (mis en cache 30 s)."""
    if time.time() - _cache.get("lighton_t", 0) < 30:
        return _cache["lighton"]
    out = []
    try:
        s = requests.Session()
        s.headers["Authorization"] = "Token " + open(chemin(".arkindex_token")).read().strip()
        for nom, pid in PROCESS_LIGHTON.items():
            p = s.get(f"{BASE}/process/{pid}/", timeout=20).json()
            taches = p.get("tasks") or [{}]
            out.append({"nom": nom, "etat": p.get("state"), "cree": (p.get("created") or "")[11:16],
                        "debut": (taches[0].get("started") or "")[11:16], "fin": (taches[0].get("finished") or "")[11:16],
                        "lien": f"{FRONT}/process/{pid}"})
    except Exception as e:  # réseau, jeton…
        out = [{"nom": "Arkindex injoignable", "etat": "inconnu", "detail": str(e)[:120]}]
    _cache.update(lighton=out, lighton_t=time.time())
    return out


def eval_ocr():
    """Taux d'erreur de l'OCR Gallica sur l'échantillon transcrit à la main."""
    f = chemin("docs", "evaluation_ocr", "echantillon_gallica.json")
    if not os.path.exists(f):
        return None
    if _cache.get("eval_m") == os.path.getmtime(f):
        return _cache["eval"]

    def lev(a, b):
        prev = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            cur = [i]
            for j, y in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
            prev = cur
        return prev[-1]

    souple = lambda t: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFKD", t.lower())
                                                    .encode("ascii", "ignore").decode())).strip()
    lignes, tot = [], {"c": [0, 0], "w": [0, 0], "c_txt": [0, 0], "w_txt": [0, 0]}
    for e in json.load(open(f)):
        ref, g = souple(e["reference_claude"]), souple(e["gallica"])
        c, w = lev(ref, g), lev(ref.split(), g.split())
        pub = e["page"].startswith("1940-12-20/page_04")
        for k, (a, b) in (("c", (c, len(ref))), ("w", (w, len(ref.split())))):
            tot[k][0] += a; tot[k][1] += b
            if not pub:
                tot[k + "_txt"][0] += a; tot[k + "_txt"][1] += b
        lignes.append({"page": e["page"], "confiance": e["confiance"], "cer": c / len(ref), "wer": w / len(ref.split()),
                       "ref": e["reference_claude"][:90], "gallica": e["gallica"][:90]})
    r = {"cer": tot["c"][0] / tot["c"][1], "wer": tot["w"][0] / tot["w"][1],
         "cer_txt": tot["c_txt"][0] / tot["c_txt"][1], "wer_txt": tot["w_txt"][0] / tot["w_txt"][1],
         "mots": tot["w"][1], "blocs": lignes}
    _cache.update(eval=r, eval_m=os.path.getmtime(f))
    return r


def illustrations_recentes(n=12):
    fichiers = sorted(glob.glob(chemin("illustrations_arkindex", "*", "*.jpg")), key=os.path.getmtime, reverse=True)
    return [os.path.relpath(f, chemin("illustrations_arkindex")) for f in fichiers if "bandeau" not in f][:n]


def similarite():
    """Avancement de similarite.py (journal similarite_complet.log) puis bilan de similarite_out/resultats.json."""
    out = {"lignes": [], "bilan": None, "evaluation": None}
    f = chemin("journaux", "similarite_complet.log")
    if os.path.exists(f):
        out["lignes"] = [l.rstrip() for l in open(f, encoding="utf-8", errors="replace") if l.strip()][-4:]
    r = chemin("similarite_out", "resultats.json")
    if os.path.exists(r) and (not os.path.exists(f) or os.path.getmtime(r) >= os.path.getmtime(f) - 5):
        if _cache.get("sim_m") != os.path.getmtime(r):
            j = json.load(open(r))
            ev = j["evaluation"]
            _cache.update(sim={"bilan": j["bilan"], "duree": j["duree_minutes"],
                               "evaluation": {k: ev[k] for k in ev if k not in ("detail", "note")}},
                          sim_m=os.path.getmtime(r))
        out.update(_cache["sim"])
    return out


def etat():
    return {
        "similarite": similarite(),
        "heure": datetime.now().strftime("%H:%M:%S"),
        "images": {"faits": compter("petit_parisien_1940/*/page_*.jpg"), "total": TOTAL_PAGES},
        "alto": {"faits": compter("alto_1940/*/page_*.xml"), "total": TOTAL_PAGES},
        "arkindex": journal_envoi(),
        "illustrations": {"total": compter("illustrations_arkindex/*/*.jpg"),
                          "numeros": compter("illustrations_arkindex/*/index.json"),
                          "recentes": illustrations_recentes()},
        "lighton": lighton(),
        "ocr": eval_ocr(),
    }


PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Suivi · Petit Parisien 1940</title>
<style>
:root{--ok:#1f8a4c;--run:#c77700;--wait:#6b6b6b;--err:#c0392b;--fond:#f6f4ef;--carte:#fff;--txt:#1d1d1b;--gris:#8a877f}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 -apple-system,system-ui,sans-serif;background:var(--fond);color:var(--txt)}
header{padding:18px 28px;display:flex;justify-content:space-between;align-items:baseline;border-bottom:1px solid #e3dfd6;background:#fff}
h1{font-size:19px;margin:0;font-family:Georgia,serif}#maj{color:var(--gris);font-size:13px}
main{padding:22px 28px;display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:18px;max-width:1400px}
.carte{background:var(--carte);border:1px solid #e3dfd6;border-radius:10px;padding:16px 18px}
.carte.large{grid-column:1/-1}h2{font-size:14px;text-transform:uppercase;letter-spacing:.06em;color:var(--gris);margin:0 0 12px}
.ligne{margin:10px 0}.etiq{display:flex;justify-content:space-between;font-weight:600}.etiq span:last-child{font-variant-numeric:tabular-nums}
.barre{height:10px;background:#ece8df;border-radius:6px;overflow:hidden;margin-top:5px}.barre i{display:block;height:100%;background:var(--run);transition:width .6s}
.barre i.ok{background:var(--ok)}.note{color:var(--gris);font-size:13px;margin-top:3px}
.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;color:#fff}
.b-ok{background:var(--ok)}.b-run{background:var(--run)}.b-wait{background:var(--wait)}.b-err{background:var(--err)}
.grand{font-size:30px;font-weight:700;font-variant-numeric:tabular-nums}.grand small{font-size:14px;color:var(--gris);font-weight:400}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:5px 6px;border-bottom:1px solid #f0ece4;text-align:left;vertical-align:top}
th{color:var(--gris);font-weight:600}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.vignettes{display:grid;grid-template-columns:repeat(6,1fr);gap:8px}.vignettes figure{margin:0}
.vignettes img{width:100%;height:110px;object-fit:cover;border-radius:6px;border:1px solid #e3dfd6;background:#eee}
.vignettes figcaption{font-size:11px;color:var(--gris);overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
a{color:#2457a6}.err{color:var(--err)}
</style></head><body>
<header><h1>Le Petit Parisien · oct.–déc. 1940 — suivi</h1><div id="maj">chargement…</div></header>
<main id="m"></main>
<script>
const pct=(a,b)=>b?Math.round(100*a/b):0, f1=x=>(100*x).toFixed(1).replace('.',',')+' %';
function barre(nom,a,b,note){const p=pct(a,b);return `<div class="ligne"><div class="etiq"><span>${nom}</span><span>${a} / ${b}</span></div>
<div class="barre"><i class="${p>=100?'ok':''}" style="width:${p}%"></i></div>${note?`<div class="note">${note}</div>`:''}</div>`}
function badge(e){const m={completed:['terminé','ok'],termine:['terminé','ok'],running:['en cours','run'],en_cours:['en cours','run'],
pending:['en attente du GPU','wait'],unscheduled:['pas lancé','wait'],failed:['échec','err'],error:['erreur','err']}[e]||[e,'wait'];
return `<span class="badge b-${m[1]}">${m[0]}</span>`}
async function maj(){
 const d=await (await fetch('/etat.json')).json(); const a=d.arkindex||{}; let h='';
 h+=`<section class="carte"><h2>1 · Téléchargement Gallica</h2>${barre('Pages pleine résolution',d.images.faits,d.images.total)}
 ${barre('Texte OCR (ALTO)',d.alto.faits,d.alto.total)}</section>`;
 const note=a.etat==='termine'?'Terminé.':a.en_cours?`En cours : ${a.en_cours} · ~${a.moyenne_s||'?'} s par numéro · fin dans ~${a.reste_min} min`:'';
 h+=`<section class="carte"><h2>2 · Envoi dans Arkindex ${badge(a.etat)}</h2>${barre('Numéros envoyés',a.faits||0,a.total||83,note)}
 ${(a.erreurs||[]).length?`<div class="err">⚠ ${a.erreurs.length} erreur(s) : ${a.erreurs.map(e=>e.date).join(', ')}</div>`:'<div class="note">Aucune erreur.</div>'}
 <table><tr><th>Dernier envoyé</th><th class="num">Illustrations</th></tr>${(a.derniers||[]).map(x=>`<tr><td>${x.lien?`<a href="${x.lien}" target="_blank">${x.date}</a>`:x.date}${x.deja?' (déjà là)':''}</td><td class="num">${x.illustrations}</td></tr>`).join('')}</table></section>`;
 h+=`<section class="carte"><h2>3 · Illustrations extraites</h2><div class="grand">${d.illustrations.total} <small>images · ${d.illustrations.numeros} numéros</small></div>
 <div class="note">Dossier <code>illustrations_arkindex/&lt;date&gt;/</code>, avec <code>index.json</code> (légende, titre, lien Arkindex).</div></section>`;
 if(!d.lighton.length) h+=`<section class="carte"><h2>4 · OCR Arkindex (LightOn) <span class="badge b-wait">abandonné</span></h2>
 <div class="note">On garde l'OCR Gallica (ALTO) : il donne déjà le texte et sa position (bloc, ligne, mot) dans la page.</div></section>`;
 else h+=`<section class="carte"><h2>4 · OCR Arkindex (LightOn)</h2><table>${d.lighton.map(p=>`<tr><td>${p.lien?`<a href="${p.lien}" target="_blank">${p.nom}</a>`:p.nom}</td><td>${badge(p.etat)}</td>
 <td class="note">${p.debut?'démarré '+p.debut+' UTC':p.cree?'créé '+p.cree+' UTC':(p.detail||'')}${p.fin?' · fini '+p.fin:''}</td></tr>`).join('')}</table></section>`;
 const s=d.similarite||{};
 if(s.bilan){const b=s.bilan,e=s.evaluation;h+=`<section class="carte large"><h2>5 · Similarité journal ↔ originaux <span class="badge b-ok">terminé</span></h2>
 <div style="display:flex;gap:40px;flex-wrap:wrap"><div><div class="grand">${b.originaux_retrouves} <small>/ ${b.originaux} originaux retrouvés</small></div></div>
 <div><div class="grand">${b.illustrations_avec_original} <small>/ ${b.illustrations} illustrations reliées</small></div></div>
 <div><div class="grand">${b.paires_validees} <small>paires (${b.dont_variantes} variantes, ${b.illustrations_montages} montages)</small></div></div>
 <div><div class="grand">${e.retrouves_le_bon_jour} <small>/ ${e.originaux_dates_dans_la_periode} originaux datés retrouvés le bon jour</small></div></div></div>
 <div class="note">Calculé en ${s.duree} min, résultat dans <code>similarite_out/resultats.json</code>.</div>
 <p style="margin:12px 0 0;font-size:16px"><a href="/similarite">Ouvrir la table lumineuse pour voir chaque paire</a></p></section>`}
 else if((s.lignes||[]).length) h+=`<section class="carte large"><h2>5 · Similarité journal ↔ originaux <span class="badge b-run">en cours</span></h2>
 <pre style="margin:0;font-size:12px;white-space:pre-wrap">${s.lignes.join('\\n')}</pre>
 <p style="margin:10px 0 0"><a href="/similarite">Voir les paires du test dans la table lumineuse</a></p></section>`;
 if(d.ocr){const o=d.ocr;h+=`<section class="carte large"><h2>6 · Qualité de l'OCR Gallica (${o.blocs.length} blocs tirés au hasard, ${o.mots} mots relus à la main)</h2>
 <div style="display:flex;gap:40px;flex-wrap:wrap"><div><div class="grand">${f1(o.cer_txt)}</div><div class="note">caractères faux, texte courant</div></div>
 <div><div class="grand">${f1(o.wer_txt)}</div><div class="note">mots faux, texte courant</div></div>
 <div><div class="grand">${f1(o.cer)}</div><div class="note">caractères faux, petites annonces comprises</div></div></div>
 <table style="margin-top:12px"><tr><th>Page</th><th class="num">Confiance Gallica</th><th class="num">Car. faux</th><th class="num">Mots faux</th><th>Relu à la main</th><th>OCR Gallica</th></tr>
 ${o.blocs.map(b=>`<tr><td>${b.page.replace('.xml','')}</td><td class="num">${b.confiance.toFixed(2)}</td><td class="num">${f1(b.cer)}</td><td class="num">${f1(b.wer)}</td><td>${b.ref}…</td><td>${b.gallica}…</td></tr>`).join('')}</table></section>`}
 h+=`<section class="carte large"><h2>Dernières illustrations récupérées</h2><div class="vignettes">${d.illustrations.recentes.map(f=>`<figure><img src="/img/${encodeURI(f)}" loading="lazy"><figcaption>${f}</figcaption></figure>`).join('')}</div></section>`;
 document.getElementById('m').innerHTML=h; document.getElementById('maj').textContent='mis à jour à '+d.heure+' · rafraîchi toutes les 5 s';
}
maj(); setInterval(maj,5000);
</script></body></html>"""


class Gestion(BaseHTTPRequestHandler):
    def envoyer(self, code, type_, corps, cache=False):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def envoyer_json(self, code, donnees):
        self.envoyer(code, "application/json", json.dumps(donnees, ensure_ascii=False).encode())

    def do_GET(self):
        url = urlparse(self.path).path
        if url == "/":
            return self.envoyer(200, "text/html; charset=utf-8", PAGE.encode())
        if url == "/etat.json":
            return self.envoyer(200, "application/json", json.dumps(etat(), ensure_ascii=False).encode())
        if url == "/similarite":
            return self.envoyer(200, "text/html; charset=utf-8", visionneuse.PAGE.encode())
        if url == "/contexte":
            return self.envoyer(200, "text/html; charset=utf-8", visionneuse_contexte.PAGE.encode())
        if url == "/contexte.json":
            return self.envoyer(200, "application/json",
                                json.dumps(visionneuse_contexte.donnees(), ensure_ascii=False).encode())
        if url == "/fiches":
            return self.envoyer(200, "text/html; charset=utf-8", visionneuse_fiches.PAGE.encode())
        if url == "/fiches.json":
            return self.envoyer(200, "application/json",
                                json.dumps(visionneuse_fiches.donnees(), ensure_ascii=False).encode())
        if url == "/valider":
            import validation
            return self.envoyer(200, "text/html; charset=utf-8", validation.PAGE.encode())
        if url == "/valider.json":
            import validation
            return self.envoyer_json(200, validation.donnees())
        if url.startswith("/restaure/") and url.endswith(".jpg"):
            import validation
            taille = parse_qs(urlparse(self.path).query).get("taille", ["normal"])[0]
            data = validation.restauree(unquote(url[len("/restaure/"):-4]), taille)
            if data:
                return self.envoyer(200, "image/jpeg", data, cache=True)
        if url.startswith("/zone/") and url.endswith(".jpg"):
            data = visionneuse_fiches.zone(unquote(url[len("/zone/"):-4]))
            if data:
                return self.envoyer(200, "image/jpeg", data)
        if url.startswith("/page/") and url.endswith(".jpg"):
            morceaux = url[len("/page/"):-4].split("/")
            data = visionneuse_contexte.page_vignette(*morceaux) if len(morceaux) == 2 else None
            if data:
                return self.envoyer(200, "image/jpeg", data)
        if url == "/similarite.json":
            return self.envoyer(200, "application/json", json.dumps(visionneuse.donnees(), ensure_ascii=False).encode())
        if url.startswith("/original/") and url.endswith(".jpg"):
            grand = "grand=1" in (urlparse(self.path).query or "")
            data = visionneuse.vignette(unquote(url[len("/original/"):-4]), 2200 if grand else 1000)
            if data:
                return self.envoyer(200, "image/jpeg", data)
        if url.startswith("/img/"):
            base = os.path.realpath(chemin("illustrations_arkindex"))
            f = os.path.realpath(os.path.join(base, unquote(url[5:])))
            if f.startswith(base + os.sep) and f.endswith(".jpg") and os.path.isfile(f):
                return self.envoyer(200, "image/jpeg", open(f, "rb").read())
        self.envoyer(404, "text/plain", b"introuvable")

    def do_POST(self):
        """Décisions de relecture (page /valider). Le serveur n'écoute que 127.0.0.1 ; on refuse en plus les requêtes
        venues d'une autre page (Origin) et tout ce qui n'est pas du JSON, qu'un formulaire d'un autre site ne peut pas envoyer."""
        url = urlparse(self.path).path
        origine = self.headers.get("Origin")
        if origine and origine not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.envoyer_json(403, {"erreur": "origine refusée"})
        if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
            return self.envoyer_json(415, {"erreur": "JSON attendu"})
        taille = int(self.headers.get("Content-Length") or 0)
        if taille > 100_000:
            return self.envoyer_json(413, {"erreur": "requête trop grosse"})
        try:
            corps = json.loads(self.rfile.read(taille) or b"{}")
        except ValueError:
            return self.envoyer_json(400, {"erreur": "JSON illisible"})
        import validation
        try:
            if url == "/valider/decision":
                return self.envoyer_json(200, {"decision": validation.decider(corps)})
            if url == "/valider/tableur":
                return self.envoyer_json(200, validation.tableur())
        except ValueError as e:
            return self.envoyer_json(400, {"erreur": str(e)})
        except PermissionError:
            return self.envoyer_json(409, {"erreur": "Le tableur est ouvert ailleurs : ferme-le, puis recommence."})
        self.envoyer_json(404, {"erreur": "introuvable"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    os.chdir(RACINE)
    print(f"Suivi : http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Gestion).serve_forever()
