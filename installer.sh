#!/bin/sh
# Twin Picks sur Linux (Mint, Ubuntu, Debian…) ou Mac. À lancer UNE fois, depuis un terminal :
#
#   git clone https://github.com/COMPTE/DEPOT.git ~/twin-picks && sh ~/twin-picks/installer.sh
#   (COMPTE/DEPOT : l'adresse du dépôt du jeu sur GitHub)
#
# Crée l'icône « Twin Picks » (menu des applications et bureau). Chaque lancement met le jeu à jour (git).
cd "$(dirname "$0")" || exit 1
ICI="$(pwd)"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) echo "Sous Windows, lancez installer.bat."; exit 1 ;;
esac
chmod +x lancer.sh
mkdir -p donnees

if [ "$(uname)" = "Darwin" ]; then
  python3 -m pip install --quiet --disable-pip-version-check -r requirements.txt
  cp requirements.txt donnees/requirements.installe
  printf '#!/bin/sh\nexec "%s/lancer.sh"\n' "$ICI" > "$HOME/Desktop/Twin Picks.command"
  chmod +x "$HOME/Desktop/Twin Picks.command"
  echo "« Twin Picks.command » est sur le bureau."; exit 0
fi

# Python, son module venv et git (Linux Mint récent n'accepte plus pip hors d'un environnement à part : le jeu a le sien)
manque=""
command -v python3 >/dev/null 2>&1 || manque="$manque python3"
command -v git >/dev/null 2>&1 || manque="$manque git"
python3 -c "import venv, ensurepip" >/dev/null 2>&1 || manque="$manque python3-venv"
if [ -n "$manque" ]; then
  if command -v apt-get >/dev/null 2>&1; then
    echo "Installation de :$manque (votre mot de passe va être demandé)"
    sudo apt-get install -y $manque || { echo "Installation impossible. Installez$manque puis relancez ce script."; exit 1; }
  else
    echo "Installez d'abord :$manque, puis relancez ce script."; exit 1
  fi
fi

echo "Préparation du Python du jeu (une à deux minutes la première fois)…"
[ -x donnees/venv/bin/python ] || python3 -m venv donnees/venv || { echo "Création de l'environnement impossible."; exit 1; }
donnees/venv/bin/python -m pip install --quiet --disable-pip-version-check --upgrade pip
donnees/venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt && cp requirements.txt donnees/requirements.installe

ENTREE="[Desktop Entry]
Type=Application
Name=Twin Picks
Comment=Le quiz cinéma des soirées
Exec=\"$ICI/lancer.sh\"
Icon=$ICI/web/icone.png
Terminal=false
Categories=Game;
StartupNotify=true"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"
printf '%s\n' "$ENTREE" > "$APPS/twin-picks.desktop"
chmod +x "$APPS/twin-picks.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" 2>/dev/null
BUREAU="$(xdg-user-dir DESKTOP 2>/dev/null)"
[ -d "$BUREAU" ] || BUREAU="$HOME/Bureau"
[ -d "$BUREAU" ] || BUREAU="$HOME/Desktop"
if [ -d "$BUREAU" ]; then
  printf '%s\n' "$ENTREE" > "$BUREAU/twin-picks.desktop"
  chmod +x "$BUREAU/twin-picks.desktop"
  command -v gio >/dev/null 2>&1 && gio set "$BUREAU/twin-picks.desktop" metadata::trusted true 2>/dev/null
fi
echo ""
echo "C'est prêt : « Twin Picks » est dans le menu des applications et sur le bureau."
