"""Processus d'acquisition séparé : programme autonome sans Qt, dialogue par
tube (trames pickle préfixées par leur longueur), comme dans l'exe."""
import io
import os
import queue
import subprocess
import sys
import time

import numpy as np
import pytest

import protocole

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


# ---------------------------------------------------------------- trames
def test_aller_retour_des_trames():
    buf = io.BytesIO()
    w = protocole.Ecrivain(buf)
    w.put(("ouvert", {"cadence": 1000.0}))
    w.put(("data", {"J1": np.arange(3.0)}))
    buf.seek(0)
    msgs = list(protocole.lire(buf))
    assert msgs[0] == ("ouvert", {"cadence": 1000.0})
    assert msgs[1][1]["J1"].tolist() == [0.0, 1.0, 2.0]


def test_trame_tronquee_ignoree():
    buf = io.BytesIO()
    protocole.Ecrivain(buf).put(("data", {"J1": np.ones(10)}))
    tronque = io.BytesIO(buf.getvalue()[:-5])
    assert list(protocole.lire(tronque)) == []


# ---------------------------------------------------------------- programme
def lancer_programme(*args):
    return subprocess.Popen([sys.executable, os.path.join(SRC, "acquisition_main.py"),
                             *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)


def test_programme_autonome_en_simulation():
    p = lancer_programme("--banc", "torsion_1.x", "--simulation")
    msgs = protocole.lire(p.stdout)
    kind, info = next(msgs)
    assert kind == "ouvert" and info["chassis"] == "simulation"
    kind, bloc = next(msgs)
    assert kind == "data" and set(bloc) == {"J1", "J2", "J3", "J4", "J5", "J6"}
    t = time.time()
    p.stdin.close()                          # fermeture du tube = arrêt demandé
    assert p.wait(5) == 0
    assert time.time() - t < 3


def test_programme_banc_inconnu():
    p = lancer_programme("--banc", "flexion_1", "--simulation")
    assert p.wait(10) != 0


def test_programme_sans_qt():
    code = ("import sys, runpy; sys.argv=['x','--banc','torsion_1.x','--simulation'];"
            "import acquisition_main, acquisition, daq;"
            "assert not any(m.startswith('PySide6') for m in sys.modules)")
    subprocess.run([sys.executable, "-c", code], cwd=SRC, check=True)


# ---------------------------------------------------------------- lanceur (interface)
def recevoir(q, kind, timeout=10):
    fin = time.time() + timeout
    vus = []
    while time.time() < fin:
        try:
            m = q.get(timeout=0.1)
        except queue.Empty:
            continue
        vus.append(m[0])
        if m[0] == kind:
            return m
    raise AssertionError(f"pas de {kind!r} ; reçus : {vus}")


def test_lanceur_demarre_et_arrete(qapp):
    import gui
    lanceur = gui.LanceurProcessus()
    q = lanceur.start("flexion_645730", True)
    assert recevoir(q, "ouvert")[1]["chassis"] == "simulation"
    recevoir(q, "data")
    proc = lanceur.proc
    t = time.time()
    lanceur.stop()
    assert proc.poll() is not None and time.time() - t < 3
    assert lanceur.proc is None


def test_lanceur_signale_un_arret_brutal(qapp):
    """Plantage du processus (ex. access violation DAQmx) : message explicite."""
    import gui
    lanceur = gui.LanceurProcessus()
    q = lanceur.start("torsion_2.x", True)
    recevoir(q, "ouvert")
    lanceur.proc.kill()
    kind, texte = recevoir(q, "fatal")
    assert "processus d'acquisition" in texte
    lanceur.stop()


def test_lanceur_redemarrage_immediat(qapp):
    import gui
    lanceur = gui.LanceurProcessus()
    lanceur.start("torsion_1.x", True)
    q = lanceur.start("torsion_2.x", True)
    recevoir(q, "ouvert")
    lanceur.stop()


def test_programme_erreur_fatale_sort_proprement():
    """Sans driver NI-DAQmx (cas de ce poste de test) : message fatal, puis fin
    propre du programme même si l'interface n'a pas fermé le tube."""
    pytest.importorskip("nidaqmx")
    p = lancer_programme("--banc", "torsion_1.x")
    kind, texte = next(protocole.lire(p.stdout))
    if kind != "fatal":                  # driver NI-DAQmx installé sur ce poste
        p.stdin.close()
        p.wait(5)
        pytest.skip("driver NI-DAQmx présent : cas non reproductible ici")
    assert p.wait(5) == 0
