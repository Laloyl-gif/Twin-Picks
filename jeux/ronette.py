"""Ronette's Bridge (Le grand écart) : Ronette Pulaski traverse le pont, entre deux rives qui ne se touchent pas. À chaque
enveloppe, deux joueurs présents (avec des notes : profils ou comptes Silencio) et cinq films qu'ils ont notés tous les
deux : sur lequel sont-ils le plus en désaccord ? Les deux concernés jouent aussi (ils connaissent leur note, pas celle
de l'autre). Les écarts des nommés sont proches, jamais d'égalité en tête. À la révélation : les deux notes de chaque
film. Les paires changent d'une enveloppe à l'autre.
"""
import itertools
import random

from PIL import ImageOps

from tmdb import cle_film
from visuels import en_jpeg
from .commun import affiche

ECART_MIN = 1.5            # l'écart du lauréat : en dessous, ce n'est pas un grand écart


def _fmt(n):
    return f"{float(n):g}".replace(".", ",")


def construire(api, cfg, pool, deja):
    presents = sorted({p["nom"] for p in cfg.get("_profils", []) if p.get("notes")})
    if len(presents) < 2:
        raise RuntimeError("Le grand écart : il faut au moins 2 joueurs présents avec des notes (profils ou comptes Silencio).")
    paires = list(itertools.combinations(presents, 2))
    random.shuffle(paires)
    n = max(1, int(cfg.get("ronette_n", 3)))
    images, envs, utilises = [], [], set()
    for a, b in (paires * n)[:n * 3]:
        if len(envs) == n:
            break
        tous = [f for f in pool if a in f["notes"] and b in f["notes"] and f.get("poster_path")]
        films = [f for f in tous if cle_film(f) not in deja and cle_film(f) not in utilises] or \
            [f for f in tous if cle_film(f) not in utilises]
        if len(films) < 5:
            continue
        ecart = {cle_film(f): abs(float(f["notes"][a]) - float(f["notes"][b])) for f in films}
        films.sort(key=lambda f: -ecart[cle_film(f)])
        fenetres = []
        for i in range(0, len(films) - 4):
            w = films[i:i + 5]
            vs = [ecart[cle_film(f)] for f in w]
            if vs[0] > vs[1] and vs[0] >= max(ECART_MIN, ecart[cle_film(films[0])] / 2):   # un vrai grand écart
                fenetres.append((vs[0] - vs[-1], w))
        if not fenetres:
            continue
        fenetres.sort(key=lambda x: x[0])                       # au hasard parmi les plus serrées
        _, w = random.choice(fenetres[:max(3, len(fenetres) // 2)])
        ordre = w[:]
        random.shuffle(ordre)
        items, infos = [], []
        for f in ordre:
            images.append(en_jpeg(ImageOps.fit(affiche(api, f, "w185"), (160, 240)), 240))
            items.append({"img": len(images) - 1, "txt": f["title"]})
            infos.append(f"{a} {_fmt(f['notes'][a])} · {b} {_fmt(f['notes'][b])} (écart {_fmt(ecart[cle_film(f)])})")
        for f in w:
            utilises.add(cle_film(f))
            deja.add(cle_film(f))
        env = {"titre": f"{a} et {b}", "sous": "le film qui les sépare le plus", "items": items,
               "bonne": ordre.index(w[0]), "infos": infos,
               "question": f"Le grand écart entre {a} et {b} : quel film ?"}
        env["simple"] = {"items": items, "bonne": env["bonne"]}
        envs.append(env)
    if not envs:
        raise RuntimeError("Le grand écart : pas assez de films notés par deux joueurs présents (5 au moins, dont un vrai désaccord).")
    D, R = float(cfg.get("ronette_dur", 15)), 6.0
    t0 = 2.0
    return dict(jeu="ronette", vue="ceremonie", duree=round(t0 + len(envs) * (D + R), 1), reponse="enveloppes",
                etapes=[(0.0, {"cachees": list(range(len(images)))})], images=images, revelation=None, cles=[],
                bonne="", solution="Les grands écarts", detail="", films=[], enveloppes=envs,
                dur_question=D, dur_revelation=R, t0=t0, pts=int(cfg.get("ronette_pts", 500)), bonus=0,
                hote_nom="Ronette Pulaski", signature=tuple(e["titre"] + str(e["bonne"]) for e in envs))
