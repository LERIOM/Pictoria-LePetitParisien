<p align="center">
  <img src="docs/images/logo_pictoria.png" width="280" alt="pictorIA, consortium Huma-Num">
</p>

<h1 align="center">Rendre leur légende aux photos du <i>Petit Parisien</i></h1>

<p align="center">
  Hackathon pictorIA · Archives nationales, fonds du <i>Petit Parisien</i> (11AR), lot 1 · négatifs sur verre de l'automne 1940
</p>

![Mosaïque de négatifs restaurés du lot](docs/images/mosaique.jpg)

Les Archives nationales conservent 401 négatifs sur verre des photographes du *Petit Parisien*, pris à l'automne 1940.
Leur inventaire dit presque toujours la même chose : « Prise de vue des photographes du Petit Parisien » (353 fois
sur 401). Seuls 28 sont datés.

Ce projet retrouve dans le journal, numérisé sur Gallica, les négatifs qui ont été publiés, et en tire une
description dont **chaque fait est cité et vérifié**. Pour les autres négatifs, il décrit seulement ce qui se voit.
Le résultat est une copie complétée du tableur des Archives, plus une page pour que les archivistes relisent chaque
description.

> **Pour les archivistes :** tout le rendu est dans [`rendu_archivistes/`](rendu_archivistes/), avec son
> [LISEZ-MOI](rendu_archivistes/LISEZ-MOI.md).

## En chiffres

| | |
|---|---|
| **401** négatifs | décrits, chacun avec sa source |
| **108** | retrouvés imprimés dans le journal (111 publications, dont 15 montages) |
| **16** | rattachés à une séance d'un négatif publié, marqués « à valider » |
| **277** | jamais publiés pendant la période : décrits par ce qui se voit |
| **27 sur 28** | négatifs datés par les archivistes, retrouvés le bon jour |
| **90 %** | des citations des fiches retrouvées dans un OCR indépendant de Claude |
| **~28 $** | d'API Claude pour tout le lot |

## Comment ça marche

```mermaid
flowchart LR
    A["Gallica (BnF)<br/>84 numéros, 338 pages<br/>texte OCR"] --> B["Arkindex<br/>2 215 illustrations<br/>découpées"]
    B --> C["Retrouver<br/>DINOv2 trie,<br/>SIFT + RANSAC confirme"]
    N["401 négatifs<br/>Archives nationales"] --> C
    C --> D["Décrire<br/>fiche citée par Claude,<br/>contrôlée en code"]
    C --> E["Jamais publiés<br/>séances et<br/>description visuelle"]
    D --> F["Tableur des Archives<br/>complété"]
    E --> F
    F --> G["Page de relecture<br/>pour les archivistes"]
```

Une seule commande, `python code/pipeline.py lancer`, enchaîne les dix étapes et ne refait que ce qui manque.

### 1. Retrouver le négatif derrière l'image imprimée

Chaque illustration du journal reçoit une empreinte (DINOv2), comparée à celles des 401 négatifs : on garde les 10
plus proches. Puis on repère des centaines de points remarquables dans les deux images, on les apparie, et on ne
garde que ceux qui se déplacent tous de la même façon (RANSAC). S'il en reste assez, c'est la même photo, et ce
déplacement donne le cadre que le journal a gardé (en rouge).

![Points communs entre la photo imprimée et le négatif n° 380](docs/images/correspondance_380.jpg)

### 2. Même dans un montage

Le journal compose souvent une image avec plusieurs photos. Chaque partie est retrouvée séparément.

![Le cross de Roissy-en-France, 4 novembre 1940 : deux négatifs fondus en une image](docs/images/montage_cross.jpg)

*Une du 4 novembre 1940 : le peloton (n° 347, en bleu) et les vainqueurs portés en triomphe (n° 350, en rouge) fondus en une seule image, sans bord visible.*

![Montage du 13 octobre 1940 : la foule, le cheval et le garage à vélos](docs/images/montage_velos.jpg)

*13 octobre 1940 : le cheval (n° 31) découpé et collé devant la foule (n° 29), et le garage à vélos (n° 30). Les deux femmes, à droite, ne sont pas dans le lot.*

### 3. Une fiche où chaque fait est cité

![Du journal au négatif restauré](docs/images/journal_negatif_restaure.jpg)

*L'image imprimée, le négatif retrouvé avec la partie gardée par le journal, le négatif restauré.*

Claude lit la zone du journal autour de la photo et rédige la fiche. Chaque fait (événement, lieu, date, personnes)
doit venir avec une phrase du journal copiée mot pour mot ; le code cherche cette phrase dans les OCR. Sans preuve,
le fait est retiré.

| Négatif n° 380 | Valeur | Preuve |
|---|---|---|
| Personnes | Mmes Roblot et Dedon | « Deux malades : Mmes Roblot (à gauche) et Dedon » |
| Événement | L'affaire d'Orsay | « L'affaire d'Orsay. Accusées à nouveau, les infirmières nient » |
| Lieu | *vide* | l'article situe la confrontation, pas la prise de vue |

<img src="docs/images/laval_montage.jpg" width="460" align="right" alt="Montage titré « M. Pierre Laval à Paris », la vue du négatif n° 236 en bleu">

**Pas de preuve, pas de fait.** Le titre dit « M. Pierre Laval à Paris », mais la légende de la vue retrouvée (en bleu)
dit seulement « le vice-président du Conseil ». Le nom est retiré de la fiche, et la fiche est signalée à
l'archiviste : dans le doute, on laisse vide.

<br clear="right"/>

### 4. Les négatifs jamais publiés

![Les négatifs placés selon leur empreinte ; même couleur de cadre = même séance](docs/images/carte_vectorielle.jpg)

*Chaque négatif devient un vecteur de 768 nombres (DINOv2), ramené à deux dimensions : les photos qui se ressemblent
tombent côte à côte. Même couleur de cadre = même séance probable (numéros à 2 près et images proches). Seuls les
négatifs publiés et ceux d'une séance sont affichés.*

- **Même séance (16 négatifs).** Un négatif non publié, voisin et ressemblant d'un négatif publié, reprend le
  reportage, le lieu et la date, marqués « à valider ». Jamais les noms. Contrôle : 16 séances justes sur 18.
- **Ce qui se voit (277 négatifs).** Claude décrit l'image seule : ni nom, ni lieu, ni date, sauf s'ils sont écrits
  sur la plaque. Exemple, n° 199 : « Enfant sur un cheval de manège en plein air, attrapant les anneaux. »

### 5. Relire et confirmer

![La page de relecture, négatif n° 236](docs/images/relecture_236.jpg)

Rien ne doit partir dans un catalogue sans relecture. La page `/valider` montre, pour chaque négatif, l'image
restaurée, la coupure du journal et la proposition dans les couleurs du tableur. Trois choix : **valider**,
**corriger** un champ, **rejeter** avec un commentaire. Chaque décision est écrite dans le tableur.

## Ce qui vient du journal, ce que Claude écrit

| Colonne du tableur | Négatifs publiés (108) | Même séance (16) | Jamais publiés (277) |
|---|---|---|---|
| Événement, lieu, date, personnes | **journal**, citation vérifiée en code | lieu et date du voisin publié, « à valider » | vide |
| Description | rédigée par **Claude** à partir des faits cités et de l'image | Claude, d'après l'image, plus le reportage voisin | **Claude**, d'après l'image seule |
| Ce qu'on voit sur le négatif | **Claude**, d'après l'image | Claude | Claude |
| Citations du journal | phrases du journal | – | – |

Couleur des cases : **jaune** = cité et vérifié dans le journal, **bleu** = déduit de la séance, à valider,
**vert** = vu sur le négatif, **mauve** = corrigé à la relecture.

## Limites connues

- **La base de référence a été écrite par Claude.** Les 20 fiches et légendes qui servent à mesurer la méthode ont
  été rédigées par Claude pendant la session de travail, pas par un humain. 89 % de leurs mots sont confirmés par un
  OCR indépendant (LightOn ou Gallica) ; deux erreurs y ont déjà été trouvées (n° 296 et 159). À faire relire.
- **Une photo très retouchée peut être ratée.** Le n° 28 (« Lapins montmartrois », 18 octobre 1940) est bien publié,
  mais le journal l'a tant retouché que l'empreinte le classe 20e : il n'a pas été vérifié. Vérifier 20 candidats
  au lieu de 10 le retrouverait (23 points communs).
- **Numéros des plaques.** Sur plusieurs plaques, le numéro écrit à la main ne correspond pas au nom du fichier
  (n° 17, 28, 29, 30, 31 : plaque = fichier − 1). À vérifier sur l'inventaire.
- **Négatif n° 302** absent du lot livré. **Numéro du 8 octobre** présent seulement en PDF dans Arkindex.

## Organisation du dossier

```
Pictoria-LePetitParisien/
├── README.md
├── requirements.txt
├── issues_1940.xml          liste des numéros du journal sur Gallica (identifiants ark)
│
├── code/                    les scripts ; pipeline.py enchaîne les 10 étapes
├── tests/                   base de référence et mesures
│   └── reference/
├── presentation/            présentation de fin de hackathon
│   ├── logos/
│   └── images/              images générées (hors git)
├── rendu_archivistes/       le rendu : tableur, présentation, exemple, liste à relire
│   ├── 1_tableur/
│   ├── 2_presentation/
│   └── 3_exemple/
└── docs/                    documentation, images de ce README
```

Données et sorties de calcul, hors git (à copier à la racine) :

```
├── LOT_1/                   les 401 négatifs et les tableurs des Archives (1,7 Go)
├── petit_parisien_1940/     pages du journal (2,2 Go)
├── alto_1940/               texte OCR Gallica (ALTO)
├── illustrations_arkindex/  illustrations découpées
├── similarite_out/          appariements journal ↔ négatifs
├── contexte_v2/             fiches, OCR Arkindex, descriptions visuelles, relecture
└── planches_pdf/            planches PDF d'exemple
```

Tous les scripts se lancent depuis la racine du projet : `.venv/bin/python code/<script>.py`.

## Démarrer

```bash
git clone https://github.com/LERIOM/Pictoria-LePetitParisien.git
cd Pictoria-LePetitParisien
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python code/pipeline.py            # état des 10 étapes
.venv/bin/python code/pipeline.py lancer     # lance ce qui manque
.venv/bin/python code/suivi.py               # pages locales : http://127.0.0.1:8765
```

Pages locales :
- **http://127.0.0.1:8765** : suivi des traitements ;
- **/similarite** : la table lumineuse, chaque coupure de journal à côté de son négatif ;
- **/fiches** : pour chaque photo, l'inventaire (avant), la fiche citée (après) et la fiche de référence ;
- **/valider** : la relecture des 401 descriptions.

Les données lourdes ne sont pas dans git : copier `LOT_1/` (1,7 Go) et `illustrations_arkindex/` (266 Mo) à la
racine. Identifiants : jeton Arkindex dans `.arkindex_token` (jamais commité), Claude par `ant auth login` (ou
`ANTHROPIC_API_KEY`).

---

# Détails techniques

## Pipeline complet (`code/pipeline.py`)

```bash
.venv/bin/python code/pipeline.py                 # état de chaque étape, rien n'est lancé
.venv/bin/python code/pipeline.py lancer          # lance dans l'ordre les étapes qui ne sont pas faites
.venv/bin/python code/pipeline.py lancer fiches   # relance à partir d'une étape
```

| # | Étape | Script (dans `code/`) | Test « fait » |
|---|---|---|---|
| 1 | pages | `petit_parisien_1940.py tuiles` | une page au moins par numéro |
| 2 | alto | `alto_1940.py` | un ALTO par page |
| 3 | arkindex | `envoi_arkindex.py <date>` | un dossier par numéro (sauf le 8/10, importé en PDF par l'équipe) |
| 4 | illustrations | `recuperer_illustrations.py <date>` (`--local` pour le 8/10) | un `index.json` par numéro |
| 5 | similarite | `similarite.py --planches` | `resultats.json` plus récent que les illustrations |
| 6 | fiches | `contexte_v2.py tout` | une fiche par publication retrouvée |
| 7 | ocr_arkindex | `ocr_arkindex.py lancer`, puis `recuperer` à la fin du traitement | chaque zone transcrite |
| 8 | controle | `contexte_v2.py recontroler` | fiches contrôlées avec l'OCR Arkindex |
| 9 | visuel | `description_visuelle.py tout` | chaque négatif non publié décrit |
| 10 | excel | `excel_descriptions.py` | tableur plus récent que ses sources |

**OCR Arkindex.** LightOn (LightOnOCR-3-4B) lit environ 35 jetons par seconde sur l'unique GPU de la ferme : une
zone de contexte prend 50 s à 3 min ; une page entière (3432 x 4800 px) devrait être découpée et prendrait 4 à 6 min.
Les 338 pages demanderaient donc ~30 h ; on ne passe que les zones autour des photos publiées (~2 h 30). Arkindex
coupe toute tâche au bout de 2 h : `ocr_arkindex.py lancer` envoie donc au plus 60 zones par traitement, et
`pipeline.py` relance jusqu'à ce que toutes soient lues. Le texte LightOn devient une source de preuve indépendante
de Claude dans le contrôle des citations : 80 % des 304 citations y sont retrouvées (OCR Gallica : 53 %, l'un ou
l'autre : 90 %).

## Similarité journal ↔ négatifs (`code/similarite.py`)

Les photos imprimées sont **recadrées**, **tramées** (points d'impression) et parfois **en montage**. L'algorithme
travaille donc en deux étages.

1. **Empreintes (DINOv2), pour trouver vite des candidats.**
   - Originaux : on enlève le cadre noir du négatif, on passe en niveaux de gris, et on calcule 7 vues
     (l'image entière plus 6 recadrages plausibles).
   - Illustrations : un léger flou efface la trame, et on calcule l'image entière plus une **grille de fenêtres qui
     suit sa forme**, avec une deuxième taille plus petite pour les grandes zones (30 vues au maximum).
   - Score d'une paire = meilleur cosinus entre une vue de l'illustration et une vue de l'original.
2. **Vérification géométrique (RootSIFT + RANSAC), pour décider.** Elle se fait dans les deux sens :
   - chaque illustration vérifie ses `--k` (10) meilleurs originaux ;
   - chaque original vérifie ses `--k-inverse` (10) meilleures illustrations.
   - Une paire est **validée** si les conditions suivantes sont toutes réunies :
     - au moins `--min-points` (12) points sont cohérents ;
     - au moins 25 % des appariements sont cohérents ;
     - la rotation est presque nulle ;
     - la partie commune couvre au moins 2 % de l'original.
   - La transformation donne le **recadrage** dans l'original et la **zone** occupée dans l'illustration.

Contrôle automatique (`evaluation`) : pour chaque original dont l'inventaire donne la date de parution, on regarde
s'il est retrouvé le bon jour, et à quel rang l'empreinte place la première illustration de ce jour.

| Option | Défaut | Effet |
|---|---|---|
| `--modele` | `facebook/dinov2-small` | `-base` ou `-large` : plus lents, pas forcément meilleurs ici |
| `--k` / `--k-inverse` | 10 / 10 | Candidats vérifiés dans chaque sens. Plus = meilleur rappel, plus lent |
| `--min-points` | 12 | Seuil de validation |
| `--seuil-variante` | 0,85 | Ressemblance entre deux originaux pour parler de variante |
| `--dates`, `--limite` | – | Restreindre pour un essai |
| `--planches` | non | Images de contrôle des paires validées |

```bash
.venv/bin/python code/similarite.py --planches                      # tout : environ 15 min sur un Mac M1
.venv/bin/python code/similarite.py --dates 1940-10-13,1940-10-14 --sortie similarite_test   # essai rapide
```

- **Carte NVIDIA :** installer d'abord la version CUDA de PyTorch (commande sur https://pytorch.org).
- **Mac :** le GPU (MPS) est utilisé tout seul. Créer le `.venv` **sans** `--system-site-packages`.
  Sinon, le `numpy` de Homebrew charge une deuxième `libomp` et PyTorch plante (« OMP: Error #15 »).
- Le modèle DINOv2 se télécharge au premier lancement depuis Hugging Face : environ 90 Mo pour `small`.
- `LOT_1/FRAN_0568_000289_L.jpg` a une fin de fichier abîmée. Il est lu quand même et signalé dans `originaux_tronques`.

Sortie dans **`similarite_out/`** :

| Fichier | Contenu |
|---|---|
| `resultats.json` | **Le résultat complet**, détaillé ci-dessous |
| `appariements.csv` | Une ligne par paire validée, à ouvrir dans un tableur |
| `similarites.npy` | Scores d'empreinte (illustrations × originaux), dans l'ordre des listes du JSON |
| `empreintes_originaux.npy` | Empreintes DINOv2 des originaux, 7 vues par original |
| `empreintes_illustrations.npy` + `_debut.npy` | Empreintes de toutes les vues des illustrations à la suite, et l'indice de la première vue de chacune |
| `planches/` | Avec `--planches` : image de contrôle de chaque paire validée |

<details>
<summary>Format de <code>resultats.json</code></summary>

```jsonc
{
  "genere_le": "...", "duree_minutes": 13.6, "parametres": { ... },
  "originaux_illisibles": [], "originaux_tronques": ["FRAN_0568_000289_L"],
  "bilan": { "illustrations": 2027, "originaux": 401, "illustrations_avec_original": 82,
             "originaux_retrouves": 108, "paires_validees": 111, "dont_variantes": 3, "illustrations_montages": 15 },
  "evaluation": { "originaux_dates_dans_la_periode": 28, "retrouves_le_bon_jour": 27, "detail": [ ... ] },
  "originaux": [                        // un par original de LOT_1
    { "id": "FRAN_0568_000031_L", "fichier": "LOT_1/...", "fichier_tronque": false,
      "date_parution": "1940-10-13", "titre_article": "...", "legende": "...", "description": "...",
      "publications": [                 // là où il a été retrouvé dans le journal
        { "illustration": "1940-10-13/p1_IL000004", "date": "1940-10-13", "page": 1, "points_communs": 87,
          "recadrage_relatif": [x0, y0, x1, y1], "zone_dans_illustration": [x0, y0, x1, y1],
          "montage_probable": true, "variante_de": null, "element_arkindex": "https://..." } ] } ],
  "illustrations": [                    // une par illustration du journal
    { "id": "1940-10-13/p1_IL000004", "date": "1940-10-13", "page": 1, "fichier": "illustrations_arkindex/...",
      "largeur": 1276, "hauteur": 1244, "score_photo": 0.77,    // indicatif : élevé = photo, bas = dessin
      "element_arkindex": "https://pictoria-doc.huma-num.fr/element/...", "polygone_page": [[x, y], ...],
      "legende_probable": "...", "titre_au_dessus": "...",
      "meilleur_original": "FRAN_0568_000030_L", "nombre_photos_identifiees": 3,
      "originaux_trouves": [ { "original": "...", "points_communs": 345, "score_empreinte": 0.60,
                               "recadrage_relatif": [...], "zone_dans_illustration": [...],
                               "montage_probable": true, "variante_de": null, "source": "illustration->original" } ],
      "candidats": [                    // tout ce qui a été vérifié, validé ou non
        { "original": "...", "source": "illustration->original",
          "rang_empreinte": 1, "rang_inverse": 1, "score_empreinte": 0.70,
          "points_communs": 263, "bons_appariements": 284, "part_coherente": 0.93,
          "echelle": 0.6, "angle": -0.1, "plausible": true, "valide": true,
          "recadrage_relatif": [x0, y0, x1, y1],         // zone de l'original visible dans le journal (0 à 1, cadre noir enlevé)
          "recadrage_pixels_original": [x0, y0, x1, y1], // la même, en pixels du fichier original
          "zone_dans_illustration": [x0, y0, x1, y1],    // partie de l'illustration occupée par l'original (montages)
          "montage_probable": true } ] } ]
}
```

- **Montage :** l'original n'occupe qu'une partie de l'illustration. Celle-ci peut avoir plusieurs `originaux_trouves`.
- **Variante :** prise de vue presque identique à un original mieux apparié (empreintes à au moins 0,85 l'une de
  l'autre) et qui couvre la même zone de l'illustration.
- **Cas douteux :** les `candidats` non validés restent dans le JSON.

</details>

## Fiches de contexte (`code/contexte_v2.py`)

But : une notice fiable pour chaque original retrouvé (événement, lieu, date de prise de vue, personnes, description),
tirée du journal, **sans aucune information fausse**.

1. **Zone** : découpe de la page autour de l'illustration (photo, légende, titre, article), élargie jusqu'à ne couper
   aucun bloc de texte ALTO. La photo est encadrée en rouge, la vue d'un montage en bleu.
2. **Lecture** (re-OCR ciblé) : Claude relit la zone en haute résolution (légende, titre, article, texte incrusté, renvois
   « voir page N »).
3. **Fiche** : Claude rédige la fiche à partir de la lecture, de l'OCR Gallica de la colonne et des pages de renvoi, de la
   photo originale et de la notice d'inventaire. Chaque fait porte une **citation exacte** du journal et son
   **rattachement** à la photo (légende, titre, texte incrusté, article sur la scène photographiée, ou simple contexte).
4. **Contrôle en code** :
   - chaque citation est découpée en morceaux et cherchée par comparaison floue (`rapidfuzz`, seuil 0,8 calibré sur
     320 citations) dans la lecture, l'OCR Gallica, l'OCR LightOn d'Arkindex et la notice ;
   - si un morceau reste introuvable, Claude transcrit toute la zone **sans indice** et la citation est recherchée dans
     cette transcription ; sinon le fait est retiré ;
   - un nom doit figurer dans sa citation ;
   - « hier », « avant-hier » et « dimanche » sont recalculés ;
   - un fait qui n'est que le contexte de l'article va dans « contexte de l'article », jamais dans la fiche de la photo ;
   - les noms propres de la description absents du texte sont signalés « à relire » ;
   - si un fait a été retiré, la description est réécrite à partir des seuls champs prouvés.

**Base de référence (`tests/reference/`).** 20 photos (10 « dev » pour régler la méthode, 10 « test » pour la
mesurer), rédigées par Claude pendant la session de travail, pas encore relues par un humain (voir
[Limites connues](#limites-connues)).

| Re-OCR des légendes (caractères faux, contre la référence) | Moyenne |
|---|---|
| OCR Gallica | 39 % |
| LightOn sur Arkindex | 7,9 % |
| Claude vision (biaisé : la référence est aussi de Claude) | 8,5 % |

| Groupe test (10 photos) | v2.0 | v2.1 |
|---|---|---|
| Événement juste | 9 | 10 |
| Lieu juste ou vide à raison | 9 (+1 en plus, juste) | 10 |
| Date juste ou vide à raison | 9 (1 en trop) | 10 |
| Personnes retrouvées / en trop | 8 sur 8 / 0 | 8 sur 8 / 0 |
| Affirmations fausses | 2 (la photo d'un article attribuée à son audience) | 1 (une légende de montage trop large) |

**Passage complet (111 paires, 108 originaux), 18,26 $ :** événement 111, lieu 80, date de prise de vue 46, au moins
une personne nommée 50, contexte d'article mis à part 9. Faits retirés : 2 fiches. Alertes « à relire » : 3.

```bash
.venv/bin/python code/contexte_v2.py reference          # les 20 photos de référence
.venv/bin/python code/contexte_v2.py tout               # toutes les paires (saute celles déjà faites)
.venv/bin/python code/contexte_v2.py recontroler        # rejoue le contrôle sur les fiches existantes
.venv/bin/python code/contexte_v2.py bilan              # statistiques des fiches
.venv/bin/python tests/evaluer_contexte.py              # mesure contre la référence (+ juge, ~0,35 $)
```

## Négatifs jamais publiés

- **Séance** (`code/excel_descriptions.py`) : un négatif voisin (écart de numéro ≤ 2) et ressemblant (cosinus ≥ 0,7)
  d'un négatif publié reprend le reportage, le lieu et la date, marqués « à valider », jamais les noms ni l'événement
  de la photo publiée ; 16 négatifs, contrôle 16 sur 18 (`tests/test_clustering.py`).
- **Image** (`code/description_visuelle.py`) : ce qui se voit, sans nom, lieu ni date sauf s'ils sont écrits sur la
  plaque. Sur les 20 photos de référence, jugé par Claude : 15 justes sur 20 au premier essai (erreurs de main gauche
  ou droite, de comptes exacts), 20 sur 20 après avoir interdit ces détails. 8,07 $ pour les 293.

## Tableur et relecture

**Tableur enrichi** (`code/excel_descriptions.py`) : copie du tableur des archivistes,
`LOT_1/FRAN_RCL_0568_Petit_Parisien_11AR_lot1_descriptions.xlsx`, avec 17 colonnes ajoutées. Les cases déjà remplies
par les archivistes ne sont jamais écrasées ; 242 cases vides complétées (date de parution, titre, légende).

**Relecture** (`code/validation.py`, page `/valider`) :

1. écrire son nom en haut à droite (gardé dans le navigateur) ;
2. choisir un groupe : signalées (7), même séance (16), échantillon de 20 négatifs publiés, journal (108),
   vu sur le négatif (277), toutes ;
3. pour chaque négatif : **Valider** (`V`), corriger un champ puis **Enregistrer la correction** (`Ctrl+Entrée`), ou
   **Rejeter** (`R`, avec un commentaire) ; la page passe seule au suivant ;
4. **Mettre à jour le tableur** réécrit le `.xlsx`.

Quatre colonnes après « Source et fiabilité » : « Relecture Pictoria » (À relire, Validé, Corrigé, Rejeté), « Relu
par », « Date de relecture », « Commentaire de relecture ». Elles ne se confondent pas avec le bloc « CONTRÔLE »
(Rejet, Validation, Commentaire) du tableur d'origine, qui porte sur la numérisation. Un champ corrigé remplace la
proposition sur fond mauve ; une description rejetée est vidée. Décisions : `contexte_v2/validations.json`,
historique : `contexte_v2/validations_journal.jsonl`.

## Présentation

`presentation/` : `images.py` et `correspondances.py` (images), `chiffres.py` (tous les chiffres, recalculés depuis
les sorties), `construire_presentation.js` (pptxgenjs) → `Pictoria_Le_Petit_Parisien_1940_genere.pptx`. La version
finale, retouchée à la main, est `Pictoria_Le_Petit_Parisien_1940.pptx` : le script ne l'écrase pas.
`capture_page.swift` capture la page de relecture avec WebKit.

## Tous les scripts (`code/`)

| Script | Rôle |
|---|---|
| `pipeline.py` | État et lancement de toute la chaîne |
| `petit_parisien_1940.py tuiles` | Pages en résolution d'origine par `openapi.bnf.fr`, l'API officielle (gallica.bnf.fr bloque les scripts) |
| `alto_1940.py` | Texte OCR Gallica (ALTO), réencodé en UTF-8 |
| `alto_arkindex.py` | Lecture ALTO, liens illustration → légende et titre, appariement texte avec `LOT_1` |
| `envoi_arkindex.py <date>` | Envoie un numéro dans Arkindex (pages, figures, blocs, transcriptions) |
| `recuperer_illustrations.py <date>` | Récupère les figures découpées par Arkindex, avec `index.json` |
| `similarite.py` | Appariement illustrations ↔ originaux |
| `contexte_v2.py` | Fiche de contexte vérifiée pour chaque photo retrouvée |
| `ocr_arkindex.py` | OCR LightOn des zones de contexte dans Arkindex ; `mesurer` : part des citations retrouvées dans chaque OCR |
| `description_visuelle.py` | Description visuelle des négatifs non publiés |
| `excel_descriptions.py` | Écrit les descriptions dans une copie du tableur LOT_1 |
| `planche_pdf.py <original>` | Planche PDF : négatif brut, zone gardée par le journal, version restaurée, fiche |
| `suivi.py` + `visionneuse.py` | Page de suivi et table lumineuse |
| `visionneuse_fiches.py` | Page `/fiches` : avant, après, référence |
| `validation.py` | Page `/valider` : relecture des descriptions, décisions reportées dans le tableur |

Tests (`tests/`) : `ocr_zones.py` (comparaison des OCR sur les zones de contexte), `evaluer_contexte.py` (fiches
contre la référence), `test_clustering.py` (regroupement par séance).

Documentation (`docs/`) : `arkindex_api_possibilites.md` (ce que permet l'API Arkindex de pictoria-doc) ;
`evaluation_ocr/echantillon_gallica.json` (12 blocs relus : l'OCR Gallica fait 8,1 % de caractères faux sur le texte
courant, 53 % dans les petites annonces).
