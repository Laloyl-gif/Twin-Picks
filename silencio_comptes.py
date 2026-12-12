"""Les comptes Silencio dans Twin Picks : chaque compte du cercle Silencio devient un profil du jeu (ses films vus et
ses notes), et le palmarès des joueurs reliés à un compte part sur leur profil Silencio.

On relie le jeu au cercle en collant une invitation Silencio (le lien ou le texte du QR code : Silencio › Amis ›
Inviter). Elle contient le dépôt GitHub privé des comptes et sa clé. Rien n'est écrit dans les comptes eux-mêmes :
seulement un petit fichier par joueur, profils/<id>.twinpicks.json, que Silencio affiche sur son profil.

Fichiers (dossier donnees/) :
    silencio.json        le lien (dépôt, branche, clé), les profils lus, les réglages faits dans le jeu (photo,
                         réalisateurs connus) et la date de la dernière lecture
    silencio_infos.json  titre, année, affiche… de chaque film (cherchés une fois sur TMDB, gardés)
"""
import base64
import datetime
import gzip
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import requests

from config import DOSSIER_DONNEES

FICHIER = os.path.join(DOSSIER_DONNEES, "silencio.json")
FICHIER_INFOS = os.path.join(DOSSIER_DONNEES, "silencio_infos.json")
DOSSIER_DEPOT = "profils"
PREFIXE = "silencio-"
API = "https://api.github.com"
_verrou = threading.RLock()
_etat = {"en_cours": False, "msg": ""}


# ---------------------------------------------------------------- fichiers
def _lire(chemin, defaut):
    try:
        with open(chemin, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, type(defaut)) else defaut
    except (OSError, ValueError):
        return defaut


def _ecrire(chemin, d):
    try:
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(chemin + ".tmp", chemin)
    except OSError:
        pass


def etat():
    return _lire(FICHIER, {})


def _sauver(d):
    with _verrou:
        _ecrire(FICHIER, d)


# ---------------------------------------------------------------- invitation
def decoder(code):
    """Le texte d'une invitation Silencio (lien, QR code ou code seul) -> {d: dépôt, b: branche, j: clé, n: nom}."""
    code = str(code or "").strip().split("invitation?")[-1].split("#")[-1]
    code = re.sub(r"[^A-Za-z0-9_-]", "", code[2:] if code.startswith("d=") else code)
    try:
        d = json.loads(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)).decode("utf-8"))
    except (ValueError, TypeError):
        raise RuntimeError("Invitation Silencio illisible : collez le lien ou le texte du QR code.") from None
    if not isinstance(d, dict) or not d.get("d") or not d.get("j"):
        raise RuntimeError("Invitation Silencio incomplète.")
    return d


def relier(code):
    d = decoder(code)
    with _verrou:
        e = etat()
        e.pop("delie", None)
        e["lien"] = {"depot": str(d["d"]), "branche": str(d.get("b") or "profils"), "jeton": str(d["j"])}
        e["par"] = str(d.get("n") or "")
        _sauver(e)


def delier():
    with _verrou:
        e = etat()
        e.pop("lien", None)
        e["profils"] = []
        e["delie"] = True              # le cercle de Silencio sur ce PC n'est plus repris tout seul
        _sauver(e)


FICHIER_LOCAL = os.path.join(os.path.expanduser("~"), ".silencio", "cercle.json")


def lien_local():
    """Le cercle de Silencio installé sur ce même ordinateur (Silencio l'écrit dans ~/.silencio/cercle.json) :
    le jeu trouve les comptes tout seul, sans coller d'invitation."""
    try:
        with open(FICHIER_LOCAL, encoding="utf-8") as f:
            d = decoder(json.load(f).get("code"))
        return {"depot": str(d["d"]), "branche": str(d.get("b") or "profils"), "jeton": str(d["j"]), "par": str(d.get("n") or ""), "auto": True}
    except (OSError, ValueError, RuntimeError, AttributeError, KeyError, TypeError):
        return None


def lien():
    """Le cercle utilisé : celui collé à la main s'il y en a un, sinon celui de Silencio sur cet ordinateur."""
    e = etat()
    if e.get("delie"):
        return None
    return e.get("lien") or lien_local()


def relie():
    return bool((lien() or {}).get("jeton"))


# ---------------------------------------------------------------- GitHub
def _gh(methode, chemin, lien, **kw):
    entetes = {"Authorization": "Bearer " + lien["jeton"], "Accept": kw.pop("accept", "application/vnd.github+json"),
               "X-GitHub-Api-Version": "2022-11-28"}
    r = requests.request(methode, API + chemin, headers=entetes, timeout=20, **kw)
    if r.status_code in (401, 403):
        raise RuntimeError("La clé du cercle Silencio est refusée (expirée ou supprimée) : collez une nouvelle invitation.")
    if r.status_code == 404:
        raise FileNotFoundError(chemin)
    r.raise_for_status()
    return r


def _lister(lien):
    r = _gh("GET", f"/repos/{lien['depot']}/contents/{DOSSIER_DEPOT}", lien, params={"ref": lien["branche"]})
    return {f["name"]: f["sha"] for f in r.json() if f.get("type") == "file"}


def _brut(lien, nom):
    return _gh("GET", f"/repos/{lien['depot']}/contents/{DOSSIER_DEPOT}/{nom}", lien, params={"ref": lien["branche"]},
               accept="application/vnd.github.raw+json").content


# ---------------------------------------------------------------- lecture des comptes
def _note(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    n = round(n * 2) / 2
    return int(n) if n == int(n) else n


def _profil_de(pid, doc, infos, options):
    p = doc.get("profil") or {}
    nom = " ".join(str(p.get("nom") or pid).split())[:16] or pid
    films = {}
    for c, t in (doc.get("titres") or {}).items():
        if not isinstance(t, dict) or t.get("x") or not re.fullmatch(r"[mt]:\d+", c):
            continue
        n = _note(t.get("note"))
        if not t.get("vu") and n is None:
            continue
        k = ("tv:" if c[0] == "t" else "m:") + c[2:]
        films[k] = dict(infos.get(k) or {}, n=n)
    photo = p.get("photo_perso") or p.get("photo") or ""
    opt = options.get(PREFIXE + pid) or {}
    return {"id": PREFIXE + pid, "nom": nom, "avatar": str(opt.get("avatar") or ""), "listes": [], "listes_noms": [],
            "source": "Silencio", "importe": datetime.date.today().isoformat(), "films": films,
            "realisateurs": opt.get("realisateurs"), "silencio": pid,
            "photo": photo if isinstance(photo, str) and len(photo) < 120000 else ""}


def completer_infos(api, cles, maxi=4000):
    """Titre, titre original, année, affiche, genres, note et langue de chaque film, cherchés une fois sur TMDB."""
    infos = _lire(FICHIER_INFOS, {})
    manquants = [k for k in cles if k not in infos][:maxi]
    if not manquants or api is None:
        return infos

    def lire(k):
        typ, ident = k.split(":")
        try:
            return k, api.get(f"/{'tv' if typ == 'tv' else 'movie'}/{ident}")
        except Exception:  # noqa: BLE001
            return k, None

    with ThreadPoolExecutor(max_workers=8) as ex:
        for i, (k, d) in enumerate(ex.map(lire, manquants)):
            if d:
                infos[k] = {"t": d.get("title") or d.get("name") or "", "o": d.get("original_title") or d.get("original_name") or "",
                            "a": (d.get("release_date") or d.get("first_air_date") or "")[:4], "p": d.get("poster_path") or "",
                            "g": [g["id"] for g in d.get("genres") or []], "v": d.get("vote_average") or 0,
                            "c": d.get("vote_count") or 0, "l": d.get("original_language") or ""}
            if i % 200 == 199:
                _ecrire(FICHIER_INFOS, infos)
                _etat["msg"] = f"Silencio : films cherchés sur TMDB ({i + 1}/{len(manquants)})…"
    _ecrire(FICHIER_INFOS, infos)
    return infos


def synchroniser(api=None):
    """Relit les comptes du cercle (et complète les films sur TMDB). Retourne un message."""
    lien_ = lien()
    if not lien_:
        return "Pas de cercle Silencio relié."
    if _etat["en_cours"]:
        return "Lecture des comptes Silencio déjà en cours…"
    _etat["en_cours"], _etat["msg"] = True, "Lecture des comptes Silencio…"
    try:
        fichiers = _lister(lien_)
        docs = {}
        for nom in fichiers:
            if nom.endswith(".json.gz"):
                try:
                    docs[nom[:-8]] = json.loads(gzip.decompress(_brut(lien_, nom)).decode("utf-8"))
                except (FileNotFoundError, ValueError, OSError):
                    continue
        cles = {("tv:" if c[0] == "t" else "m:") + c[2:] for d in docs.values() for c, t in (d.get("titres") or {}).items()
                if isinstance(t, dict) and not t.get("x") and (t.get("vu") or t.get("note") is not None) and re.fullmatch(r"[mt]:\d+", c)}
        infos = completer_infos(api, sorted(cles))
        with _verrou:
            e = etat()
            opts = e.get("options") or {}
            e["profils"] = [_profil_de(pid, d, infos, opts) for pid, d in sorted(docs.items())]
            e["shas"] = {k: v for k, v in fichiers.items() if k.endswith(".twinpicks.json")}
            e["lu"] = datetime.datetime.now().strftime("%d/%m %H:%M")
            _sauver(e)
        n = len(docs)
        _etat["msg"] = f"{n} compte{'s' if n > 1 else ''} Silencio lu{'s' if n > 1 else ''}."
        return _etat["msg"]
    except FileNotFoundError:
        _etat["msg"] = "Le cercle Silencio est vide (ou la branche n'existe pas encore)."
        return _etat["msg"]
    except Exception as ex:  # noqa: BLE001
        _etat["msg"] = f"Silencio injoignable : {ex}"
        return _etat["msg"]
    finally:
        _etat["en_cours"] = False


def synchroniser_fond(api=None):
    threading.Thread(target=synchroniser, args=(api,), daemon=True).start()


def message():
    e = etat()
    if not relie():
        return ""
    return _etat["msg"] or (f"Comptes lus le {e['lu']}." if e.get("lu") else "")


def profils():
    """Les profils venus de Silencio (format de profils.py, avec « silencio » = identifiant du compte)."""
    if not relie():
        return []
    return [p for p in etat().get("profils") or [] if isinstance(p, dict) and p.get("id")]


def regler(ident, champ, valeur):
    """Les réglages faits dans le jeu sur un profil Silencio (photo proposée, réalisateurs connus)."""
    with _verrou:
        e = etat()
        e.setdefault("options", {}).setdefault(ident, {})[champ] = valeur
        for p in e.get("profils") or []:
            if p.get("id") == ident:
                p[champ] = valeur
        _sauver(e)


def memoriser_infos(infos):
    """Affiches et infos trouvées en cours de partie : gardées pour la prochaine lecture."""
    if not infos:
        return
    with _verrou:
        base = _lire(FICHIER_INFOS, {})
        change = False
        for k, extra in infos.items():
            if k in base:
                for c, v in extra.items():
                    if v and not base[k].get(c):
                        base[k][c] = v
                        change = True
        if change:
            _ecrire(FICHIER_INFOS, base)


# ---------------------------------------------------------------- palmarès
def publier_palmares(entrees):
    """entrees : {identifiant Silencio: ligne du palmarès}. Écrit profils/<id>.twinpicks.json (en tâche de fond)."""
    lien_ = lien()
    if not lien_ or not entrees:
        return

    def envoyer():
        try:
            shas = _lister(lien_)
        except Exception:  # noqa: BLE001
            return
        for pid, ligne in entrees.items():
            nom = f"{pid}.twinpicks.json"
            corps = json.dumps(dict(ligne, maj=datetime.datetime.now().isoformat(timespec="seconds")),
                               ensure_ascii=False, indent=1).encode("utf-8")
            data = {"message": f"Twin Picks : palmarès de {ligne.get('nom') or pid}",
                    "content": base64.b64encode(corps).decode("ascii"), "branch": lien_["branche"]}
            if shas.get(nom):
                data["sha"] = shas[nom]
            try:
                _gh("PUT", f"/repos/{lien_['depot']}/contents/{DOSSIER_DEPOT}/{nom}", lien_, json=data)
            except Exception:  # noqa: BLE001
                continue

    threading.Thread(target=envoyer, daemon=True).start()
