#!/bin/bash
# Lance l'application sur Mac, en SIMULATION (NI-DAQmx n'existe pas sous macOS).
#   bash lancer_mac.command           -> application
#   bash lancer_mac.command --tests   -> tests automatiques
# Premier lancement : crée .venv_mac, qui RÉUTILISE les bibliothèques déjà
# installées dans le Python Homebrew (--system-site-packages) et n'installe
# que celles qui manquent.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv_mac/bin/python ]; then
  PY=""
  for c in python3 python3.14 python3.13 python3.12 python3.11; do
    if command -v "$c" >/dev/null && "$c" -c "import PySide6" 2>/dev/null; then PY=$(command -v "$c"); break; fi
  done
  [ -z "$PY" ] && PY=$(command -v python3)
  if [ -z "$PY" ]; then echo "Python 3 introuvable (brew install python)"; read -r; exit 1; fi
  echo "Création de .venv_mac avec $PY (réutilise les bibliothèques existantes)..."
  "$PY" -m venv --system-site-packages .venv_mac || { read -r; exit 1; }
fi
paires="PySide6:PySide6-Essentials numpy:numpy"
[ "$1" = "--tests" ] && paires="$paires pytest:pytest pytestqt:pytest-qt"
for paire in $paires; do
  mod=${paire%%:*}; pkg=${paire##*:}
  if ! .venv_mac/bin/python -c "import $mod" 2>/dev/null; then
    echo "Installation de $pkg (absent)..."
    .venv_mac/bin/python -m pip install "$pkg" || { read -r; exit 1; }
  fi
done
if [ "$1" = "--tests" ]; then
  .venv_mac/bin/python -m pytest -q
else
  .venv_mac/bin/python src/main.py --simulation
fi
