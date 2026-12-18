"""
Page de validation des fiches de la méthode v2 (contexte_v2.py), servie par suivi.py.

  /fiches              la page : pour chaque photo, inventaire AN (avant) | fiche v2 (après) | référence (à la main)
  /fiches.json         fiches + référence + évaluation
  /zone/<original>.jpg zone du journal envoyée à Claude (contexte_v2/zones/)
"""
import json
import os
import re

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
FICHES = os.path.join(RACINE, "contexte_v2", "fiches.json")
REF = os.path.join(RACINE, "tests", "reference", "descriptions_reference.json")
EVAL = os.path.join(RACINE, "tests", "reference", "evaluation_v2.json")


def lire(chemin, defaut):
    try:
        return json.load(open(chemin)) if os.path.exists(chemin) else defaut
    except ValueError:                      # fichier en cours d'écriture par contexte_v2.py
        return defaut


def donnees():
    fiches = lire(FICHES, {})
    ref = {r["original"]: r for r in lire(REF, [])}
    ev = lire(EVAL, {}).get("lignes", {})
    inv = {o["id"]: o for o in json.load(open(os.path.join(RACINE, "similarite_out", "resultats.json")))["originaux"]}
    cas = []
    for f in fiches.values():
        o = inv.get(f["original"], {})
        cas.append({**f, "reference": ref.get(f["original"]), "evaluation": ev.get(f["original"]),
                    "inventaire": {k: o.get(k) for k in ("titre_article", "legende", "description", "date_parution")}})
    ordre = list(ref)
    cas.sort(key=lambda c: (ordre.index(c["original"]) if c["original"] in ordre else 999, c["original"]))
    return {"cas": cas, "cout": round(sum(c["cout_dollars"] for c in cas), 2),
            "bilan": lire(EVAL, {}).get("bilan", {})}


def zone(nom):
    """nom = <original>__<date>_<illustration> (une image par publication), ou <original> (ancien nom)."""
    if not re.fullmatch(r"FRAN_\d{4}_\d{6}_L(__1940-\d\d-\d\d_p\d+_IL\d+)?", nom):
        return None
    f = os.path.join(RACINE, "contexte_v2", "zones", f"{nom}.jpg")
    return open(f, "rb").read() if os.path.isfile(f) else None


PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fiches des photos · avant, après, référence</title>
<style>
:root{--table:#3b4247;--bord:#4a5258;--lumiere:#f5f8fa;--journal:#dcd6c8;--encre:#26241f;--crayon:#e3262c;
  --grise:#aab3b9;--clair:#e9eef1;--orange:#ffb35c;--vert:#7fd19a;--rouge:#ff7a7a;--focus:#ffd34d;
  --ui:"Futura","Avenir Next","Century Gothic",system-ui,sans-serif;--presse:"Baskerville","Iowan Old Style",Georgia,serif}
*{box-sizing:border-box}html{background:var(--table)}
body{margin:0;color:var(--clair);font:16px/1.5 var(--ui)}
:focus-visible{outline:3px solid var(--focus);outline-offset:3px}
header,main{max-width:1560px;margin:0 auto;padding:30px clamp(18px,4vw,56px) 0}
h1{font-weight:500;font-size:clamp(28px,3.6vw,44px);margin:0}
.intro{color:var(--grise);max-width:78ch;margin:10px 0 0}
.bilan{margin:14px 0 0;display:flex;gap:28px;flex-wrap:wrap}
.bilan div{min-width:200px}.bilan b{display:block;font-size:30px;font-weight:500;color:#fff;line-height:1.1}
.bilan span{font-size:13px;color:var(--grise)}
.filtres{margin:18px 0 0;display:flex;gap:8px;flex-wrap:wrap}
.filtres button{font:14px var(--ui);background:none;color:var(--clair);border:1px solid var(--bord);border-radius:16px;padding:3px 12px;cursor:pointer}
.filtres button[aria-pressed=true]{background:var(--clair);color:var(--table);border-color:var(--clair)}
.cas[hidden]{display:none}
.cas{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,7fr);gap:clamp(18px,3vw,36px);padding:34px 0;border-top:1px solid var(--bord)}
.photos{display:flex;flex-direction:column;gap:12px;align-self:start}
.boite{background:var(--lumiere);padding:10px}.boite img{width:100%;display:block}
.journal{background:var(--journal);padding:10px}.journal img{width:100%;display:block}
.photos p{margin:6px 0 0;font-size:13px;color:var(--encre)}
h2{font-weight:500;font-size:22px;margin:0 0 2px}.meta{font-size:13px;color:var(--grise);margin:0 0 12px}
table{width:100%;border-collapse:collapse;table-layout:fixed}
th{font-weight:600;font-size:13px;color:var(--grise);text-align:left;padding:6px 10px 6px 0;border-bottom:1px solid var(--bord);vertical-align:bottom}
th:first-child{width:15%}
td{vertical-align:top;padding:9px 12px 9px 0;border-bottom:1px solid var(--bord);font:15px/1.5 var(--presse)}
td:first-child{font:13px/1.4 var(--ui);color:var(--grise)}
td.v2{background:rgba(255,255,255,.035);padding-left:10px}
.vide{color:#7d878d;font-style:italic}
.preuve{display:block;margin-top:4px;font:12px/1.4 var(--ui);color:var(--grise)}
.preuve::before{content:"« "}.preuve::after{content:" »"}
.v{display:inline-block;font:12px/1.6 var(--ui);border-radius:10px;padding:0 8px;margin-top:5px}
.correct,.vide_ok{background:var(--vert);color:#0d2a17}.partiel,.en_trop{background:var(--orange);color:#3a2300}
.manquant{border:1px solid var(--grise);color:var(--grise)}.faux{background:var(--rouge);color:#3a0000}
.notes{margin-top:12px;font-size:14px}.notes li{margin:3px 0}
.retire{color:var(--orange)}.alerte{color:var(--focus)}.fauxl{color:var(--rouge)}
@media (max-width:980px){.cas{grid-template-columns:1fr}th:first-child{width:22%}}
</style></head><body>
<header>
  <h1>Fiches des photos : avant, après, référence</h1>
  <p class="intro">Pour chaque photo : ce que dit l'inventaire des Archives nationales, la fiche produite par la méthode v2 (chaque fait vient avec sa citation du journal ; ce qui n'est pas prouvé est retiré), et la fiche rédigée à la main. Les pastilles donnent le verdict de l'évaluation.</p>
  <div class="bilan" id="bilan">Chargement…</div>
  <div class="filtres" id="filtres"></div>
</header>
<main id="contenu"></main>
<script>
const esc=s=>(s==null?'':String(s)).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const vide='<span class="vide">rien</span>';
const val=s=>s?esc(s):vide;
const pastille=v=>v?`<span class="v ${v}">${{correct:'correct',vide_ok:'vide, à raison',partiel:'partiel',en_trop:'en plus',manquant:'manquant',faux:'faux'}[v]||v}</span>`:'';
const pers=l=>l&&l.length?l.map(p=>esc(p.nom)+(p.role?` <span class="preuve" style="display:inline">(${esc(p.role)})</span>`:'')).join('<br>'):vide;
const preuve=p=>p?`<span class="preuve">${esc(p)}</span>`:'';
let avecRef=true;
function ligne(nom,avant,apres,ref,verdict){return `<tr><td>${nom}</td><td>${avant}</td><td class="v2">${apres}${pastille(verdict)}</td>${avecRef?`<td>${ref}</td>`:''}</tr>`}
function cas(c){
  const f=c.fiche,r=c.reference||{},inv=c.inventaire||{},e=c.evaluation||{},j=e.juge||{};
  avecRef=!!c.reference;
  const jv=k=>(j[k]||{}).verdict;
  const dateV2=f.date_evenement.valeur?`${esc(f.date_evenement.valeur)} <span class="preuve" style="display:inline">(${esc(f.date_evenement.base||'')})</span>`:vide;
  const persV2=f.personnes.length?f.personnes.map(p=>`${esc(p.nom)}${p.role?' ('+esc(p.role)+')':''}${preuve(p.preuve)}`).join('<br>'):vide;
  const notes=[...c.retires.map(x=>`<li class="retire">Retiré : ${esc(x.champ)} « ${esc(x.valeur)} » (${esc(x.raison)})</li>`),
    ...c.alertes.map(x=>`<li class="alerte">À relire : ${esc(x)}</li>`),
    ...(j.affirmations_fausses||[]).map(x=>`<li class="fauxl">Faux selon l'évaluation : ${esc(x)}</li>`),
    ...(c.fiche_brute.doutes?[`<li>Doutes notés par Claude : ${esc(c.fiche_brute.doutes)}</li>`]:[])].join('');
  return `<article class="cas" data-groupe="${esc(r.groupe||'hors')}" data-alerte="${c.retires.length||c.alertes.length?1:0}">
  <div class="photos">
    <figure class="boite" style="margin:0"><img src="/original/${esc(c.original)}.jpg" loading="lazy" alt="Photo originale ${esc(c.original)}"><p>Original ${esc(c.original.slice(10,16))}</p></figure>
    <figure class="journal" style="margin:0"><img src="/zone/${esc(c.original+'__'+c.illustration.replace('/','_'))}.jpg" loading="lazy" alt="Zone du journal autour de la photo"><p>${esc(c.date_publication)}, page ${c.page}${c.montage?' · montage (vue en bleu)':''}${c.pages_renvoi.length?' · suite page '+c.pages_renvoi.join(', '):''}</p></figure>
  </div>
  <div><h2>${esc(c.original)}</h2><p class="meta">${r.groupe?'Groupe '+esc(r.groupe)+' · ':'Sans fiche de référence · '}${c.cout_dollars.toFixed(3)} $${e.cer_legende!=null?' · légende relue avec '+(100*e.cer_legende).toFixed(0)+' % de caractères faux':''}</p>
  <table><thead><tr><th></th><th>Inventaire AN (avant)</th><th>Méthode v2 (après)</th>${avecRef?'<th>Référence (à la main)</th>':''}</tr></thead><tbody>
  ${ligne('Légende de cette photo',val(inv.legende),val(f.legende_de_cette_photo),val(r.legende_de_cette_photo),jv('legende_de_cette_photo'))}
  ${ligne('Titre',val(inv.titre_article),val(f.titre_article),val(r.titre_article))}
  ${ligne('Événement',vide,val(f.evenement.valeur)+preuve(f.evenement.valeur&&f.evenement.preuve),val(r.evenement),jv('evenement'))}
  ${ligne('Lieu',vide,val(f.lieu.valeur)+preuve(f.lieu.valeur&&f.lieu.preuve),val(r.lieu),jv('lieu'))}
  ${ligne('Date de prise de vue',vide,dateV2,val(r.date_evenement),e.date)}
  ${ligne('Personnes',vide,persV2,pers(r.personnes),null)}
  ${ligne('Description',val(inv.description),val(f.description),val(r.description),jv('description'))}
  ${ligne("Ce qu'on voit",vide,val(f.ce_qu_on_voit),val(r.ce_qu_on_voit))}
  ${(f.contexte_article||[]).length?ligne("Contexte de l'article (non attribué à la photo)",vide,f.contexte_article.map(x=>esc(x.valeur)+preuve(x.preuve)).join('<br>'),vide):''}
  </tbody></table>${notes?`<ul class="notes">${notes}</ul>`:''}</div></article>`;
}
let D;
function afficher(filtre){
  document.querySelectorAll('#filtres button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.f===filtre));
  document.querySelectorAll('.cas').forEach(a=>{a.hidden=!(filtre==='tout'||a.dataset.groupe===filtre||(filtre==='alerte'&&a.dataset.alerte==='1'))});
}
fetch('/fiches.json').then(r=>r.json()).then(d=>{
  D=d;
  if(!d.cas.length){document.getElementById('bilan').textContent='Pas encore de fiche : lance contexte_v2.py reference.';return}
  const b=d.bilan, t=b.test||{}, dv=b.dev||{};
  const bloc=(n,l)=>`<div><b>${n}</b><span>${l}</span></div>`;
  const ok=(x,k)=>x[k]?(x[k].correct||0)+(x[k].vide_ok||0):'?';
  const nR=d.cas.filter(c=>c.retires.length).length, nA=d.cas.filter(c=>c.alertes.length).length;
  document.getElementById('bilan').innerHTML=[bloc(d.cas.length,'fiches, '+d.cout+' $'),
    bloc(nR+' / '+nA,'fiches avec un fait retiré / une alerte'),
    t.photos?bloc(`${ok(t,'evenement')}/${t.photos}`,'événements justes (test)'):'',
    t.photos?bloc(`${ok(t,'lieu')}/${t.photos}`,'lieux justes ou vides à raison (test)'):'',
    t.photos?bloc(`${ok(t,'date')}/${t.photos}`,'dates justes ou vides à raison (test)'):'',
    t.photos?bloc((t.affirmations_fausses??'?')+' / '+(dv.affirmations_fausses??'?'),'affirmations fausses (test / dev)'):''].join('');
  document.getElementById('filtres').innerHTML=[['tout','Toutes'],['hors','Hors référence'],['test','Groupe test'],['dev','Groupe dev'],['alerte','Avec retraits ou alertes']]
    .map(([f,l])=>`<button type="button" data-f="${f}">${l}</button>`).join('');
  document.querySelectorAll('#filtres button').forEach(x=>x.onclick=()=>afficher(x.dataset.f));
  document.getElementById('contenu').innerHTML=d.cas.map(cas).join('');
  afficher('tout');
});
</script></body></html>"""
