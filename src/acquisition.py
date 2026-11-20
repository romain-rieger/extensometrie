"""
Processus d'acquisition (sans Qt)
=================================

L'interface (PySide6) lance acquisition_main.py (ou l'exe compilé
correspondant) comme programme séparé : sur les postes du TP, charger Qt et
nidaqmx dans le même processus fait planter DAQmxCreateTask (access
violation). Ce module et ceux qu'il importe n'importent jamais Qt.

run() envoie ses messages dans q (file, ou protocole.Ecrivain) :
    ("ouvert",  info)    tâche ouverte : châssis, cadence effective, excitations
    ("data",    bloc)    {code: tableau µdef, "F": tableau N}
    ("attente", texte)   ouverture impossible (matériel absent ou mauvais banc) :
                         nouvelle tentative dans retry_s
    ("coupure", texte)   erreur en cours d'acquisition : réouverture dans retry_s
    ("fatal",   texte)   erreur sans espoir de reprise (driver absent...) : fin
"""

import sys

import bancs
import daq

RETRY_S = 3.0           # délai avant nouvelle tentative
PERIOD_S = 0.2          # période de lecture


def run(cle_banc, simulate, q, stop, retry_s=RETRY_S, period_s=PERIOD_S,
        verifier_qt=True):
    if verifier_qt and any(m == "PySide6" or m.startswith("PySide6.") for m in sys.modules):
        q.put(("fatal", "Qt est chargé dans le processus d'acquisition : "
                        "erreur de programmation (voir acquisition.py)."))
        return
    acq = daq.Acquisition(bancs.get(cle_banc), simulate=simulate)
    try:
        while not stop.is_set():
            try:
                info = acq.open()
            except Exception as exc:            # noqa: BLE001
                acq.close()
                msg = daq.describe_error(exc)
                if daq.is_fatal(exc):
                    q.put(("fatal", msg))
                    return
                q.put(("attente", msg))
                stop.wait(retry_s)
                continue
            q.put(("ouvert", info))
            try:
                while not stop.wait(period_s):
                    bloc = acq.read()
                    if bloc is not None:
                        q.put(("data", bloc))
            except Exception as exc:            # noqa: BLE001
                acq.close()
                if stop.is_set():
                    return
                q.put(("coupure", daq.describe_error(exc)))
                stop.wait(retry_s)
    finally:
        acq.close()


def main(argv=None):
    """Point d'entrée du programme d'acquisition autonome (acquisition_main.py)."""
    import argparse
    import threading

    import protocole

    p = argparse.ArgumentParser(prog="Extensometrie_acquisition")
    p.add_argument("--banc", required=True, choices=list(bancs.BANCS))
    p.add_argument("--simulation", action="store_true")
    a = p.parse_args(sys.argv[1:] if argv is None else argv)

    sortie = sys.stdout.buffer
    sys.stdout = sys.stderr             # aucun print ne doit corrompre les trames
    stop = threading.Event()

    def surveiller_stdin():             # fin de stdin = arrêt demandé (ou interface fermée)
        try:
            while sys.stdin.buffer.read(1024):
                pass
        except Exception:               # noqa: BLE001
            pass
        stop.set()

    threading.Thread(target=surveiller_stdin, daemon=True).start()
    import os
    try:
        run(a.banc, a.simulation, protocole.Ecrivain(sortie), stop)
    except (BrokenPipeError, OSError):  # interface disparue
        pass
    # Sortie immédiate : le fil qui lit stdin peut rester bloqué et faire
    # échouer la finalisation de Python (abort, code -6 / 0xC0000409).
    try:
        sortie.flush()
        sys.stderr.flush()
    except Exception:                   # noqa: BLE001
        pass
    os._exit(0)
