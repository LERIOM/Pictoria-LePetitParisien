"""
Tests du regroupement des originaux LOT_1 en « reportages », pour savoir si on peut étendre
une description d'un original publié à ses voisins non publiés.

Usage : python3 tests/test_clustering.py   (après similarite.py, lit similarite_out/)

Règle testée : deux négatifs sont du même groupe s'ils se suivent (écart de numéro <= E)
ET se ressemblent (cosinus des empreintes DINOv2 >= S) ; groupes = composantes connexes.
Contrôle (laisser-un-dehors) : pour chaque original publié qui a un autre publié dans son groupe,
on « propage » la date de parution des autres ; c'est juste si l'un d'eux est paru le même jour.
"""
import collections
import json
import os
import sys

import numpy as np

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
r = json.load(open(os.path.join(RACINE, "similarite_out", "resultats.json")))
ids = [o["id"] for o in r["originaux"]]
num = np.array([int(i[10:16]) for i in ids])
E = np.load(os.path.join(RACINE, "similarite_out", "empreintes_originaux.npy")).astype(np.float32)[:, 0]
E /= np.linalg.norm(E, axis=1, keepdims=True)
S = E @ E.T
pub = [{p["date"] for p in o["publications"]} for o in r["originaux"]]


def groupes(ecart, seuil):
    parent = list(range(len(ids)))
    def racine(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i in range(len(ids)):
        for j in range(i + 1, min(len(ids), i + 1 + ecart + 2)):
            if abs(num[i] - num[j]) <= ecart and S[i, j] >= seuil:
                parent[racine(i)] = racine(j)
    g = collections.defaultdict(list)
    for i in range(len(ids)):
        g[racine(i)].append(i)
    return [v for v in g.values() if len(v) > 1]


def mesurer(ecart, seuil):
    gs = groupes(ecart, seuil)
    testes = justes = 0
    couverts = 0
    erreurs = []
    for g in gs:
        publies = [i for i in g if pub[i]]
        if publies:
            couverts += sum(1 for i in g if not pub[i])
        for i in publies:
            autres = [j for j in publies if j != i]
            if not autres:
                continue
            testes += 1
            if any(pub[i] & pub[j] for j in autres):
                justes += 1
            else:
                erreurs.append((ids[i][10:16], sorted(pub[i]), [(ids[j][10:16], sorted(pub[j])) for j in autres][:2]))
    return {"ecart": ecart, "seuil": seuil, "groupes": len(gs), "testes": testes, "justes": justes,
            "justesse": justes / testes if testes else None, "non_publies_couverts": couverts, "erreurs": erreurs}


if __name__ == "__main__":
    lignes = [mesurer(e, s) for e in (1, 2, 3, 5) for s in (0.5, 0.6, 0.7, 0.8, 0.85)]
    print(f"{'écart':>5} {'seuil':>5} {'groupes':>7} {'testés':>6} {'justes':>6} {'justesse':>8} {'non publiés couverts':>20}")
    for l in lignes:
        j = f"{l['justesse']:.0%}" if l["justesse"] is not None else "-"
        print(f"{l['ecart']:>5} {l['seuil']:>5} {l['groupes']:>7} {l['testes']:>6} {l['justes']:>6} {j:>8} {l['non_publies_couverts']:>20}")
    json.dump(lignes, open(os.path.join(RACINE, "similarite_out", "test_clustering.json"), "w"), ensure_ascii=False, indent=1)
