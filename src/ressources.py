"""Fichiers de ressources (icône) : à côté des sources, ou dans l'exe compilé
(sys._MEIPASS, embarqués par build_windows.bat avec --add-data)."""

import os
import sys


def chemin(nom):
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, nom)
