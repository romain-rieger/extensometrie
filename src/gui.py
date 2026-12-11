"""
Extensométrie – interface des TP (PySide6)
=========================================

Une seule application pour les 4 bancs (flexion S/N 645726 / 645730, torsion
1.x / 2.x). L'étudiant choisit son banc dans la liste ; le panneau des
afficheurs se reconstruit selon le banc (bancs.py). Afficheurs numériques
seulement, mise à zéro, quitter, aucun enregistrement.

L'acquisition tourne dans un programme séparé (acquisition_main.py) : Qt et
nidaqmx ne doivent jamais être chargés dans le même processus (plantage de
DAQmxCreateTask constaté sur les postes du TP).
"""

import collections
import os
import queue
import subprocess
import sys
import threading
import time

from PySide6 import QtCore, QtGui, QtWidgets

import acquisition
import bancs
import protocole
import ressources
from mesure import Mesures, fmt

APP = "Extensométrie"
POLL_MS = 100                   # lecture de la file des messages
STRAIN_DECIMALS = 0             # µdef entiers (comme les exe précédents)
FORCE_DECIMALS = 1
PLACEHOLDER = "— Choisir le banc —"

C_BG, C_CARD, C_BORDER = "#f2f4f7", "#ffffff", "#dfe3ea"
C_TEXT, C_MUTED = "#1c2029", "#6b7280"
C_STRAIN, C_STRAIN_DARK = "#2f6fed", "#1e4aa8"
C_FORCE = "#d63b31"
C_OK, C_OK_BG = "#1a8a4c", "#e5f6ec"
C_WARN, C_WARN_BG = "#a85a00", "#fdf1de"
C_ERR = "#c0262d"

FONT_UI = ["Segoe UI", "Helvetica Neue", "Arial"]
FONT_NUM = ["Consolas", "Menlo", "Courier New"]

STYLE = f"""
QWidget#fond {{ background: {C_BG}; }}
QLabel {{ color: {C_TEXT}; }}
QFrame#carte {{ background: {C_CARD}; border: 1px solid {C_BORDER}; border-radius: 6px; }}
QFrame#carte QLabel {{ background: transparent; }}
QLabel#titreCarte {{ color: {C_MUTED}; font-weight: bold; font-size: 9pt; }}
QLabel#code {{ color: {C_STRAIN_DARK}; font-weight: bold; font-size: 13pt; }}
QLabel#libelle, QLabel#unite {{ color: {C_MUTED}; font-size: 11pt; }}
QLabel#valeur {{ color: {C_STRAIN}; font-weight: bold; font-size: 22pt; }}
QLabel#force {{ color: {C_FORCE}; font-weight: bold; font-size: 34pt; }}
QLabel#uniteForce {{ color: {C_MUTED}; font-weight: bold; font-size: 16pt; }}
QLabel#titre {{ font-weight: bold; font-size: 16pt; }}
QLabel#aide {{ color: {C_MUTED}; font-size: 11pt; }}
QLabel#info {{ color: {C_MUTED}; font-size: 8pt; }}
QLabel#status {{ font-size: 9pt; }}
QLabel#status[kind="muted"] {{ color: {C_MUTED}; }}
QLabel#status[kind="ok"] {{ color: {C_OK}; }}
QLabel#status[kind="warn"] {{ color: {C_WARN}; }}
QLabel#status[kind="error"] {{ color: {C_ERR}; }}
QLabel#badge {{ font-weight: bold; font-size: 9pt; padding: 3px 10px; border-radius: 3px; }}
QComboBox {{ font-size: 11pt; padding: 5px 8px; background: {C_CARD}; color: {C_TEXT};
             border: 1px solid {C_BORDER}; border-radius: 4px; }}
QComboBox QAbstractItemView {{ background: {C_CARD}; color: {C_TEXT}; outline: 0;
             border: 1px solid {C_BORDER};
             selection-background-color: {C_STRAIN}; selection-color: white; }}
QComboBox QAbstractItemView::item {{ padding: 4px 8px; }}
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{
             background: {C_STRAIN}; color: white; }}
QPushButton {{ font-weight: bold; font-size: 11pt; padding: 9px 20px; border-radius: 4px; }}
QPushButton#zero {{ background: {C_STRAIN}; color: white; border: none; }}
QPushButton#zero:hover {{ background: {C_STRAIN_DARK}; }}
QPushButton#zero:disabled {{ background: #9db8f5; color: #e8eefc; }}
QPushButton#quitter {{ background: {C_CARD}; color: {C_MUTED}; border: 1px solid {C_BORDER}; }}
QPushButton#quitter:hover {{ background: #fbeceb; color: {C_FORCE}; }}
"""


# ============================================================
# LANCEMENT DU PROCESSUS D'ACQUISITION
# ============================================================

class LanceurProcessus:
    """Démarre / arrête le programme d'acquisition (acquisition_main.py, ou
    Extensometrie_acquisition.exe embarqué dans l'exe) et relaie ses messages
    dans une file lue par l'interface.

    Un programme séparé, et non multiprocessing : dans un exe PyInstaller, le
    hook de PySide6 chargerait Qt aussi dans le processus d'acquisition.
    """

    EXE = "Extensometrie_acquisition" + (".exe" if sys.platform == "win32" else "")

    def __init__(self):
        self.proc = None
        self._etat = None

    @classmethod
    def commande(cls, cle, simulate):
        if getattr(sys, "frozen", False):
            # dossier embarqué par build_windows.bat (--add-data)
            cmd = [os.path.join(sys._MEIPASS, "Extensometrie_acquisition", cls.EXE)]
        else:
            cmd = [sys.executable, "-u",
                   os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "acquisition_main.py")]
        return cmd + ["--banc", cle] + (["--simulation"] if simulate else [])

    def start(self, cle, simulate):
        self.stop()
        q = queue.Queue()
        flags = 0x08000000 if sys.platform == "win32" else 0     # sans console
        self.proc = subprocess.Popen(self.commande(cle, simulate), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     creationflags=flags)
        self._etat = etat = {"arret": False, "fatal": False,
                             "stderr": collections.deque(maxlen=12)}
        threading.Thread(target=self._relayer, args=(self.proc, q, etat), daemon=True).start()
        threading.Thread(target=self._stderr, args=(self.proc, etat), daemon=True).start()
        return q

    @staticmethod
    def _stderr(proc, etat):
        for ligne in proc.stderr:
            etat["stderr"].append(ligne.decode("utf-8", "replace").rstrip())

    @staticmethod
    def _relayer(proc, q, etat):
        for msg in protocole.lire(proc.stdout):
            if msg[0] == "fatal":
                etat["fatal"] = True
            q.put(msg)
        code = proc.wait()
        if not etat["arret"] and not etat["fatal"]:
            time.sleep(0.2)                     # derniers messages d'erreur
            detail = "\n".join(list(etat["stderr"])[-6:])
            q.put(("fatal", f"Le processus d'acquisition s'est arrêté (code {code}). "
                            "Relancer le programme ; si le problème persiste, "
                            f"vérifier NI-DAQmx dans NI MAX.\n{detail}".rstrip()))

    def stop(self):
        if self.proc is None:
            return
        self._etat["arret"] = True
        try:
            self.proc.stdin.close()             # demande d'arrêt
            self.proc.wait(3)
        except Exception:                       # noqa: BLE001
            pass
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(2)
        self.proc = None


# ============================================================
# FENÊTRE
# ============================================================

def _font(families, bold=False):
    f = QtGui.QFont()
    f.setFamilies(families)
    f.setBold(bold)
    return f


def _label(text, name, families=FONT_UI):
    lbl = QtWidgets.QLabel(text)
    lbl.setObjectName(name)
    lbl.setFont(_font(families))
    return lbl


class Fenetre(QtWidgets.QWidget):
    def __init__(self, lanceur=None, simulate=False, clock=time.perf_counter,
                 poll_ms=POLL_MS, banc=None):
        super().__init__()
        self.setObjectName("fond")
        self.setStyleSheet(STYLE)
        self.setWindowIcon(QtGui.QIcon(ressources.chemin("icone.png")))
        self.lanceur = lanceur or LanceurProcessus()
        self.simulate = simulate
        self.clock = clock
        self.banc = None
        self.q = None
        self.mesures = None
        self.connecte = False
        self.valeurs = {}           # code -> QLabel (ordre d'affichage)
        self._cartes = []

        self._construire()
        if banc is not None:
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(self.combo.findData(banc))
            self.combo.blockSignals(False)
        self._changer_banc()
        QtGui.QShortcut(QtGui.QKeySequence("Esc"), self, activated=self.close)
        if poll_ms:
            self.timer = QtCore.QTimer(self, interval=poll_ms, timeout=self._poll)
            self.timer.start()

    # ------------------------------------------------------------ construction
    def _construire(self):
        self.setMinimumWidth(560)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(12)

        head = QtWidgets.QHBoxLayout()
        self.titre = _label(APP, "titre")
        self.badge = _label("", "badge")
        if self.simulate:
            self.badge.setText("SIMULATION")
            self.badge.setStyleSheet(f"color: {C_WARN}; background: {C_WARN_BG};")
        else:
            self.badge.setText("ACQUISITION RÉELLE")
            self.badge.setStyleSheet(f"color: {C_OK}; background: {C_OK_BG};")
        head.addWidget(self.titre)
        head.addStretch(1)
        head.addWidget(self.badge)
        lay.addLayout(head)

        ligne = QtWidgets.QHBoxLayout()
        ligne.addWidget(_label("Banc :", "libelle"))
        self.combo = QtWidgets.QComboBox()
        self.combo.setFont(_font(FONT_UI))
        # Sur Mac, le menu natif de la liste ignore la feuille de style (ligne
        # survolée blanc sur blanc) : style Fusion et vue Qt standard imposés.
        self._fusion = QtWidgets.QStyleFactory.create("Fusion")
        self.combo.setStyle(self._fusion)
        vue = QtWidgets.QListView()
        vue.setStyle(self._fusion)
        pal = vue.palette()
        for groupe in (QtGui.QPalette.Active, QtGui.QPalette.Inactive):
            pal.setColor(groupe, QtGui.QPalette.Highlight, QtGui.QColor(C_STRAIN))
            pal.setColor(groupe, QtGui.QPalette.HighlightedText, QtGui.QColor("white"))
            pal.setColor(groupe, QtGui.QPalette.Base, QtGui.QColor(C_CARD))
            pal.setColor(groupe, QtGui.QPalette.Text, QtGui.QColor(C_TEXT))
        vue.setPalette(pal)
        self.combo.setView(vue)
        self.combo.addItem(PLACEHOLDER, None)
        for b in bancs.BANCS.values():
            self.combo.addItem(b.nom, b.cle)
        self.combo.currentIndexChanged.connect(self._changer_banc)
        ligne.addWidget(self.combo, 1)
        lay.addLayout(ligne)

        self.panneau = QtWidgets.QWidget()
        self.panneau_lay = QtWidgets.QVBoxLayout(self.panneau)
        self.panneau_lay.setContentsMargins(0, 0, 0, 0)
        self.panneau_lay.setSpacing(12)
        lay.addWidget(self.panneau)
        lay.addStretch(1)

        btns = QtWidgets.QHBoxLayout()
        self.btn_zero = QtWidgets.QPushButton("Mise à zéro")
        self.btn_zero.setObjectName("zero")
        self.btn_zero.setCursor(QtCore.Qt.PointingHandCursor)
        self.btn_zero.clicked.connect(self._demander_zero)
        quitter = QtWidgets.QPushButton("Quitter")
        quitter.setObjectName("quitter")
        quitter.setCursor(QtCore.Qt.PointingHandCursor)
        quitter.clicked.connect(self.close)
        for b in (self.btn_zero, quitter):
            b.setFont(_font(FONT_UI, bold=True))
        btns.addWidget(self.btn_zero)
        btns.addStretch(1)
        btns.addWidget(quitter)
        lay.addLayout(btns)

        sep = QtWidgets.QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {C_BORDER};")
        lay.addWidget(sep)
        self.status = _label("", "status")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(56)
        self.status.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        lay.addWidget(self.status)
        self.info = _label("", "info")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

    def _carte(self, titre):
        carte = QtWidgets.QFrame()
        carte.setObjectName("carte")
        v = QtWidgets.QVBoxLayout(carte)
        v.setContentsMargins(16, 10, 16, 12)
        v.setSpacing(2)
        v.addWidget(_label(titre, "titreCarte"))
        self._cartes.append(titre)
        self.panneau_lay.addWidget(carte)
        return v

    def _construire_panneau(self):
        while self.panneau_lay.count():
            w = self.panneau_lay.takeAt(0).widget()
            if w is not None:           # détaché tout de suite (deleteLater est différé)
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.valeurs, self._cartes = {}, []
        b = self.banc
        if b is None:
            aide = _label("Choisir le banc dans la liste :\n"
                          "  – flexion : numéro de série de la cellule de force ;\n"
                          "  – torsion : numéro du banc (1.x ou 2.x).", "aide")
            self.panneau_lay.addWidget(aide)
            return
        for carte in b.cartes:
            v = self._carte(carte.titre)
            grille = QtWidgets.QGridLayout()
            grille.setColumnStretch(1, 1)
            grille.setVerticalSpacing(3)
            for row, code in enumerate(carte.codes):
                grille.addWidget(_label(code, "code"), row, 0)
                grille.setColumnMinimumWidth(0, 40)
                grille.addWidget(_label(b.jauge(code).libelle, "libelle"), row, 1)
                val = _label("---", "valeur", FONT_NUM)
                val.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                val.setMinimumWidth(160)
                grille.addWidget(val, row, 2)
                grille.addWidget(_label("µdef", "unite"), row, 3)
                self.valeurs[code] = val
            v.addLayout(grille)
        if b.force is not None:
            v = self._carte("FORCE")
            h = QtWidgets.QHBoxLayout()
            h.addStretch(1)
            val = _label("---", "force", FONT_NUM)
            val.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            val.setMinimumWidth(200)
            h.addWidget(val)
            h.addWidget(_label("N", "uniteForce"), 0, QtCore.Qt.AlignBottom)
            h.addStretch(1)
            v.addLayout(h)
            self.valeurs["F"] = val

    def titres_cartes(self):
        return list(self._cartes)

    # ------------------------------------------------------------ état
    def _set_status(self, text, kind="muted"):
        self.status.setText(text)
        self.status.setProperty("kind", kind)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _tirets(self):
        for lbl in self.valeurs.values():
            lbl.setText("---")

    # ------------------------------------------------------------ changement de banc
    def _changer_banc(self, *_):
        self.lanceur.stop()
        self.q = None
        self.connecte = False
        self.btn_zero.setEnabled(False)
        self.info.setText("")
        cle = self.combo.currentData()
        self.banc = bancs.get(cle) if cle else None
        self._construire_panneau()
        if self.banc is None:
            self.titre.setText(APP)
            self.setWindowTitle(APP)
            self.mesures = None
            self._set_status("Choisir le banc pour démarrer l'acquisition.")
            return
        b = self.banc
        self.titre.setText(b.titre)
        self.setWindowTitle(f"{APP} – {b.nom}")
        codes = [j.code for j in b.jauges] + (["F"] if b.force else [])
        self.mesures = Mesures(codes, cadence=b.materiel.cadence, moyenne_s=b.moyenne_s,
                               tare_s=b.tare_s, clock=self.clock)
        self._set_status(f"Recherche du matériel ({b.materiel.description})…")
        self.q = self.lanceur.start(b.cle, self.simulate)

    # ------------------------------------------------------------ mise à zéro
    def _demander_zero(self):
        if self.connecte and not self.mesures.en_tare:
            self._debut_tare("Mise à zéro en cours…")

    def _debut_tare(self, texte):
        self.mesures.debut_tare()
        self.btn_zero.setEnabled(False)
        self._set_status(texte, "warn")

    # ------------------------------------------------------------ messages
    def _poll(self):
        if self.q is None:
            return
        q = self.q
        while True:
            try:
                kind, val = q.get_nowait()
            except queue.Empty:
                break
            if q is not self.q:                 # banc changé pendant le traitement
                return
            getattr(self, f"_msg_{kind}")(val)
        if self.mesures is not None and self.connecte:
            self._afficher()

    def _msg_ouvert(self, info):
        b = self.banc
        self.connecte = True
        self.mesures.nouvelle_cadence(info["cadence"])
        ex = f"jauges {fmt(info['excitation_jauges'], 1)} V"
        if info.get("excitation_force") is not None:
            ex += f", force {fmt(info['excitation_force'], 1)} V"
        dec = 1 if info["cadence"] < 10 else 0
        self.info.setText(f"Excitation : {ex}   |   Cadence : {fmt(info['cadence'], dec)} "
                          f"éch/s   |   Châssis {info['chassis']}\n{b.detail()}")
        if not self.mesures.zero_fait:
            self._debut_tare("Mise à zéro initiale : laisser le banc À VIDE…")
        else:
            self.btn_zero.setEnabled(True)
            self._set_status("Connexion rétablie. Zéro précédent conservé : refaire la "
                             "mise à zéro banc à vide si besoin.", "warn")

    def _msg_data(self, bloc):
        self.mesures.ajouter(bloc)
        if self.mesures.maj() == "tare_finie":
            self.btn_zero.setEnabled(True)
            self._set_status(f"Zéro appliqué à {time.strftime('%H:%M:%S')}.", "ok")

    def _perte(self, texte):
        self.connecte = False
        if self.mesures is not None:
            self.mesures.annuler_tare()
        self.btn_zero.setEnabled(False)
        self._tirets()
        self._set_status(f"{texte}\nNouvelle tentative dans {acquisition.RETRY_S:.0f} s…",
                         "error")

    def _msg_attente(self, texte):
        self._perte(texte)

    def _msg_coupure(self, texte):
        self._perte(f"Acquisition interrompue – {texte}")

    def _msg_fatal(self, texte):
        self.connecte = False
        self.btn_zero.setEnabled(False)
        self._tirets()
        self._set_status(texte, "error")
        QtWidgets.QMessageBox.critical(self, APP, texte)

    def _afficher(self):
        for code, v in self.mesures.valeurs().items():
            if v is None:
                continue
            if code == "F":
                self.valeurs[code].setText(fmt(v, FORCE_DECIMALS))
            else:
                self.valeurs[code].setText(fmt(v, STRAIN_DECIMALS, signed=True))

    # ------------------------------------------------------------ sortie
    def closeEvent(self, ev):
        self.lanceur.stop()
        super().closeEvent(ev)


# ============================================================
# POINT D'ENTRÉE
# ============================================================

def arguments(argv):
    """[--simulation] [--banc CLE] -> (simulation, banc présélectionné ou None)."""
    import argparse
    p = argparse.ArgumentParser(prog="Extensometrie")
    p.add_argument("--simulation", action="store_true")
    p.add_argument("--banc", choices=list(bancs.BANCS))
    a, _ = p.parse_known_args(argv[1:])
    return a.simulation, a.banc


def main(argv=None):
    argv = sys.argv if argv is None else argv
    simulate, banc = arguments(argv)
    # NI-DAQmx n'existe que sous Windows : simulation d'office ailleurs (Mac).
    simulate = simulate or sys.platform != "win32"
    if sys.platform == "win32":
        try:                            # icône propre dans la barre des tâches
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ECL.Extensometrie")
        except Exception:
            pass
    app = QtWidgets.QApplication(argv)
    app.setStyle("Fusion")              # rendu identique sur Windows et Mac
    app.setWindowIcon(QtGui.QIcon(ressources.chemin("icone.png")))   # barre des tâches / Dock
    w = Fenetre(simulate=simulate, banc=banc)
    w.show()
    return app.exec()
