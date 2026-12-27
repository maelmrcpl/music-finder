"""Mode infini : une file qui s'adapte aux avis, a partir d'un ou plusieurs titres."""
import random
from collections import Counter, defaultdict

from graphe import *

# Un titre adore compte autant qu'un titre de depart. Passer un titre dit peu de chose :
# on peut aimer une chanson et ne pas en avoir envie maintenant.
POIDS = {"depart": 1.0, "adore": 1.0, "aime": 0.4, "fini": 0.1, "passe": -0.2, "pas": -1.0}


class Seance:
    def __init__(self, departs, decouverte=0.15, graine=0, **options):
        self.avis, self.fiche, self.V = {}, {}, {}
        self.proche = defaultdict(dict)
        self.joues, self.artistes = [], []
        self.decouverte, self.alea, self.options = decouverte, random.Random(graine), options
        for d in departs:
            self.ajoute(d, "depart")

    def ajoute(self, t, avis):
        self.avis[t["id"]] = avis
        self.fiche[t["id"]] = t
        if avis in ("depart", "adore"):
            for x in voisins(t, **self.options):
                self.fiche.setdefault(x["id"], x)
                self.proche[t["id"]][x["id"]] = x["proche"]
            m = max(self.proche[t["id"]].values(), default=1)
            for k in self.proche[t["id"]]:
                self.proche[t["id"]][k] /= m
        for k in list(self.proche[t["id"]]) + [t["id"]]:
            if k not in self.V:
                self.V[k] = vecteur(radio(k))
                self.V[k][cle(self.fiche[k])] = 1.0
        df = Counter(c for v in self.V.values() for c in v)
        n = len(self.V) + 1
        self.idf = defaultdict(lambda: math.log(1 + n), {c: math.log(1 + n / (1 + x)) for c, x in df.items()})
        self._cos = {}

    def lien(self, a, b):
        if b in self.proche.get(a, {}):
            return self.proche[a][b]
        k = (a, b) if a < b else (b, a)
        if k not in self._cos:
            self._cos[k] = cosinus(self.V[a], self.V[b], self.idf)
        return self._cos[k]

    def note(self, c):
        pour = sorted((POIDS[a] * self.lien(i, c) for i, a in self.avis.items() if POIDS[a] > 0), reverse=True)
        contre = max((-POIDS[a] * self.lien(i, c) for i, a in self.avis.items() if POIDS[a] < 0), default=0)
        # le lien le plus fort d'abord : une moyenne melangerait des gouts differents
        return pour[0] + 0.5 * sum(pour[1:4]) / 3 - 0.6 * contre

    def reste(self):
        faites = {chanson(self.fiche[i]["titre"]) for i in list(self.avis) + self.joues}
        return [k for k in self.V if k in self.fiche and k not in self.avis and k not in self.joues
                and chanson(self.fiche[k]["titre"]) not in faites]

    def suivant(self):
        dispo = [k for k in self.reste() if norm(self.fiche[k]["artiste"].split(",")[0]) not in self.artistes[-4:]] or self.reste()
        if not dispo:
            return None
        ordre = sorted(dispo, key=lambda k: -self.note(k))
        surprise = len(self.joues) > 3 and self.alea.random() < self.decouverte
        k = self.alea.choice(ordre[len(ordre) // 4:len(ordre) // 2]) if surprise and len(ordre) > 12 else ordre[0]
        self.joues.append(k)
        self.artistes.append(norm(self.fiche[k]["artiste"].split(",")[0]))
        return {**self.fiche[k], "decouverte": surprise}
