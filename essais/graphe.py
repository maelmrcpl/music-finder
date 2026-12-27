"""Proximite entre deux titres d'apres les radios YouTube Music.

La radio d'un titre dit avec quoi les gens l'ecoutent. Deux titres dont les radios
se recoupent sont ecoutes par les memes personnes, meme s'ils ne se citent pas.
"""
import hashlib
import json
import math
import re
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ytmusicapi import YTMusic


CACHE = Path(__file__).resolve().parent / "cache"
CACHE.mkdir(exist_ok=True)
_local = threading.local()

VERSION = re.compile(
    r"\b(super|ultra|hyper|extremely|perfect(ly)?|over|hell)?\s*(slowed|slow|sped|speed|spedup)( down| up)?( to perfection)?\b|"
    r"\b(reverb|reverbed|nightcore|8d|bass ?boosted|best part|second drop|edit audio|instrumental|remaster(ed)?|"
    r"radio edit|extended( mix)?|original mix|official( music)?( video| audio)?|lyrics?|tiktok( version| remix)?|version|visuali[sz]er|audio|clip officiel)\b", re.I)
STYLE = re.compile(r"\b(hyper ?techno|hard ?techno|techno|hard ?tekk|tekk(no)?|hard ?style|hardstylish|jump ?style|phonk|frenchcore|remix|mix|edit|cover|bootleg|flip|rework|mashup|epic|orchestral|piano)\b", re.I)


FAUX = re.compile(
    r"made (popular|famous) by|originally performed|in the style of|karaok|tribute|backing track|vocal version|"
    r"party tyme|ameritz|zzang|sing2piano|como lo canta|al estilo de|lullaby (version|rendition)|8.?bit|ringtone", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())


def _yt():
    if not hasattr(_local, "yt"):
        _local.yt = YTMusic(language="fr", location="FR")
    return _local.yt


def chanson(titre):
    """Nom de la chanson sans les mentions de version, pour reconnaitre deux versions."""
    t = re.sub(r"[\(\[][^\)\]]*\b(feat|ft|avec|with|prod)\b[^\)\]]*[\)\]]", " ", titre, flags=re.I)
    dehors = re.sub(r"[\(\[].*?[\)\]]", " ", t)
    for base in (dehors, t):
        s = norm(STYLE.sub(" ", VERSION.sub(" ", base)))
        if s:
            return s
    return norm(titre)


def lent(titre):
    return bool(re.search(r"\bslow(ed)?\b", titre, re.I))


def _appel(cle, f):
    p = CACHE / (hashlib.md5(cle.encode()).hexdigest() + ".json")
    if p.exists():
        return json.loads(p.read_text("utf-8"))
    for essai in range(3):
        try:
            d = f()
            p.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
            return d
        except Exception:
            time.sleep(1 + essai)
    return None


def _court(t):
    a = [x["name"] for x in t.get("artists") or [] if x.get("name")]
    return {"id": t["videoId"], "titre": t["title"], "artiste": ", ".join(a), "duree": t.get("length") or t.get("duration"),
            "type": t.get("videoType"), "vues": t.get("views"),
            "img": ((t.get("thumbnail") or t.get("thumbnails") or [{}])[-1] or {}).get("url")}


def cherche(q, n=5):
    return _appel(f"q:{q}", lambda: [_court(t) for t in _yt().search(q, filter="songs", limit=20) if t.get("videoId")]) or []


def radio(vid):
    return _appel(f"r:{vid}", lambda: [_court(t) for t in _yt().get_watch_playlist(videoId=vid, radio=True, limit=50)["tracks"]
                                       if t.get("videoId") and t["videoId"] != vid]) or []


def radios(vids, n=10):
    vids = list(dict.fromkeys(vids))
    with ThreadPoolExecutor(n) as ex:
        return dict(zip(vids, ex.map(radio, vids)))


def cle(t):
    """Une chanson chez un artiste, toutes versions confondues."""
    return f"{norm(t['artiste'].split(',')[0])}|{chanson(t['titre'])}"


def vecteur(liste):
    """Radio vue comme un vecteur : les premiers titres comptent plus."""
    v = defaultdict(float)
    for i, t in enumerate(liste):
        v[cle(t)] = max(v[cle(t)], 1 / math.log2(i + 3))
    return v


def cosinus(a, b, idf):
    if len(b) < len(a):
        a, b = b, a
    haut = sum(x * b[k] * idf[k] ** 2 for k, x in a.items() if k in b)
    if not haut:
        return 0.0
    n = lambda v: math.sqrt(sum((x * idf[k]) ** 2 for k, x in v.items()))
    return haut / (n(a) * n(b))


def artistes(nom):
    return {norm(a) for a in re.split(r",|&| x | feat\.? | ft\.? | vs\.? |/", nom, flags=re.I) if norm(a)}


def meme_artiste(a, b):
    a, b = artistes(a), artistes(b)
    return bool(a & b) or any(min(len(x), len(y)) > 3 and (x in y or y in x) for x in a for y in b)


def secondes(d):
    p = [int(x) for x in (d or "").split(":") if x.isdigit()]
    return sum(x * 60 ** i for i, x in enumerate(reversed(p))) if p else 0


def trouve(artiste, titre, duree=0):
    """Le titre YouTube qui correspond a un titre connu d'ailleurs, ou rien."""
    voulu, note = set(chanson(titre).split()), []
    for i, t in enumerate(cherche(f"{artiste} {titre}")):
        eu = set(chanson(t["titre"]).split())
        commun = len(voulu & eu) / max(1, len(voulu | eu))
        ecart = abs(secondes(t["duree"]) - duree) if duree else 99
        qui = meme_artiste(t["artiste"], artiste)
        # artiste ecrit autrement (KoЯn, 大貫妙子) : la duree doit alors tomber juste
        if commun >= 0.6 and (qui or ecart <= 3) or qui and ecart <= 2:
            note.append((commun + 0.5 * qui + 0.5 * (lent(t["titre"]) == lent(titre)) + 0.3 * (ecart <= 3) - 0.01 * i, i, t))
    return max(note)[2] if note else None


def versions(depart, q=None):
    """Autres mises en ligne du meme titre, a la meme vitesse : elles ont chacune leur radio."""
    q = q or f"{depart['artiste']} {depart['titre']}"
    vus, out = {depart["id"]}, []
    for t in cherche(q) + cherche(f"{chanson(depart['titre'])}{' slowed' if lent(depart['titre']) else ''}"):
        if t["id"] not in vus and chanson(t["titre"]) == chanson(depart["titre"]) and lent(t["titre"]) == lent(depart["titre"]):
            vus.add(t["id"])
            out.append(t)
    return out[:4]


def voisins(depart, profondeur=30, large=140, autres=None):
    """Titres proches de `depart` (un titre de `cherche`), avec leur proximite d'ecoute."""
    r0 = radio(depart["id"])
    # un homonyme ("Unstoppable") a une radio sans rapport : on ne garde que celles qui se recoupent
    ici = {cle(t) for t in r0}
    # sauf pour un slowed au titre assez long : ses radios different selon la mise en ligne
    sur = lent(depart["titre"]) and len(norm(VERSION.sub(" ", depart["titre"])).split()) >= 3
    autres = [t for t in (versions(depart) if autres is None else autres)
              if sur or len(ici & {cle(x) for x in radio(t["id"])}) >= 5]
    sources = [(1.0, r0)] + [(0.5, l) for l in radios([t["id"] for t in autres]).values()]
    if not any(l for _, l in sources):
        return []
    fiche, vu, v0 = {}, defaultdict(float), defaultdict(float)
    for part, l in sources:
        for i, t in enumerate(l):
            fiche.setdefault(t["id"], t)
            vu[t["id"]] += part * 2 / math.log2(i + 3)
        # YouTube complete les radios peu ecoutees avec des tubes du pays : seule la radio exacte
        # du depart sert de reference, sauf quand ses mises en ligne sont interchangeables
        if part == 1.0 or sur:
            for c, x in vecteur(l).items():
                v0[c] += part * x
    premiers = sorted(vu, key=lambda k: -vu[k])[:profondeur]
    for v, l in radios(premiers).items():
        poids = vu[v] / 2
        for i, t in enumerate(l):
            fiche.setdefault(t["id"], t)
            vu[t["id"]] += 0.35 * poids / math.log2(i + 3)
    tete = sorted(vu, key=lambda k: -vu[k])[:large]
    V = {k: vecteur(l) for k, l in radios(tete).items() if l}
    # un titre fait partie de ce qu'on ecoute avec lui
    v0[cle(depart)] = 1.0
    for k in V:
        V[k][cle(fiche[k])] = 1.0
    df = Counter(c for v in V.values() for c in v)
    n = len(V) + 1
    idf = defaultdict(lambda: math.log(1 + n), {c: math.log(1 + n / (1 + x)) for c, x in df.items()})
    # la version la plus citee d'une chanson, pour reconnaitre les reprises de remplissage
    tete_chanson = {}
    for c, x in df.items():
        a, t = c.split("|", 1)
        if x > tete_chanson.get(t, ("", 0))[1]:
            tete_chanson[t] = (a, x)
    maxi = max(vu.values())
    meme = {cle(depart)} | {cle(t) for t in autres}
    out = []
    for k in V:
        t, (a, c) = fiche[k], cle(fiche[k]).split("|", 1)
        lui, chef = df[f"{a}|{c}"], tete_chanson.get(c, (a, 0))
        reprise = chef[0] != a and chef[1] >= 3 * lui and len(c) > 4 and not STYLE.search(t["titre"]) and not VERSION.search(t["titre"])
        if FAUX.search(f"{t['titre']} {t['artiste']}") or reprise:
            continue
        out.append({**fiche[k], "ecoute": cosinus(v0, V[k], idf), "cite": vu[k] / maxi,
                    "retour": max(V[k].get(c, 0.0) for c in meme)})
    out = [x for x in out if x["ecoute"] > 0]
    m = max((x["ecoute"] for x in out), default=1)
    for x in out:
        x["ecoute"] /= m
        x["proche"] = 0.66 * x["ecoute"] + 0.13 * x["cite"] + 0.21 * min(1, 2 * x["retour"])
        if lent(x["titre"]) != lent(depart["titre"]):
            x["proche"] *= 0.6
    return sorted(out, key=lambda x: -x["proche"])


def meme_chanson(a, b):
    """Meme chanson malgre l'ordre des mots ou un ajout ("Fox and the Farmer", "Farmer and the Fox")."""
    if a == b:
        return True
    x, y = set(a.split()), set(b.split())
    if min(len(a), len(b)) > 7 and (a in b or b in a):
        return True
    return min(len(x), len(y)) > 1 and len(x & y) / len(x | y) >= 0.75


def trie(depart, liste, n=20, par_artiste=2):
    """Une seule version par chanson, pas la chanson de depart, et de la variete dans les artistes."""
    ici = norm(depart["artiste"].split(",")[0])
    # on connait deja l'artiste de depart : ses autres titres passent apres les decouvertes
    liste = sorted(liste, key=lambda t: -t["proche"] * (0.75 if norm(t["artiste"].split(",")[0]) == ici else 1))
    chansons, artistes, out = [chanson(depart["titre"])], Counter(), []
    for t in liste:
        c, a = chanson(t["titre"]), norm(t["artiste"].split(",")[0])
        if artistes[a] >= par_artiste or any(meme_chanson(c, x) for x in chansons):
            continue
        chansons.append(c)
        artistes[a] += 1
        out.append(t)
        if len(out) == n:
            break
    return out
