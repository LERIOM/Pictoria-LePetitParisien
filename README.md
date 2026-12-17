# Pictoria · Le Petit Parisien (oct.–déc. 1940)

But : retrouver, parmi les photographies originales des Archives nationales (`LOT_1`, fonds 11AR),
celles qui ont été publiées dans *Le Petit Parisien* entre le 8 octobre et le 31 décembre 1940, et
savoir où, avec quel recadrage et dans quel contexte (légende, titre, article).

## Où on en est

| Étape | État |
|---|---|
| Pages en résolution d'origine (84 numéros, 338 pages) | Fait |
| Texte OCR Gallica (ALTO) avec la position des blocs, lignes, mots et illustrations | Fait |
| Numéros envoyés dans Arkindex (projet *Hackathon Le Petit Parisien*) | Fait (83, plus le 8/10 importé en PDF) |
| Illustrations découpées (`illustrations_arkindex/`) | Fait : 84 numéros, 2 215 illustrations |
| **Similarité illustrations ↔ originaux** (`similarite.py`) | 1er calcul complet fait ; 2e calcul (amélioré) en cours |

**Premier calcul complet** (Mac M1, 13,6 min) :
- **101 originaux sur 401 retrouvés** dans 81 illustrations, soit **103 paires**, dont 13 montages et 3 variantes ;
- **contrôle :** 25 des 28 originaux dont l'inventaire donne la date de parution sont retrouvés **le bon jour** ;
- **contrôle à l'œil des 10 paires les plus faibles :** 8 justes, 1 douteuse, 1 fausse (un titre de journal apparié à
  une carte de famille manuscrite). Un garde-fou l'écarte désormais.

Le 2e calcul ajoute des fenêtres adaptées aux longues bandes et aux grands montages, une vérification inverse plus
large et ce garde-fou.

## Voir les résultats

```bash
python3 suivi.py
```

Ouvrir ensuite deux pages :
- **http://127.0.0.1:8765** : suivi des traitements (téléchargements, Arkindex, similarité en direct, qualité de l'OCR).
- **http://127.0.0.1:8765/similarite**, la **table lumineuse** :
  - chaque coupure de journal est posée à côté de l'original, avec la zone gardée par le journal tracée en rouge ;
  - les montages ont leur zone en pointillés ;
  - les légendes du journal et de l'inventaire sont face à face ;
  - un calendrier permet de choisir un jour, et des filtres permettent de chercher, de trier ou de n'afficher que les montages ;
  - une vue « Originaux » montre aussi ceux qui ne sont pas retrouvés.

---

## Lancer la similarité (ici ou sur un autre ordinateur)

### 1. Code et données

```bash
git clone https://github.com/LERIOM/Pictoria-LePetitParisien.git
cd Pictoria-LePetitParisien
```

Copier à la racine les deux dossiers **qui ne sont pas dans git** (trop lourds) :

| Dossier | Contenu | Taille |
|---|---|---|
| `illustrations_arkindex/` | 84 numéros, 2 215 illustrations découpées + un `index.json` par numéro (page, légende, titre, lien Arkindex) | 266 Mo |
| `LOT_1/` | 401 originaux (`FRAN_0568_*_L.jpg`) + les 2 tableurs `.xlsx` | 1,7 Go |

`LOT_1/FRAN_0568_000289_L.jpg` a une fin de fichier abîmée. Il est lu quand même et signalé dans `originaux_tronques`.

### 2. Installer (Python 3.10 ou plus récent)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

- **Carte NVIDIA :** installer d'abord la version CUDA de PyTorch (commande sur https://pytorch.org).
- **Mac :** le GPU (MPS) est utilisé tout seul. Créer le `.venv` **sans** `--system-site-packages`.
  Sinon, le `numpy` de Homebrew charge une deuxième `libomp` et PyTorch plante (« OMP: Error #15 »).
- Le modèle DINOv2 se télécharge au premier lancement depuis Hugging Face : environ 90 Mo pour
  `small` (le modèle par défaut), 350 Mo pour `base`.
- Espace disque : 1,1 Go pour `.venv`, environ 60 Mo pour les résultats et les planches.

### 3. Lancer

```bash
.venv/bin/python similarite.py --planches                      # tout : environ 15 min sur un Mac M1
.venv/bin/python similarite.py --dates 1940-10-13,1940-10-14 --sortie similarite_test   # essai rapide
```

### 4. Ce qu'il faut rapporter

Le dossier **`similarite_out/`** :

| Fichier | Contenu |
|---|---|
| `resultats.json` | **Le résultat complet**, détaillé ci-dessous |
| `appariements.csv` | Une ligne par paire validée, à ouvrir dans un tableur |
| `similarites.npy` | Scores d'empreinte (illustrations × originaux), dans l'ordre des listes du JSON |
| `empreintes_originaux.npy` | Empreintes DINOv2 des originaux, 7 vues par original |
| `empreintes_illustrations.npy` + `_debut.npy` | Empreintes de toutes les vues des illustrations à la suite, et l'indice de la première vue de chacune |
| `planches/` | Avec `--planches` : image de contrôle de chaque paire validée |

---

## Format de `resultats.json`

```jsonc
{
  "genere_le": "...", "duree_minutes": 13.6, "parametres": { ... },
  "originaux_illisibles": [], "originaux_tronques": ["FRAN_0568_000289_L"],
  "bilan": { "illustrations": 2027, "originaux": 401, "illustrations_avec_original": 81,
             "originaux_retrouves": 101, "paires_validees": 103, "dont_variantes": 3, "illustrations_montages": 13 },
  "evaluation": { "originaux_dates_dans_la_periode": 28, "retrouves_le_bon_jour": 25, "detail": [ ... ] },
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
- **Cas douteux :** les `candidats` non validés restent dans le JSON. On pourra les vérifier plus tard,
  par exemple avec l'API Claude en vision.

---

## Comment marche l'algorithme (`similarite.py`)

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

---

## Les autres scripts

Données sur le premier ordinateur, hors git : `petit_parisien_1940/` (2,2 Go), `alto_1940/` (410 Mo),
`illustrations_arkindex/`, `LOT_1/`. Le jeton Arkindex va dans `.arkindex_token`, qui n'est jamais commité.

| Script | Rôle |
|---|---|
| `petit_parisien_1940.py tuiles` | Pages en résolution d'origine par `openapi.bnf.fr`, l'API officielle (gallica.bnf.fr bloque les scripts) |
| `alto_1940.py` | Texte OCR Gallica (ALTO), réencodé en UTF-8 |
| `alto_arkindex.py` | Lecture ALTO, liens illustration → légende et titre, appariement texte avec `LOT_1` |
| `envoi_arkindex.py <date>` | Envoie un numéro dans Arkindex (pages, figures, blocs, transcriptions), signé par un worker run utilisateur |
| `recuperer_illustrations.py <date>` | Récupère les figures découpées par Arkindex, avec `index.json` |
| `similarite.py` | Appariement illustrations ↔ originaux |
| `suivi.py` + `visionneuse.py` | Page de suivi et table lumineuse |

Documentation dans `docs/` :
- `docs/arkindex_api_possibilites.md` : ce que permet l'API Arkindex de pictoria-doc ;
- `docs/evaluation_ocr/echantillon_gallica.json` : 12 blocs relus à la main. L'OCR Gallica fait 8,1 % de caractères
  faux sur le texte courant, et 53 % dans les petites annonces.
