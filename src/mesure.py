"""
Traitement des mesures pour l'affichage (sans Qt ni nidaqmx)
============================================================

  - moyenne glissante sur `moyenne_s` secondes (rejet du 50 Hz en torsion :
    1 s = 50 périodes ; réduction du bruit en flexion : 3 s) ;
  - mise à zéro logicielle : moyenne de chaque voie sur `tare_s` secondes
    (déséquilibre initial des quarts de pont, jusqu'à quelques milliers de µdef) ;
  - pendant la tare INITIALE, aucune valeur n'est affichée (valeurs brutes sans
    intérêt) ; pendant une tare demandée ensuite, l'affichage continue.

La force est traitée comme une voie de plus (code "F").
"""

import time

import numpy as np


def fmt(value, decimals, signed=False):
    """Nombre au format français (virgule décimale), sans « -0 »."""
    if round(value, decimals) == 0:
        value = 0.0
    s = f"{value:+.{decimals}f}" if signed and value != 0 else f"{value:.{decimals}f}"
    return s.replace(".", ",")


class RollingMean:
    """Moyenne glissante sur les n derniers échantillons."""

    def __init__(self, n):
        self.n = max(1, int(round(n)))
        self.buf = np.empty(0)

    def push(self, x):
        self.buf = np.concatenate((self.buf, np.asarray(x, dtype=float)))[-self.n:]

    def mean(self):
        return float(self.buf.mean()) if self.buf.size else None

    def clear(self):
        self.buf = np.empty(0)


class Mesures:
    """État d'affichage d'un banc : moyennes, zéros, tare en cours."""

    def __init__(self, codes, cadence, moyenne_s, tare_s, clock=time.perf_counter):
        self.codes = list(codes)
        self.moyenne_s = moyenne_s
        self.tare_s = tare_s
        self.clock = clock
        self.offset = {c: 0.0 for c in self.codes}
        self.zero_fait = False
        self.fin_tare = None
        self._somme = {}
        self._n = {}
        self.nouvelle_cadence(cadence)

    # ------------------------------------------------------------------
    @property
    def en_tare(self):
        return self.fin_tare is not None

    def nouvelle_cadence(self, cadence):
        """(Re)crée les moyennes ; le zéro est conservé (reconnexion)."""
        self.cadence = float(cadence)
        self.moy = {c: RollingMean(self.cadence * self.moyenne_s) for c in self.codes}

    def debut_tare(self):
        self.fin_tare = self.clock() + self.tare_s
        self._somme = {c: 0.0 for c in self.codes}
        self._n = {c: 0 for c in self.codes}

    def annuler_tare(self):
        self.fin_tare = None

    def ajouter(self, bloc):
        """bloc : {code: tableau d'échantillons (ou None)}."""
        for c, x in bloc.items():
            if c not in self.moy or x is None or len(x) == 0:
                continue
            self.moy[c].push(x)
            if self.en_tare:
                self._somme[c] += float(np.sum(x))
                self._n[c] += len(x)

    def maj(self):
        """À appeler après chaque lecture. Retourne "tare_finie" à la fin d'une tare."""
        if not self.en_tare or self.clock() < self.fin_tare:
            return None
        if min(self._n.values()) == 0:          # pas encore de données : prolonger
            return None
        for c in self.codes:
            self.offset[c] = self._somme[c] / self._n[c]
            self.moy[c].clear()
        self.fin_tare = None
        self.zero_fait = True
        return "tare_finie"

    def valeurs(self):
        """{code: valeur relative au zéro, ou None (rien à afficher)}."""
        if self.en_tare and not self.zero_fait:
            return {c: None for c in self.codes}
        out = {}
        for c in self.codes:
            m = self.moy[c].mean()
            out[c] = None if m is None else m - self.offset[c]
        return out
