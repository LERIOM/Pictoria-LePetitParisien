# Arkindex (pictoria-doc) : ce que l'API permet pour le Petit Parisien

État au 17/12/2026. Instance `https://pictoria-doc.huma-num.fr`, Arkindex **1.13.2**, 257 opérations
(schéma public : `/api/v1/openapi/?format=json`, doc interactive : `/api-docs/`).
Projet cible : `3b552b87-800e-43b9-ab7f-f10ae3dea262`. Il est privé (404 sans jeton), donc tout ce qui
dépend de tes droits reste à vérifier avec un jeton valide (voir la dernière section).

**Objectif :** envoyer les 54 numéros (oct.–nov. 1940, 216 pages), récupérer les illustrations avec leur
position dans la page et le texte, relier textes et images pour donner du contexte, puis comparer ces
illustrations à un corpus d'images originales.

---

## 1. Envoyer les journaux

Structure proposée : projet → dossier « Le Petit Parisien 1940 » → **un dossier par numéro** (date) →
**pages** (élément avec image) → **zones** (illustration, bloc de texte, ligne).

| Voie | Opérations | Droits nécessaires | Verdict |
|---|---|---|---|
| **Import de fichiers** | `CreateDataFile` → PUT sur `s3_put_url` → `PartialUpdateDataFile` (`status=checked`) → `CreateFilesProcess` (`files`, `element_id`, `folder_type`, `element_type`) | e-mail vérifié + écriture sur le projet | **Recommandé.** On crée d'abord le dossier du numéro (`CreateElement`), puis on importe ses pages dedans via `element_id`. |
| Image directe | `CreateImage` → PUT S3 → statut `checked` → `CreateElement` (type page, `image`) | permission `can_upload_s3_image` | Contrôle plus fin, mais permission spéciale. |
| URL IIIF | `CreateIIIFURL` | permission `can_create_iiif_image` | **Non viable** : Arkindex veut de l'IIIF 2.x. gallica.bnf.fr bloque les scripts (Cloudflare) et openapi.bnf.fr ne sert l'IIIF v3 qu'à 1 500 px maximum. |

Métadonnées par numéro (`CreateMetaData`, ou `CreateMetaDataBulk`) : `date` (`1940-10-08`, indexée),
`reference` (ARK `bpt6k684153d`, indexée), `url` (lien Gallica). Types disponibles : `text`,
`markdown`, `date`, `location`, `reference`, `numeric`, `url`.

**Important :** il faut envoyer les pages **en résolution d'origine** (mode `tuiles`, 3432×4800). Les
coordonnées de l'ALTO Gallica (section 3) sont exprimées dans ce repère et s'appliquent alors sans
conversion.

## 2. Récupérer les illustrations à leur place dans le journal

- Chaque illustration est un **élément enfant de sa page**, avec un `polygon` en pixels de la page
  (`CreateElement` avec `parent` + `polygon`, ou en masse `CreateElements` sur une page).
- Lecture :
  - `ListElementChildren(id, type=illustration, recursive=true)` renvoie la `zone` : `polygon`,
    `image` et `url` (URL IIIF du recadrage, donc l'image découpée directement) ;
  - `ListElementNeighbors(id)` renvoie le chemin complet (journal → numéro → page), la position
    (`ordering`) et les éléments précédent et suivant ;
  - `ListImageElements` liste tous les éléments posés sur une image.
- Tri spatial possible : `order=vertical-lr`, `horizontal-lr`, `position`, etc.
- Typage des illustrations (photo, dessin, carte, publicité, bandeau-titre) : **classifications**
  (`CreateMLClass`, `CreateClassifications`), filtrables ensuite (`class_id`).

**D'où viennent les zones :**
1. **ALTO de Gallica (vérifié).** Les balises `<Illustration>` donnent des boîtes (`HPOS`, `VPOS`,
   `WIDTH`, `HEIGHT`). Sur la page 1 du 8 octobre, il y en a 5 et elles correspondent aux images
   visibles : bandeau-titre, portrait de Camille Barrère, photo du viaduc, portrait de Jacques Copeau,
   photo de Georgius. Ce sont des rectangles sans type.
2. **Worker de segmentation sur Arkindex**, s'il en existe un sur l'instance (`ListWorkers`, à
   vérifier). Il a un coût (voir section 6).
3. **Chaîne FINLAM / Newspaper de Teklia** (https://doc.teklia.com/newspaper/). C'est un outil
   séparé, conçu pour les manifestes Gallica : segmentation YOLO (`ARTICLE-ILLUSTRATION`,
   `ARTICLE-ILLUSTRATEDTEXT`, `ARTICLE-TITLE`, `ARTICLE-TEXT`, `ARTICLE-AUTHOR`, `HEADER-TITLE`…),
   OCR PeroOCR, ordre de lecture (LayoutReader), puis **regroupement en articles**. Il faut ses
   modèles. Il existe aussi en API REST (`POST /api/v1/task/` avec une URL de manifeste). Sa sortie
   JSON (pages → boîtes typées avec polygone, texte et ordre ; articles → boîtes) se traduit
   directement en éléments Arkindex.

## 3. Récupérer le texte

- Les transcriptions s'attachent aux éléments (page, bloc, ligne) : `CreateTranscriptions` (en masse)
  ou `CreateElementTranscriptions`. La lecture passe par `ListTranscriptions(id, recursive=true,
  element_type=…)`, ou par `with_transcriptions=true` sur les listes d'éléments.
- **Source immédiate : l'ALTO de Gallica (vérifié).** On l'obtient avec
  `RequestDigitalElement?O=<ark>&E=ALTO&Deb=<vue>` sur openapi.bnf.fr, à 6 requêtes par minute
  maximum, soit environ 36 minutes pour 216 pages. Page 1 du 8 octobre : 143 blocs de texte,
  588 lignes, 2 944 mots, confiance moyenne 0,914, avec des erreurs d'OCR (« Lc PETIT PARISIEN »,
  « Iu hommes »). Le fichier se déclare **ISO-8859-1 mais il est en UTF-8** : il faut le décoder en
  UTF-8 avant de le parser. Il n'y a pas de regroupement en articles (aucun `ComposedBlock`).
- Pour un meilleur OCR : un worker OCR sur Arkindex (payant) ou PeroOCR via FINLAM.
- Entités nommées (personnes, lieux, dates), utiles pour le contexte : `CreateEntityType`,
  `CreateTranscriptionEntities` (position dans le texte). Elles sont indexées pour la recherche.
- Recherche plein texte : `SearchCorpus` (Solr) sur les transcriptions, les métadonnées et les
  entités. L'index se construit avec `BuildSearchIndex` (l'activation dépend de l'instance).

## 4. Relier textes et images (le contexte)

Arkindex ne fait pas ce lien tout seul, mais il a de quoi le stocker :
- **Même page parente.** Illustrations et blocs de texte sont frères : on peut calculer la proximité
  à partir des polygones (légende juste dessous, titre au-dessus).
- **Élément « article ».** Un élément peut avoir **plusieurs parents**
  (`CreateElementParent`, `CreateElementChildren`). Un article peut donc regrouper une illustration,
  son titre et ses blocs de texte sans les sortir de leur page. C'est la structure qu'utilise FINLAM.
- **Métadonnées sur l'illustration :** `markdown` ou `text` pour la légende ou le titre de l'article,
  `reference` pour l'ID de l'image originale appariée, `numeric` pour un score.
- Ordre de lecture : `ReorderElementChildren`, `ordering` des voisins.

## 5. Similarité avec le corpus d'originaux

- Arkindex **stocke des embeddings** (`CreateEmbedding` : un vecteur de flottants par élément, signé
  par un worker run ; `ListEmbeddings`). Il n'y a **aucune recherche par similarité** dans l'API
  (pas de « plus proches voisins »). Le calcul se fait à l'extérieur, par exemple avec CLIP, SigLIP
  ou DINOv2 et un index FAISS.
- Démarche :
  1. récupérer les recadrages des illustrations par `zone.url` (IIIF) ;
  2. calculer leurs embeddings, puis ceux des originaux ;
  3. comparer ;
  4. réécrire dans Arkindex : embedding sur l'élément, métadonnée `reference` vers l'original,
     `numeric` pour le score, classification « apparié ».
- On peut importer les originaux dans Arkindex (autre dossier ou autre projet) pour que les deux
  côtés aient un ID, ou les garder à l'extérieur.
- **Export SQLite** du projet (`StartExport`, une fois toutes les 6 h maximum, droit contributeur ;
  `DownloadExport`). La bibliothèque `arkindex-export` (Peewee) permet ensuite de tout interroger hors
  ligne : éléments, zones, transcriptions, métadonnées. La présence des embeddings dans l'export
  n'est pas vérifiée. D'autres exports existent : `pdf`, `page_xml`, `docx`, `csv`
  (`CreateExportProcess`, droit admin).
- Jeux d'entraînement : `datasets` (train, val, test), si un jour on entraîne un détecteur
  d'illustrations.

## 6. Traçabilité, droits et coûts

- Toute création en masse (éléments, transcriptions, métadonnées, embeddings, entités) exige un
  `worker_run_id`. Un **worker run utilisateur** (`CreateUserWorkerRun`, avec un simple résumé comme
  « Import ALTO Gallica ») suffit. Tous les résultats en portent la signature et peuvent être
  supprimés d'un coup (`DestroyWorkerResults`).
- Les types d'éléments (`illustration`, `text_block`, `article`…) se créent avec `CreateElementType`,
  qui demande un **accès admin** au projet.
- Lancer des workers sur Arkindex demande un accès admin au projet. Les workers ont un **coût en
  euros** (par heure CPU ou GPU, ou pour 1 000 éléments), suivi par des budgets (fonction Enterprise).

## 7. Pipeline proposé

1. **Images en résolution d'origine** : téléchargement `tuiles` en cours.
2. **ALTO Gallica** pour les 216 pages (texte, lignes, blocs, illustrations), à 6 requêtes par minute.
3. **Arkindex** :
   1. créer le worker run utilisateur ;
   2. créer les types d'éléments ;
   3. créer un dossier par numéro, avec ses métadonnées date, ARK et URL ;
   4. importer les pages (`CreateFilesProcess`).
4. **Pousser l'ALTO** : illustrations et blocs de texte comme éléments avec polygones, puis les
   transcriptions en masse.
5. **Contexte** : rattacher légendes et titres aux illustrations (proximité des polygones, ou
   articles FINLAM) sous forme de métadonnées ou d'éléments « article ».
6. **Similarité** : export, recadrages, embeddings, appariement avec les originaux, réécriture des
   correspondances dans Arkindex.

## À vérifier dès qu'un jeton valide est disponible

- `RetrieveUser` : `verified_email`, `can_upload_s3_image`, `can_create_iiif_image`.
- `RetrieveCorpus` : tes droits sur le projet (contributeur ou admin) et les types d'éléments déjà
  définis.
- `ListWorkers` : segmentation, OCR et embeddings disponibles sur l'instance, avec leur coût.
- `ListExportSources`, `ListBudgets` : sources d'export et budget associé au projet.
