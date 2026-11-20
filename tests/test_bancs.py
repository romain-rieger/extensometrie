"""Profils des 4 bancs : valeurs issues des fiches constructeur et des
programmes Flexion_SN*.exe / Torsion_*.exe validés sur les bancs."""
import pytest

import bancs


def test_quatre_bancs_dans_l_ordre():
    assert list(bancs.BANCS) == ["flexion_645726", "flexion_645730",
                                 "torsion_1.x", "torsion_2.x"]


def test_familles():
    assert [b.famille for b in bancs.BANCS.values()] == [
        "flexion", "flexion", "torsion", "torsion"]


@pytest.mark.parametrize("cle, mv_v", [("flexion_645726", 3.23821),
                                       ("flexion_645730", 3.24429)])
def test_cellule_de_force_deduite_du_sn(cle, mv_v):
    f = bancs.BANCS[cle].force
    assert f.sn == cle.split("_")[1]
    assert f.mv_v == mv_v
    assert f.capacite_n == 1000.0
    assert f.voie == 5
    assert f.r_pont_ohm == 350.0


def test_jauges_flexion():
    b = bancs.BANCS["flexion_645726"]
    assert [(j.code, j.voie, j.gf) for j in b.jauges] == [
        ("J1", 0, 2.120), ("J2", 1, 2.120), ("J3", 2, 2.110),
        ("J4", 3, 2.130), ("J5", 4, 2.110)]
    assert bancs.BANCS["flexion_645730"].jauges == b.jauges


@pytest.mark.parametrize("cle, gf", [("torsion_1.x", (2.070, 2.095, 2.070)),
                                     ("torsion_2.x", (2.095, 2.110, 2.095))])
def test_jauges_torsion(cle, gf):
    b = bancs.BANCS[cle]
    assert b.force is None
    assert [(j.code, j.voie) for j in b.jauges] == [
        ("J1", 0), ("J2", 1), ("J3", 2), ("J4", 3), ("J5", 4), ("J6", 5)]
    assert tuple(j.gf for j in b.jauges[:3]) == gf      # rosette inférieure
    assert tuple(j.gf for j in b.jauges[3:]) == gf      # rosette supérieure


def test_disposition_flexion():
    b = bancs.BANCS["flexion_645730"]
    assert [(c.titre, c.codes) for c in b.cartes] == [
        ("DÉFORMATIONS", ("J1", "J2", "J3", "J4", "J5"))]


def test_disposition_torsion_rosette_superieure_en_haut():
    b = bancs.BANCS["torsion_2.x"]
    assert [(c.titre, c.codes) for c in b.cartes] == [
        ("ROSETTE SUPÉRIEURE", ("J4", "J5", "J6")),
        ("ROSETTE INFÉRIEURE", ("J1", "J2", "J3"))]


def test_libelles_des_jauges():
    fl = {j.code: j.libelle for j in bancs.BANCS["flexion_645726"].jauges}
    assert fl == {"J1": "Jauge sup", "J2": "Jauge inf", "J3": "Rosette gauche",
                  "J4": "Rosette centrale", "J5": "Rosette droite"}
    to = {j.code: j.libelle for j in bancs.BANCS["torsion_1.x"].jauges}
    assert to == {"J1": "Grille 1", "J2": "Grille 2", "J3": "Grille 3",
                  "J4": "Grille 1", "J5": "Grille 2", "J6": "Grille 3"}


def test_chaque_jauge_affichee_une_fois():
    for b in bancs.BANCS.values():
        affichees = [c for carte in b.cartes for c in carte.codes]
        assert sorted(affichees) == sorted(j.code for j in b.jauges)


def test_materiel_par_famille():
    fl = bancs.BANCS["flexion_645726"].materiel
    assert (fl.module, fl.n_modules, fl.voies_par_module) == ("9219", 2, 4)
    assert (fl.cadence, fl.mode_adc, fl.horloge_test) == (2.0, "HIGH_RESOLUTION", False)
    to = bancs.BANCS["torsion_1.x"].materiel
    assert (to.module, to.n_modules, to.voies_par_module) == ("9235", 1, 8)
    assert (to.cadence, to.mode_adc, to.horloge_test) == (1000.0, None, True)


def test_reglages_affichage():
    fl = bancs.BANCS["flexion_645726"]
    assert (fl.moyenne_s, fl.tare_s) == (3.0, 5.0)
    to = bancs.BANCS["torsion_2.x"]
    assert (to.moyenne_s, to.tare_s) == (1.0, 2.0)


def test_noms_affiches_dans_la_liste():
    noms = [b.nom for b in bancs.BANCS.values()]
    assert noms == ["Flexion – capteur de force S/N 645726",
                    "Flexion – capteur de force S/N 645730",
                    "Torsion 1.x (bancs 1.1 et 1.2)",
                    "Torsion 2.x (bancs 2.1 et 2.2)"]


def test_banc_inconnu():
    with pytest.raises(KeyError, match="Banc inconnu"):
        bancs.get("flexion_999")


def test_description_courte():
    assert "GF 2,095 / 2,110 / 2,095" in bancs.BANCS["torsion_2.x"].detail()
    assert "3,24429 mV/V à 1000 N" in bancs.BANCS["flexion_645730"].detail()
