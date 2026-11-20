"""Logique d'affichage : moyenne glissante, mise à zéro, format français.
Comportement repris de flexion_bench_tk.py / torsion_bench_tk.py."""
import numpy as np
import pytest

from mesure import Mesures, RollingMean, fmt


# ---------------------------------------------------------------- format
@pytest.mark.parametrize("v, d, signe, attendu", [
    (12.34, 1, False, "12,3"), (-0.04, 1, False, "0,0"), (-0.4, 0, True, "0"),
    (617.4, 0, True, "+617"), (-615.6, 0, True, "-616"), (0.0, 0, True, "0")])
def test_fmt(v, d, signe, attendu):
    assert fmt(v, d, signed=signe) == attendu


# ---------------------------------------------------------------- moyenne
def test_rolling_mean_garde_les_n_derniers():
    m = RollingMean(3)
    assert m.mean() is None
    m.push(np.array([1.0, 2.0]))
    m.push(np.array([3.0, 4.0, 5.0]))
    assert m.mean() == pytest.approx(4.0)
    m.clear()
    assert m.mean() is None


def test_rolling_mean_au_moins_un():
    m = RollingMean(0.4)
    m.push(np.array([1.0, 7.0]))
    assert m.mean() == 7.0


# ---------------------------------------------------------------- Mesures
class Horloge:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def bloc(valeurs, n):
    return {k: np.full(n, float(v)) for k, v in valeurs.items()}


@pytest.fixture
def h():
    return Horloge()


def make(h, codes=("J1", "J2"), cadence=10.0, moyenne_s=1.0, tare_s=2.0):
    return Mesures(codes, cadence=cadence, moyenne_s=moyenne_s, tare_s=tare_s, clock=h)


def test_tare_initiale_masque_les_valeurs(h):
    m = make(h)
    m.debut_tare()
    m.ajouter(bloc({"J1": 100, "J2": -50}, 5))
    assert m.en_tare and not m.zero_fait
    assert m.valeurs() == {"J1": None, "J2": None}


def test_tare_puis_affichage_relatif(h):
    m = make(h)
    m.debut_tare()
    m.ajouter(bloc({"J1": 100, "J2": -50}, 20))
    h.t = 2.0
    assert m.maj() == "tare_finie"
    assert m.zero_fait and not m.en_tare
    m.ajouter(bloc({"J1": 110, "J2": -70}, 10))
    assert m.valeurs() == pytest.approx({"J1": 10.0, "J2": -20.0})


def test_moyenne_glissante_sur_la_duree_demandee(h):
    m = make(h, cadence=10.0, moyenne_s=1.0)       # 10 échantillons
    m.debut_tare()
    m.ajouter(bloc({"J1": 0, "J2": 0}, 10))
    h.t = 2.0
    m.maj()
    m.ajouter(bloc({"J1": 100, "J2": 0}, 5))
    m.ajouter(bloc({"J1": 200, "J2": 0}, 10))
    assert m.valeurs()["J1"] == pytest.approx(200.0)


def test_tare_prolongee_si_aucune_donnee(h):
    m = make(h)
    m.debut_tare()
    h.t = 5.0
    assert m.maj() is None
    assert m.en_tare
    m.ajouter(bloc({"J1": 3, "J2": 4}, 2))
    assert m.maj() == "tare_finie"


def test_tare_ignore_les_donnees_anterieures(h):
    m = make(h)
    m.debut_tare()
    m.ajouter(bloc({"J1": 0, "J2": 0}, 20))
    h.t = 2.0
    m.maj()
    m.ajouter(bloc({"J1": 50, "J2": 0}, 20))       # charge posée
    h.t = 3.0
    m.debut_tare()                                  # zéro refait sous charge
    m.ajouter(bloc({"J1": 80, "J2": 0}, 20))
    h.t = 5.0
    m.maj()
    assert m.valeurs()["J1"] is None               # moyennes vidées à la fin de la tare
    m.ajouter(bloc({"J1": 80, "J2": 0}, 5))
    assert m.valeurs()["J1"] == pytest.approx(0.0)


def test_pendant_une_nouvelle_tare_on_continue_d_afficher(h):
    m = make(h)
    m.debut_tare()
    m.ajouter(bloc({"J1": 0, "J2": 0}, 20))
    h.t = 2.0
    m.maj()
    m.ajouter(bloc({"J1": 30, "J2": 0}, 10))
    m.debut_tare()
    assert m.valeurs()["J1"] == pytest.approx(30.0)


def test_force_traitee_comme_une_voie(h):
    m = make(h, codes=("J1", "F"))
    m.debut_tare()
    m.ajouter(bloc({"J1": 5, "F": 1.7}, 20))
    h.t = 2.0
    m.maj()
    m.ajouter(bloc({"J1": 5, "F": 51.7}, 10))
    assert m.valeurs()["F"] == pytest.approx(50.0)


def test_voie_absente_d_un_bloc(h):
    m = make(h)
    m.ajouter({"J1": np.ones(3)})
    m.ajouter({"J1": None})
    assert m.valeurs()["J2"] is None


def test_reinit_change_la_cadence_et_garde_le_zero(h):
    m = make(h, cadence=10.0)
    m.debut_tare()
    m.ajouter(bloc({"J1": 100, "J2": 0}, 20))
    h.t = 2.0
    m.maj()
    m.nouvelle_cadence(4.0)                         # reconnexion : DAQmx a arrondi
    assert m.zero_fait
    m.ajouter(bloc({"J1": 101, "J2": 0}, 4))
    assert m.valeurs()["J1"] == pytest.approx(1.0)
