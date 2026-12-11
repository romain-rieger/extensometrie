"""
Accès NI-DAQmx commun aux bancs de flexion et de torsion (sans Qt)
==================================================================

Ce module est utilisé UNIQUEMENT dans le processus d'acquisition
(acquisition.py) : sur les postes du TP, charger Qt et nidaqmx dans le même
processus fait planter DAQmxCreateTask ("access violation reading 0x0").

nidaqmx est importé à l'intérieur des fonctions (jamais au chargement) : le
mode simulation fonctionne sans driver, et les tests remplacent nidaqmx.

Repris de flexion_daq.py et torsion_daq.py (version des exe validés) :
  - détection du châssis par type de module (le nom cDAQn dépend du PC ; un
    châssis débranché garde son nom dans NI MAX et est écarté) ;
  - une seule tâche cadencée par banc (un module n'appartient qu'à une tâche) ;
  - excitation : première valeur acceptée par le module (-200077 sinon) ;
  - NI-9235 : toute tâche, même de vérification, doit être cadencée (-201087) ;
  - lecture de TOUT le disponible à chaque cycle (sinon -200279).
"""

import math
import time

import numpy as np

import bancs as _bancs

GAGE_RESISTANCE_OHM = 120.0
STRAIN_RANGE = 3000e-6          # +/- (strain) ; marge pour le déséquilibre initial
ERR_UNSUPPORTED_VALUE = -200077
ERR_ABSENT = (-201003, -88705, -200220)

DAQMX_HINTS = {
    -200077: "valeur de paramètre non supportée par le module (excitation, "
             "cadence, mode de conversion...).",
    -200090: "bibliothèque NI-DAQmx inutilisable par ce programme. Réparer "
             "NI-DAQmx (NI Package Manager) puis redémarrer le PC.",
    -200220: "module introuvable : vérifier le châssis dans NI MAX.",
    -200332: "cadence trop élevée pour le mode de conversion du NI-9219.",
    -201003: "périphérique inaccessible : châssis éteint, débranché ou câble USB "
             "défectueux.",
    -50103:  "ressource déjà utilisée : fermer FlexLogger, les panneaux de test "
             "NI MAX ou une autre fenêtre de ce programme.",
    -200279: "buffer DAQmx débordé : lecture trop lente.",
    -88705:  "périphérique introuvable : châssis débranché ?",
    -201087: "le NI-9235 exige une horloge d'échantillonnage configurée, même "
             "pour une tâche de test.",
}


class MaterielIntrouvable(RuntimeError):
    """Pas de châssis correspondant au banc choisi (non fatale : on retente)."""


# ============================================================
# MESSAGES
# ============================================================

def describe_error(exc, full=False):
    """Message d'erreur lisible (français) à partir d'une exception."""
    code = getattr(exc, "error_code", None)
    text = str(exc).strip() or repr(exc)
    detail = text if full else text.splitlines()[0]
    if type(exc).__name__ == "DaqNotFoundError":
        return ("Driver NI-DAQmx introuvable sur ce poste. L'installer depuis le "
                "site de National Instruments (l'exe ne l'embarque pas).")
    if isinstance(exc, ImportError):
        return (f"Module Python manquant ({exc.name or text}). "
                "Recompiler l'exe avec build_windows.bat.")
    if isinstance(exc, MaterielIntrouvable):
        return text
    if code in DAQMX_HINTS:
        return f"DAQmx {code} : {DAQMX_HINTS[code]}\n({detail})"
    if code is not None:
        return f"DAQmx {code} : {detail}"
    return detail


def is_fatal(exc):
    """Erreurs pour lesquelles il est inutile de retenter automatiquement."""
    return (isinstance(exc, ImportError)
            or type(exc).__name__ == "DaqNotFoundError"
            or getattr(exc, "error_code", None) == -200090)


# ============================================================
# DÉTECTION DU MATÉRIEL
# ============================================================

def _inventaire():
    """[(nom, product_type, châssis ou None, type du châssis, emplacement)]."""
    from nidaqmx.system import System
    out = []
    for dev in System.local().devices:
        ptype = dev.product_type
        try:
            ch = dev.compact_daq_chassis_device
            out.append((dev.name, ptype, ch.name, ch.product_type,
                        dev.compact_daq_slot_num))
        except Exception:
            out.append((dev.name, ptype, None, None, None))
    return out


def _candidats(materiel, inventaire):
    """{châssis: [modules triés par emplacement]} portant assez de modules."""
    par_chassis = {}
    for name, ptype, ch, _, slot in inventaire:
        if ch is not None and materiel.module in ptype:
            par_chassis.setdefault(ch, []).append((slot or 0, name))
    return {c: [m for _, m in sorted(mods)][:materiel.n_modules]
            for c, mods in par_chassis.items() if len(mods) >= materiel.n_modules}


def _test_timing(task, materiel):
    if materiel.horloge_test:
        from nidaqmx.constants import AcquisitionType
        task.timing.cfg_samp_clk_timing(rate=materiel.cadence,
                                        sample_mode=AcquisitionType.FINITE,
                                        samps_per_chan=100)


def _module_absent(banc, module):
    """True si DAQmx déclare le module absent (châssis fantôme de NI MAX)."""
    import nidaqmx
    from nidaqmx.constants import TaskMode
    from nidaqmx.errors import DaqError
    task = nidaqmx.Task()
    try:
        j = banc.jauges[0]
        _add_strain(task, banc, f"{module}/ai0", "test", j.gf,
                    banc.materiel.excitations_jauges[0], adc=False)
        _test_timing(task, banc.materiel)
        task.control(TaskMode.TASK_VERIFY)
        return False
    except DaqError as exc:
        return exc.error_code in ERR_ABSENT
    finally:
        task.close()


def detecter(banc):
    """Châssis et modules du banc : {"chassis", "type", "modules"}.

    Lève MaterielIntrouvable (avec, si possible, le type de banc qui correspond
    au matériel présent) ; les erreurs du driver remontent telles quelles.
    """
    inv = _inventaire()
    cand = _candidats(banc.materiel, inv)
    if len(cand) > 1:
        presents = {c: m for c, m in cand.items() if not _module_absent(banc, m[0])}
        cand = presents or cand
    if cand:
        nom = sorted(cand)[0]
        typ = next((t for _, _, c, t, _ in inv if c == nom), "?")
        return {"chassis": nom, "type": typ, "modules": cand[nom]}

    vus = ", ".join(f"{n} ({p})" for n, p, *_ in inv)
    msg = (f"{banc.titre} choisi, mais aucun {banc.materiel.description} n'est vu "
           f"par NI-DAQmx.\nPériphériques vus : {vus or 'aucun'}.")
    autres = {b.titre: b for b in _bancs.BANCS.values() if b.famille != banc.famille}
    for titre, b in autres.items():
        if _candidats(b.materiel, inv):
            msg += (f"\nLe matériel branché correspond à un {titre.lower()} : "
                    "choisir le bon banc dans la liste.")
            break
    else:
        msg += "\nChâssis éteint ou câble USB débranché ?"
    raise MaterielIntrouvable(msg)


def voie_physique(banc, modules, n):
    """Voie globale CHn -> voie DAQmx (ex. 'cDAQ2Mod2/ai1')."""
    k = banc.materiel.voies_par_module
    return f"{modules[n // k]}/ai{n % k}"


# ============================================================
# VOIES
# ============================================================

def _set_adc(chan, materiel):
    if materiel.mode_adc:
        from nidaqmx.constants import ADCTimingMode
        chan.ai_adc_timing_mode = getattr(ADCTimingMode, materiel.mode_adc)


def _add_strain(task, banc, phys, code, gf, excit, adc=True):
    from nidaqmx.constants import ExcitationSource, StrainGageBridgeType, StrainUnits
    chan = task.ai_channels.add_ai_strain_gage_chan(
        phys,
        name_to_assign_to_channel=code,
        min_val=-STRAIN_RANGE,
        max_val=STRAIN_RANGE,
        units=StrainUnits.STRAIN,
        strain_config=StrainGageBridgeType.QUARTER_BRIDGE_I,
        voltage_excit_source=ExcitationSource.INTERNAL,
        voltage_excit_val=excit,
        gage_factor=gf,
        nominal_gage_resistance=GAGE_RESISTANCE_OHM,
    )
    if adc:
        _set_adc(chan, banc.materiel)
    return chan


def _add_force(task, banc, phys, excit, adc=True):
    from nidaqmx.constants import (BridgeConfiguration, BridgeElectricalUnits,
                                   BridgePhysicalUnits, ExcitationSource, ForceUnits)
    f = banc.force
    chan = task.ai_channels.add_ai_force_bridge_two_point_lin_chan(
        phys,
        name_to_assign_to_channel="Force",
        min_val=-f.plage_n,
        max_val=f.plage_n,
        units=ForceUnits.NEWTONS,
        bridge_config=BridgeConfiguration.FULL_BRIDGE,
        voltage_excit_source=ExcitationSource.INTERNAL,
        voltage_excit_val=excit,
        nominal_bridge_resistance=f.r_pont_ohm,
        first_electrical_val=0.0,
        second_electrical_val=f.mv_v,
        electrical_units=BridgeElectricalUnits.MILLIVOLTS_PER_VOLT,
        first_physical_val=0.0,
        second_physical_val=f.capacite_n,
        physical_units=BridgePhysicalUnits.NEWTONS,
    )
    if adc:
        _set_adc(chan, banc.materiel)
    return chan


def probe_excitation(build, materiel, candidates, label):
    """Première excitation acceptée par DAQmx (tâche de test, puis fermée)."""
    import nidaqmx
    from nidaqmx.constants import TaskMode
    from nidaqmx.errors import DaqError

    last_exc = None
    for excit in candidates:
        task = nidaqmx.Task()
        try:
            build(task, excit)
            _test_timing(task, materiel)            # obligatoire sur NI-9235
            task.control(TaskMode.TASK_VERIFY)      # -200077 levé ici si refus
            return excit
        except DaqError as exc:
            if exc.error_code != ERR_UNSUPPORTED_VALUE:
                raise
            last_exc = exc
        finally:
            task.close()
    raise RuntimeError(f"{label} : aucune excitation acceptée parmi {tuple(candidates)} V."
                       f"\nDernière erreur : {describe_error(last_exc, full=True)}")


# ============================================================
# ACQUISITION
# ============================================================

class Acquisition:
    """Tâche DAQmx unique du banc (jauges + force éventuelle), ou sa simulation.

    open()  -> {"chassis", "modules", "cadence", "excitation_jauges", "excitation_force"}
    read()  -> {code: µdef, ..., "F": N} (tableaux numpy), ou None si rien de neuf
    close()
    """

    def __init__(self, banc, simulate=False):
        self.banc = banc
        self.simulate = simulate
        self.codes = [j.code for j in banc.jauges]
        self.task = None
        self.info = {}
        self._sim = None

    # --------------------------------------------------------------- ouverture
    def open(self):
        self.close()
        if self.simulate:
            self._sim = _Simulation(self.banc)
            hw = self.banc.materiel
            self.info = {"chassis": "simulation", "modules": [],
                         "cadence": self._sim.rate,
                         "excitation_jauges": hw.excitations_jauges[0],
                         "excitation_force": hw.excitations_force[0] if self.banc.force else None}
            return self.info

        import nidaqmx
        from nidaqmx.constants import AcquisitionType

        b, hw = self.banc, self.banc.materiel
        det = detecter(b)                   # refaite à chaque ouverture (reconnexion)
        mods = det["modules"]
        j0 = b.jauges[0]
        ex_j = probe_excitation(
            lambda t, e: _add_strain(t, b, voie_physique(b, mods, j0.voie), j0.code,
                                     j0.gf, e, adc=False),
            hw, hw.excitations_jauges, f"Jauges (NI-{hw.module}, quart de pont)")
        ex_f = None
        if b.force is not None:
            ex_f = probe_excitation(
                lambda t, e: _add_force(t, b, voie_physique(b, mods, b.force.voie), e,
                                        adc=False),
                hw, hw.excitations_force, f"Force (NI-{hw.module}, pont complet)")

        task = nidaqmx.Task()
        try:
            for j in b.jauges:
                _add_strain(task, b, voie_physique(b, mods, j.voie), j.code, j.gf, ex_j)
            if b.force is not None:
                _add_force(task, b, voie_physique(b, mods, b.force.voie), ex_f)
            task.timing.cfg_samp_clk_timing(
                rate=hw.cadence, sample_mode=AcquisitionType.CONTINUOUS,
                samps_per_chan=max(1000, int(hw.cadence * hw.buffer_s)))
            task.start()
            rate = task.timing.samp_clk_rate
        except Exception:
            task.close()
            raise
        self.task = task
        self.info = {"chassis": f"{det['chassis']} ({det['type']})", "modules": mods,
                     "cadence": rate, "excitation_jauges": ex_j, "excitation_force": ex_f}
        return self.info

    # ----------------------------------------------------------------- lecture
    def read(self):
        if self.simulate:
            return self._sim.read()
        n = self.task.in_stream.avail_samp_per_chan
        if n == 0:
            return None
        block = np.atleast_2d(np.asarray(
            self.task.read(number_of_samples_per_channel=n, timeout=2.0), dtype=float))
        out = {c: block[i] * 1e6 for i, c in enumerate(self.codes)}
        if self.banc.force is not None:
            out["F"] = block[len(self.codes)]
        return out

    # -------------------------------------------------------------- fermeture
    def close(self):
        if self.task is not None:
            try:
                self.task.close()
            except Exception:
                pass
            self.task = None


class _Simulation:
    """Chargement lent aller-retour (période 20 s), déséquilibres initiaux
    réalistes pour que la mise à zéro ait un effet visible.
    Flexion : 0 -> 100 N, sensibilités du TP (µdef/N).
    Torsion : 0 -> 4 kg, sensibilités plausibles (µdef/kg)."""

    SENS = {"flexion": {"J1": 6.28, "J2": -6.24, "J3": 1.12, "J4": -1.24, "J5": 1.19},
            "torsion": {"J1": 97.0, "J2": 1.0, "J3": -97.0,
                        "J4": 67.0, "J5": 73.0, "J6": -65.0}}
    OFFSET = {"flexion": {"J1": 312.0, "J2": -158.0, "J3": 87.0, "J4": -421.0, "J5": 236.0},
              "torsion": {"J1": 412.0, "J2": -233.0, "J3": 158.0,
                          "J4": -96.0, "J5": 321.0, "J6": 75.0}}

    def __init__(self, banc):
        self.banc = banc
        self.fam = banc.famille
        self.rate = 2.0 if self.fam == "flexion" else 50.0
        self.amp = 100.0 if self.fam == "flexion" else 4.0
        self.bruit = 1.0 if self.fam == "flexion" else 1.5
        self.t0 = self.last = time.perf_counter()

    def read(self):
        n = int((time.perf_counter() - self.last) * self.rate)
        if n == 0:
            return None
        self.last += n / self.rate
        ts = (self.last - self.t0) - np.arange(n)[::-1] / self.rate
        load = self.amp / 2 * (1.0 - np.cos(2.0 * math.pi * ts / 20.0))
        out = {j.code: self.OFFSET[self.fam][j.code] + self.SENS[self.fam][j.code] * load
               + np.random.normal(0.0, self.bruit, n) for j in self.banc.jauges}
        if self.banc.force is not None:
            out["F"] = 1.7 + load + np.random.normal(0.0, 0.1, n)
        return out
