"""Réglage Slowed sur « Non » : chaque slowed ou sped up laisse la place à sa version normale."""
from graphe import *

MODIF = re.compile(r"\bslow(ed)?\b|\bsped\b|speed up|nightcore|reverb", re.I)


def normale(t):
    """Le même morceau à vitesse normale chez le même artiste, ou rien s'il n'existe pas."""
    if not MODIF.search(t["titre"]):
        return t
    artiste = t["artiste"].split(",")[0]
    for x in cherche(f"{artiste} {chanson(t['titre'])}"):
        if not MODIF.search(x["titre"]) and chanson(x["titre"]) == chanson(t["titre"]) and meme_artiste(x["artiste"], artiste):
            # voisins() a baissé la note des slowed quand le départ n'en est pas un
            return {**t, **{k: x[k] for k in ("id", "titre", "artiste", "duree")}, "proche": t["proche"] / 0.6}
    return None


def sans_slowed(liste):
    with ThreadPoolExecutor(6) as ex:
        return [t for t in ex.map(normale, liste) if t]
