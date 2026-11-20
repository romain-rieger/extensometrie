"""Processus d'acquisition : messages, reconnexion, absence de Qt."""
import os
import queue
import subprocess
import sys
import threading
import time

import pytest

import fake_nidaqmx as fk

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


def lancer(cle, simulate=False, retry_s=0.05, period_s=0.01):
    import acquisition
    q, stop = queue.Queue(), threading.Event()
    th = threading.Thread(target=acquisition.run, args=(cle, simulate, q, stop),
                          kwargs={"retry_s": retry_s, "period_s": period_s, "verifier_qt": False}, daemon=True)
    th.start()
    return q, stop, th


def attendre(q, kind, timeout=2.0):
    """Premier message de type `kind` (les autres sont renvoyés dans une liste)."""
    vus = []
    fin = time.time() + timeout
    while time.time() < fin:
        try:
            m = q.get(timeout=0.05)
        except queue.Empty:
            continue
        vus.append(m)
        if m[0] == kind:
            return m, vus
    raise AssertionError(f"pas de message {kind!r} ; reçus : {vus}")


def test_ouverture_puis_donnees():
    etat = fk.install(fk.poste_torsion())
    q, stop, th = lancer("torsion_1.x")
    m, _ = attendre(q, "ouvert")
    assert m[1]["cadence"] == 1000.0
    etat.value = {"cDAQ1Mod1/ai0": 100e-6}
    etat.avail = 5
    m, _ = attendre(q, "data")
    assert m[1]["J1"].tolist() == pytest.approx([100.0] * 5)
    stop.set()
    th.join(1)
    assert not th.is_alive()
    assert all(t.closed for t in etat.tasks)          # tâche fermée à l'arrêt


def test_mauvais_banc_message_puis_nouvelle_tentative():
    fk.install(fk.poste_torsion())
    q, stop, th = lancer("flexion_645726")
    m1, _ = attendre(q, "attente")
    assert "banc de torsion" in m1[1]
    m2, _ = attendre(q, "attente")                     # retente sans fin
    stop.set()
    th.join(1)


def test_branchement_tardif():
    fk.install([])
    q, stop, th = lancer("torsion_2.x")
    attendre(q, "attente")
    fk.ETAT.devices = fk.poste_torsion()               # le châssis est branché
    attendre(q, "ouvert")
    stop.set()
    th.join(1)


def test_coupure_puis_reconnexion():
    etat = fk.install(fk.poste_torsion())
    q, stop, th = lancer("torsion_2.x")
    attendre(q, "ouvert")
    etat.read_error = fk.DaqError("gone", -201003)
    etat.avail = 3
    m, _ = attendre(q, "coupure")
    assert "débranché" in m[1]
    attendre(q, "ouvert")
    stop.set()
    th.join(1)


def test_erreur_fatale_arrete_le_processus():
    fk.install(fk.poste_torsion())

    def boom(self, name=""):
        raise fk.DaqError("lib", -200090)
    old = fk.Task.__init__
    fk.Task.__init__ = boom
    try:
        q, stop, th = lancer("torsion_2.x")
        m, _ = attendre(q, "fatal")
        assert "NI-DAQmx" in m[1]
        th.join(1)
        assert not th.is_alive()
    finally:
        fk.Task.__init__ = old


def test_le_processus_d_acquisition_ne_charge_pas_qt():
    code = ("import sys; import acquisition, daq, bancs, mesure; "
            "assert not any(m.startswith('PySide6') for m in sys.modules)")
    subprocess.run([sys.executable, "-c", code], cwd=SRC, check=True)


def test_refus_si_qt_charge(monkeypatch):
    import acquisition
    monkeypatch.setitem(sys.modules, "PySide6", object())
    q = queue.Queue()
    acquisition.run("torsion_1.x", False, q, threading.Event())
    kind, msg = q.get_nowait()
    assert kind == "fatal" and "Qt" in msg

