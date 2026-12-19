"""
Relecture des descriptions par les archivistes, servie par suivi.py.

  /valider                 la page : un négatif à la fois, la proposition de Pictoria, et trois décisions
                           (valider, corriger, rejeter)
  /valider.json            les 401 négatifs décrits, leurs propositions et les décisions déjà prises
  /restaure/<orig>.jpg     le négatif restauré (cadre retiré, contraste) ; ?taille=grand|petit
  POST /valider/decision   {original, statut: valide|corrige|rejete|annuler, corrections, commentaire, par}
  POST /valider/tableur    réécrit le tableur des Archives avec les décisions (excel_descriptions.py)

Les décisions sont dans contexte_v2/validations.json (une par négatif, la dernière) et chaque action est
ajoutée à contexte_v2/validations_journal.jsonl, qui garde tout l'historique.
"""
import datetime as dt
import json
import os
import random
import re
import tempfile
import threading

import excel_descriptions as X

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
JOURNAL = os.path.join(RACINE, "contexte_v2", "validations_journal.jsonl")
RESTAUREES = os.path.join(RACINE, "contexte_v2", "restaurees")
TAILLES = {"grand": 2600, "normal": 1600, "petit": 700}
CHAMPS = ("description", "evenement", "lieu", "date", "personnes", "ce_qu_on_voit", "texte_lisible", "publications",
          "lien", "citations", "contexte", "source", "doutes")
LONGUEUR_MAX = {"par": 80, "commentaire": 2000, "champ": 5000}
TAILLE_ECHANTILLON = 20

_verrou = threading.Lock()
_cache = {}


def _sources():
    return [os.path.join(RACINE, "contexte_v2", "fiches.json"),
            os.path.join(RACINE, "contexte_v2", "descriptions_visuelles.json"),
            os.path.join(RACINE, "similarite_out", "resultats.json"),
            X.source_inventaire()]


def base():
    """Les négatifs à relire avec la proposition de Pictoria (sans les décisions) ; recalculé si une source change."""
    cle = tuple(os.path.getmtime(p) for p in _sources())
    if _cache.get("cle") == cle:
        return _cache["base"]
    E = X.entrees()
    ark_de = X.arks()
    cas = []
    for ligne in X.lignes_inventaire():
        v, fond, niveau, extra = X.proposition(ligne["fichier"], E)
        if niveau in ("absente", "aucune"):
            continue
        orig = ligne["original"]
        raisons = [a for x in E["fiches"].get(orig, []) for a in x.get("alertes") or []]
        raisons += (E["visuel"].get(orig) or {}).get("alertes") or []
        c = {"original": orig, "numero": int(orig[10:16]), "cote": ligne["cote"], "piece": ligne["piece"],
             "inventaire": {k: ligne[k] for k in ("intitule", "date_parution", "titre", "legende")},
             "niveau": niveau, "proposition": {k: v.get(k) or "" for k in CHAMPS}, "fonds": fond,
             "signale": bool(raisons), "raisons": raisons, "publications": []}
        for x in sorted(E["fiches"].get(orig, []), key=lambda x: (x["date_publication"], x["page"])):
            ark = ark_de.get(x["date_publication"])
            c["publications"].append({
                "zone": f"{orig}__{x['illustration'].replace('/', '_')}", "date": X.date_fr(x["date_publication"]),
                "page": x["page"], "lien": f"https://gallica.bnf.fr/ark:/12148/{ark}/f{x['page']}.item" if ark else None})
        if extra.get("voisin"):
            o = extra["voisin"]
            c["voisin"] = {"original": o, "numero": int(o[10:16]),
                           "zones": [f"{o}__{x['illustration'].replace('/', '_')}" for x in E["fiches"][o]],
                           "date": X.date_fr(E["fiches"][o][0]["date_publication"])}
        cas.append(c)
    cas.sort(key=lambda c: c["numero"])
    journal = sorted(c["original"] for c in cas if c["niveau"] == "journal" and not c["signale"])
    echantillon = set(random.Random(1940).sample(journal, min(TAILLE_ECHANTILLON, len(journal))))
    for c in cas:
        c["echantillon"] = c["original"] in echantillon
    _cache.update(cle=cle, base={"cas": cas})
    return _cache["base"]


def donnees():
    return {**base(), "decisions": X.lire_validations()}


def _ecrire(decisions):
    os.makedirs(os.path.dirname(X.VALIDATIONS), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(X.VALIDATIONS), suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(decisions, f, ensure_ascii=False, indent=1)
    os.replace(tmp, X.VALIDATIONS)


def decider(corps):
    """Enregistre une décision. Renvoie la décision gardée (None après « annuler ») ; ValueError si refusée."""
    if not isinstance(corps, dict):
        raise ValueError("Requête mal formée.")
    cas = {c["original"]: c for c in base()["cas"]}
    orig = corps.get("original")
    if orig not in cas:
        raise ValueError("Négatif inconnu.")
    statut = corps.get("statut")
    if statut not in ("valide", "corrige", "rejete", "annuler"):
        raise ValueError("Décision inconnue.")
    par = str(corps.get("par") or "").strip()
    if not par:
        raise ValueError("Indique ton nom en haut de la page avant de décider.")
    if len(par) > LONGUEUR_MAX["par"]:
        raise ValueError("Nom trop long (80 caractères au plus).")
    commentaire = str(corps.get("commentaire") or "").strip()[:LONGUEUR_MAX["commentaire"]]
    quand = dt.datetime.now().isoformat(timespec="seconds")
    with _verrou:
        decisions = X.lire_validations()
        if statut == "annuler":
            decisions.pop(orig, None)
            garde = None
        else:
            corrections = {}
            if statut == "corrige":
                recues = corps.get("corrections") or {}
                if not isinstance(recues, dict):
                    raise ValueError("Corrections mal formées.")
                prop = cas[orig]["proposition"]
                for k in X.CORRIGEABLES:
                    if k in recues:
                        val = str(recues[k] or "").strip()[:LONGUEUR_MAX["champ"]]
                        if val != (prop.get(k) or "").strip():
                            corrections[k] = val
                if not corrections:
                    statut = "valide"
            if statut == "rejete" and len(commentaire) < 3:
                raise ValueError("Écris en quelques mots pourquoi tu rejettes cette description.")
            garde = {"statut": statut, "corrections": corrections, "commentaire": commentaire, "par": par, "quand": quand}
            decisions[orig] = garde
        _ecrire(decisions)
        with open(JOURNAL, "a") as f:
            f.write(json.dumps({"original": orig, "action": statut, "par": par, "quand": quand,
                                "decision": garde}, ensure_ascii=False) + "\n")
    return garde


def tableur():
    with _verrou:
        bilan = X.main()
    return {"fichier": os.path.relpath(X.SORTIE, RACINE), "bilan": bilan}


def restauree(orig, taille="normal"):
    """Le négatif restauré, en JPEG, mis en cache sur disque (le calcul prend 1 à 2 s par image)."""
    if not re.fullmatch(r"FRAN_\d{4}_\d{6}_L", orig or "") or taille not in TAILLES:
        return None
    src = os.path.join(RACINE, "LOT_1", orig + ".jpg")
    if not os.path.isfile(src):
        return None
    cache = os.path.join(RESTAUREES, f"{orig}_{TAILLES[taille]}.jpg")
    if not os.path.exists(cache):
        from PIL import Image
        import planche_pdf
        os.makedirs(RESTAUREES, exist_ok=True)
        with Image.open(src) as scan:
            im = planche_pdf.restaurer(scan)
        im.thumbnail((TAILLES[taille], TAILLES[taille]), Image.LANCZOS)
        fd, tmp = tempfile.mkstemp(dir=RESTAUREES, suffix=".jpg")
        os.close(fd)
        im.convert("L").save(tmp, "JPEG", quality=88)
        os.replace(tmp, cache)
    return open(cache, "rb").read()


def zone(nom):
    """Image de la zone du journal autour d'une photo : <original>__<date>_<illustration>."""
    if not re.fullmatch(r"FRAN_\d{4}_\d{6}_L(__1940-\d\d-\d\d_p\d+_IL\d+)?", nom):
        return None
    f = os.path.join(RACINE, "contexte_v2", "zones", f"{nom}.jpg")
    return open(f, "rb").read() if os.path.isfile(f) else None


PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Relecture des descriptions, Petit Parisien 1940</title>
<style>
:root{--papier:#F3F4F2;--blanc:#FFFFFF;--encre:#1C2433;--gris:#5F6670;--filet:#D6D9D6;--rouge:#A3271F;--vert:#2F6B3A;--mauve:#6E3F78;
  --journal:#FFF4D6;--seance:#E3ECF7;--visuel:#E6F2E6;--corrige:#F1E4F3;
  --texte:"Charter","Iowan Old Style",Georgia,serif;--ui:"Seravek","Gill Sans",system-ui,sans-serif}
*{box-sizing:border-box}html{background:var(--papier)}
body{margin:0;color:var(--encre);font:16px/1.5 var(--ui)}
:focus-visible{outline:2px solid var(--encre);outline-offset:2px}
button{font:inherit;color:inherit;cursor:pointer}
a{color:inherit;text-underline-offset:3px}
header{display:grid;grid-template-columns:1fr auto auto;gap:16px 48px;align-items:end;padding:20px 32px 16px;border-bottom:1px solid var(--filet)}
h1{font:400 30px/1.1 var(--texte);margin:0}
.titre p{margin:4px 0 0;color:var(--gris);font-size:15px}
.moi{display:grid;grid-template-columns:auto 210px;gap:4px 10px;align-items:center}
.moi label{font-size:14px;color:var(--gris)}
.moi input{font:16px var(--ui);color:var(--encre);background:var(--blanc);border:1px solid var(--filet);padding:5px 8px}
.avance{grid-column:1/-1;margin:4px 0 0;font-size:14px;color:var(--gris)}
.avance b{font:600 17px var(--texte);color:var(--encre);font-variant-numeric:tabular-nums}
.jauge{grid-column:1/-1;height:3px;background:var(--filet)}.jauge i{display:block;height:100%;width:0;background:var(--encre)}
.export{text-align:right}
.export p{margin:6px 0 0;font-size:13px;color:var(--gris);max-width:40ch;min-height:1.2em;margin-left:auto}
.manque{border-color:var(--rouge)!important}
.corps{display:grid;grid-template-columns:300px minmax(0,1fr);height:calc(100vh - var(--haut,110px))}
.registre{display:flex;flex-direction:column;min-height:0;border-right:1px solid var(--filet)}
#groupes{list-style:none;margin:0;padding:12px 0 10px}
#groupes button{display:flex;justify-content:space-between;width:100%;background:none;border:0;padding:4px 20px;font-size:15px;text-align:left}
#groupes button:hover{background:rgba(28,36,51,.04)}
#groupes button[aria-pressed=true]{background:var(--blanc);font-weight:600}
#groupes .compte{font:14px var(--texte);color:var(--gris);font-variant-numeric:tabular-nums;font-weight:400}
#statuts{display:flex;gap:20px;padding:6px 20px;border-top:1px solid var(--filet);border-bottom:1px solid var(--filet)}
#statuts button{background:none;border:0;padding:3px 0;font-size:14px;color:var(--gris)}
#statuts button[aria-pressed=true]{color:var(--encre);text-decoration:underline 2px;text-underline-offset:6px}
#liste{flex:1;overflow:auto;margin:0;padding:4px 0 16px;list-style:none}
#liste button{display:grid;grid-template-columns:38px minmax(0,1fr) auto;gap:10px;align-items:baseline;width:100%;background:none;border:0;
  text-align:left;padding:5px 20px;font-size:14px}
#liste button:hover{background:rgba(28,36,51,.04)}
#liste button[aria-current=true]{background:var(--blanc)}
#liste button[aria-current=true] .no{font-weight:700}
#liste .no{font:15px var(--texte);font-variant-numeric:tabular-nums}
#liste .txt{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--gris)}
.etat{font-size:12px}
.etat.valide{color:var(--vert)}.etat.corrige{color:var(--mauve)}.etat.rejete,.etat.signale{color:var(--rouge)}
.vide{padding:16px 20px;color:var(--gris);font-size:15px}
main{overflow:auto;padding:24px 36px 0}
.tete{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:6px 24px}
.tete h2{font:400 40px/1 var(--texte);margin:0}
.tete .cote{margin:6px 0 0;color:var(--gris);font-size:14px}
.provenance{font-size:14px;padding:2px 8px;display:inline-block;margin-top:8px}
.decision{font-size:15px;margin:0}
.decision.valide{color:var(--vert)}.decision.corrige{color:var(--mauve)}.decision.rejete{color:var(--rouge)}
.signal{color:var(--rouge);margin:14px 0 0;font-size:15px;max-width:80ch}
.duo{display:grid;grid-template-columns:minmax(0,11fr) minmax(0,10fr);gap:32px;margin-top:20px;padding-bottom:130px}
.images{display:flex;flex-direction:column;gap:18px;align-self:start}
figure{margin:0}
.passe{background:var(--blanc);border:1px solid var(--filet);padding:12px}
.passe img{display:block;width:100%;max-height:62vh;object-fit:contain}
figcaption{font-size:13px;color:var(--gris);margin-top:8px}
.voisin{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.intro-voisin{margin:0;font-size:14px;color:var(--gris)}
.inv{margin:0 0 16px;font-size:14px;color:var(--gris)}
.inv q{font-family:var(--texte);color:var(--encre)}
form{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px 18px}
.champ{display:flex;flex-direction:column;gap:3px}
.champ.large{grid-column:1/-1}
.champ label,.lecture h3{font-size:13px;color:var(--gris);font-weight:400;margin:0}
.champ label em{font-style:normal;color:var(--mauve);margin-left:6px}
textarea{font:16px/1.5 var(--texte);color:var(--encre);background:var(--blanc);border:1px solid var(--filet);padding:7px 9px;
  resize:vertical;width:100%;overflow:hidden}
textarea::placeholder{color:#8B9198;font-style:italic}
textarea.modifie{background:var(--corrige)!important;border-color:var(--mauve)}
.couleurs{grid-column:1/-1;margin:2px 0 0;font-size:13px;color:var(--gris)}
.lecture{display:flex;flex-direction:column;gap:16px;border-top:1px solid var(--filet);padding-top:16px;margin-top:20px}
.lecture section div{font:15px/1.55 var(--texte);white-space:pre-line}
.lecture .doutes h3{color:var(--rouge)}
.actions{position:sticky;bottom:0;background:var(--papier);border-top:1px solid var(--filet);padding:12px 0 12px;
  display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center}
.actions input{flex:1 1 280px;font:15px var(--ui);color:var(--encre);background:var(--blanc);border:1px solid var(--filet);padding:7px 9px}
.bouton{border:1px solid var(--encre);border-radius:2px;background:var(--blanc);padding:7px 18px;font-size:15px}
.bouton.principal{background:var(--encre);color:var(--blanc)}
.bouton.rejet{border-color:var(--rouge);color:var(--rouge)}
.lien{background:none;border:0;padding:7px 2px;font-size:14px;color:var(--gris);text-decoration:underline;text-underline-offset:3px}
[hidden]{display:none!important}
#msg{width:100%;margin:0;font-size:14px;color:var(--rouge);min-height:1.2em}
.aide{width:100%;margin:0;font-size:13px;color:var(--gris)}
@media (max-width:1000px){header{grid-template-columns:1fr}.export{text-align:left}.export p{margin-left:0}
  .corps{grid-template-columns:1fr;height:auto}.registre{border-right:0;border-bottom:1px solid var(--filet)}#liste{max-height:34vh}
  main{padding:20px 18px 0}.duo,form{grid-template-columns:1fr}}
@media (prefers-reduced-motion:no-preference){.jauge i{transition:width .3s}}
</style></head><body>
<header id="haut">
  <div class="titre"><h1>Relecture des descriptions</h1><p>Négatifs du Petit Parisien, fonds 11AR, lot 1</p></div>
  <div class="moi"><label for="nom">Relu par</label><input id="nom" autocomplete="name" placeholder="Ton nom">
    <p class="avance"><b id="nb-relus">0</b> relues sur <span id="nb-total">…</span></p><div class="jauge"><i id="jauge"></i></div></div>
  <div class="export"><button type="button" class="bouton" id="btn-tableur">Mettre à jour le tableur</button><p id="msg-tableur" role="status"></p></div>
</header>
<div class="corps">
  <nav class="registre" aria-label="Négatifs à relire">
    <ul id="groupes"></ul>
    <div id="statuts"></div>
    <ol id="liste"></ol>
  </nav>
  <main id="detail" tabindex="-1"><p class="vide">Chargement…</p></main>
</div>
<script>
const esc=s=>(s==null?'':String(s)).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const PROVENANCE={journal:'Publiée : vérifiée dans le journal',seance:'Même séance qu’un négatif publié, à valider',visuel:'Jamais publiée : décrite par ce qui se voit'};
const TEINTE={journal:'var(--journal)',seance:'var(--seance)',visuel:'var(--visuel)'};
const STATUTS={valide:'Validé',corrige:'Corrigé',rejete:'Rejeté'};
const ETATS={valide:'validé',corrige:'corrigé',rejete:'rejeté'};
const CHAMPS=[['description','Description',4,true],['evenement','Événement',2],['personnes','Personnes identifiées',2],['lieu','Lieu de la prise de vue',1],['date','Date de la prise de vue',1]];
const LECTURE=[['doutes','À vérifier'],['ce_qu_on_voit','Ce qu’on voit sur le négatif'],['texte_lisible','Texte lisible sur le négatif'],['citations','Citations du journal (preuves)'],['contexte','Contexte de l’article (non attribué à la photo)'],['publications','Publication dans Le Petit Parisien'],['source','Source et fiabilité']];
const GROUPES=[['signale','Signalées par le contrôle'],['seance','Même séance'],['echantillon','Échantillon du journal'],['journal','Publiées'],['visuel','Jamais publiées'],['tout','Tous les négatifs']];
const FILTRES=[['a_relire','À relire'],['relues','Relues'],['tout','Toutes']];
let D,DEC={},groupe=null,filtre='a_relire',liste=[],courant=null,rejetArme=false;
const $=id=>document.getElementById(id);
const dansGroupe=(c,g)=>g==='tout'||(g==='signale'&&c.signale)||(g==='echantillon'&&c.echantillon)||c.niveau===g;
const relu=c=>!!DEC[c.original];
const dateFr=iso=>{if(!iso)return'';const d=new Date(iso);return d.toLocaleDateString('fr-FR',{day:'numeric',month:'long',year:'numeric'})};

function filtrer(){liste=D.cas.filter(c=>dansGroupe(c,groupe)&&(filtre==='tout'||(filtre==='a_relire')!==relu(c)))}
function puces(){
  $('groupes').innerHTML=GROUPES.map(([g,l])=>{const t=D.cas.filter(c=>dansGroupe(c,g));const r=t.filter(relu).length;
    return `<li><button type="button" data-g="${g}" aria-pressed="${g===groupe}"><span>${l}</span><span class="compte">${r} / ${t.length}</span></button></li>`}).join('');
  $('statuts').innerHTML=FILTRES.map(([f,l])=>`<button type="button" data-f="${f}" aria-pressed="${f===filtre}">${l}</button>`).join('');
  document.querySelectorAll('[data-g]').forEach(b=>b.onclick=()=>{groupe=b.dataset.g;rafraichir(true)});
  document.querySelectorAll('[data-f]').forEach(b=>b.onclick=()=>{filtre=b.dataset.f;rafraichir(true)});
  const n=Object.keys(DEC).length;$('nb-relus').textContent=n;$('nb-total').textContent=D.cas.length;
  $('jauge').style.width=(100*n/D.cas.length)+'%';
}
function ligneListe(c){
  const d=DEC[c.original];
  let txt=(d&&d.corrections&&d.corrections.description)||c.proposition.description;
  if(c.niveau==='seance'&&txt.includes('Sur ce négatif : '))txt=txt.split('Sur ce négatif : ')[1];   // la partie propre à ce négatif
  const etat=d?`<span class="etat ${d.statut}">${ETATS[d.statut]}</span>`:(c.signale?'<span class="etat signale">à vérifier</span>':'<span></span>');
  return `<li><button type="button" data-o="${c.original}" aria-current="${courant&&courant.original===c.original}">
    <span class="no">${c.numero}</span><span class="txt">${esc(d&&d.statut==='rejete'?'Rejetée : '+d.commentaire:txt)}</span>${etat}</button></li>`;
}
function rafraichir(choisirPremier){
  filtrer();puces();
  $('liste').innerHTML=liste.length?liste.map(ligneListe).join(''):`<li class="vide">${filtre==='a_relire'?'Tout est relu dans ce groupe.':'Rien ici pour l’instant.'}</li>`;
  document.querySelectorAll('#liste button').forEach(b=>b.onclick=()=>aller(D.cas.find(c=>c.original===b.dataset.o)));
  if(choisirPremier){if(liste.length)aller(liste[0]);else{courant=null;$('detail').innerHTML='<p class="vide">Tout est relu dans ce groupe. Choisis-en un autre à gauche.</p>';}}
}
function valeurCourante(c,k){const d=DEC[c.original];return d&&d.corrections&&k in d.corrections?d.corrections[k]:(c.proposition[k]||'')}
function image(o,t){return `/restaure/${o}.jpg${t?'?taille='+t:''}`}
function aller(c){
  if(!c)return;courant=c;rejetArme=false;history.replaceState(null,'','#'+c.numero);
  document.querySelectorAll('#liste button').forEach(b=>b.setAttribute('aria-current',b.dataset.o===c.original));
  const sel=document.querySelector(`#liste button[data-o="${c.original}"]`);if(sel)sel.scrollIntoView({block:'nearest'});
  const d=DEC[c.original],p=c.proposition,inv=c.inventaire;
  const journal=c.publications.map(x=>`<figure class="passe"><img src="/zone/${esc(x.zone)}.jpg" alt="Le journal autour de la photo, ${esc(x.date)}, page ${x.page}">
      <figcaption>Le Petit Parisien du ${esc(x.date)}, page ${x.page}.${x.lien?` <a href="${esc(x.lien)}" target="_blank" rel="noopener">Voir sur Gallica</a>`:''}</figcaption></figure>`).join('');
  const voisin=c.voisin?`<p class="intro-voisin">Même séance ? Négatif voisin n° ${c.voisin.numero}, publié le ${esc(c.voisin.date)}.</p>
      <div class="voisin"><figure class="passe"><img src="${image(c.voisin.original,'petit')}" alt="Négatif voisin n° ${c.voisin.numero}"></figure>${c.voisin.zones.slice(0,1).map(z=>`<figure class="passe"><img src="/zone/${esc(z)}.jpg" alt="Le journal autour du négatif voisin"></figure>`).join('')}</div>`:'';
  const invTxt=[inv.intitule&&`intitulé <q>${esc(inv.intitule)}</q>`,inv.date_parution&&`date de parution ${esc(String(inv.date_parution).slice(0,10))}`,
    inv.titre&&`titre <q>${esc(inv.titre)}</q>`,inv.legende&&`légende <q>${esc(inv.legende)}</q>`].filter(Boolean).join(', ');
  const teinte=k=>p[k]&&c.fonds[k]&&TEINTE[c.fonds[k]]?` style="background:${TEINTE[c.fonds[k]]}"`:'';
  $('detail').innerHTML=`
  <div class="tete"><div><h2>N° ${c.numero}</h2><p class="cote">Cote ${esc(c.cote||'?')}${c.piece!=null?', pièce '+esc(c.piece):''}, fichier ${esc(c.original)}.jpg</p>
    <span class="provenance" style="background:${TEINTE[c.niveau]}">${PROVENANCE[c.niveau]}</span></div>
    ${d?`<p class="decision ${d.statut}">${STATUTS[d.statut]} par ${esc(d.par)} le ${dateFr(d.quand)}</p>`:''}</div>
  ${c.signale?c.raisons.map(r=>`<p class="signal">Signalé par le contrôle : ${esc(r)}.</p>`).join(''):''}
  <div class="duo"><div class="images"><figure class="passe"><a href="${image(c.original,'grand')}" target="_blank" rel="noopener"><img id="neg" src="${image(c.original)}" alt="Négatif n° ${c.numero}, restauré"></a>
    <figcaption>Négatif restauré. Cliquer pour l’agrandir.</figcaption></figure>${journal}${voisin}</div>
  <div>${invTxt?`<p class="inv">Inventaire des Archives : ${invTxt}.</p>`:''}
  <form id="f" onsubmit="return false">
    ${CHAMPS.map(([k,l,h,large])=>`<div class="champ${large?' large':''}"><label for="c-${k}">${l}<em hidden>modifié</em></label>
      <textarea id="c-${k}" data-k="${k}" rows="${h}" placeholder="Rien de proposé"${teinte(k)}>${esc(valeurCourante(c,k))}</textarea></div>`).join('')}
    <p class="couleurs">Les cases ont la couleur qu’elles auront dans le tableur : jaune pour le journal, bleu pour la séance, vert pour ce qui se voit, mauve pour une correction.</p>
  </form>
  <div class="lecture">${LECTURE.filter(([k])=>p[k]).map(([k,l])=>`<section class="${k}"><h3>${l}</h3><div>${esc(p[k])}</div></section>`).join('')}</div></div></div>
  <div class="actions">
    <input id="com" placeholder="Commentaire, obligatoire pour rejeter" value="${esc(d?d.commentaire:'')}" maxlength="2000" aria-label="Commentaire">
    <button type="button" class="bouton principal" id="b-ok">Valider</button>
    <button type="button" class="bouton rejet" id="b-rejet">Rejeter</button>
    <button type="button" class="lien" id="b-retablir" hidden>Rétablir la proposition</button>
    <button type="button" class="lien" id="b-annuler" ${d?'':'hidden'}>Annuler la décision</button>
    <p id="msg" role="status"></p>
    <p class="aide">Raccourcis : V pour valider, R pour rejeter, J et K pour passer d’un négatif à l’autre, N pour le prochain à relire, Ctrl+Entrée pour enregistrer une correction.</p>
  </div>`;
  document.querySelectorAll('#f textarea').forEach(t=>{t.oninput=()=>{ajuster(t);etatBoutons()};ajuster(t)});
  $('b-ok').onclick=()=>enregistrer(modifies().length?'corrige':'valide');
  $('b-rejet').onclick=rejeter;
  $('b-annuler').onclick=()=>enregistrer('annuler');
  $('b-retablir').onclick=()=>{document.querySelectorAll('#f textarea').forEach(t=>{t.value=c.proposition[t.dataset.k]||'';ajuster(t)});etatBoutons()};
  etatBoutons();$('detail').scrollTop=0;
  const i=liste.indexOf(c),s=liste[i+1];if(s){new Image().src=image(s.original)}
}
function ajuster(t){t.style.height='auto';t.style.height=(t.scrollHeight+2)+'px'}
function modifies(){return [...document.querySelectorAll('#f textarea')].filter(t=>t.value.trim()!==(courant.proposition[t.dataset.k]||'').trim())}
function etatBoutons(){
  const m=modifies();
  document.querySelectorAll('#f textarea').forEach(t=>{const on=m.includes(t);t.classList.toggle('modifie',on);t.closest('.champ').querySelector('em').hidden=!on});
  $('b-ok').textContent=m.length?'Enregistrer la correction':'Valider';
  $('b-retablir').hidden=!m.length;
}
function message(t){$('msg').textContent=t}
function rejeter(){
  const com=$('com');
  if(com.value.trim().length<3){com.classList.add('manque');com.focus();message('Écris en quelques mots pourquoi, puis appuie à nouveau sur Rejeter.');rejetArme=true;return}
  enregistrer('rejete');
}
async function enregistrer(statut){
  const nom=$('nom').value.trim();
  if(!nom){$('nom').classList.add('manque');$('nom').focus();message('Indique ton nom en haut de la page, puis recommence.');return}
  const corrections={};document.querySelectorAll('#f textarea').forEach(t=>corrections[t.dataset.k]=t.value);
  const c=courant;
  try{
    const r=await fetch('/valider/decision',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({original:c.original,statut,corrections,commentaire:$('com').value,par:nom})});
    const j=await r.json();
    if(!r.ok){message(j.erreur||'Erreur');return}
    if(j.decision)DEC[c.original]=j.decision;else delete DEC[c.original];
  }catch(e){message('Le serveur ne répond pas : relance suivi.py.');return}
  const avant=D.cas.indexOf(c);rafraichir(false);
  if(statut==='annuler'){aller(c);message('Décision annulée.');return}
  const suivant=liste.find(x=>D.cas.indexOf(x)>avant&&!relu(x))||liste.find(x=>!relu(x));
  if(suivant)aller(suivant);else{aller(c);message(`${STATUTS[DEC[c.original].statut]}. Plus rien à relire dans ce groupe.`)}
}
function voisinListe(pas){if(!courant)return;const i=liste.indexOf(courant);const n=liste[i<0?0:i+pas];if(n)aller(n)}
document.addEventListener('keydown',e=>{
  if(!courant)return;
  if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();enregistrer(modifies().length?'corrige':'valide');return}
  const dansChamp=/^(TEXTAREA|INPUT)$/.test(document.activeElement.tagName);
  if(e.key==='Escape'&&dansChamp){document.activeElement.blur();return}
  if(dansChamp&&!(document.activeElement.id==='com'&&e.key==='Enter'))return;
  if(document.activeElement.id==='com'&&e.key==='Enter'){e.preventDefault();rejetArme?rejeter():enregistrer(modifies().length?'corrige':'valide');return}
  if(e.ctrlKey||e.metaKey||e.altKey)return;
  const k=e.key.toLowerCase();
  if(k==='v'){e.preventDefault();enregistrer(modifies().length?'corrige':'valide')}
  else if(k==='r'){e.preventDefault();rejeter()}
  else if(k==='j'||e.key==='ArrowDown'){e.preventDefault();voisinListe(1)}
  else if(k==='k'||e.key==='ArrowUp'){e.preventDefault();voisinListe(-1)}
  else if(k==='n'){e.preventDefault();const s=liste.find(x=>D.cas.indexOf(x)>D.cas.indexOf(courant)&&!relu(x))||liste.find(x=>!relu(x));if(s)aller(s)}
});
$('nom').value=localStorage.getItem('pictoria-relecteur')||'';
$('nom').oninput=()=>{localStorage.setItem('pictoria-relecteur',$('nom').value.trim());$('nom').classList.remove('manque')};
$('btn-tableur').onclick=async()=>{
  const m=$('msg-tableur');m.textContent='Écriture du tableur…';
  try{const r=await fetch('/valider/tableur',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const j=await r.json();
    if(!r.ok){m.textContent=j.erreur||'Erreur';return}
    const b=j.bilan,n=k=>b['relecture : '+k]||0;
    const pl=(x,mot)=>`${x} ${mot}${x>1?'s':''}`;
    m.textContent=`Tableur mis à jour : ${pl(n('validé'),'validée')}, ${pl(n('corrigé'),'corrigée')}, ${pl(n('rejeté'),'rejetée')}, ${n('à relire')} à relire.`;
  }catch(e){m.textContent='Le serveur ne répond pas.'}
};
window.addEventListener('hashchange',()=>{   // lien direct vers un négatif : …/valider#345
  const no=parseInt(location.hash.slice(1)),c=D&&D.cas.find(x=>x.numero===no);
  if(!c||c===courant)return;
  if(!liste.includes(c)){groupe='tout';filtre='tout';rafraichir(false)}
  aller(c);
});
function hauteur(){document.documentElement.style.setProperty('--haut',$('haut').offsetHeight+'px')}
window.addEventListener('resize',hauteur);
fetch('/valider.json').then(r=>r.json()).then(d=>{
  D=d;DEC=d.decisions||{};
  groupe=(GROUPES.find(([g])=>D.cas.some(c=>dansGroupe(c,g)&&!relu(c)))||['tout'])[0];
  const no=parseInt(location.hash.slice(1));const cible=D.cas.find(c=>c.numero===no);
  if(cible){groupe='tout';filtre='tout'}
  rafraichir(!cible);if(cible)aller(cible);hauteur();
});
</script></body></html>"""
