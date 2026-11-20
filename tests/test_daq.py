"""Accès matériel unifié, testé avec le faux nidaqmx (tests/fake_nidaqmx.py)."""
import time

import numpy as np
import pytest

import bancs
import fake_nidaqmx as fk

FLEX = bancs.get("flexion_645730")
FLEX2 = bancs.get("flexion_645726")
TORS1 = bancs.get("torsion_1.x")
TORS2 = bancs.get("torsion_2.x")


@pytest.fixture
def daq():
    import daq as module
    return module


def install(devs):
    return fk.install(devs)


# ================================================================ détection
def test_detection_flexion_in1266(daq):
    install(fk.poste_flexion_in1266())
    hw = daq.detecter(FLEX)
    assert hw["chassis"] == "cDAQ2"
    assert hw["modules"] == ["cDAQ2Mod1", "cDAQ2Mod2"]
    assert daq.voie_physique(FLEX, hw["modules"], 4) == "cDAQ2Mod2/ai0"
    assert daq.voie_physique(FLEX, hw["modules"], 5) == "cDAQ2Mod2/ai1"


def test_detection_flexion_chassis_fantome_ecarte(daq):
    install(fk.poste_flexion_fantome())
    assert daq.detecter(FLEX)["chassis"] == "cDAQ2"


def test_detection_torsion(daq):
    install(fk.poste_torsion())
    hw = daq.detecter(TORS1)
    assert hw["modules"] == ["cDAQ1Mod1"]
    assert daq.voie_physique(TORS1, hw["modules"], 5) == "cDAQ1Mod1/ai5"


def test_detection_torsion_fantome_ecarte(daq):
    install(fk.poste_torsion_fantome())
    assert daq.detecter(TORS2)["modules"] == ["cDAQ3Mod1"]


def test_flexion_choisie_sur_un_poste_de_torsion(daq):
    install(fk.poste_torsion())
    with pytest.raises(daq.MaterielIntrouvable) as e:
        daq.detecter(FLEX)
    msg = str(e.value)
    assert "deux NI-9219" in msg
    assert "NI 9235" in msg
    assert "banc de torsion" in msg


def test_torsion_choisie_sur_un_poste_de_flexion(daq):
    install(fk.poste_flexion_in1266())
    with pytest.raises(daq.MaterielIntrouvable) as e:
        daq.detecter(TORS2)
    msg = str(e.value)
    assert "NI-9235" in msg and "banc de flexion" in msg


def test_aucun_materiel(daq):
    install([])
    with pytest.raises(daq.MaterielIntrouvable, match="aucun"):
        daq.detecter(TORS1)


def test_un_seul_9219_n_est_pas_un_banc_de_flexion(daq):
    install(fk.chassis("cDAQ1", "cDAQ-9170", ["NI 9219"]))
    with pytest.raises(daq.MaterielIntrouvable):
        daq.detecter(FLEX)


# ================================================================ ouverture
def _canaux(acq):
    return acq.task.ai_channels.list


def test_ouverture_flexion(daq):
    etat = install(fk.poste_flexion_in1266())
    acq = daq.Acquisition(FLEX, simulate=False)
    info = acq.open()
    ch = _canaux(acq)
    assert [c.name for c in ch] == ["J1", "J2", "J3", "J4", "J5", "Force"]
    assert [c.phys for c in ch] == ["cDAQ2Mod1/ai0", "cDAQ2Mod1/ai1", "cDAQ2Mod1/ai2",
                                    "cDAQ2Mod1/ai3", "cDAQ2Mod2/ai0", "cDAQ2Mod2/ai1"]
    assert [c.kw["gage_factor"] for c in ch[:5]] == [2.120, 2.120, 2.110, 2.130, 2.110]
    assert all(c.excit == 2.5 for c in ch)
    assert all(c.ai_adc_timing_mode == "ADCTimingMode.HIGH_RESOLUTION" for c in ch)
    f = ch[5].kw
    assert (f["first_electrical_val"], f["second_electrical_val"]) == (0.0, 3.24429)
    assert (f["first_physical_val"], f["second_physical_val"]) == (0.0, 1000.0)
    assert f["nominal_bridge_resistance"] == 350.0
    assert acq.task.timing.rate == 2.0
    assert acq.task.timing.mode == "AcquisitionType.CONTINUOUS"
    assert info["cadence"] == 2.0
    assert info["chassis"] == "cDAQ2 (cDAQ-9173)"
    assert (info["excitation_jauges"], info["excitation_force"]) == (2.5, 2.5)
    # tâches de test fermées : seule la tâche d'acquisition reste ouverte
    assert [t for t in etat.tasks if not t.closed] == [acq.task]


def test_ouverture_flexion_autre_cellule(daq):
    install(fk.poste_flexion_in1266())
    acq = daq.Acquisition(FLEX2, simulate=False)
    acq.open()
    assert _canaux(acq)[5].kw["second_electrical_val"] == 3.23821


@pytest.mark.parametrize("banc, gf", [(TORS1, [2.070, 2.095, 2.070] * 2),
                                      (TORS2, [2.095, 2.110, 2.095] * 2)])
def test_ouverture_torsion(daq, banc, gf):
    etat = install(fk.poste_torsion())
    acq = daq.Acquisition(banc, simulate=False)
    info = acq.open()                         # -201087 si une tâche de test sans horloge
    ch = _canaux(acq)
    assert [c.name for c in ch] == ["J1", "J2", "J3", "J4", "J5", "J6"]
    assert [c.phys for c in ch] == [f"cDAQ1Mod1/ai{i}" for i in range(6)]
    assert [c.kw["gage_factor"] for c in ch] == gf
    assert all(c.excit == 2.0 for c in ch)
    assert all(c.ai_adc_timing_mode is None for c in ch)
    assert acq.task.timing.rate == 1000.0
    assert info["excitation_force"] is None
    assert [t for t in etat.tasks if not t.closed] == [acq.task]


def test_torsion_le_9235_exige_l_horloge_meme_en_test(daq):
    """Régression du 15/10 : sans horloge, la vérification lève -201087."""
    install(fk.poste_torsion())
    acq = daq.Acquisition(TORS1, simulate=False)
    acq.open()
    tests = [t for t in fk.ETAT.tasks if t is not acq.task]
    assert tests and all(t.timing.rate is not None for t in tests)


def test_cadence_effective_retournee(daq):
    etat = install(fk.poste_torsion())
    etat.rate_coerce = lambda r: 1025.641
    info = daq.Acquisition(TORS1, simulate=False).open()
    assert info["cadence"] == pytest.approx(1025.641)


def test_aucune_excitation_acceptee(daq, monkeypatch):
    install(fk.poste_torsion())
    monkeypatch.setitem(fk.ACCEPTED_EXCIT, "9235", (9.9,))
    with pytest.raises(RuntimeError, match="aucune excitation"):
        daq.Acquisition(TORS1, simulate=False).open()


def test_mauvais_type_de_banc_a_l_ouverture(daq):
    install(fk.poste_torsion())
    with pytest.raises(daq.MaterielIntrouvable):
        daq.Acquisition(FLEX, simulate=False).open()


def test_reouverture_apres_coupure(daq):
    """Châssis rebranché sous un autre nom : détection refaite à chaque open()."""
    install(fk.poste_torsion())
    acq = daq.Acquisition(TORS1, simulate=False)
    acq.open()
    acq.close()
    install(fk.chassis("cDAQ4", "cDAQ-9170", ["NI 9235"]))
    acq.open()
    assert _canaux(acq)[0].phys == "cDAQ4Mod1/ai0"


# ================================================================ lecture
def test_lecture_de_tout_le_disponible(daq):
    etat = install(fk.poste_flexion_in1266())
    acq = daq.Acquisition(FLEX, simulate=False)
    acq.open()
    etat.value = {"cDAQ2Mod1/ai0": 617e-6, "cDAQ2Mod2/ai1": 98.9}
    etat.avail = 7
    data = acq.read()
    assert set(data) == {"J1", "J2", "J3", "J4", "J5", "F"}
    assert data["J1"] == pytest.approx(np.full(7, 617.0))      # µdef
    assert data["F"] == pytest.approx(np.full(7, 98.9))         # N
    assert etat.avail == 0
    assert acq.read() is None


def test_lecture_torsion_sans_force(daq):
    etat = install(fk.poste_torsion())
    acq = daq.Acquisition(TORS2, simulate=False)
    acq.open()
    etat.avail = 3
    assert set(acq.read()) == {"J1", "J2", "J3", "J4", "J5", "J6"}


def test_erreur_de_lecture_remonte(daq):
    etat = install(fk.poste_torsion())
    acq = daq.Acquisition(TORS2, simulate=False)
    acq.open()
    etat.avail = 3
    etat.read_error = fk.DaqError("gone", -201003)
    with pytest.raises(fk.DaqError):
        acq.read()


# ================================================================ simulation
@pytest.mark.parametrize("banc", list(bancs.BANCS.values()), ids=list(bancs.BANCS))
def test_simulation(daq, banc):
    acq = daq.Acquisition(banc, simulate=True)
    info = acq.open()
    assert info["chassis"] == "simulation"
    time.sleep(0.6)
    data = acq.read()
    attendu = {j.code for j in banc.jauges} | ({"F"} if banc.force else set())
    assert set(data) == attendu
    assert all(len(v) >= 1 for v in data.values())
    acq.close()


# ================================================================ messages
def test_messages_d_erreur(daq):
    assert "débranché" in daq.describe_error(fk.DaqError("x", -201003))
    assert "horloge" in daq.describe_error(fk.DaqError("x", -201087))
    assert "Driver NI-DAQmx introuvable" in daq.describe_error(fk.DaqNotFoundError("x"))
    imp = ImportError("No module named 'nidaqmx'", name="nidaqmx")
    assert "nidaqmx" in daq.describe_error(imp)
    assert daq.describe_error(fk.DaqError("ligne 1\nligne 2", -1)) == "DAQmx -1 : ligne 1"


def test_erreurs_fatales(daq):
    assert daq.is_fatal(fk.DaqError("x", -200090))
    assert daq.is_fatal(fk.DaqNotFoundError("x"))
    assert daq.is_fatal(ImportError("x"))
    assert not daq.is_fatal(fk.DaqError("x", -201003))
    assert not daq.is_fatal(daq.MaterielIntrouvable("x"))
