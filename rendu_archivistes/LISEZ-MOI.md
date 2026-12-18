# Descriptions des négatifs du *Petit Parisien* — fonds 11AR, lot 1

Rendu du hackathon pictorIA (décembre 2026). Ce dossier propose une description pour chacun des 401 négatifs sur
verre du lot 1, avec, pour chaque information, sa source.

**Rien de ce qui est ici ne doit être publié sans relecture.** Les descriptions sont des propositions.

## Contenu du dossier

| Dossier | Fichier | Contenu |
|---|---|---|
| `1_tableur/` | `FRAN_RCL_0568_Petit_Parisien_11AR_lot1_descriptions.xlsx` | Copie de votre tableur d'inventaire, complétée |
| `1_tableur/` | `A_relire_en_priorite.csv` | Les 25 négatifs à relire en premier, avec la raison (s'ouvre dans Excel) |
| `2_presentation/` | `Pictoria_Le_Petit_Parisien_1940.pptx` | La présentation de fin de hackathon : la méthode en images |
| `3_exemple/` | `Exemple_negatif_380.pdf` | Un exemple complet : le négatif, la partie imprimée par le journal, la version restaurée, la fiche |

## Le tableur

C'est une copie du tableur d'inventaire « compléments légendes » ; l'original n'est pas modifié.

**Vos colonnes ne sont jamais écrasées.** Les colonnes « Date de parution », « Titre de l'article » et « Légende de
l'image » ont été complétées seulement quand elles étaient vides (242 cases, sur fond jaune).

**17 colonnes ont été ajoutées à droite :**

| Colonne | Contenu |
|---|---|
| Description (Pictoria) | La description proposée, en une à trois phrases |
| Ce qu'on voit sur le négatif | Description détaillée de l'image, sans identifier personne |
| Texte lisible sur le négatif | Inscriptions lues sur la plaque (numéro, enseignes…) |
| Événement, Lieu de la prise de vue, Date de la prise de vue, Personnes identifiées | Seulement si le journal le dit, pour cette photo |
| Publication dans Le Petit Parisien | Date, page et légende imprimée |
| Lien Gallica | La page du journal sur Gallica |
| Citations du journal (preuves) | La phrase du journal qui prouve chaque fait |
| Contexte de l'article | Ce que raconte l'article, sans preuve que la photo y a été prise |
| Source et fiabilité | D'où vient la description |
| Relecture Pictoria, Relu par, Date de relecture, Commentaire de relecture | Vos décisions de relecture (vides pour l'instant) |
| Doutes / à vérifier | Ce qui reste incertain, et les alertes du contrôle |

**La couleur de chaque case dit d'où vient l'information :**

| Couleur | Source | Négatifs |
|---|---|---|
| Jaune | Cité et vérifié dans *Le Petit Parisien* | 108 négatifs publiés entre le 8 octobre et le 31 décembre 1940 |
| Bleu | Déduit d'un négatif voisin de la même séance, **à valider** | 16 négatifs |
| Vert | Vu sur le négatif (description de l'image seule) | 277 négatifs jamais publiés dans la période |
| Mauve | Corrigé à la relecture | aucun pour l'instant |

Le négatif n° 302 figure dans l'inventaire mais son image est absente du lot livré.

## D'où viennent les informations

- **Les faits (événement, lieu, date, personnes)** des 108 négatifs publiés viennent **uniquement du journal**.
  Chacun est accompagné de la phrase du journal qui le prouve, retrouvée automatiquement dans le texte de la page.
  Sans preuve, le fait est retiré : un champ vide veut dire « non prouvé », pas « inconnu ».
- **Les phrases de description** sont rédigées par une intelligence artificielle (Claude), à partir de ces faits et
  de l'image. Une partie de la description vient donc de ce qui se voit sur la photo.
- **Les 277 négatifs jamais publiés** sont décrits par Claude à partir de l'image seule : ni nom, ni lieu, ni date,
  sauf s'ils sont écrits sur la plaque.
- **Les 16 négatifs « même séance »** reprennent le reportage, le lieu et la date d'un négatif voisin publié (numéro
  proche, image ressemblante), jamais les noms : c'est une hypothèse à valider.

**Deux dates différentes :**
- *Date de parution* : le jour où la photo est imprimée dans le journal (connue pour les 108 négatifs publiés) ;
- *Date de la prise de vue* : seulement quand le journal permet de la calculer, le plus souvent « hier » (45 négatifs).

## Ce que nous savons de la fiabilité

- Les dates de parution que vous aviez notées pour 28 négatifs ont servi de contrôle : 27 sont retrouvées le bon
  jour. La 28e (n° 28, « Lapins montmartrois », 18 octobre 1940) est bien publiée, mais la photo a été si retouchée
  par le journal que la méthode ne l'a pas retrouvée : elle n'a pas de fiche.
- D'autres photos très retouchées ont pu être manquées de la même façon : certains négatifs « jamais publiés »
  ont peut-être été publiés.
- La méthode a été mesurée sur 20 photos de référence, rédigées par Claude et non encore relues par une personne.
  Une relecture humaine de cette référence reste à faire.
- **Numéros des plaques :** sur plusieurs plaques, le numéro écrit à la main ne correspond pas au nom du fichier
  (n° 17, 28, 29, 30, 31 : la plaque porte le numéro du fichier moins un). À vérifier.

## Par où commencer

1. Ouvrir `1_tableur/A_relire_en_priorite.csv` : 25 négatifs, dans l'ordre :
   - 7 descriptions signalées par le contrôle automatique ;
   - 16 négatifs « même séance », à confirmer ;
   - le n° 28, publié mais sans fiche ;
   - le n° 302, image absente.
2. Pour chacun, comparer la description du tableur au négatif et à la page du journal (lien Gallica).
3. Puis relire un échantillon d'une vingtaine de négatifs publiés (fond jaune), pris au hasard.

Une page web de relecture existe aussi : elle montre chaque négatif, la coupure du journal et la proposition, avec
trois boutons (valider, corriger, rejeter), et reporte les décisions dans le tableur. Elle s'installe à partir du
code du projet : https://github.com/LERIOM/Pictoria-LePetitParisien (voir la section « Relire et confirmer »).
