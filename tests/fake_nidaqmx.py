"""Faux paquet nidaqmx pour les tests (aucun driver nécessaire).

Reproduit les comportements rencontrés sur les postes du TP :
  - châssis nommé selon le PC (cDAQ1, cDAQ2...), châssis fantôme (-201003) ;
  - excitations refusées (-200077) : NI-9219 -> 2,5 V seulement, NI-9235 -> 2,0 V ;
  - NI-9235 : toute tâche non cadencée refusée à la vérification (-201087) ;
  - lecture d'un nombre d'échantillons supérieur au disponible -> -200279 ;
  - une tâche cadencée par module (-50103).

install(devices) remplace nidaqmx dans sys.modules et renvoie l'état (Etat).
"""

import sys
import types

import numpy as np


class DaqError(Exception):
    def __init__(self, message, error_code):
        super().__init__(message)
        self.error_code = error_code


class DaqNotFoundError(Exception):
    pass


class _Enum:
    """Constantes : chaque attribut renvoie son propre nom."""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, item):
        if item.startswith("__"):
            raise AttributeError(item)
        return f"{self._name}.{item}"


ACCEPTED_EXCIT = {"9219": (2.5,), "9235": (2.0,)}


class Device:
    def __init__(self, name, product_type, chassis=None, slot=None, present=True):
        self.name = name
        self.product_type = product_type
        self._chassis = chassis
        self.compact_daq_slot_num = slot
        self.present = present

    @property
    def compact_daq_chassis_device(self):
        if self._chassis is None:
            raise DaqError("not in a chassis", -200197)
        return self._chassis


def chassis(name, ptype, modules, present=True):
    """chassis("cDAQ2", "cDAQ-9173", ["NI 9219", "NI 9219"]) -> [châssis, modules...]"""
    ch = Device(name, ptype, present=present)
    mods = [Device(f"{name}Mod{i + 1}", p, ch, i + 1, present)
            for i, p in enumerate(modules)]
    return [ch, *mods]


class Etat:
    def __init__(self, devices):
        self.devices = devices
        self.tasks = []             # toutes les tâches créées
        self.started = []           # tâches démarrées (non fermées)
        self.read_error = None      # DaqError à lever à la prochaine lecture
        self.avail = 0              # échantillons disponibles à la prochaine lecture
        self.value = {}             # nom de voie physique -> valeur lue (strain ou N)
        self.rate_coerce = None     # fonction cadence demandée -> cadence effective

    def device(self, name):
        for d in self.devices:
            if d.name == name:
                return d
        return None


class _Chan:
    def __init__(self, kind, phys, name, excit, **kw):
        self.kind, self.phys, self.name, self.excit, self.kw = kind, phys, name, excit, kw
        self.ai_adc_timing_mode = None


class _Channels:
    def __init__(self, task):
        self.task = task
        self.list = []

    def _add(self, kind, phys, kw):
        ch = _Chan(kind, phys, kw.get("name_to_assign_to_channel", ""),
                   kw.get("voltage_excit_val"), **kw)
        self.list.append(ch)
        return ch

    def add_ai_strain_gage_chan(self, phys, **kw):
        return self._add("strain", phys, kw)

    def add_ai_force_bridge_two_point_lin_chan(self, phys, **kw):
        return self._add("force", phys, kw)

    def add_ai_voltage_chan(self, phys, **kw):
        return self._add("voltage", phys, kw)


class _Timing:
    def __init__(self):
        self.rate = None
        self.mode = None
        self.samps = None

    def cfg_samp_clk_timing(self, rate, sample_mode=None, samps_per_chan=1000):
        self.rate, self.mode, self.samps = rate, sample_mode, samps_per_chan

    @property
    def samp_clk_rate(self):
        return self.rate


class _InStream:
    def __init__(self, task):
        self.task = task

    @property
    def avail_samp_per_chan(self):
        return ETAT.avail


class Task:
    def __init__(self, name=""):
        self.ai_channels = _Channels(self)
        self.timing = _Timing()
        self.in_stream = _InStream(self)
        self.closed = False
        self.verified = False
        ETAT.tasks.append(self)

    # ------------------------------------------------------------ vérification
    def _check(self):
        for ch in self.ai_channels.list:
            mod = ch.phys.split("/")[0]
            dev = ETAT.device(mod)
            if dev is None:
                raise DaqError(f"Device {mod} not found", -200220)
            if not dev.present:
                raise DaqError(f"Device {mod} inaccessible", -201003)
            ptype = dev.product_type.split()[-1]
            if ch.kind in ("strain", "force") and ch.excit not in ACCEPTED_EXCIT[ptype]:
                raise DaqError(f"excitation {ch.excit} refusée", -200077)
            if ptype == "9235" and self.timing.rate is None:
                raise DaqError("Task contains physical channels on one or more "
                               "devices that require you to specify the Sample "
                               "Clock rate", -201087)
        for other in ETAT.started:
            if other is not self and not other.closed:
                mine = {c.phys.split("/")[0] for c in self.ai_channels.list}
                theirs = {c.phys.split("/")[0] for c in other.ai_channels.list}
                if mine & theirs:
                    raise DaqError("resource reserved", -50103)
        self.verified = True

    def control(self, action):
        self._check()

    def start(self):
        self._check()
        if ETAT.rate_coerce and self.timing.rate:
            self.timing.rate = ETAT.rate_coerce(self.timing.rate)
        ETAT.started.append(self)

    def read(self, number_of_samples_per_channel=1, timeout=10.0):
        if ETAT.read_error is not None:
            err, ETAT.read_error = ETAT.read_error, None
            raise err
        n = number_of_samples_per_channel
        if n > ETAT.avail:
            raise DaqError("Attempted to read samples that are no longer available",
                           -200279)
        ETAT.avail -= n
        return [list(np.full(n, ETAT.value.get(ch.phys, 0.0)))
                for ch in self.ai_channels.list]

    def stop(self):
        pass

    def close(self):
        self.closed = True
        if self in ETAT.started:
            ETAT.started.remove(self)


class _System:
    @staticmethod
    def local():
        s = types.SimpleNamespace()
        s.devices = list(ETAT.devices)
        return s


ETAT = Etat([])


def install(devices):
    """Installe le faux nidaqmx (sys.modules) avec la liste de périphériques."""
    global ETAT
    ETAT = Etat(devices)
    pkg = types.ModuleType("nidaqmx")
    pkg.Task = Task
    pkg.__fake__ = True
    constants = types.ModuleType("nidaqmx.constants")
    for n in ("AcquisitionType", "TaskMode", "ExcitationSource", "StrainGageBridgeType",
              "StrainUnits", "BridgeConfiguration", "BridgeElectricalUnits",
              "BridgePhysicalUnits", "ForceUnits", "ADCTimingMode", "VoltageUnits"):
        setattr(constants, n, _Enum(n))
    errors = types.ModuleType("nidaqmx.errors")
    errors.DaqError = DaqError
    errors.DaqNotFoundError = DaqNotFoundError
    system = types.ModuleType("nidaqmx.system")
    system.System = _System
    pkg.constants, pkg.errors, pkg.system = constants, errors, system
    sys.modules.update({"nidaqmx": pkg, "nidaqmx.constants": constants,
                        "nidaqmx.errors": errors, "nidaqmx.system": system})
    return ETAT


# Postes rencontrés -----------------------------------------------------------
def poste_flexion_in1266():
    """cDAQ2 (cDAQ-9173) : Mod1 et Mod2 = NI 9219."""
    return chassis("cDAQ2", "cDAQ-9173", ["NI 9219", "NI 9219"])


def poste_flexion_fantome():
    """cDAQ1 débranché mais connu de NI MAX + cDAQ2 présent."""
    return (chassis("cDAQ1", "cDAQ-9174", ["NI 9219", "NI 9219"], present=False)
            + chassis("cDAQ2", "cDAQ-9173", ["NI 9219", "NI 9219"]))


def poste_torsion():
    """cDAQ1 (cDAQ-9170, 1 emplacement) : NI 9235."""
    return chassis("cDAQ1", "cDAQ-9170", ["NI 9235"])


def poste_torsion_fantome():
    return (chassis("cDAQ1", "cDAQ-9170", ["NI 9235"], present=False)
            + chassis("cDAQ3", "cDAQ-9170", ["NI 9235"]))
