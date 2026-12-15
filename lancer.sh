#!/bin/sh
# Twin Picks (Linux / macOS) : outils/lanceur.py met le jeu à jour (git), installe ce qui manque, puis le lance.
# Linux : le Python du jeu (donnees/venv, créé par installer.sh) s'il existe.
cd "$(dirname "$0")" || exit 1
PY=python3
[ -x donnees/venv/bin/python ] && PY=donnees/venv/bin/python
exec "$PY" outils/lanceur.py "$@"
