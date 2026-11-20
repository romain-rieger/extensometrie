"""Interface PySide6 : liste des bancs, panneau adaptatif, flux des messages.
Le processus d'acquisition est remplacé par un faux lanceur (file en mémoire)."""
import queue

import numpy as np
import pytest

import bancs
import gui


class FauxLanceur:
    def __init__(self):
        self.q = None
        self.demarrages = []
        self.arrets = 0

    def start(self, cle, simulate):
        self.demarrages.append((cle, simulate))
        self.q = queue.Queue()
        return self.q

    def stop(self):
        self.arrets += 1

    def envoyer(self, *msg):
        self.q.put(msg)


class Horloge:
    t = 0.0

    def __call__(self):
        return self.t


@pytest.fixture
def env(qtbot):
    lanceur, horloge = FauxLanceur(), Horloge()
    w = gui.Fenetre(lanceur=lanceur, simulate=True, clock=horloge, poll_ms=0)
    qtbot.addWidget(w)
    return w, lanceur, horloge


def choisir(w, cle):
    w.combo.setCurrentIndex(w.combo.findData(cle))


def poll(w):
    w._poll()


# ------------------------------------------------------------------ démarrage
def test_aucun_banc_choisi_au_demarrage(env):
    w, lanceur, _ = env
    assert w.combo.currentData() is None
    assert w.combo.itemText(0).startswith("— Choisir")
    assert [w.combo.itemData(i) for i in range(1, w.combo.count())] == list(bancs.BANCS)
    assert lanceur.demarrages == []
    assert w.valeurs == {}
    assert not w.btn_zero.isEnabled()
    assert "Choisir le banc" in w.status.text()


def test_badge_simulation(env):
    w, *_ = env
    assert w.badge.text() == "SIMULATION"


# ------------------------------------------------------------------ panneau adaptatif
def test_choix_flexion(env):
    w, lanceur, _ = env
    choisir(w, "flexion_645730")
    assert lanceur.demarrages == [("flexion_645730", True)]
    assert w.titre.text() == "Banc de flexion"
    assert w.titres_cartes() == ["DÉFORMATIONS", "FORCE"]
    assert list(w.valeurs) == ["J1", "J2", "J3", "J4", "J5", "F"]
    assert "645730" in w.windowTitle()


def test_choix_torsion_rosette_superieure_en_haut(env):
    w, lanceur, _ = env
    choisir(w, "torsion_2.x")
    assert w.titre.text() == "Banc de torsion"
    assert w.titres_cartes() == ["ROSETTE SUPÉRIEURE", "ROSETTE INFÉRIEURE"]
    assert list(w.valeurs) == ["J4", "J5", "J6", "J1", "J2", "J3"]


def test_changement_de_banc_arrete_l_acquisition_precedente(env):
    w, lanceur, _ = env
    choisir(w, "flexion_645726")
    choisir(w, "torsion_1.x")
    assert lanceur.arrets >= 1
    assert lanceur.demarrages[-1] == ("torsion_1.x", True)
    assert "F" not in w.valeurs
    assert w.titres_cartes() == ["ROSETTE SUPÉRIEURE", "ROSETTE INFÉRIEURE"]


def test_retour_au_choix_vide(env):
    w, lanceur, _ = env
    choisir(w, "torsion_1.x")
    w.combo.setCurrentIndex(0)
    assert w.valeurs == {}
    assert not w.btn_zero.isEnabled()


# ------------------------------------------------------------------ messages
INFO_T = {"chassis": "cDAQ1 (cDAQ-9170)", "modules": ["cDAQ1Mod1"], "cadence": 10.0,
          "excitation_jauges": 2.0, "excitation_force": None}
INFO_F = {"chassis": "cDAQ2 (cDAQ-9173)", "modules": ["cDAQ2Mod1", "cDAQ2Mod2"],
          "cadence": 2.0, "excitation_jauges": 2.5, "excitation_force": 2.5}


def bloc(vals, n):
    return {k: np.full(n, float(v)) for k, v in vals.items()}


def test_tare_initiale_puis_valeurs(env):
    w, lanceur, h = env
    choisir(w, "flexion_645730")
    lanceur.envoyer("ouvert", INFO_F)
    poll(w)
    assert "À VIDE" in w.status.text()
    assert not w.btn_zero.isEnabled()
    assert "cDAQ2" in w.info.text() and "S/N 645730" in w.info.text()
    zeros = {"J1": 312, "J2": -158, "J3": 87, "J4": -421, "J5": 236, "F": 1.7}
    lanceur.envoyer("data", bloc(zeros, 10))
    poll(w)
    assert w.valeurs["J1"].text() == "---"
    h.t = 5.0
    lanceur.envoyer("data", bloc(zeros, 2))
    poll(w)
    assert "Zéro appliqué" in w.status.text()
    assert w.btn_zero.isEnabled()
    charge = {"J1": 312 + 617.4, "J2": -158 - 615.6, "J3": 87, "J4": -421, "J5": 236,
              "F": 1.7 + 98.94}
    lanceur.envoyer("data", bloc(charge, 6))
    poll(w)
    assert w.valeurs["J1"].text() == "+617"
    assert w.valeurs["J2"].text() == "-616"
    assert w.valeurs["J3"].text() == "0"
    assert w.valeurs["F"].text() == "98,9"


def test_bouton_mise_a_zero(env, qtbot):
    w, lanceur, h = env
    choisir(w, "torsion_1.x")
    lanceur.envoyer("ouvert", INFO_T)
    poll(w)
    lanceur.envoyer("data", bloc({f"J{i}": 0 for i in range(1, 7)}, 30))
    h.t = 2.0
    poll(w)
    lanceur.envoyer("data", bloc({f"J{i}": 50 for i in range(1, 7)}, 30))
    poll(w)
    assert w.valeurs["J1"].text() == "+50"
    w.btn_zero.click()
    assert "Mise à zéro en cours" in w.status.text()
    assert w.valeurs["J1"].text() == "+50"           # affichage maintenu
    lanceur.envoyer("data", bloc({f"J{i}": 50 for i in range(1, 7)}, 30))
    h.t = 4.0
    poll(w)
    lanceur.envoyer("data", bloc({f"J{i}": 50 for i in range(1, 7)}, 5))
    poll(w)
    assert w.valeurs["J1"].text() == "0"


def test_mauvais_banc_affiche_le_message(env):
    w, lanceur, _ = env
    choisir(w, "flexion_645726")
    lanceur.envoyer("attente", "Banc de flexion choisi, mais ... banc de torsion")
    poll(w)
    assert "banc de torsion" in w.status.text()
    assert "Nouvelle tentative" in w.status.text()
    assert w.status.property("kind") == "error"
    assert all(l.text() == "---" for l in w.valeurs.values())
    assert not w.btn_zero.isEnabled()


def test_coupure_puis_reconnexion_garde_le_zero(env):
    w, lanceur, h = env
    choisir(w, "torsion_2.x")
    lanceur.envoyer("ouvert", INFO_T)
    poll(w)
    lanceur.envoyer("data", bloc({f"J{i}": 100 for i in range(1, 7)}, 30))
    h.t = 2.0
    poll(w)
    lanceur.envoyer("coupure", "DAQmx -201003 : débranché")
    poll(w)
    assert all(l.text() == "---" for l in w.valeurs.values())
    lanceur.envoyer("ouvert", INFO_T)
    poll(w)
    assert "Zéro précédent conservé" in w.status.text()
    lanceur.envoyer("data", bloc({f"J{i}": 103 for i in range(1, 7)}, 10))
    poll(w)
    assert w.valeurs["J1"].text() == "+3"


def test_erreur_fatale(env, monkeypatch):
    w, lanceur, _ = env
    vus = []
    monkeypatch.setattr(gui.QtWidgets.QMessageBox, "critical",
                        lambda *a, **k: vus.append(a[2]))
    choisir(w, "torsion_1.x")
    lanceur.envoyer("fatal", "Driver NI-DAQmx introuvable")
    poll(w)
    assert vus == ["Driver NI-DAQmx introuvable"]
    assert "Driver" in w.status.text()


def test_messages_d_un_ancien_banc_ignores(env):
    """La file du banc précédent n'est plus lue après un changement."""
    w, lanceur, _ = env
    choisir(w, "torsion_1.x")
    ancienne = lanceur.q
    choisir(w, "flexion_645730")
    ancienne.put(("data", bloc({"J6": 5}, 3)))
    poll(w)                                          # pas d'erreur (J6 inconnu en flexion)


def test_fermeture_arrete_l_acquisition(env):
    w, lanceur, _ = env
    choisir(w, "torsion_1.x")
    w.close()
    assert lanceur.arrets >= 1


def test_l_ancien_panneau_disparait_immediatement(env):
    """Régression : cartes de la flexion encore visibles après choix de la torsion."""
    w, *_ = env
    w.show()
    choisir(w, "flexion_645726")
    choisir(w, "torsion_1.x")
    cartes = [c for c in w.panneau.findChildren(gui.QtWidgets.QFrame, "carte")]
    titres = sorted(c.findChild(gui.QtWidgets.QLabel, "titreCarte").text() for c in cartes)
    assert titres == ["ROSETTE INFÉRIEURE", "ROSETTE SUPÉRIEURE"]


def test_option_banc_en_ligne_de_commande(qtbot):
    """python main.py --banc torsion_1.x : banc présélectionné (essais)."""
    lanceur = FauxLanceur()
    w = gui.Fenetre(lanceur=lanceur, simulate=True, poll_ms=0, banc="torsion_1.x")
    qtbot.addWidget(w)
    assert w.combo.currentData() == "torsion_1.x"
    assert lanceur.demarrages == [("torsion_1.x", True)]


def test_lecture_des_arguments():
    assert gui.arguments(["main.py"]) == (False, None)
    assert gui.arguments(["main.py", "--simulation", "--banc", "torsion_2.x"]) == (
        True, "torsion_2.x")
    with pytest.raises(SystemExit):
        gui.arguments(["main.py", "--banc", "flexion_1"])


def test_liste_des_bancs_ligne_survolee_lisible(env):
    """Régression (Mac, 20/11) : la ligne survolée était blanc sur blanc."""
    w, *_ = env
    w.show()
    w.combo.showPopup()
    v = w.combo.view()
    idx = v.model().index(2, 0)
    v.setCurrentIndex(idx)
    img = v.grab().toImage()
    r = v.visualRect(idx)
    fond = img.pixelColor(r.center().x() + 40, r.center().y())
    assert fond.lightness() < 200, fond.name()          # surbrillance colorée
    w.combo.hidePopup()


def test_liste_des_bancs_en_style_fusion(env):
    """Sur Mac, le menu natif de QComboBox ignore la feuille de style (ligne
    survolée blanc sur blanc, 20/11) : style Fusion imposé à la liste."""
    w, *_ = env
    assert w._fusion.metaObject().className() == "QFusionStyle"
    # avec feuille de style, Qt enveloppe le style (QStyleSheetStyle) : on
    # vérifie que la liste ne garde pas le style par défaut de la plateforme
    defaut = gui.QtWidgets.QApplication.style()
    assert w.combo.style() is not defaut and w.combo.view().style() is not defaut
    pal = w.combo.view().palette()
    assert pal.color(gui.QtGui.QPalette.Highlight).name() == gui.C_STRAIN
    assert pal.color(gui.QtGui.QPalette.HighlightedText).name() == "#ffffff"


def test_icone_de_la_fenetre(env):
    w, *_ = env
    assert not w.windowIcon().isNull()
