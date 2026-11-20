"""
Profils des bancs du TP Extensométrie (MSStc2)
==============================================

TOUTE la configuration des bancs est ici, et seulement ici.

  - Flexion : 2 bancs, distingués par le S/N de leur cellule de force
    (Interface SSM-AJ-1000N). Châssis cDAQ portant DEUX NI-9219.
  - Torsion : 2 familles de bancs, distinguées par le lot de rosettes collé
    sur le tube (facteurs de jauge). Châssis cDAQ-9170 avec un NI-9235.

Ajouter un banc : ajouter une entrée dans BANCS (l'interface s'adapte seule).
Ce module ne dépend ni de Qt ni de nidaqmx.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Jauge:
    code: str           # "J1"...
    libelle: str        # affiché à côté du code
    voie: int           # numéro global de voie (CHn) : module = n // voies_par_module
    gf: float           # facteur de jauge


@dataclass(frozen=True)
class CelluleForce:
    sn: str
    mv_v: float         # sortie certificat (mV/V) à la capacité
    capacite_n: float
    voie: int
    r_pont_ohm: float = 350.0
    plage_n: float = 150.0          # +/- N déclarés à DAQmx (essais <= 100 N)

    def libelle(self):
        return (f"S/N {self.sn} ({fmt_fr(self.mv_v, 5)} mV/V à "
                f"{self.capacite_n:.0f} N)")


@dataclass(frozen=True)
class Materiel:
    module: str                 # product_type DAQmx recherché ("9219", "9235")
    n_modules: int              # nombre de ces modules sur le même châssis
    voies_par_module: int
    cadence: float              # éch/s par voie demandés
    mode_adc: Optional[str]     # ADCTimingMode (NI-9219) ; None = sans objet
    horloge_test: bool          # True : toute tâche, même de test, doit être cadencée (NI-9235)
    buffer_s: float
    excitations_jauges: tuple   # V, essayées dans l'ordre (-200077 = refus)
    excitations_force: tuple = ()
    description: str = ""


@dataclass(frozen=True)
class Carte:
    titre: str
    codes: tuple


@dataclass(frozen=True)
class Banc:
    cle: str
    nom: str                    # libellé de la liste déroulante
    famille: str                # "flexion" / "torsion"
    titre: str                  # en-tête de la fenêtre
    materiel: Materiel
    jauges: tuple
    cartes: tuple               # disposition des afficheurs de déformation
    force: Optional[CelluleForce]
    moyenne_s: float            # moyenne glissante affichée
    tare_s: float               # durée de moyennage de la mise à zéro
    infos: str = ""

    def jauge(self, code):
        return next(j for j in self.jauges if j.code == code)

    def detail(self):
        """Ligne d'information affichée sous les boutons."""
        if self.force is not None:
            return f"Cellule de force {self.force.libelle()}"
        gf = [j.gf for j in self.jauges[:3]]          # grilles 1 / 2 / 3
        return f"{self.infos}, GF " + " / ".join(fmt_fr(g, 3) for g in gf)


def fmt_fr(x, decimales):
    return f"{x:.{decimales}f}".replace(".", ",")


# ============================================================
# MATÉRIEL
# ============================================================

# NI-9219 (flexion) : mode High resolution, 2 éch/s (bruit mesuré le
# 15/10/2026 sur in1266 : sigma affichage ~0,8 µdef avec la moyenne de 3 s).
# Excitations acceptées : 2,5 V constatés en quart de pont et en pont complet.
FLEXION_HW = Materiel(
    module="9219", n_modules=2, voies_par_module=4,
    cadence=2.0, mode_adc="HIGH_RESOLUTION", horloge_test=False, buffer_s=300.0,
    excitations_jauges=(2.5, 2.0, 2.2, 2.7, 3.3),
    excitations_force=(2.5, 2.7, 2.2, 2.0, 3.3),
    description="châssis cDAQ portant deux NI-9219",
)

# NI-9235 (torsion) : 794 à 10 000 éch/s, excitation interne fixe 2,0 V ;
# convertisseur delta-sigma : horloge obligatoire même pour une vérification
# (sinon DAQmx -201087).
TORSION_HW = Materiel(
    module="9235", n_modules=1, voies_par_module=8,
    cadence=1000.0, mode_adc=None, horloge_test=True, buffer_s=30.0,
    excitations_jauges=(2.0, 2.5, 3.3),
    description="châssis cDAQ portant un NI-9235",
)

# ============================================================
# JAUGES
# ============================================================

# Flexion : Vishay CEA-13-125UW-120 (J1, J2) et rosette CEA-13-125UR-120
# (J3-J5), quart de pont 120 Ohm 2 fils. CH0-CH3 = 1er NI-9219, CH4-CH7 = 2e.
FLEXION_JAUGES = (
    Jauge("J1", "Jauge sup", 0, 2.120),
    Jauge("J2", "Jauge inf", 1, 2.120),
    Jauge("J3", "Rosette gauche", 2, 2.110),
    Jauge("J4", "Rosette centrale", 3, 2.130),
    Jauge("J5", "Rosette droite", 4, 2.110),
)
FLEXION_CARTES = (Carte("DÉFORMATIONS", ("J1", "J2", "J3", "J4", "J5")),)


def _cellule(sn, mv_v):
    return CelluleForce(sn=sn, mv_v=mv_v, capacite_n=1000.0, voie=5)


def _torsion_jauges(gf):
    """Rosettes Vishay CEA-13-062UR-120 ; mêmes GF pour les deux rosettes.
    Rosette inférieure J1-J3 = ai0-ai2, supérieure J4-J6 = ai3-ai5.
    Sensibilité transversale (+1,4 / +0,9 / +1,4 %) non corrigée."""
    return tuple(Jauge(f"J{3 * r + g + 1}", f"Grille {g + 1}", 3 * r + g, gf[g])
                 for r in range(2) for g in range(3))


TORSION_CARTES = (Carte("ROSETTE SUPÉRIEURE", ("J4", "J5", "J6")),
                  Carte("ROSETTE INFÉRIEURE", ("J1", "J2", "J3")))


def _flexion(sn, mv_v):
    return Banc(cle=f"flexion_{sn}", nom=f"Flexion – capteur de force S/N {sn}",
                famille="flexion", titre="Banc de flexion", materiel=FLEXION_HW,
                jauges=FLEXION_JAUGES, cartes=FLEXION_CARTES,
                force=_cellule(sn, mv_v), moyenne_s=3.0, tare_s=5.0)


def _torsion(lot, bancs_physiques, gf):
    return Banc(cle=f"torsion_{lot}", nom=f"Torsion {lot} ({bancs_physiques})",
                famille="torsion", titre="Banc de torsion", materiel=TORSION_HW,
                jauges=_torsion_jauges(gf), cartes=TORSION_CARTES, force=None,
                moyenne_s=1.0, tare_s=2.0, infos=f"Torsion {lot} ({bancs_physiques})")


# ============================================================
# LES BANCS (ordre de la liste déroulante)
# ============================================================
BANCS = {b.cle: b for b in (
    _flexion("645726", 3.23821),         # certificat : 3,23821 mV/V à 1000 N
    _flexion("645730", 3.24429),         # certificat : 3,24429 mV/V à 1000 N
    _torsion("1.x", "bancs 1.1 et 1.2", (2.070, 2.095, 2.070)),
    _torsion("2.x", "bancs 2.1 et 2.2", (2.095, 2.110, 2.095)),
)}


def get(cle):
    try:
        return BANCS[cle]
    except KeyError:
        raise KeyError(f"Banc inconnu : {cle!r}. Connus : {', '.join(BANCS)}") from None
