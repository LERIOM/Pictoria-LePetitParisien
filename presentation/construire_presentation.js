// Présentation de fin de hackathon, construite depuis les résultats du pipeline.
// Mise en page inspirée du modèle de l'équipe : fond blanc, titre en haut à gauche, bandeau en bas
// (« Hackathon pictorIA »), flèches rouges ; peu de texte, une idée par diapositive. Les sources sont
// regroupées sur l'avant-dernière diapositive, et rappelées dans les notes de chaque diapositive.
//
//   .venv/bin/python presentation/images.py      images, correspondances, carte des séances (presentation/images/)
//   .venv/bin/python presentation/chiffres.py    chiffres (presentation/chiffres.json)
//   swift presentation/capture_page.swift "http://127.0.0.1:8765/valider#236" capture.png 1600 1000 6
//                                                capture de la page de relecture (suivi.py doit tourner), à convertir en
//                                                presentation/images/relecture_236.jpg
//   PPTXGENJS=<chemin de pptxgenjs> APPLY_THEME=<chemin de apply_theme.js> node presentation/construire_presentation.js
//
// Logos : déposer les fichiers PNG ou JPEG dans presentation/logos/ (ex. archives_nationales.png, pictoria.png) ;
// ils sont placés en tête et en fin de présentation, et le logo pictorIA en haut à droite de chaque diapositive.
//
// Sortie : presentation/Pictoria_Le_Petit_Parisien_1940.pptx
const fs = require("fs");
const path = require("path");
const pptxgen = require(process.env.PPTXGENJS || "pptxgenjs");
const { applyTheme } = require(process.env.APPLY_THEME || "./apply_theme.js");

const ICI = __dirname;
const IMG = (n) => path.join(ICI, "images", n);
const K = JSON.parse(fs.readFileSync(path.join(ICI, "chiffres.json"), "utf8"));
const INFOS = JSON.parse(fs.readFileSync(IMG("infos.json"), "utf8"));
const L = INFOS.listes;
const CO = INFOS.correspondances;
const SORTIE = path.join(ICI, "Pictoria_Le_Petit_Parisien_1940_genere.pptx");   // la version finale, retouchée à la main, est Pictoria_Le_Petit_Parisien_1940.pptx : ne pas l'écraser

const THEME = {
  name: "pictorIA 1940",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: "1C1B19", lt1: "FFFFFF", dk2: "3A3833", lt2: "F2F1EE",
    accent1: "C8262B",   // rouge : flèches, cadres, la zone gardée par le journal
    accent2: "6E6A63",   // gris chaud : textes secondaires
    accent3: "B8862B",   // ocre : vérifié dans le journal (jaune du tableur)
    accent4: "4A6FA5",   // bleu : même séance, à valider
    accent5: "5E8C61",   // vert : vu sur le négatif
    accent6: "A9A49A",
    hlink: "C8262B", folHlink: "8A1C20",
  },
};
const HEX = THEME.colors;
const TEINTE = { journal: "FFF4D6", seance: "E3ECF7", visuel: "E6F2E6" };   // mêmes fonds que le tableur
const TRAIT = { rouge: "C8262B", bleu: "3668BE", ocre: "A87410" };            // couleurs des images de correspondances
const W = 13.333, M = 0.6, LARGEUR = W - 2 * M;
const BANDE = 7.12, HBANDE = 0.38;       // bandeau du bas
const Y0 = 1.3, YB = 6.9;                // zone de contenu

const fr = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u202f");   // 2 215 avec espace fine
const pct = (x, d = 0) => `${(100 * x).toFixed(d).replace(".", ",")}\u00a0%`;
const virgule = (v) => String(v).replace(".", ",");

// dimensions d'une image JPEG ou PNG, pour garder les proportions
function taille(fichier) {
  const b = fs.readFileSync(fichier);
  if (b.readUInt32BE(0) === 0x89504e47) return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
  let i = 2;
  while (i < b.length) {
    const m = b[i + 1], l = b.readUInt16BE(i + 2);
    if (m >= 0xc0 && m <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(m)) return { w: b.readUInt16BE(i + 7), h: b.readUInt16BE(i + 5) };
    i += 2 + l;
  }
  throw new Error("taille introuvable : " + fichier);
}

// logos fournis par l'équipe : Archives d'abord, pictorIA ensuite, les autres après
const DOSSIER_LOGOS = path.join(ICI, "logos");
const rang = (f) => (/archive/i.test(f) ? 0 : /pictor/i.test(f) ? 1 : 2);
const LOGOS = fs.existsSync(DOSSIER_LOGOS)
  ? fs.readdirSync(DOSSIER_LOGOS).filter((f) => /\.(png|jpe?g)$/i.test(f))
    .sort((a, b) => rang(a) - rang(b) || a.localeCompare(b)).map((f) => path.join(DOSSIER_LOGOS, f))
  : [];
const LOGO_COIN = LOGOS.find((f) => /pictor/i.test(path.basename(f)));
const COIN = LOGO_COIN ? [{ image: { path: LOGO_COIN, ...cadreLogo(LOGO_COIN, W - M - 1.85, 0.3, 1.85, 0.55, true) } }] : [];   // logo en haut à droite

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Rendre leur légende aux photos du Petit Parisien";
pres.author = "Équipe Le Petit Parisien, hackathon pictorIA";
pres.subject = "Hackathon pictorIA, décembre 2026";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

// ---------------------------------------------------------------- dispositions
pres.defineSlideMaster({
  title: "CONTENU",
  background: { color: HEX.lt1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.3, w: 10.2, h: 0.75, fontSize: 28,
      color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { rect: { x: 0, y: BANDE, w: W, h: HBANDE, fill: { color: HEX.dk2 } } },
    { text: { text: "Hackathon pictorIA", options: { x: M, y: BANDE, w: 4, h: HBANDE, fontSize: 10, bold: true,
      color: HEX.lt1, valign: "middle", margin: 0 } } },
    ...COIN,
  ],
  slideNumber: { x: W - M - 0.6, y: BANDE + 0.08, w: 0.6, h: 0.22, fontSize: 10, color: HEX.lt1, align: "right" },
});
pres.defineSlideMaster({
  title: "TITRE",
  background: { color: HEX.lt1 },
  objects: [
    { line: { x: 3.67, y: 2.75, w: 6.0, h: 0, line: { color: HEX.dk2, width: 0.75 } } },
    { placeholder: { options: { name: "title", type: "title", x: 1.67, y: 2.95, w: 10.0, h: 1.4, fontSize: 32,
      color: C.text1, valign: "middle", align: "center", margin: 0 }, text: "" } },
    { line: { x: 3.67, y: 4.55, w: 6.0, h: 0, line: { color: HEX.dk2, width: 0.75 } } },
    { placeholder: { options: { name: "body", type: "body", x: 1.67, y: 4.8, w: 10.0, h: 1.2, fontSize: 16,
      color: C.accent2, valign: "top", align: "center", margin: 0 }, text: "" } },
    { rect: { x: 0, y: BANDE, w: W, h: HBANDE, fill: { color: HEX.dk2 } } },
    { text: { text: "Hackathon pictorIA", options: { x: M, y: BANDE, w: 4, h: HBANDE, fontSize: 10, bold: true,
      color: HEX.lt1, valign: "middle", margin: 0 } } },
    ...COIN,
  ],
});

// ---------------------------------------------------------------- aides
function cadreLogo(fichier, x, y, w, h, droite) {
  const t = taille(fichier), r = t.w / t.h;
  let iw = w, ih = w / r;
  if (ih > h) { ih = h; iw = h * r; }
  return { x: droite ? x + w - iw : x, y: y + (h - ih) / 2, w: iw, h: ih };
}
function image(slide, nom, x, y, w, h, opts = {}) {
  // l'image tient dans la boîte, proportions gardées ; calée en haut à gauche sauf demande
  const t = taille(IMG(nom));
  const r = t.w / t.h;
  let iw = w, ih = w / r;
  if (ih > h) { ih = h; iw = h * r; }
  const dx = opts.centrer ? (w - iw) / 2 : opts.droite ? w - iw : 0, dy = opts.centrerV ? (h - ih) / 2 : opts.bas ? h - ih : 0;
  slide.addImage({ path: IMG(nom), x: x + dx, y: y + dy, w: iw, h: ih, altText: opts.alt || nom, objectName: opts.nom || nom });
  return { x: x + dx, y: y + dy, w: iw, h: ih };
}
// typographie française : espaces insécables dans les guillemets, devant « % » et « : », entre jour et mois
function nb(t) {
  return t.replace(/« /g, "«\u00a0").replace(/ »/g, "\u00a0»").replace(/ %/g, "\u00a0%").replace(/ :/g, "\u00a0:")
    .replace(/n° /g, "n°\u00a0").replace(/N° /g, "N°\u00a0")
    .replace(/(\d) (janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)/g, "$1\u00a0$2")
    .replace(/(\d) (\$|h )/g, "$1\u00a0$2").replace(/Petit Parisien/g, "Petit\u00a0Parisien");
}
const nbs = (c) => (typeof c === "string" ? nb(c) : c.map((r) => ({ ...r, text: nb(r.text) })));
function texte(slide, contenu, opts) {
  slide.addText(nbs(contenu), { isTextBox: true, margin: 0, valign: "top", color: C.text1, fontSize: 16, ...opts });
}
function chiffre(slide, grand, legende, x, y, w, opts = {}) {
  const hg = opts.hGrand || 1.0;
  texte(slide, grand, { x, y, w, h: hg, fontSize: opts.taille || 60, bold: true, color: opts.couleur || C.text1,
    valign: "bottom", objectName: "chiffre " + grand });
  texte(slide, legende, { x, y: y + hg + 0.08, w, h: opts.hLegende || 0.9, fontSize: opts.tailleLegende || 16,
    color: C.text2, objectName: "légende " + grand });
}
// flèche du modèle : un trait gris terminé par un triangle rouge
function fleche(slide, x, y, w) {
  slide.addShape(pres.ShapeType.line, { x, y, w: w - 0.3, h: 0, line: { color: HEX.accent6, width: 1 }, objectName: "trait" });
  slide.addShape(pres.ShapeType.triangle, { x: x + w - 0.42, y: y - 0.15, w: 0.5, h: 0.3, rotate: 90,
    fill: { color: C.accent1 }, line: { type: "none" }, objectName: "flèche" });
}
function legende(slide, t, x, y, w, opts = {}) {
  texte(slide, t, { x, y, w, h: opts.h || 0.4, fontSize: opts.taille || 13, color: opts.couleur || C.accent2,
    bold: !!opts.gras, align: opts.align || "left", objectName: "légende" });
}
// une diapositive de contenu ; la source va dans les notes (et sur la diapositive des sources)
function diapo(titre, section, source, notes) {
  const s = pres.addSlide({ masterName: "CONTENU", sectionTitle: section });
  s.addText(nb(titre), { placeholder: "title" });
  const n = [notes, source ? "Source : " + source + "." : null].filter(Boolean).join("\n\n");
  if (n) s.addNotes(n);
  return s;
}
function logos(slide, y, h) {
  // le logo pictorIA est déjà en haut à droite (disposition) : ici les autres partenaires
  const autres = LOGOS.filter((f) => f !== LOGO_COIN);
  if (!autres.length) {   // en attendant leurs fichiers : les noms en toutes lettres
    texte(slide, LOGO_COIN ? "Archives nationales" : "Archives nationales  |  pictorIA (Huma-Num)", { x: M, y, w: LARGEUR, h,
      fontSize: 18, color: C.accent2, align: "center", valign: "middle", objectName: "partenaires" });
    return;
  }
  const ecart = 0.6;
  const tailles = autres.map((f) => { const t = taille(f); return Math.min(h * t.w / t.h, 3.4); });
  let x = (W - tailles.reduce((a, b) => a + b, 0) - ecart * (autres.length - 1)) / 2;
  autres.forEach((f, i) => {
    slide.addImage({ path: f, ...cadreLogo(f, x, y, tailles[i], h), altText: "Logo " + path.basename(f).replace(/\.\w+$/, ""),
      objectName: "logo " + path.basename(f) });
    x += tailles[i] + ecart;
  });
}
// les 402 lignes de l'inventaire, une case par négatif, dans l'ordre des numéros
const EN = (liste) => new Set(liste);
const DATES = EN(L.dates_inventaire), PUBLIES = EN(L.publies), SEANCE = EN(L.seance), ABSENTES = EN(L.absentes);
function grille(slide, x, y, colonnes, cote, couleur) {
  const ecart = cote * 0.28;
  for (let n = 1; n <= L.total; n++) {
    const i = n - 1;
    const c = ABSENTES.has(n) ? null : couleur(n);
    slide.addShape(pres.ShapeType.rect, {
      x: x + (i % colonnes) * (cote + ecart), y: y + Math.floor(i / colonnes) * (cote + ecart), w: cote, h: cote,
      fill: c ? { color: c } : undefined, line: c ? { type: "none" } : { color: HEX.accent6, width: 0.75 },
      objectName: `négatif ${n}`,
    });
  }
}
const GRIS = "DEDAD3";
function pastille(slide, x, y, couleur, libelle, w = 3.2) {
  slide.addShape(pres.ShapeType.rect, { x, y: y + 0.08, w: 0.22, h: 0.22, fill: couleur ? { color: couleur } : undefined,
    line: couleur ? { type: "none" } : { color: HEX.accent6, width: 0.75 }, objectName: "pastille " + libelle });
  texte(slide, libelle, { x: x + 0.38, y, w, h: 0.4, fontSize: 15, valign: "middle", objectName: "légende " + libelle });
}
// cinq cases côte à côte, celles « en cours » encadrées en rouge (le fil rouge du modèle)
function cases(slide, liste, enCours, y = 2.4, h = 2.5) {
  const w = 2.05, ecart = (LARGEUR - 5 * w) / 4;
  liste.forEach(([nom, detail], i) => {
    const x = M + i * (w + ecart), actif = enCours.includes(i);
    slide.addShape(pres.ShapeType.rect, { x, y, w, h, fill: { color: actif ? C.background1 : C.background2 },
      line: { color: HEX.accent6, width: 0.75 }, objectName: "case " + nom });
    texte(slide, `${i + 1}`, { x: x + 0.2, y: y + 0.2, w: 0.6, h: 0.45, fontSize: 18, bold: true,
      color: actif ? C.accent1 : C.accent6, objectName: "numéro " + nom });
    texte(slide, nom, { x: x + 0.15, y: y + 0.8, w: w - 0.3, h: 0.5, fontSize: 19, bold: true, align: "center",
      color: C.text1, objectName: "nom " + nom });
    texte(slide, detail, { x: x + 0.18, y: y + 1.4, w: w - 0.36, h: h - 1.5, fontSize: 13, align: "center",
      color: C.text2, objectName: "détail " + nom });
    if (actif) slide.addShape(pres.ShapeType.rect, { x: x - 0.1, y: y - 0.1, w: w + 0.2, h: h + 0.2,
      line: { color: HEX.accent1, width: 1.5 }, objectName: "cadre " + nom });
  });
}
function liste(s, items, x, y0, w, pas = 1.0, taillePolice = 19) {
  items.forEach((t, k) => {
    const y = y0 + k * pas;
    s.addShape(pres.ShapeType.rect, { x, y: y + 0.12, w: 0.15, h: 0.15, fill: { color: C.accent1 }, line: { type: "none" }, objectName: "repère" });
    texte(s, t, { x: x + 0.42, y, w: w - 0.42, h: pas - 0.1, fontSize: taillePolice, objectName: "point " + (k + 1) });
  });
}

// ================================================================ 1. titre
pres.addSection({ title: "Le problème" });
{
  const s = pres.addSlide({ masterName: "TITRE", sectionTitle: "Le problème" });
  logos(s, 0.75, 1.3);
  s.addText(nb("Rendre leur légende aux photos du Petit Parisien"), { placeholder: "title" });
  s.addText(nb("Hackathon pictorIA, décembre 2026\nNégatifs sur verre de l'automne 1940, Archives nationales"), { placeholder: "body" });
  s.addNotes("Nous avons travaillé sur un lot de négatifs du Petit Parisien conservés aux Archives nationales. " +
    "Question de départ : peut-on retrouver ce que montrent ces photos, et le prouver ?");
}

// ================================================================ 2. le lot
{
  const s = diapo(`${K.negatifs} photos sur verre`, "Le problème", "Archives nationales, fonds du Petit Parisien (11AR), lot 1",
    "Le lot 1 du fonds 11AR : 401 négatifs sur verre des photographes du journal, automne 1940.");
  const i = image(s, "mosaique.jpg", M, Y0 + 0.1, LARGEUR, 4.8, { centrer: true, alt: "Mosaïque de 72 négatifs restaurés du lot" });
  texte(s, "Les négatifs des photographes du journal, automne 1940", { x: M, y: i.y + i.h + 0.2, w: LARGEUR, h: 0.45, fontSize: 18,
    color: C.text2, align: "center" });
}

// ================================================================ 3. l'inventaire
{
  const s = diapo("Ce que dit l'inventaire", "Le problème", "Archives nationales, inventaire du lot 1 (11AR)",
    `${K.inventaire_generique} lignes sur ${K.negatifs} portent cette seule mention : pas de sujet, pas de nom, pas de lieu. ` +
    `Seuls ${K.inventaire_date} négatifs sont datés (en rouge). Une case par négatif, dans l'ordre des numéros ; la case vide est le n° 302, absent du lot livré.`);
  texte(s, "« Prise de vue des photographes du Petit Parisien »", { x: M, y: 1.55, w: 4.5, h: 1.3, fontSize: 22, italic: true,
    objectName: "citation inventaire" });
  chiffre(s, `${K.inventaire_generique} sur ${K.negatifs}`, "négatifs ne portent que cette mention", M, 2.85, 4.5, { taille: 40, hGrand: 0.8 });
  chiffre(s, String(K.inventaire_date), "seulement sont datés (en rouge)", M, 4.55, 4.5, { taille: 40, hGrand: 0.8, couleur: C.accent1 });
  grille(s, 5.5, Y0 + 0.3, 24, 0.21, (n) => (DATES.has(n) ? HEX.accent1 : GRIS));
}

// ================================================================ 4. publiées
{
  const s = diapo("Pourtant, beaucoup ont été publiées", "Le problème",
    "Le Petit Parisien, 5 novembre 1940, page 1 (Gallica, BnF) ; Archives nationales, 11AR, négatif n° 380",
    "Le journal de l'époque est numérisé sur Gallica. Ici, la une du 5 novembre 1940 : la photo encadrée en rouge est le négatif n° 380.");
  const h = YB - Y0 - 0.5;
  const a = image(s, "380_page.jpg", M + 0.4, Y0, 4.5, h, { alt: "Une du Petit Parisien du 5 novembre 1940, la photo encadrée en rouge" });
  fleche(s, a.x + a.w + 0.4, Y0 + h / 2, 1.4);
  const b = image(s, "380_restaure.jpg", a.x + a.w + 2.2, Y0, W - M - (a.x + a.w + 2.2), h, { centrerV: true,
    alt: "Le négatif n° 380 restauré" });
  legende(s, "La une du 5 novembre 1940", a.x, a.y + a.h + 0.1, a.w, { align: "center" });
  legende(s, "Le négatif n° 380, aux Archives nationales", b.x, b.y + b.h + 0.1, b.w, { align: "center" });
}

// ================================================================ 5. objectif
{
  const s = diapo("Notre objectif", "Le problème", "Archives nationales, 11AR, négatif n° 278",
    "Une description par négatif, et pour chaque fait, la phrase du journal qui le prouve. Ce qui n'est pas prouvé reste vide.");
  texte(s, "Une description pour chaque négatif", { x: M, y: 2.2, w: 6.2, h: 1.4, fontSize: 32, bold: true, valign: "bottom" });
  texte(s, "et, pour chaque fait, la phrase qui le prouve", { x: M, y: 3.75, w: 6.2, h: 1.0, fontSize: 22, color: C.accent1 });
  image(s, "278_restaure.jpg", 7.3, Y0, W - M - 7.3, YB - Y0, { centrerV: true, droite: true, alt: "Négatif n° 278 restauré" });
}

// ================================================================ 6. projet général, avec les outils
pres.addSection({ title: "La méthode" });
{
  const s = diapo("Projet général", "La méthode", "Méthode et code de l'équipe (pipeline.py)",
    "Cinq étapes, enchaînées par une seule commande (pipeline.py). Sous chaque étape, les outils utilisés.");
  cases(s, [["Collecter", "API Gallica (BnF) : pages et OCR ALTO"], ["Structurer", "Arkindex : illustrations découpées, OCR LightOn"],
    ["Retrouver", "DINOv2 pour trier, puis SIFT et RANSAC (OpenCV)"], ["Décrire", "Claude, citations vérifiées dans les OCR"],
    ["Livrer", "Tableur des Archives, page de relecture"]], [], 2.3, 2.7);
  texte(s, "Une seule commande relance tout ce qui manque : python code/pipeline.py", { x: M, y: 5.6, w: LARGEUR, h: 0.5, fontSize: 16,
    color: C.accent2, align: "center" });
}

// ================================================================ 7. collecter et structurer
{
  const s = diapo("Collecter le journal, le découper dans Arkindex", "La méthode",
    "Gallica, BnF, via l'API openapi.bnf.fr ; Arkindex, plateforme pictorIA (Huma-Num)",
    `${K.numeros} numéros, du 8 octobre au 31 décembre 1940, avec leur texte (OCR ALTO), téléchargés par l'API officielle de la BnF. ` +
    `Chaque page est envoyée dans Arkindex ; ${fr(K.illustrations_decoupees)} illustrations sont repérées par leur cadre et découpées.`);
  const w = (LARGEUR - 0.6) / 2, h = 3.55;
  const a = image(s, "gallica_haut.jpg", M, Y0 + 0.1, w, h, { alt: "Haut de la une du 5 novembre 1940, sur Gallica" });
  const b = image(s, "arkindex_page.jpg", M + w + 0.6, Y0 + 0.1, w, h, { alt: "La même page dans Arkindex, illustrations encadrées" });
  chiffre(s, `${K.numeros} numéros`, `${K.pages} pages téléchargées sur Gallica`, a.x, a.y + a.h + 0.05, a.w, { taille: 34, hGrand: 0.7 });
  chiffre(s, fr(K.illustrations_decoupees), "illustrations découpées dans Arkindex", b.x, b.y + b.h + 0.05, b.w, { taille: 34, hGrand: 0.7 });
}

// ================================================================ 8. retrouver, étape 1 : trier
{
  const c = CO.candidats_380;
  const s = diapo("Retrouver le négatif, étape 1 : trier", "La méthode",
    "Le Petit Parisien, 5 novembre 1940 (Gallica, BnF) ; Archives nationales, 11AR ; modèle DINOv2 (Meta)",
    "DINOv2 donne à chaque image une empreinte. Pour chaque illustration, on garde les 10 négatifs aux empreintes les plus proches " +
    "(ici les 6 premiers, avec leur ressemblance). Le bon négatif est souvent premier, mais pas toujours : d'où l'étape 2.");
  // en haut : l'illustration et le principe ; en bas : les 6 négatifs les plus proches, le bon encadré en rouge
  const a = image(s, "380_journal.jpg", M, Y0 + 0.1, LARGEUR / 6, 2.1, { centrer: true, alt: "Illustration du 5 novembre 1940" });   // au-dessus du 1er candidat
  texte(s, "L'illustration du journal reçoit une empreinte (DINOv2), comparée à celles des 401 négatifs",
    { x: a.x + a.w + 0.6, y: a.y + 0.35, w: W - M - (a.x + a.w + 0.6), h: 0.9, fontSize: 19, bold: true });
  texte(s, "On garde les 10 plus proches ; ici les 6 premiers, avec leur ressemblance", { x: a.x + a.w + 0.6, y: a.y + 1.25,
    w: W - M - (a.x + a.w + 0.6), h: 0.6, fontSize: 16, color: C.text2 });
  const yb = a.y + a.h + 0.35;
  s.addShape(pres.ShapeType.line, { x: a.x + a.w / 2, y: a.y + a.h + 0.05, w: 0, h: 0.12, line: { color: HEX.accent6, width: 1 },
    objectName: "trait" });
  s.addShape(pres.ShapeType.triangle, { x: a.x + a.w / 2 - 0.2, y: a.y + a.h + 0.15, w: 0.4, h: 0.15, rotate: 180,
    fill: { color: C.accent1 }, line: { type: "none" }, objectName: "flèche" });
  const b = image(s, c.fichier, M, yb, LARGEUR, YB - yb - 0.6, { centrer: true, alt: "Les 6 négatifs les plus ressemblants, le bon encadré en rouge" });
  const pas = b.w / c.scores.length;
  c.scores.forEach((v, k) => {
    legende(s, `n° ${c.numeros[k]} : ${virgule(v.toFixed(2))}`, b.x + k * pas, b.y + b.h + 0.1, pas,
      { align: "center", taille: 14, couleur: c.valides[k] ? C.accent1 : C.accent2, gras: c.valides[k] });
  });
}

// ================================================================ 9. retrouver, étape 2 : confirmer
{
  const p = CO.paire_380;
  const s = diapo("Retrouver le négatif, étape 2 : confirmer", "La méthode",
    "Le Petit Parisien, 5 novembre 1940 (Gallica, BnF) ; Archives nationales, 11AR, négatif n° 380 ; OpenCV (SIFT, RANSAC)",
    `Des points caractéristiques (SIFT) sont cherchés dans les deux images, puis RANSAC garde ceux qui s'accordent sur un même ` +
    `déplacement : ici ${p.points} points communs (un échantillon est tracé). Ce déplacement donne aussi le cadre du journal sur le négatif, en rouge.`);
  const i = image(s, p.fichier, M, Y0, LARGEUR, 3.75, { centrer: true, alt: "Points communs entre l'illustration et le négatif n° 380" });
  legende(s, "Dans le journal", i.x, i.y + i.h + 0.06, i.w * p.illustration_w, { align: "center" });
  legende(s, "Négatif n° 380 : en rouge, la partie imprimée", i.x + i.w * p.illustration_w, i.y + i.h + 0.06, i.w * (1 - p.illustration_w),
    { align: "center" });
  texte(s, "Comment : on repère des centaines de points remarquables (coins, contrastes) dans chaque image, on les apparie, puis on ne garde " +
    "que ceux qui se déplacent tous de la même façon. S'il en reste assez, c'est la même photo, et ce déplacement place le cadre du journal sur le négatif.",
    { x: M + 0.4, y: 5.55, w: LARGEUR - 0.8, h: 0.75, fontSize: 15, color: C.text2, align: "center" });
  texte(s, `${p.points} points communs : c'est la même photo`, { x: M, y: 6.38, w: LARGEUR, h: 0.45, fontSize: 18, bold: true, align: "center" });
}

// ================================================================ 10. le montage aux vélos
{
  const m = CO.montage, n = m.negatifs;
  const s = diapo("Un montage, trois négatifs retrouvés", "La méthode",
    "Le Petit Parisien, 13 octobre 1940, page 1 (Gallica, BnF) ; Archives nationales, 11AR, négatifs n° 29, 30 et 31",
    "Le journal a composé cette image avec plusieurs photos : la foule en fond (n° 29), le cheval découpé et collé devant (n° 31), " +
    `le garage à vélos en bas (n° 30). Chaque partie est retrouvée séparément : ${n["29"].points}, ${n["31"].points} et ${n["30"].points} points communs. ` +
    "Les deux femmes, à droite, ne correspondent à aucun négatif du lot.");
  const i = image(s, m.fichier, M, Y0, LARGEUR, YB - Y0 - 0.45, { centrer: true, alt: "Montage du 13 octobre 1940 relié à ses trois négatifs" });
  const sous = (k, t, couleur) => legende(s, t, i.x + n[k].x * i.w, i.y + (n[k].y + n[k].h) * i.h + 0.04, n[k].w * i.w,
    { align: "center", couleur, gras: true, taille: 13 });
  sous("31", "N° 31 : le cheval, collé au premier plan", TRAIT.rouge);
  sous("29", "N° 29 : la foule, en fond", TRAIT.bleu);
  sous("30", "N° 30 : le garage à vélos", TRAIT.ocre);
  legende(s, "Les deux femmes : aucun négatif du lot", i.x + m.montage.x * i.w, i.y + i.h + 0.04, m.montage.w * i.w,
    { align: "center", taille: 13 });
}

// ================================================================ 10 bis. deux photos fondues en une
{
  const m = CO.montage_cross, n = m.negatifs;
  const s = diapo("Deux photos fondues en une", "La méthode",
    "Le Petit Parisien, 4 novembre 1940, page 1 (Gallica, BnF) ; Archives nationales, 11AR, négatifs n° 347 et 350",
    "Cross cyclo-pédestre de Roissy-en-France, une du 4 novembre 1940. Légende : « En haut : l'imposant passage du peloton dans un " +
    "terrain labouré. Au centre : le vainqueur Robert Oubron (à gauche) et Harmand, portés en triomphe après l'arrivée ». " +
    "Le journal a fondu les deux photos en une seule image, sans bord visible : les coureurs portés en triomphe sont découpés et posés " +
    `devant le peloton. Les deux négatifs sont retrouvés : ${n["347"].points} et ${n["350"].points} points communs.`);
  const i = image(s, m.fichier, M, Y0, LARGEUR, YB - Y0 - 0.45, { centrer: true, alt: "Montage du 4 novembre 1940 relié aux négatifs n° 347 et 350" });
  const sous = (k, t, couleur) => legende(s, t, i.x + n[k].x * i.w, i.y + (n[k].y + n[k].h) * i.h + 0.04, n[k].w * i.w,
    { align: "center", couleur, gras: true, taille: 13 });
  sous("347", "N° 347 : le peloton, en haut", TRAIT.bleu);
  sous("350", "N° 350 : les vainqueurs, posés devant", TRAIT.rouge);
  legende(s, "Une seule image imprimée, sans bord visible entre les deux photos", i.x + m.montage.x * i.w, i.y + i.h + 0.04,
    m.montage.w * i.w, { align: "center", taille: 13 });
}

// ================================================================ 11. 108 retrouvés
{
  const sim = K.similarite;
  const s = diapo(`${sim.originaux_retrouves} négatifs retrouvés dans le journal`, "La méthode", "Gallica, BnF ; Archives nationales, 11AR",
    `${sim.originaux_retrouves} négatifs publiés, ${sim.paires_validees} publications en tout, dont ${sim.illustrations_montages} montages. ` +
    `Contrôle : ${K.dates_archivistes.bon_jour} des ${K.dates_archivistes.datees} négatifs datés par les archivistes sont retrouvés au bon jour.`);
  chiffre(s, String(sim.originaux_retrouves), `négatifs sur ${K.negatifs}, retrouvés imprimés`, M, 1.6, 4.4, { taille: 96, hGrand: 1.5 });
  chiffre(s, `${K.dates_archivistes.bon_jour} sur ${K.dates_archivistes.datees}`, "dates des archivistes retrouvées au bon jour",
    M, 4.0, 4.4, { taille: 34, hGrand: 0.7 });
  texte(s, `dont ${sim.illustrations_montages} montages de plusieurs photos`, { x: M, y: 5.6, w: 4.4, h: 0.5, fontSize: 16, color: C.text2 });
  grille(s, 5.5, Y0 + 0.3, 24, 0.21, (n) => (PUBLIES.has(n) ? HEX.accent3 : GRIS));
}

// ================================================================ 12. du journal au négatif restauré
{
  const s = diapo("Du journal au négatif restauré", "La méthode",
    "Le Petit Parisien, 5 novembre 1940 (Gallica, BnF) ; Archives nationales, 11AR, négatif n° 380",
    "L'image imprimée, puis le négatif retrouvé avec la partie gardée par le journal, puis le négatif restauré (recadrage, contraste) : " +
    "c'est cette dernière image que Claude décrit, avec l'article autour.");
  const w = 3.45, h = 4.5, y = Y0 + 0.4, pas = (LARGEUR - 3 * w) / 2;
  [["380_journal.jpg", "Dans le journal"], ["380_zone.jpg", "Le négatif : en rouge, la partie gardée"],
    ["380_restaure.jpg", "Le négatif restauré"]].forEach(([f, l], k) => {
    const x = M + k * (w + pas);
    const i = image(s, f, x, y, w, h, { centrer: true, centrerV: true, alt: l });
    legende(s, l, x, i.y + i.h + 0.12, w, { align: "center" });
    if (k < 2) fleche(s, x + w + 0.12, y + h / 2, pas - 0.24);
  });
}

// ================================================================ 13. une fiche, des citations
{
  const s = diapo("Chaque fait vient avec sa citation", "La méthode", "Le Petit Parisien, 5 novembre 1940, page 1 (Gallica, BnF)",
    "Pour la photo n° 380 : les noms viennent de la légende, l'événement du titre. L'article situe la confrontation, pas la prise de vue : " +
    "le lieu reste vide.");
  image(s, "380_restaure.jpg", M, Y0, 4.3, YB - Y0, { centrerV: true, alt: "Négatif n° 380 restauré" });
  const x = 5.4, w = W - M - x;
  [["Personnes", "Mmes Roblot et Dedon", "« Deux malades : Mmes Roblot (à gauche) et Dedon »"],
    ["Événement", "L'affaire d'Orsay", "« L'affaire d'Orsay. Accusées à nouveau, les infirmières nient »"],
    ["Lieu", "vide", "l'article situe la confrontation, pas la prise de vue"]].forEach(([champ, valeur, preuve], k) => {
    const y = 1.65 + k * 1.65;
    texte(s, champ, { x, y, w: 1.8, h: 0.45, fontSize: 14, color: C.accent2, objectName: "champ " + champ });
    texte(s, valeur, { x: x + 1.9, y, w: w - 1.9, h: 0.5, fontSize: 22, bold: true,
      color: valeur === "vide" ? C.accent6 : C.text1, objectName: "valeur " + champ });
    texte(s, preuve, { x: x + 1.9, y: y + 0.55, w: w - 1.9, h: 0.75, fontSize: 15, italic: valeur !== "vide",
      color: C.text2, objectName: "preuve " + champ });
  });
}

// ================================================================ 14. pas de preuve, pas de fait
{
  const s = diapo("Pas de preuve, pas de fait", "La méthode", "Le Petit Parisien, 26 octobre 1940, page 1 (Gallica, BnF) ; négatif n° 236",
    "Le titre dit « M. Pierre Laval à Paris », mais la légende de cette vue (cadre bleu) dit seulement « le vice-président du Conseil ». " +
    "Le contrôle retire le nom de la fiche et la signale à l'archiviste : dans le doute, on laisse vide.");
  const i = image(s, "236_montage.jpg", M, Y0, 7.3, YB - Y0, { centrerV: true,
    alt: "Montage de trois vues titré « M. Pierre Laval à Paris », la vue du négatif n° 236 encadrée en bleu" });
  const x = i.x + i.w + 0.6, w = W - M - x;
  texte(s, [{ text: "Pierre Laval", options: { strike: "sngStrike" } }], { x, y: 2.0, w, h: 0.7, fontSize: 32, bold: true,
    color: C.accent1, objectName: "nom retiré" });
  texte(s, "La légende de cette vue dit seulement « le vice-président du Conseil ».", { x, y: 2.9, w, h: 1.2, fontSize: 17, color: C.text2 });
  texte(s, "Nom retiré, fiche signalée à l'archiviste.", { x, y: 4.3, w, h: 0.9, fontSize: 17, bold: true });
}

// ================================================================ 15. OCR
{
  const o = K.ocr_legendes, a = K.ocr_arkindex;
  const s = diapo("L'OCR d'Arkindex lit cinq fois mieux", "La méthode", "OCR Gallica (ALTO) ; LightOn sur Arkindex, ferme GPU pictorIA",
    "À gauche : caractères faux sur les légendes de 20 photos, comparées à une transcription faite à la main. " +
    `À droite : les ${a.citations} citations des fiches, cherchées dans l'OCR LightOn de leur zone et dans celui de Gallica. ` +
    "Une citation retrouvée dans un OCR ne dépend pas de la lecture de Claude.");
  texte(s, "Caractères faux dans les légendes", { x: M, y: Y0 + 0.2, w: 6.5, h: 0.45, fontSize: 16, color: C.accent2 });
  const x0 = M + 2.5, wz = 3.2, max = 42, hb = 0.7;
  [["OCR Gallica", o.gallica, GRIS], ["LightOn, Arkindex", o.lighton, HEX.accent1], ["Lecture par Claude", o.claude, HEX.accent6]]
    .forEach(([nom, v, couleur], k) => {
      const y = 2.3 + k * 1.2;
      texte(s, nom, { x: M, y, w: 2.4, h: hb, fontSize: 16, valign: "middle", objectName: "moteur " + nom });
      s.addShape(pres.ShapeType.rect, { x: x0, y, w: (v / max) * wz, h: hb, fill: { color: couleur }, line: { type: "none" },
        objectName: "barre " + nom });
      texte(s, `${virgule(v)}\u00a0%`, { x: x0 + (v / max) * wz + 0.15, y, w: 1.3, h: hb, fontSize: 20, bold: true, valign: "middle",
        objectName: "valeur " + nom });
    });
  const xr = 8.3, wr = W - M - xr;
  chiffre(s, pct(a.lighton / a.citations), `des citations retrouvées dans l'OCR LightOn (Gallica : ${pct(a.gallica / a.citations)})`,
    xr, 1.55, wr, { taille: 60, hGrand: 1.0, couleur: C.accent1, hLegende: 0.8 });
  chiffre(s, pct(a.lighton_ou_gallica / a.citations), "appuyées par un OCR, sans dépendre de Claude", xr, 3.85, wr,
    { taille: 60, hGrand: 1.0, hLegende: 0.8 });
}

// ================================================================ 16. espace vectoriel
{
  const c = CO.carte;
  const s = diapo("Ranger les photos dans un espace", "La méthode", "Archives nationales, 11AR ; empreintes DINOv2, projection t-SNE",
    `Chaque négatif devient un vecteur de ${c.dimensions} nombres (son empreinte DINOv2), ramené à 2 dimensions par t-SNE et posé à sa place : ` +
    "les photos qui se ressemblent tombent côte à côte. Les axes n'ont pas de sens en eux-mêmes, seules les distances comptent. " +
    `Même couleur de cadre : même séance probable (numéros à 2 près et images proches) : ${c.groupes} séances, ${c.negatifs_groupes} négatifs, ` +
    `16 justes sur 18 au contrôle. En rouge, les n° 344 et 345 (même course, ressemblance ${virgule(c.cosinus_344_345)}). ` +
    `Pour la lisibilité, seuls ${c.affiches} négatifs sont affichés en image : les publiés et ceux d'une séance ; les autres sont des points gris.`);
  // à gauche : une photo devient un vecteur
  const wg = 2.9;
  const a = image(s, "345_restaure.jpg", M, Y0 + 0.2, wg, 1.9, { centrer: true, alt: "Négatif n° 345" });
  s.addShape(pres.ShapeType.line, { x: M + wg / 2, y: a.y + a.h + 0.08, w: 0, h: 0.25, line: { color: HEX.accent6, width: 1 }, objectName: "trait" });
  s.addShape(pres.ShapeType.triangle, { x: M + wg / 2 - 0.2, y: a.y + a.h + 0.3, w: 0.4, h: 0.15, rotate: 180,
    fill: { color: C.accent1 }, line: { type: "none" }, objectName: "flèche" });
  const v = c.vecteur_345.slice(0, 3).map((x) => (x < 0 ? "\u2212" : "") + virgule(Math.abs(x).toFixed(3)));
  s.addText(`[ ${v.join(" ; ")} ; … ]`, { x: M, y: a.y + a.h + 0.55, w: wg, h: 0.45, fontFace: "Courier New", fontSize: 11, align: "center",
    isTextBox: true, margin: 0, color: C.text1, objectName: "vecteur" });
  texte(s, `${c.dimensions} nombres par photo (DINOv2)`, { x: M, y: a.y + a.h + 1.05, w: wg, h: 0.4, fontSize: 14, color: C.text2, align: "center" });
  texte(s, "Photos proches = vecteurs proches", { x: M, y: a.y + a.h + 1.6, w: wg, h: 0.8, fontSize: 16, bold: true, align: "center" });
  fleche(s, M + wg + 0.1, Y0 + 2.6, 0.6);
  // à droite : l'espace
  const x0 = M + wg + 0.8;
  const i = image(s, c.fichier, x0, Y0, W - M - x0, YB - Y0 - 0.5, { centrerV: true, alt: "Les 401 négatifs placés selon leur empreinte, séances encadrées de la même couleur" });
  const r = c.reperes["344"];
  texte(s, "N° 344 et 345", { x: i.x + r[0] * i.w + 0.25, y: i.y + r[1] * i.h - 0.62, w: 1.15, h: 0.3, fontSize: 12, bold: true,
    color: C.accent1, fill: { color: HEX.lt1 }, objectName: "repère 344 345" });
  legende(s, `Affichés : les ${c.publies} négatifs publiés et les ${c.negatifs_groupes} rangés en séances ; points gris : les autres. ` +
    `Même couleur de cadre = même séance (${c.groupes} séances, 16 justes sur 18).`, i.x, i.y + i.h + 0.08, i.w, { align: "center", taille: 13, h: 0.5 });
}

// ================================================================ 17. même séance
{
  const s = diapo(`${K.excel.seance} négatifs de la même séance`, "La méthode",
    "Le Petit Parisien, 4 novembre 1940 (Gallica, BnF) ; Archives nationales, 11AR, négatifs n° 344 et 345",
    "Un négatif non publié, voisin et ressemblant d'un négatif publié, reprend le reportage, le lieu et la date, marqués « à valider ». " +
    "Jamais les noms : ils décrivent la photo publiée.");
  const h = 3.9, y = Y0 + 0.2, w = 5.2;
  const a = image(s, "344_restaure.jpg", M, y, w, h, { centrerV: true, alt: "Négatif n° 344, publié" });
  fleche(s, a.x + a.w + 0.3, y + h / 2, LARGEUR - 2 * w - 0.6);
  const b = image(s, "345_restaure.jpg", W - M - w, y, w, h, { centrerV: true, alt: "Négatif n° 345, jamais publié" });
  legende(s, "N° 344, publié le 4 novembre 1940", a.x, y + h + 0.1, a.w, { align: "center" });
  legende(s, "N° 345, jamais publié", b.x, y + h + 0.1, b.w, { align: "center" });
  texte(s, "Auteuil, 3 novembre 1940 : à valider", { x: M, y: YB - 0.6, w: LARGEUR, h: 0.5, fontSize: 18, bold: true, align: "center",
    color: C.accent4 });
}

// ================================================================ 18. ce qui se voit
{
  const v = K.visuel;
  const s = diapo("Le reste : seulement ce qui se voit", "La méthode", "Archives nationales, 11AR, négatif n° 199",
    `${v.decrits} négatifs n'ont pas été imprimés. Pour eux, une description de ce qui se voit, sans nom, lieu ni date. ` +
    `Testée sur les photos de référence : ${v.reference_correct} justes sur ${v.reference_total}.`);
  const i = image(s, "199_restaure.jpg", M, Y0, 7.0, YB - Y0, { centrerV: true, alt: "Négatif n° 199 restauré" });
  const x = i.x + i.w + 0.6, w = W - M - x;
  texte(s, `« ${K.exemples.visuel.description} »`, { x, y: 2.0, w, h: 1.7, fontSize: 22, italic: true, valign: "bottom" });
  texte(s, "Ni nom, ni lieu, ni date.", { x, y: 4.0, w, h: 0.5, fontSize: 17, bold: true });
  texte(s, `${v.reference_correct} justes sur ${v.reference_total} sur les photos de référence`, { x, y: 4.55, w, h: 0.8, fontSize: 16,
    color: C.text2 });
}

// ================================================================ 19. le tableur
pres.addSection({ title: "Les résultats" });
{
  const e = K.excel;
  const s = diapo("Le tableur des Archives, complété", "Les résultats", "Inventaire du lot 1 (11AR), complété par l'équipe",
    "Une copie du tableur des Archives nationales : 17 colonnes ajoutées, dont 4 pour la relecture (Relecture Pictoria, Relu par, date, commentaire). " +
    "Chaque case dit d'où vient l'information, par sa couleur et par la colonne « Source et fiabilité ».");
  chiffre(s, String(e.journal + e.seance + e.visuel), "négatifs décrits : tout le lot", M, 1.5, 4.4, { taille: 80, hGrand: 1.3 });
  pastille(s, M, 3.8, HEX.accent3, `${e.journal} vérifiés dans le journal`, 3.8);
  pastille(s, M, 4.35, HEX.accent4, `${e.seance} même séance, à valider`, 3.8);
  pastille(s, M, 4.9, HEX.accent5, `${e.visuel} décrits par ce qui se voit`, 3.8);
  pastille(s, M, 5.45, null, `${e.absente} image absente du lot`, 3.8);
  grille(s, 5.5, Y0 + 0.3, 24, 0.21, (n) => (PUBLIES.has(n) ? HEX.accent3 : SEANCE.has(n) ? HEX.accent4 : HEX.accent5));
}

// ================================================================ 20. une case, une source
{
  const ex = K.exemples;
  const s = diapo("Une case, une source", "Les résultats", "Inventaire du lot 1 (11AR), complété par l'équipe",
    "Trois lignes du tableur. Les couleurs sont celles des cases : jaune pour le journal, bleu pour la séance, vert pour ce qui se voit.");
  const premiere = (t) => t.split(/(?<=\.) /)[0];
  const ent = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 }, fontSize: 13 } });
  const cel = (t, teinte, o = {}) => ({ text: nb(t), options: { fill: { color: teinte }, fontSize: 17, ...o } });
  s.addTable([
    [ent("N°"), ent("Description"), ent("Source")],
    [cel("380", TEINTE.journal, { bold: true }), cel(premiere(ex.journal.description), TEINTE.journal), cel("Journal, cité", TEINTE.journal)],
    [cel("345", TEINTE.seance, { bold: true }), cel("Course de chevaux, même séance que le n° 344 (Auteuil, 3 novembre 1940), à valider", TEINTE.seance),
      cel("Séance, à valider", TEINTE.seance)],
    [cel("199", TEINTE.visuel, { bold: true }), cel(ex.visuel.description, TEINTE.visuel), cel("Vu sur le négatif", TEINTE.visuel)],
  ], { x: M, y: Y0 + 0.3, w: LARGEUR, colW: [0.9, 8.43, 2.8], rowH: [0.45, 1.0, 1.0, 1.0], valign: "middle",
    margin: [0.08, 0.15, 0.08, 0.15], border: { type: "solid", color: HEX.lt1, pt: 2 }, color: HEX.dk1, fontFace: "Arial" });
  texte(s, "Aucune case des archivistes n'est écrasée : 242 cases vides complétées.", { x: M, y: 5.75, w: LARGEUR, h: 0.5,
    fontSize: 16, color: C.text2 });
}

// ================================================================ 20 bis. la page de relecture
{
  const s = diapo("Une page pour confirmer chaque fiche", "Les résultats", "Page de relecture de l'équipe (suivi.py, /valider) ; négatif n° 236",
    "La page de relecture, servie en local. Pour chaque négatif : l'image restaurée, la coupure du journal, la proposition dans les " +
    "couleurs du tableur, les doutes et les alertes du contrôle. Trois choix : valider, corriger un champ, rejeter avec un commentaire. " +
    "Chaque décision est écrite dans le tableur (Relecture Pictoria, Relu par, date, commentaire). Ici le n° 236, signalé par le contrôle.");
  const i = image(s, "relecture_236.jpg", M, Y0, LARGEUR, YB - Y0 - 0.5, { centrer: true,
    alt: "Capture de la page de relecture, négatif n° 236 : image, proposition, boutons Valider et Rejeter" });
  s.addShape(pres.ShapeType.rect, { x: i.x, y: i.y, w: i.w, h: i.h, line: { color: HEX.accent6, width: 0.75 }, objectName: "cadre capture" });
  texte(s, "Valider, corriger ou rejeter : chaque décision est écrite dans le tableur", { x: M, y: i.y + i.h + 0.12, w: LARGEUR, h: 0.4,
    fontSize: 16, color: C.text2, align: "center" });
}

// ================================================================ 21. une commande
{
  const s = diapo("Tout se relance d'une commande", "Les résultats", "Dépôt github.com/LERIOM/Pictoria-LePetitParisien",
    "Dix étapes, chacune avec un test « fait » : relancer ne refait que ce qui manque. La même commande servira pour les lots suivants.");
  const lignes = ["$ python code/pipeline.py", ...K.pipeline.map((l) => " " + l)];
  s.addShape(pres.ShapeType.rect, { x: M, y: Y0, w: LARGEUR, h: YB - Y0, fill: { color: C.text1 }, line: { type: "none" }, objectName: "terminal" });
  // le texte du terminal garde ses espaces : pas de typographie française ici
  s.addText(lignes.map((l, i) => ({ text: l, options: { breakLine: i < lignes.length - 1, color: i === 0 ? HEX.accent6 : "E8E4DC" } })),
    { x: M + 0.4, y: Y0 + 0.2, w: LARGEUR - 0.8, h: YB - Y0 - 0.4, fontFace: "Courier New", fontSize: 15, isTextBox: true, margin: 0,
      valign: "middle", objectName: "état du pipeline" });
}

// ================================================================ 22. mesure et coût
{
  const r = K.reference;
  const cout = Math.round(K.fiches.cout + K.visuel.cout + 2);
  const s = diapo("Fiable, et peu coûteux", "Les résultats",
    "Fiches de référence rédigées par l'équipe ; coût des appels à l'API Claude, compté par les scripts",
    "Avant de lancer la méthode, 20 fiches de référence écrites à la main, citations comprises. Une date ou un lieu laissé vide à raison compte comme juste. " +
    "Une seule affirmation trop large : une légende de montage appliquée à toutes ses vues. " +
    `Coût : fiches ${virgule(K.fiches.cout)} $, descriptions visuelles ${virgule(K.visuel.cout)} $, tests environ 2 $. Le GPU de l'OCR vient de la ferme pictorIA.`);
  const w = LARGEUR / 4;
  [[String(r.date_faux), "date fausse", C.accent1], [String(r.lieu_faux), "lieu faux", C.accent1],
    [String(r.personnes_en_trop), "personne inventée", C.accent1], [`${cout} $`, `pour les ${K.negatifs} négatifs`, C.text1]]
    .forEach(([v, l, couleur], k) => chiffre(s, v, l, M + k * w, 1.7, w - 0.3, { taille: 96, hGrand: 1.6, tailleLegende: 20, couleur }));
  texte(s, `Sur 20 fiches écrites à la main : ${r.personnes_justes} personnes sur ${r.personnes_ref} retrouvées, ` +
    `${r.evenement_correct} événements justes sur ${r.photos}.`, { x: M, y: 4.85, w: LARGEUR, h: 0.5, fontSize: 17, color: C.text2 });
  texte(s, "Environ 7 centimes d'API par négatif.", { x: M, y: 5.45, w: LARGEUR, h: 0.5, fontSize: 17, color: C.text2 });
}

// ================================================================ 23. pour aller plus loin
pres.addSection({ title: "Pour aller plus loin" });
{
  const s = diapo("Pour aller plus loin", "Pour aller plus loin", null,
    "Cinq pistes, de la plus proche à la plus ambitieuse. Et, plus simplement : passer les lots suivants dans le même pipeline, " +
    "écrire les descriptions validées dans les fichiers (IPTC), lancer l'OCR des pages entières (environ 30 h de GPU).");
  cases(s, [["Relire", "les images et les descriptions"], ["Partager", "la méthode avec Impresso"],
    ["Suivre", "une photo d'un journal à l'autre"], ["Comparer", "ce que le journal a coupé"], ["Publier", "les paires journal-négatif"]],
    [0, 1, 2, 3, 4], 2.3, 2.4);
  texte(s, "Et aussi : les lots suivants, les descriptions dans les fichiers (IPTC), l'OCR des pages entières.",
    { x: M, y: 5.45, w: LARGEUR, h: 0.5, fontSize: 16, color: C.accent2, align: "center" });
}

// ================================================================ 24. relire
{
  const s = diapo("Relire les images et les descriptions", "Pour aller plus loin", "Page de relecture (suivi.py, /valider) ; négatif n° 236",
    "La page de relecture est prête. Pour chaque négatif : l'image restaurée, la coupure du journal, la proposition. " +
    "Trois choix : valider, corriger, rejeter avec un commentaire. Les décisions vont dans le tableur. " +
    "Rien de ce qui est marqué « à valider » ne doit être publié sans relecture.");
  const i = image(s, "236_restaure.jpg", M, Y0, 5.9, YB - Y0, { centrerV: true, alt: "Négatif n° 236 restauré, une des fiches signalées" });
  const x = i.x + i.w + 0.7, w = W - M - x;
  texte(s, "Valider, corriger ou rejeter chaque fiche", { x, y: 1.6, w, h: 0.9, fontSize: 24, bold: true, valign: "bottom" });
  liste(s, [`D'abord les 7 fiches signalées et les ${K.excel.seance} séances`, "Puis 20 fiches tirées au sort",
    "Chaque décision est écrite dans le tableur"], x, 2.8, w, 0.75, 17);
  texte(s, "Limites : le négatif n° 302 manque au lot ; le numéro du 8 octobre n'est dans Arkindex qu'en PDF.",
    { x, y: 5.3, w, h: 0.8, fontSize: 14, color: C.accent2 });
}

// ================================================================ 25. impresso
{
  const s = diapo("Partager la méthode avec Impresso", "Pour aller plus loin",
    "impresso, Media Monitoring of the Past (EPFL, Université du Luxembourg) ; Le Petit Parisien, 13 octobre 1940 ; négatifs n° 29 à 31",
    "Impresso explore la presse ancienne suisse et luxembourgeoise et propose déjà une recherche d'images similaires. " +
    "Notre apport : relier une image imprimée, même un montage, aux négatifs d'origine, avec la partie gardée par le journal, " +
    "puis décrire la photo en citant l'article.");
  const i = image(s, CO.montage.fichier, M, Y0 + 0.1, LARGEUR, 3.9, { centrer: true, alt: "Le montage du 13 octobre relié à ses trois négatifs" });
  texte(s, "Impresso cherche déjà des images semblables dans la presse ancienne.", { x: M, y: i.y + i.h + 0.2, w: LARGEUR, h: 0.45,
    fontSize: 17, color: C.text2, align: "center" });
  texte(s, "Notre apport : retrouver les négatifs derrière l'image imprimée, même dans un montage.", { x: M, y: i.y + i.h + 0.7, w: LARGEUR,
    h: 0.45, fontSize: 18, bold: true, align: "center" });
}

// ================================================================ 26. suivre une photo
{
  const s = diapo("Suivre une photo d'un journal à l'autre", "Pour aller plus loin", "Le Petit Parisien, 13 octobre 1940, page 1 (Gallica, BnF)",
    "Les mêmes négatifs ont pu paraître dans d'autres quotidiens de 1940 numérisés sur Gallica. La même comparaison d'images, " +
    "lancée sur ces journaux, montrerait qui a publié quelle photo, quel jour, avec quelle légende.");
  const i = image(s, "029_page.jpg", M, Y0, 5.0, YB - Y0, { alt: "Une du 13 octobre 1940, l'illustration encadrée en rouge" });
  const x = i.x + i.w + 0.8, w = W - M - x;
  texte(s, "Les autres quotidiens de 1940 sont aussi sur Gallica", { x, y: 2.0, w, h: 1.0, fontSize: 24, bold: true, valign: "bottom" });
  texte(s, "Même comparaison d'images, sur leurs illustrations", { x, y: 3.25, w, h: 0.8, fontSize: 17, color: C.text2 });
  texte(s, "Qui a publié quelle photo, quel jour, avec quelle légende", { x, y: 4.2, w, h: 0.8, fontSize: 17, color: C.text2 });
}

// ================================================================ 27. ce que le journal a coupé
{
  const r = INFOS.recadrage;
  const s = diapo("Ce que le journal a coupé", "Pour aller plus loin",
    "Appariements journal-négatif de l'équipe ; Le Petit Parisien, 22 et 11 octobre 1940 (Gallica, BnF) ; négatifs n° 44 et 20",
    `Sur les ${r.publications} publications retrouvées, le journal imprime en médiane ${pct(r.mediane)} de la photo ; ` +
    `${r.moins_de_moitie} en gardent moins de la moitié. En haut, le n° 44 : seul l'homme à son bureau est gardé. En bas, le n° 20 : ` +
    "le journal garde le mur de photos et écarte l'homme qui les regarde. Comparer négatif et image imprimée, c'est voir les choix de la rédaction sous l'Occupation.");
  chiffre(s, pct(r.mediane), "de la photo imprimée, en médiane", M, 1.7, 3.6, { taille: 72, hGrand: 1.2, couleur: C.accent1 });
  texte(s, `${r.moins_de_moitie} publications sur ${r.publications} en gardent moins de la moitié`, { x: M, y: 3.55, w: 3.6, h: 0.9,
    fontSize: 16, color: C.text2 });
  texte(s, "Recadrages, retouches : les choix de la rédaction en 1940", { x: M, y: 4.6, w: 3.6, h: 0.9, fontSize: 17, bold: true });
  const x0 = 4.7, hr = 2.6;
  [["044", 1.3], ["020", 1.3 + hr + 0.15]].forEach(([p, y]) => {
    const a = image(s, `${p}_journal.jpg`, x0, y, 2.2, hr, { centrerV: true, alt: `Négatif n° ${Number(p)} tel qu'imprimé` });
    fleche(s, a.x + a.w + 0.2, y + hr / 2, 0.8);
    image(s, `${p}_zone.jpg`, a.x + a.w + 1.15, y, W - M - (a.x + a.w + 1.15), hr, { centrerV: true,
      alt: `Négatif n° ${Number(p)} : en rouge, la partie imprimée` });
  });
}

// ================================================================ 28. publier le jeu de données
{
  const s = diapo("Publier les paires journal-négatif", "Pour aller plus loin",
    "Le Petit Parisien (Gallica, BnF) ; Archives nationales, 11AR, négatifs n° 380, 29, 236 et 344",
    `${K.similarite.paires_validees} paires vérifiées (image imprimée, négatif, partie gardée) et 20 fiches de référence écrites à la main : ` +
    "un banc d'essai rare pour l'OCR de presse ancienne et la recherche d'images. Les droits sont à voir avec les Archives nationales et la BnF.");
  const i = image(s, "paires.jpg", M, Y0, LARGEUR, 4.0, { centrer: true, alt: "Quatre paires : l'image imprimée au-dessus du négatif" });
  texte(s, `${K.similarite.paires_validees} paires vérifiées et 20 fiches écrites à la main`, { x: M, y: i.y + i.h + 0.3, w: LARGEUR, h: 0.5,
    fontSize: 20, bold: true, align: "center" });
  texte(s, "Un banc d'essai pour l'OCR de presse et la recherche d'images", { x: M, y: i.y + i.h + 0.85, w: LARGEUR, h: 0.5,
    fontSize: 17, color: C.text2, align: "center" });
}

// ================================================================ 29. sources
{
  const s = diapo("Sources", "Pour aller plus loin", null, "Les sources de chaque diapositive sont aussi dans ses notes.");
  const bloc = (x, w, entrees) => {
    const runs = [];
    entrees.forEach(([titre, lignes], k) => {
      runs.push({ text: titre, options: { bold: true, fontSize: 16, color: HEX.dk1, breakLine: true, paraSpaceBefore: k ? 14 : 0 } });
      lignes.forEach((l, j) => runs.push({ text: nb(l), options: { fontSize: 14, color: HEX.dk2,
        breakLine: !(k === entrees.length - 1 && j === lignes.length - 1) } }));
    });
    s.addText(runs, { x, y: Y0 + 0.1, w, h: YB - Y0 - 0.1, isTextBox: true, margin: 0, valign: "top", objectName: "sources" });
  };
  bloc(M, 5.8, [
    ["Fonds", ["Archives nationales, fonds du Petit Parisien (11AR), lot 1 : 401 négatifs sur verre et leur inventaire"]],
    ["Journal", ["Le Petit Parisien, 8 octobre au 31 décembre 1940, Gallica (BnF), via l'API openapi.bnf.fr",
      "Numéros cités : 11, 13, 22, 26 octobre ; 4 et 5 novembre 1940"]],
    ["Plateformes", ["Arkindex, plateforme pictorIA (Huma-Num)", "LightOnOCR, sur la ferme GPU pictorIA"]],
    ["Code", ["github.com/LERIOM/Pictoria-LePetitParisien"]],
  ]);
  bloc(6.9, W - M - 6.9, [
    ["Outils", ["DINOv2 (Meta) : empreintes d'images", "OpenCV : points SIFT et RANSAC", "Claude (Anthropic) : lecture des articles, descriptions",
      "rapidfuzz : contrôle des citations ; openpyxl : tableur"]],
    ["Impresso", ["impresso, Media Monitoring of the Past (EPFL, Université du Luxembourg)",
      "Ehrmann et al., DH2020 ; Düring, Bunout, Guido, Historical Methods, 2024"]],
  ]);
}

// ================================================================ 30. fin
{
  const s = pres.addSlide({ masterName: "TITRE", sectionTitle: "Pour aller plus loin" });
  logos(s, 0.75, 1.3);
  s.addText("Merci", { placeholder: "title" });
  s.addText(`${K.excel.journal + K.excel.seance + K.excel.visuel} négatifs, une description chacun, et sa source\ngithub.com/LERIOM/Pictoria-LePetitParisien`,
    { placeholder: "body" });
  s.addNotes("En résumé : chaque négatif du lot a maintenant une description, et chacune dit d'où elle vient.");
}

pres.writeFile({ fileName: SORTIE }).then(async () => {
  await applyTheme(SORTIE, THEME);
  console.log(SORTIE, LOGOS.length ? `${LOGOS.length} logo(s)` : "sans logo (presentation/logos/ vide)");
});
