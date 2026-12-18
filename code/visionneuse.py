"""
Table lumineuse : visionneuse des appariements de similarite.py, servie par suivi.py.

  /similarite                 la page
  /similarite.json            les paires et les originaux (depuis similarite_out/, sinon similarite_test/)
  /original/<id>.jpg          vignette d'un original (cadre compris, mise en cache dans <résultats>/vignettes/)
"""
import json
import os
from functools import lru_cache

from PIL import Image, ImageFile

import alto_arkindex as A

ImageFile.LOAD_TRUNCATED_IMAGES = True   # FRAN_0568_000289_L.jpg a une fin abîmée
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
SOURCES = ("similarite_out", "similarite_test")


def source():
    for s in SOURCES:
        if os.path.exists(os.path.join(RACINE, s, "resultats.json")):
            return s
    return None


@lru_cache(maxsize=4)
def _charger(src, mtime):
    j = json.load(open(os.path.join(RACINE, src, "resultats.json")))
    arks = A.numeros_connus()
    originaux = {o["id"]: o for o in j["originaux"]}
    tailles = {}
    for o in j["originaux"]:
        try:
            with Image.open(os.path.join(RACINE, o["fichier"])) as im:
                tailles[o["id"]] = im.size
        except OSError:
            tailles[o["id"]] = None
    paires = []
    for ill in j["illustrations"]:
        valides = {c["original"]: c for c in ill["candidats"] if c.get("valide")}
        for t in ill["originaux_trouves"]:
            o, c = originaux[t["original"]], valides.get(t["original"], {})
            taille = tailles.get(o["id"])
            px = c.get("recadrage_pixels_original")
            cadre = [px[0] / taille[0], px[1] / taille[1], px[2] / taille[0], px[3] / taille[1]] if px and taille \
                else t["recadrage_relatif"]
            ark = arks.get(ill["date"])
            paires.append({
                "illustration": ill["id"], "date": ill["date"], "page": ill["page"],
                "image": "/img/" + os.path.relpath(os.path.join(RACINE, ill["fichier"]),
                                                  os.path.join(RACINE, "illustrations_arkindex")),
                "format": [ill["largeur"], ill["hauteur"]],
                "zone": t["zone_dans_illustration"], "montage": t["montage_probable"], "variante_de": t["variante_de"],
                "points": t["points_communs"], "score": t["score_empreinte"], "sens": t.get("source"),
                "legende": ill.get("legende_probable"), "titre": ill.get("titre_au_dessus"),
                "arkindex": ill.get("element_arkindex"),
                "gallica": f"https://gallica.bnf.fr/ark:/12148/{ark}/f{ill['page']}.item" if ark else None,
                "original": o["id"], "o_format": list(taille) if taille else None, "cadre": [round(v, 4) for v in cadre],
                "o_legende": o.get("legende"), "o_titre": o.get("titre_article"), "o_description": o.get("description"),
                "o_date": o.get("date_parution"), "o_tronque": o.get("fichier_tronque", False),
            })
    liste_o = [{"id": o["id"], "description": o.get("description"), "legende": o.get("legende"),
                "titre": o.get("titre_article"), "date": o.get("date_parution"),
                "publications": [{"illustration": p["illustration"], "date": p["date"], "page": p["page"],
                                  "variante_de": p.get("variante_de")} for p in o.get("publications", [])]}
               for o in j["originaux"]]
    ev = j.get("evaluation", {})
    return {"source": src, "genere_le": j.get("genere_le"), "bilan": j["bilan"],
            "evaluation": {k: ev[k] for k in ev if k not in ("detail", "note")},
            "dates": sorted({i["date"] for i in j["illustrations"]}),
            "paires": paires, "originaux": liste_o}


def donnees():
    src = source()
    if not src:
        return {"source": None, "paires": [], "originaux": []}
    return _charger(src, os.path.getmtime(os.path.join(RACINE, src, "resultats.json")))


def vignette(ident, largeur=1000):
    """Vignette JPEG d'un original de LOT_1 (cadre du négatif compris), mise en cache sur disque."""
    if not ident.replace("_", "").isalnum():
        return None
    src = os.path.join(RACINE, "LOT_1", ident + ".jpg")
    if not os.path.isfile(src):
        return None
    cache = os.path.join(RACINE, source() or "similarite_out", "vignettes", f"{ident}_{largeur}.jpg")
    if not os.path.exists(cache):
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with Image.open(src) as im:
            im.draft("L", (largeur, largeur))
            im = im.convert("L")
            im.thumbnail((largeur, largeur), Image.LANCZOS)
            im.save(cache, quality=86)
    return open(cache, "rb").read()


PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Table lumineuse · Petit Parisien 1940</title>
<style>
:root{
  --table:#3b4247; --table-bord:#4a5258; --lumiere:#f5f8fa; --journal:#dcd6c8; --encre:#26241f;
  --crayon:#e3262c; --grise:#aab3b9; --clair:#e9eef1; --focus:#ffd34d;
  --ui:"Futura","Avenir Next","Century Gothic",system-ui,sans-serif;
  --presse:"Baskerville","Iowan Old Style","Palatino",Georgia,serif;
}
*{box-sizing:border-box}
html{background:var(--table)}
body{margin:0;color:var(--clair);font:16px/1.5 var(--ui);-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration-color:rgba(255,255,255,.35);text-underline-offset:3px}
a:hover{text-decoration-color:currentColor}
:focus-visible{outline:3px solid var(--focus);outline-offset:3px;border-radius:2px}
header{padding:34px clamp(18px,4vw,56px) 10px;max-width:1500px;margin:0 auto}
h1{font-weight:500;font-size:clamp(30px,4.2vw,50px);letter-spacing:.01em;margin:0;line-height:1.05}
.sous-titre{color:var(--grise);max-width:62ch;margin:10px 0 0;font-size:17px}
.bilan{margin:14px 0 0;max-width:80ch}
.bilan strong{color:#fff;font-weight:600}
.commandes{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;margin:22px 0 0}
.vues{display:flex;border:1px solid var(--table-bord);border-radius:20px;overflow:hidden}
.vues button{all:unset;cursor:pointer;padding:7px 16px;font-size:15px;color:var(--grise)}
.vues button[aria-pressed=true]{background:var(--lumiere);color:var(--encre)}
.commandes label{display:flex;gap:7px;align-items:center;font-size:15px;color:var(--grise);cursor:pointer}
.commandes input[type=search],.commandes select{font:15px var(--ui);background:#2f3539;color:var(--clair);
  border:1px solid var(--table-bord);border-radius:6px;padding:7px 10px}
.commandes input[type=search]{min-width:min(320px,100%)}
input[type=checkbox]{accent-color:var(--crayon);width:16px;height:16px}

/* Calendrier des parutions : un trait par jour, d'autant plus haut que le jour compte de paires */
.calendrier{margin:22px 0 0;display:grid;grid-auto-flow:column;grid-auto-columns:1fr;align-items:end;gap:2px;height:64px;
  border-bottom:1px solid var(--table-bord);position:relative}
.jour{all:unset;cursor:pointer;height:100%;display:flex;align-items:flex-end;justify-content:center}
.jour i{display:block;width:100%;min-height:3px;background:#5b646a;border-radius:1px 1px 0 0}
.jour.a i{background:var(--lumiere)}
.jour[aria-pressed=true] i{background:var(--crayon)}
.jour:focus-visible{outline-offset:0}
.mois{display:flex;justify-content:space-between;color:var(--grise);font-size:13px;margin-top:6px}
.filtre-jour{color:var(--grise);font-size:15px;margin:8px 0 0;min-height:22px}
.filtre-jour button{all:unset;cursor:pointer;color:#fff;text-decoration:underline;text-underline-offset:3px;margin-left:8px}

main{max-width:1500px;margin:0 auto;padding:10px clamp(18px,4vw,56px) 80px}
.vide{color:var(--grise);font-size:18px;padding:40px 0}

/* Une paire : la coupure de journal à gauche, l'original sur la table lumineuse à droite */
.paire{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:clamp(18px,3vw,44px);
  padding:38px 0;border-top:1px solid var(--table-bord)}
.paire:first-child{border-top:0}
.coupure{background:var(--journal);color:var(--encre);padding:14px 14px 16px;align-self:start;
  box-shadow:0 1px 0 rgba(0,0,0,.25),0 14px 30px -18px rgba(0,0,0,.6)}
.coupure .cadre-img,.lumineuse .cadre-img{position:relative;line-height:0}
.coupure img{width:100%;height:100%;display:block;filter:contrast(1.04)}
.coupure .zone{position:absolute;border:3px dashed var(--crayon);border-radius:3px;pointer-events:none}
.lumineuse{background:var(--lumiere);padding:22px;border-radius:4px;align-self:start;
  box-shadow:0 0 0 1px rgba(255,255,255,.6),0 0 42px rgba(225,236,244,.22),inset 0 0 40px rgba(255,255,255,.9)}
.lumineuse img{width:100%;height:100%;display:block;mix-blend-mode:multiply}
.lumineuse .recadrage{position:absolute;border:4px solid var(--crayon);border-radius:6px 3px 7px 4px;
  box-shadow:0 0 0 1px rgba(227,38,44,.25);pointer-events:none}
.legendes{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:clamp(18px,3vw,44px);grid-column:1/-1}
.source{font-size:14px;color:var(--grise);margin:0 0 4px}
.source strong{color:#fff;font-weight:600}
blockquote{margin:0;font:18px/1.55 var(--presse);color:var(--clair);max-width:64ch}
blockquote.titre{font-size:15px;letter-spacing:.02em;margin-bottom:4px}
.manque{font-style:italic;color:var(--grise);font:15px var(--presse)}
.preuves{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:10px;font-size:14px;color:var(--grise)}
.marque{display:inline-block;padding:1px 9px;border:1px solid var(--crayon);color:#ffb3b5;border-radius:12px;font-size:13px}
.points{color:#fff}

/* Vue par original */
.grille{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:18px;padding-top:24px;align-items:start}
.vignette{all:unset;cursor:pointer;display:block}
.vignette .lum{background:var(--lumiere);padding:7px;line-height:0;border-radius:3px}
.vignette.sans .lum{background:#59626a}
.vignette img{width:100%;aspect-ratio:4/3;object-fit:cover;mix-blend-mode:multiply}
.vignette.sans img{opacity:.55;mix-blend-mode:normal}
.vignette p{margin:7px 0 0;font-size:13px;color:var(--grise);line-height:1.35}
.vignette p b{color:#fff;font-weight:600}

@media (max-width:820px){.paire,.legendes{grid-template-columns:1fr}.calendrier{height:44px}}
</style></head><body>
<header>
  <h1>Table lumineuse</h1>
  <p class="sous-titre">Les photos publiées dans <i>Le Petit Parisien</i> entre octobre et décembre 1940, posées à côté des négatifs originaux du fonds 11AR des Archives nationales. Le trait rouge montre la partie de l'original gardée par le journal.</p>
  <p class="bilan" id="bilan">Chargement des résultats…</p>
  <div class="commandes">
    <div class="vues" role="group" aria-label="Vue">
      <button id="v-paires" aria-pressed="true">Paires</button><button id="v-originaux" aria-pressed="false">Originaux</button>
    </div>
    <input type="search" id="recherche" placeholder="Chercher une légende, un titre, une cote…" aria-label="Chercher">
    <label>Trier
      <select id="tri"><option value="points">les plus sûres d'abord</option><option value="date">dans l'ordre du journal</option></select></label>
    <label><input type="checkbox" id="montages"> Montages seulement</label>
    <label><input type="checkbox" id="variantes" checked> Masquer les variantes</label>
  </div>
  <div class="calendrier" id="calendrier" aria-label="Paires par jour de parution"></div>
  <div class="mois"><span>octobre 1940</span><span>novembre</span><span>décembre</span></div>
  <p class="filtre-jour" id="filtre-jour"></p>
</header>
<main id="contenu" aria-live="polite"></main>
<script>
const $=s=>document.querySelector(s), etat={vue:'paires',jour:null}; let D=null;
const MOIS=['janv.','févr.','mars','avr.','mai','juin','juil.','août','sept.','oct.','nov.','déc.'];
const dateFr=d=>{if(!d)return '';const[a,m,j]=d.split('-');return `${+j} ${MOIS[+m-1]} ${a}`};
const esc=s=>(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pct=v=>(100*v).toFixed(2)+'%';
const boite=(c,cls)=>`<span class="${cls}" style="left:${pct(c[0])};top:${pct(c[1])};width:${pct(c[2]-c[0])};height:${pct(c[3]-c[1])}"></span>`;

function filtrer(){
  const q=$('#recherche').value.trim().toLowerCase();
  let p=D.paires.filter(x=>(!etat.jour||x.date===etat.jour)&&(!$('#montages').checked||x.montage)&&(!$('#variantes').checked||!x.variante_de));
  if(q)p=p.filter(x=>[x.legende,x.titre,x.o_legende,x.o_titre,x.o_description,x.original,x.illustration].join(' ').toLowerCase().includes(q));
  return $('#tri').value==='date'?p.sort((a,b)=>a.illustration.localeCompare(b.illustration)):p.sort((a,b)=>b.points-a.points);
}

function paire(x){
  const legJ=x.legende?`<blockquote>${esc(x.legende)}</blockquote>`:`<p class="manque">Pas de légende repérée autour de l'image.</p>`;
  const titJ=x.titre?`<blockquote class="titre">${esc(x.titre)}</blockquote>`:'';
  const ar=[x.o_titre&&`<blockquote class="titre">${esc(x.o_titre)}</blockquote>`,x.o_legende&&`<blockquote>${esc(x.o_legende)}</blockquote>`,
    !x.o_legende&&x.o_description&&`<blockquote>${esc(x.o_description)}</blockquote>`].filter(Boolean).join('')||`<p class="manque">Pas de légende dans l'inventaire.</p>`;
  const marques=[x.montage&&`<span class="marque" title="L'original n'occupe qu'une partie de l'illustration (pointillés rouges)">Dans un montage</span>`,
    x.variante_de&&`<span class="marque" title="Prise de vue presque identique à un original mieux apparié">Variante de ${esc(x.variante_de.slice(10,16))}</span>`,
    x.o_date&&x.o_date!==x.date&&`<span class="marque" title="Date de parution notée dans l'inventaire">Inventaire : ${dateFr(x.o_date)}</span>`].filter(Boolean).join(' ');
  return `<article class="paire" aria-label="${esc(x.illustration)} et ${esc(x.original)}">
   <figure class="coupure" style="margin:0"><div class="cadre-img" style="aspect-ratio:${x.format[0]}/${x.format[1]}"><img src="${esc(x.image)}" loading="lazy" alt="Illustration du ${dateFr(x.date)}, page ${x.page}">
     ${x.montage?boite(x.zone,'zone'):''}</div></figure>
   <figure class="lumineuse" style="margin:0"><div class="cadre-img" style="aspect-ratio:${x.o_format?x.o_format[0]+'/'+x.o_format[1]:'4/3'}"><img src="/original/${esc(x.original)}.jpg" loading="lazy" alt="Original ${esc(x.original)}">
     ${boite(x.cadre,'recadrage')}</div></figure>
   <div class="legendes">
     <div><p class="source">Dans le journal du <strong>${dateFr(x.date)}</strong>, page ${x.page}</p>${titJ}${legJ}
       <div class="preuves">${x.gallica?`<a href="${x.gallica}" target="_blank" rel="noopener">Voir la page sur Gallica</a>`:''}${x.arkindex?`<a href="${x.arkindex}" target="_blank" rel="noopener">Ouvrir dans Arkindex</a>`:''}</div></div>
     <div><p class="source">Aux Archives nationales, <strong>${esc(x.original)}</strong></p>${ar}
       <div class="preuves"><span class="points" title="Détails identiques retrouvés dans les deux images, à la même place">${x.points} points communs</span>${marques}<a href="/original/${esc(x.original)}.jpg?grand=1" target="_blank">Agrandir l'original</a></div></div>
   </div></article>`;
}

function vuePaires(){
  const p=filtrer();
  $('#contenu').innerHTML=p.length?p.map(paire).join(''):`<p class="vide">Aucune paire avec ces filtres. Retire un filtre ou choisis un autre jour dans le calendrier.</p>`;
}

function vueOriginaux(){
  const q=$('#recherche').value.trim().toLowerCase();
  let o=D.originaux.filter(x=>!q||[x.id,x.description,x.legende,x.titre].join(' ').toLowerCase().includes(q));
  if(etat.jour)o=o.filter(x=>x.publications.some(p=>p.date===etat.jour));
  o.sort((a,b)=>b.publications.length-a.publications.length||a.id.localeCompare(b.id));
  const n=o.filter(x=>x.publications.length).length;
  $('#contenu').innerHTML=`<p class="source" style="margin-top:20px">${n} originaux publiés, ${o.length-n} sans parution retrouvée (en gris).</p><div class="grille">${o.map(x=>{
    const pub=x.publications.length?`<b>${x.publications.length} parution${x.publications.length>1?'s':''}</b> : ${x.publications.map(p=>dateFr(p.date)).filter((v,i,a)=>a.indexOf(v)===i).join(', ')}`:'pas de parution retrouvée';
    return `<button class="vignette${x.publications.length?'':' sans'}" data-id="${x.id}" title="${esc(x.description||x.legende||'')}">
     <div class="lum"><img src="/original/${x.id}.jpg" loading="lazy" alt=""></div><p>${x.id.slice(10,16)}, ${pub}<br>${esc((x.legende||x.description||'').slice(0,70))}</p></button>`}).join('')}</div>`;
  document.querySelectorAll('.vignette').forEach(b=>b.onclick=()=>{ if(b.classList.contains('sans'))return;
    $('#recherche').value=b.dataset.id; montrer('paires'); });
}

function calendrier(){
  const compte={};D.paires.forEach(p=>{if(!$('#variantes').checked||!p.variante_de)compte[p.date]=(compte[p.date]||0)+1});
  const max=Math.max(1,...Object.values(compte));
  const jours=[];for(let d=new Date('1940-10-01T12:00');d<=new Date('1940-12-31T12:00');d.setDate(d.getDate()+1))jours.push(d.toISOString().slice(0,10));
  $('#calendrier').innerHTML=jours.map(j=>{const n=compte[j]||0,dispo=D.dates.includes(j);
    return `<button class="jour${n?' a':''}" aria-pressed="${etat.jour===j}" aria-label="${dateFr(j)} : ${dispo?n+' paire(s)':'pas de numéro'}" title="${dateFr(j)} : ${dispo?n+' paire(s)':'pas de numéro numérisé'}" data-j="${j}" ${dispo?'':'disabled'}>
      <i style="height:${n?18+82*n/max:dispo?6:0}%"></i></button>`}).join('');
  document.querySelectorAll('.jour').forEach(b=>b.onclick=()=>{etat.jour=etat.jour===b.dataset.j?null:b.dataset.j;rendre()});
  $('#filtre-jour').innerHTML=etat.jour?`Parution du ${dateFr(etat.jour)}<button id="tous">voir tous les jours</button>`:'Clique sur un jour pour ne voir que ses photos.';
  const t=$('#tous'); if(t)t.onclick=()=>{etat.jour=null;rendre()};
}

function rendre(){ calendrier(); etat.vue==='paires'?vuePaires():vueOriginaux(); }
function montrer(v){ etat.vue=v; $('#v-paires').setAttribute('aria-pressed',v==='paires'); $('#v-originaux').setAttribute('aria-pressed',v==='originaux'); rendre(); }

fetch('/similarite.json').then(r=>r.json()).then(d=>{
  D=d;
  if(!d.source){$('#bilan').textContent='Pas encore de résultat : lance similarite.py, puis recharge cette page.';return}
  const b=d.bilan,e=d.evaluation;
  $('#bilan').innerHTML=`<strong>${b.originaux_retrouves}</strong> des ${b.originaux} originaux retrouvés dans <strong>${b.illustrations_avec_original}</strong> illustrations, soit ${b.paires_validees} paires${b.dont_variantes?`, dont ${b.dont_variantes} variante${b.dont_variantes>1?'s':''}`:''}.`+
    (e&&e.originaux_dates_dans_la_periode?` Contrôle : ${e.retrouves_le_bon_jour} des ${e.originaux_dates_dans_la_periode} originaux datés par l'inventaire sont retrouvés le jour indiqué.`:'')+
    (d.source!=='similarite_out'?` <em>(résultat du test sur ${d.dates.length} numéros)</em>`:'');
  ['recherche','tri','montages','variantes'].forEach(i=>$('#'+i).addEventListener('input',rendre));
  $('#v-paires').onclick=()=>montrer('paires'); $('#v-originaux').onclick=()=>montrer('originaux');
  rendre();
});
</script></body></html>"""
