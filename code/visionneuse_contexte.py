"""
Page de validation de la mise en contexte par Claude (contexte_claude.py), servie par suivi.py.

  /contexte              la page
  /contexte.json         les résultats (contexte_test/resultats.json) + fiches d'inventaire + score vs inventaire
  /page/<date>/<n>.jpg   vignette d'une page du journal (mise en cache dans contexte_test/pages/)
"""
import json
import os
import re

from PIL import Image

import alto_arkindex as A

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # racine du projet (ce script est dans code/)
SOURCE = os.path.join(RACINE, "contexte_test", "resultats.json")


def donnees():
    if not os.path.exists(SOURCE):
        return {"resultats": []}
    res = json.load(open(SOURCE))
    fiches = {o["id"]: o for o in json.load(open(os.path.join(RACINE, "similarite_out", "resultats.json")))["originaux"]}
    for r in res:
        with Image.open(os.path.join(RACINE, "petit_parisien_1940", r["date"], f"page_{r['page']:02d}.jpg")) as im:
            w, h = im.size
        xs, ys = [p[0] for p in r["polygone_page"]], [p[1] for p in r["polygone_page"]]
        r["ill_rel"] = [min(xs) / w, min(ys) / h, max(xs) / w, max(ys) / h]
        for z in r["zones"]:
            f = fiches.get(z["original"], {})
            z["fiche"] = {k: f.get(k) for k in ("titre_article", "legende", "description", "date_parution")}
            m = re.search(rf"-\s*{z['lettre']}\s*:\s*(.*)", r["rubriques"].get("PAR ORIGINAL", {}).get("texte", ""))
            sous = m.group(1) if m and not m.group(1).upper().startswith("AUCUN") else r["rubriques"].get("LÉGENDE", {}).get("texte", "")
            z["score"] = {
                "titre": round(A.similarite(f["titre_article"], r["rubriques"].get("ARTICLE", {}).get("texte", "")), 2) if f.get("titre_article") else None,
                "legende": round(A.similarite(f["legende"], sous), 2) if f.get("legende") else None,
            }
    return {"resultats": res, "cout": round(sum(r["cout_dollars"] for r in res), 2)}


def page_vignette(jour, n, largeur=900):
    if not re.fullmatch(r"1940-\d\d-\d\d", jour) or not n.isdigit():
        return None
    src = os.path.join(RACINE, "petit_parisien_1940", jour, f"page_{int(n):02d}.jpg")
    if not os.path.isfile(src):
        return None
    cache = os.path.join(RACINE, "contexte_test", "pages", f"{jour}_{int(n):02d}_{largeur}.jpg")
    if not os.path.exists(cache):
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with Image.open(src) as im:
            im = im.convert("L")
            im.thumbnail((largeur, largeur * 2), Image.LANCZOS)
            im.save(cache, quality=82)
    return open(cache, "rb").read()


PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contexte des photos · validation</title>
<style>
:root{--table:#3b4247;--bord:#4a5258;--lumiere:#f5f8fa;--journal:#dcd6c8;--encre:#26241f;--crayon:#e3262c;
  --cite:#ffe27a;--grise:#aab3b9;--clair:#e9eef1;--orange:#ffb35c;--vert:#7fd19a;--focus:#ffd34d;
  --ui:"Futura","Avenir Next","Century Gothic",system-ui,sans-serif;--presse:"Baskerville","Iowan Old Style",Georgia,serif}
*{box-sizing:border-box}html{background:var(--table)}
body{margin:0;color:var(--clair);font:16px/1.5 var(--ui)}
a{color:inherit;text-underline-offset:3px}:focus-visible{outline:3px solid var(--focus);outline-offset:3px}
header,main{max-width:1500px;margin:0 auto;padding:30px clamp(18px,4vw,56px) 0}
h1{font-weight:500;font-size:clamp(28px,3.6vw,44px);margin:0}
.intro{color:var(--grise);max-width:70ch;margin:10px 0 0}
.bilan{margin:12px 0 0;max-width:90ch}.bilan b{color:#fff;font-weight:600}
.cas{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,6fr);gap:clamp(18px,3vw,40px);padding:36px 0;border-top:1px solid var(--bord)}
.cas:first-child{border-top:0}
.coupure{background:var(--journal);padding:12px;align-self:start}
.cadre{position:relative;line-height:0}.cadre img{width:100%;height:100%;display:block}
.zone{position:absolute;border:3px dashed #2f6fe0;pointer-events:none}
.zone b{position:absolute;left:4px;top:2px;font:600 20px/1 var(--ui);color:#2f6fe0;background:rgba(255,255,255,.8);padding:2px 5px;line-height:1}
.pages{display:flex;gap:10px;margin-top:14px;flex-wrap:wrap}
.pg{width:calc(50% - 5px);background:var(--lumiere);padding:6px}
.pg p{margin:6px 0 0;font-size:13px;color:var(--encre)}
.hl{position:absolute;background:rgba(255,214,0,.45);outline:2px solid #e8b800;pointer-events:none}
.ill{position:absolute;outline:3px solid var(--crayon);pointer-events:none}
.ru{margin:0 0 14px}.ru h3{margin:0 0 3px;font-size:13px;font-weight:600;color:var(--grise)}
.ru .t{font:17px/1.55 var(--presse);color:var(--clair);white-space:pre-wrap}
.ch{display:inline-block;font:12px var(--ui);background:var(--cite);color:#3a2f00;border-radius:10px;padding:0 7px;margin:2px 4px 0 0;cursor:help}
.nc{display:inline-block;font:12px var(--ui);border:1px solid var(--orange);color:var(--orange);border-radius:10px;padding:0 7px;margin-top:4px}
.vu{display:inline-block;font:12px var(--ui);border:1px solid var(--grise);color:var(--grise);border-radius:10px;padding:0 7px;margin-top:4px}
.fiches{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px;margin-top:8px}
.fi{border:1px solid var(--bord);border-radius:6px;padding:8px 10px;font-size:14px}
.fi b{color:#fff;font-weight:600}.sc{font-size:13px;margin-top:4px}.ok{color:var(--vert)}.ko{color:var(--orange)}
.meta{font-size:13px;color:var(--grise);margin-top:10px}
@media (max-width:860px){.cas{grid-template-columns:1fr}.pg{width:100%}}
</style></head><body>
<header>
  <h1>Contexte des photos, à valider</h1>
  <p class="intro">Pour chaque photo appariée, Claude a lu tout le numéro et répond par rubriques. Les étiquettes jaunes renvoient au bloc exact du journal ; ces blocs sont surlignés en jaune sur les pages, la photo est entourée en rouge. Le texte en orange n'est pas cité : à vérifier.</p>
  <p class="bilan" id="bilan">Chargement…</p>
</header>
<main id="contenu"></main>
<script>
const esc=s=>(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pct=v=>(100*v).toFixed(2)+'%';
const box=(c,cls,extra='')=>`<span class="${cls}" style="left:${pct(c[0])};top:${pct(c[1])};width:${pct(c[2]-c[0])};height:${pct(c[3]-c[1])}">${extra}</span>`;
const ORDRE=['LÉGENDE','ARTICLE','SUITE','CONTEXTE','PAR ORIGINAL','IMAGE','CONFIANCE'];
const NOMS={'LÉGENDE':'Légende imprimée','ARTICLE':'Article','SUITE':'Suite sur une autre page','CONTEXTE':'Contexte cité','PAR ORIGINAL':'Partie de légende par original','IMAGE':"Ce qu'on voit (d'après l'image, non cité)",'CONFIANCE':'Confiance de Claude'};
function rubrique(r,nom){
  const v=r.rubriques[nom]; if(!v) return '';
  const vus=new Set(), chips=v.citations.filter(c=>{const k=c.page_index+'-'+c.bloc;if(vus.has(k))return false;vus.add(k);return true})
    .map(c=>`<span class="ch" title="${esc(c.texte)}">p.${r.pages_numero[c.page_index]} · ${esc(c.id.slice(-8))}</span>`).join('');
  const flag=v.mots_non_cites?`<span class="nc">${v.mots_non_cites} mots non cités : à vérifier</span>`:'';
  const vu=(nom==='IMAGE')?`<span class="vu">description visuelle</span>`:'';
  return `<div class="ru"><h3>${NOMS[nom]}</h3><div class="t">${esc(v.texte)}</div>${chips}${flag}${vu}</div>`;
}
function pagesCitees(r){
  const par={}; const p0=r.pages_numero.indexOf(r.page); par[p0]=par[p0]||[];
  Object.values(r.rubriques).forEach(v=>v.citations.forEach(c=>{(par[c.page_index]=par[c.page_index]||[]).push(c.rect)}));
  return Object.keys(par).map(Number).sort((a,b)=>a-b).map(pi=>{
    const n=r.pages_numero[pi], ill=(n===r.page);
    const illBox=ill?box(r.ill_rel,'ill'):'';
    return `<figure class="pg" style="margin:0"><div class="cadre" data-page="${r.date}/${n}"><img src="/page/${r.date}/${n}.jpg" loading="lazy" alt="Page ${n} du ${r.date}">
      ${par[pi].map(c=>box(c,'hl')).join('')}${illBox}</div><p>Page ${n}${ill?' : la photo (rouge)':''}, ${par[pi].length} bloc(s) cité(s)</p></figure>`}).join('');
}
function cas(r){
  const fiches=r.zones.map(z=>{const f=z.fiche||{},s=z.score||{};
    const sc=k=>s[k]==null?'':`<span class="${s[k]>=0.8?'ok':'ko'}">${k==='titre'?'titre':'légende'} ${s[k]>=0.8?'retrouvé':'différent'} (${s[k].toFixed(2)})</span> `;
    return `<div class="fi"><b>${z.lettre} · ${esc(z.original)}</b><br>${esc(f.titre_article||'')}${f.titre_article&&f.legende?' — ':''}${esc(f.legende||(!f.titre_article?f.description:'')||'')}<div class="sc">${sc('titre')}${sc('legende')}</div></div>`}).join('');
  return `<article class="cas"><div>
    <figure class="coupure" style="margin:0"><div class="cadre"><img src="/img/${esc(r.image.replace('illustrations_arkindex/',''))}" alt="${esc(r.illustration)}">
      ${r.zones.map(z=>box(z.zone,'zone',`<b>${z.lettre}</b>`)).join('')}</div></figure>
    <div class="pages">${pagesCitees(r)}</div></div>
    <div><p class="meta" style="margin-top:0">${esc(r.illustration)} · ${r.secondes} s · ${r.cout_dollars.toFixed(3)} $</p>
      ${ORDRE.map(n=>rubrique(r,n)).join('')}
      <h3 style="font-size:13px;color:var(--grise);margin:16px 0 0">Fiches d'inventaire (référence, non envoyée comme source)</h3><div class="fiches">${fiches}</div></div></article>`;
}
fetch('/contexte.json').then(r=>r.json()).then(d=>{
  if(!d.resultats.length){document.getElementById('bilan').textContent='Pas encore de résultat : lance contexte_claude.py.';return}
  let ok=0,n=0,nc=0; d.resultats.forEach(r=>{r.zones.forEach(z=>['titre','legende'].forEach(k=>{if(z.score[k]!=null){n++;if(z.score[k]>=0.8)ok++}}));nc+=Object.values(r.rubriques).filter(v=>v.mots_non_cites).length});
  document.getElementById('bilan').innerHTML=`<b>${d.resultats.length}</b> photos, coût <b>${d.cout} $</b>. Contre l'inventaire : <b>${ok}/${n}</b> titres ou légendes retrouvés. <b>${nc}</b> rubriques contiennent du texte non cité.`;
  document.getElementById('contenu').innerHTML=d.resultats.map(cas).join('');
});
</script></body></html>"""
