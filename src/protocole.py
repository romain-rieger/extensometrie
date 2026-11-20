"""Trames échangées entre le processus d'acquisition et l'interface.

Chaque message (tuple) est sérialisé par pickle et préfixé par sa longueur
(4 octets, gros-boutiste). Les deux programmes proviennent de la même
compilation : pickle est sûr ici (aucune donnée extérieure).
"""

import pickle
import struct
import threading

_ENTETE = struct.Struct(">I")


class Ecrivain:
    """Objet « file » côté acquisition : put(message) écrit une trame."""

    def __init__(self, flux):
        self.flux = flux
        self._verrou = threading.Lock()

    def put(self, message):
        data = pickle.dumps(message, protocol=pickle.HIGHEST_PROTOCOL)
        with self._verrou:
            self.flux.write(_ENTETE.pack(len(data)) + data)
            self.flux.flush()


def _lire_exactement(flux, n):
    morceaux, reste = [], n
    while reste:
        b = flux.read(reste)
        if not b:
            return None
        morceaux.append(b)
        reste -= len(b)
    return b"".join(morceaux)


def lire(flux):
    """Générateur des messages reçus ; s'arrête à la fin du flux."""
    while True:
        h = _lire_exactement(flux, _ENTETE.size)
        if h is None:
            return
        data = _lire_exactement(flux, _ENTETE.unpack(h)[0])
        if data is None:
            return
        yield pickle.loads(data)
