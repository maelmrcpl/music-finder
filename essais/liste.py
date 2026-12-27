"""Partir d'une playlist entiere : reperer les groupes de gouts, puis servir chacun a son tour."""
import numpy as np
from sklearn.cluster import AgglomerativeClustering

from graphe import *


def groupes(departs, V, idf, seuil=0.93):
    if len(departs) < 3:
        return [departs]
    d = np.array([[0 if a is b else 1 - cosinus(V[a["id"]], V[b["id"]], idf) for b in departs] for a in departs])
    g = AgglomerativeClustering(n_clusters=None, distance_threshold=seuil, metric="precomputed", linkage="average").fit_predict(d)
    out = defaultdict(list)
    for t, k in zip(departs, g):
        out[k].append(t)
    return sorted(out.values(), key=len, reverse=True)


def depuis_liste(departs, n=30, par_groupe=35):
    R = radios([t["id"] for t in departs])
    departs = [t for t in departs if R.get(t["id"])]
    V = {t["id"]: vecteur(R[t["id"]]) for t in departs}
    for t in departs:
        V[t["id"]][cle(t)] = 1.0
    def idf_de(vs):
        df, m = Counter(c for v in vs for c in v), len(vs) + 1
        return defaultdict(lambda: math.log(1 + m), {c: math.log(1 + m / (1 + x)) for c, x in df.items()})
    G = groupes(departs, V, idf_de(V.values()))
    deja, listes = {chanson(t["titre"]) for t in departs}, []
    for g in G:
        vu, fiche = Counter(), {}
        for t in g:
            for i, x in enumerate(R[t["id"]]):
                if chanson(x["titre"]) not in deja and not FAUX.search(f"{x['titre']} {x['artiste']}"):
                    fiche[x["id"]] = x
                    vu[x["id"]] += 1 / math.log2(i + 3)
        tete = [k for k, _ in vu.most_common(par_groupe)]
        W = {k: vecteur(l) for k, l in radios(tete).items() if l}
        for k in W:
            W[k][cle(fiche[k])] = 1.0
        idf = idf_de(list(W.values()) + [V[t["id"]] for t in g])
        note = {}
        for k in W:
            liens = sorted((cosinus(V[t["id"]], W[k], idf) for t in g), reverse=True)
            note[k] = sum(liens[:3]) / min(3, len(g))
        m = max(note.values(), default=1) or 1
        # ses artistes, la personne les connait deja
        connus = {norm(t["artiste"].split(",")[0]) for t in departs}
        listes.append((g, trie({"titre": "", "artiste": ""}, [
            {**fiche[k], "proche": x / m * (0.6 if norm(fiche[k]["artiste"].split(",")[0]) in connus else 1)} for k, x in note.items()], 40)))
    # chaque groupe passe a proportion de sa taille
    out, pris, poids, credit = [], [], [len(g) for g, _ in listes], [0.0] * len(listes)
    while len(out) < n and any(l for _, l in listes):
        credit = [c + p / sum(poids) if listes[i][1] else -9 for i, (c, p) in enumerate(zip(credit, poids))]
        i = max(range(len(listes)), key=lambda j: credit[j])
        t = listes[i][1].pop(0)
        credit[i] -= 1
        if not any(meme_chanson(chanson(t["titre"]), x) for x in pris):
            pris.append(chanson(t["titre"]))
            out.append({**t, "groupe": i})
    return G, out
