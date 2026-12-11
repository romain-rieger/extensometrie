#!/bin/bash
# Extensometrie sur Mac, en SIMULATION (NI-DAQmx n'existe pas sous macOS).
#   bash run_simulation_mac.command       -> application
#   bash run_simulation_mac.command --tests -> tests automatiques
# Script identique dans Instab et Extensometrie (seule la ligne PAIRES diffère).
# Premier lancement : crée .venv_mac, qui RÉUTILISE les bibliothèques déjà
# installées dans le Python Homebrew (--system-site-packages) et n'installe
# que celles qui manquent.
PAIRES="PySide6:PySide6-Essentials numpy:numpy"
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
[ "$1" = "--tests" ] && PAIRES="$PAIRES pytest:pytest pytestqt:pytest-qt"
for paire in $PAIRES; do
  mod=${paire%%:*}; pkg=${paire##*:}
  if ! .venv_mac/bin/python -c "import $mod" 2>/dev/null; then
    echo "Installation de $pkg (absent)..."
    .venv_mac/bin/python -m pip install "$pkg" || { read -r; exit 1; }
  fi
done
if [ "$1" = "--tests" ]; then
  .venv_mac/bin/python -m pytest -q
else
  .venv_mac/bin/python src/main.py --simulation "$@"
fi
