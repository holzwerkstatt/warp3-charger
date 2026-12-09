"""Sensor platform for WARP3 Charger."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfElectricCurrent, UnitOfElectricPotential, UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability
from .const import CHARGER_STATES, CONTACTOR_STATES, DOMAIN, ERROR_STATES, EVSE_STATES, LED_STATES, LOCK_STATES, charge_mode_label

_LOGGER = logging.getLogger(__name__)


def _dict_val(c: WARP3Coordinator, topic: str, key: str) -> Any:
    v = c.get(topic)
    if isinstance(v, dict):
        return v.get(key)
    return None


def _list_val(c: WARP3Coordinator, topic: str, index: int) -> Any:
    v = c.get(topic)
    if isinstance(v, list) and len(v) > index:
        return v[index]
    return None


def _dict_list_val(c: WARP3Coordinator, topic: str, key: str, index: int) -> Any:
    v = c.get_path(topic, key)
    if isinstance(v, list) and len(v) > index:
        return v[index]
    return None


def _num(v: Any, scale: float = 1.0, digits: int | None = None) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        out = float(v) * scale
        return round(out, digits) if digits is not None else out
    except (TypeError, ValueError):
        return None


def _int(v: Any) -> int | None:
    n = _num(v)
    return None if n is None else int(n)


def _map(v: Any, mapping: dict[int, str]) -> str | None:
    i = _int(v)
    if i is None:
        return None
    return mapping.get(i, f"Unbekannt ({i})")


def _current(c: WARP3Coordinator, topic: str, key: str = "current") -> float | None:
    return _num(_dict_val(c, topic, key), 0.001, 1)


def _duration_ms(c: WARP3Coordinator, topic: str, key: str) -> int | None:
    v = _dict_val(c, topic, key)
    return None if v is None else int(float(v) / 1000)


def _charge_mode_label(c: WARP3Coordinator) -> str | None:
    return charge_mode_label(_dict_val(c, "power_manager/charge_mode", "mode"))


def _default_mode_label(c: WARP3Coordinator) -> str | None:
    return charge_mode_label(_dict_val(c, "power_manager/config", "default_mode"))


# MeterValueIDs (esp32-firmware, meter_value_id.csv)
MV_POWER_SUM = 74          # active power, all phases, import minus export [W]
MV_ENERGY_IMPORT = 209     # active energy, import, absolute [kWh]
MV_ENERGY_IMEX = 213       # active energy, import plus export, absolute [kWh]


# The wallbox's own meter is read through the meters API. The legacy topic
# meter/values ({"power", "energy_rel", "energy_abs"}) is the fallback. A
# wallbox without meter (WARP3 Smart) delivers nothing on either.
def _meter_power(c: WARP3Coordinator) -> float | None:
    value = c.meter_value(MV_POWER_SUM)
    if value is None:
        value = _dict_val(c, "meter/values", "power")
    return _num(value, 1, 0)


def _meter_energy(c: WARP3Coordinator) -> float | None:
    # One source, chosen by what the meter measures – not by which value happens to
    # be valid right now. Switching between import (209) and import+export (213)
    # would make the total-increasing statistics jump.
    if c.has_meter_value(MV_ENERGY_IMPORT):
        value = c.meter_value(MV_ENERGY_IMPORT)
    elif c.has_meter_value(MV_ENERGY_IMEX):
        value = c.meter_value(MV_ENERGY_IMEX)
    else:
        value = _dict_val(c, "meter/values", "energy_abs")
    return _num(value, 1, 3)


def _phases_active(c: WARP3Coordinator) -> int | None:
    phases = _int(_dict_val(c, "evse/low_level_state", "phases_current"))
    if phases:
        return phases
    is_3phase = _dict_val(c, "power_manager/low_level_state", "is_3phase")
    return None if is_3phase is None else (3 if is_3phase else 1)


def _phases_wanted(c: WARP3Coordinator) -> int | None:
    return _int(_dict_val(c, "evse/low_level_state", "phases_requested")) or _int(
        _dict_val(c, "power_manager/external_control", "phases_wanted")
    )


def _contactor_state(c: WARP3Coordinator) -> str | None:
    """Contactor state as text.

    WARP1/WARP2 report 0..3. WARP3/WARP4 report a bit mask: bit 0 L1+N
    closed, bit 1 L2+L3 closed, bit 2 error, bit 3 coil driven, bit 4
    three-phase selected.
    """
    value = _int(_dict_val(c, "evse/state", "contactor_state"))
    if value is None:
        return None
    version = _int(_dict_val(c, "evse/hardware_configuration", "evse_version"))
    if (version is None and value <= 3) or (version is not None and version < 30):
        return CONTACTOR_STATES.get(value, f"Unbekannt ({value})")
    if value & 0b00100:
        return "Fehler"
    l1n, l2l3 = bool(value & 0b00001), bool(value & 0b00010)
    if l1n and l2l3:
        return "Geschlossen (3-phasig)"
    if l1n:
        return "Geschlossen (1-phasig)"
    if l2l3:
        return f"Unbekannt ({value})"
    return "Offen"


def _firmware(c: WARP3Coordinator) -> str | None:
    v = c.get("info/version")
    return v.get("firmware") if isinstance(v, dict) else None


def _minutes_to_hhmm(v: Any) -> str | None:
    try:
        minutes = int(v) % (24 * 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    except (TypeError, ValueError):
        return None


def _eco_departure_label(c: WARP3Coordinator) -> str | None:
    val = _int(_dict_val(c, "eco/charge_plan", "departure"))
    return {0: "Heute", 1: "Morgen", 2: "Täglich"}.get(val, f"Unbekannt ({val})" if val is not None else None)


def _features(c: WARP3Coordinator) -> str | None:
    v = c.get("info/features")
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if isinstance(v, dict):
        return ", ".join(k for k, val in v.items() if val)
    return None


def _last_charge_energy(c: WARP3Coordinator) -> float | None:
    v = c.get("charge_tracker/last_charges")
    if isinstance(v, list) and v:
        return _num(v[0].get("energy_charged") if isinstance(v[0], dict) else None, 1, 3)
    return None


def _last_charge_duration(c: WARP3Coordinator) -> int | None:
    v = c.get("charge_tracker/last_charges")
    if isinstance(v, list) and v:
        return _int(v[0].get("charge_duration") if isinstance(v[0], dict) else None)
    return None


@dataclass(frozen=True)
class WARP3SensorDef:
    key: str
    name: str
    extractor: Callable[[WARP3Coordinator], Any]
    device_class: Any = None
    state_class: Any = None
    unit: str | None = None
    icon: str | None = None
    # only created once the wallbox's meter reports this MeterValueID
    meter_value_id: int | None = None


def _meter_def(key: str, name: str, value_id: int, device_class: Any, unit: str, digits: int, icon: str) -> WARP3SensorDef:
    return WARP3SensorDef(
        key, name, lambda c: _num(c.meter_value(value_id), 1, digits),
        device_class, SensorStateClass.MEASUREMENT, unit, icon, value_id,
    )


# Per-phase values of a wallbox with meter (WARP3 Pro)
METER_SENSORS: list[WARP3SensorDef] = [
    _meter_def(f"{kind}_l{n}", f"{label} L{n}", value_id, device_class, unit, digits, icon)
    for kind, label, device_class, unit, digits, icon, ids in (
        ("power", "Leistung", SensorDeviceClass.POWER, UnitOfPower.WATT, 0, "mdi:flash", (39, 48, 57)),
        ("current", "Strom", SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE, 2, "mdi:current-ac", (13, 17, 21)),
        ("voltage", "Spannung", SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT, 1, "mdi:sine-wave", (1, 2, 3)),
    )
    for n, value_id in enumerate(ids, start=1)
]


# Low-level values: shown under "Diagnose". The counters change every second
# and are off by default, so they do not fill the recorder.
DIAGNOSTIC_KEYS = frozenset({
    "contactor_error", "led_state", "cp_pwm", "cp_voltage", "pp_voltage", "cp_max_voltage",
    "cp_resistance", "pp_resistance", "time_since_state_change", "uptime", "firmware",
    "features", "phase_switching_mode", "meter_slot_grid_power", "cloud_filter_mode",
    "eco_last_save", "charge_limit_start_time", "charge_limit_target_time",
})
OFF_BY_DEFAULT_KEYS = frozenset({"time_since_state_change", "uptime"})


SENSORS: list[WARP3SensorDef] = [
    WARP3SensorDef("evse_state", "IEC-Status", lambda c: _map(_dict_val(c, "evse/state", "iec61851_state"), EVSE_STATES), icon="mdi:ev-station"),
    WARP3SensorDef("charger_state", "Laderegler-Status", lambda c: _map(_dict_val(c, "evse/state", "charger_state"), CHARGER_STATES), icon="mdi:ev-station"),
    WARP3SensorDef("contactor_state", "Schütz-Status", _contactor_state, icon="mdi:electric-switch"),
    WARP3SensorDef("contactor_error", "Schütz-Fehlercode", lambda c: _int(_dict_val(c, "evse/state", "contactor_error")), icon="mdi:alert-circle"),
    WARP3SensorDef("error_state", "Fehlerstatus", lambda c: _map(_dict_val(c, "evse/state", "error_state"), ERROR_STATES), icon="mdi:alert"),
    WARP3SensorDef("lock_state", "Kabelverriegelung", lambda c: _map(_dict_val(c, "evse/state", "lock_state"), LOCK_STATES), icon="mdi:lock"),
    WARP3SensorDef("charge_mode", "Lademodus", _charge_mode_label, icon="mdi:car-electric"),
    WARP3SensorDef("default_mode", "Standard-Lademodus", _default_mode_label, icon="mdi:car-electric"),
    WARP3SensorDef("eco_plan_enabled", "Eco-Ladeplan Status", lambda c: "Aktiv" if _dict_val(c, "eco/charge_plan", "enable") is True else ("Aus" if _dict_val(c, "eco/charge_plan", "enable") is False else None), icon="mdi:calendar-clock"),
    WARP3SensorDef("eco_plan_departure", "Eco-Ladeplan Abfahrt", _eco_departure_label, icon="mdi:calendar-clock"),
    WARP3SensorDef("eco_plan_time", "Eco-Ladeplan Abfahrtszeit", lambda c: _minutes_to_hhmm(_dict_val(c, "eco/charge_plan", "time")), icon="mdi:clock-end"),
    WARP3SensorDef("eco_plan_amount", "Eco-Ladeplan Ladedauer", lambda c: _int(_dict_val(c, "eco/charge_plan", "amount")), SensorDeviceClass.DURATION, None, UnitOfTime.HOURS, "mdi:timer-star"),
    WARP3SensorDef("eco_last_save", "Eco-Ladeplan gespeichert", lambda c: _int(_dict_val(c, "eco/state", "last_save")), icon="mdi:content-save-clock"),
    WARP3SensorDef("power", "Leistung", _meter_power, SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT, UnitOfPower.WATT, "mdi:flash"),
    WARP3SensorDef("energy_total", "Energie gesamt", _meter_energy, SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING, UnitOfEnergy.KILO_WATT_HOUR, "mdi:counter"),
    WARP3SensorDef("allowed_current", "Erlaubter Ladestrom", lambda c: _num(_dict_val(c, "evse/state", "allowed_charging_current"), 0.001, 1), SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT, UnitOfElectricCurrent.AMPERE, "mdi:current-ac"),
    WARP3SensorDef("external_current", "Externes Strom-Limit", lambda c: _current(c, "evse/external_current"), SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT, UnitOfElectricCurrent.AMPERE, "mdi:current-ac"),
    WARP3SensorDef("global_current", "Globales Strom-Limit", lambda c: _current(c, "evse/global_current"), SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT, UnitOfElectricCurrent.AMPERE, "mdi:current-ac"),
    WARP3SensorDef("management_current", "Lastmanagement-Strom", lambda c: _current(c, "evse/management_current"), SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT, UnitOfElectricCurrent.AMPERE, "mdi:current-ac"),
    WARP3SensorDef("user_current", "Benutzer-Strom", lambda c: _current(c, "evse/user_current"), SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT, UnitOfElectricCurrent.AMPERE, "mdi:account-flash"),
    WARP3SensorDef("phases_active", "Aktive Phasen", _phases_active, state_class=SensorStateClass.MEASUREMENT, icon="mdi:sine-wave"),
    WARP3SensorDef("phases_wanted", "Phasen-Wunsch", _phases_wanted, icon="mdi:sine-wave"),
    WARP3SensorDef("power_at_meter", "Leistung Netzanschluss", lambda c: _num(_dict_val(c, "power_manager/low_level_state", "power_at_meter"), 1, 0), SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT, UnitOfPower.WATT, "mdi:transmission-tower"),
    WARP3SensorDef("power_available", "PV-Überschuss verfügbar", lambda c: _num(_dict_val(c, "power_manager/low_level_state", "power_available"), 1, 0), SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT, UnitOfPower.WATT, "mdi:solar-power"),
    # settings, not measurements: no state class, so they stay out of the long-term statistics
    WARP3SensorDef("target_power_from_grid", "Ziel Netzbezug", lambda c: _num(_dict_val(c, "power_manager/config", "target_power_from_grid"), 1, 0), SensorDeviceClass.POWER, None, UnitOfPower.WATT, "mdi:transmission-tower-export"),
    WARP3SensorDef("guaranteed_power", "Garantierte Eco-Leistung", lambda c: _num(_dict_val(c, "power_manager/config", "guaranteed_power"), 1, 0), SensorDeviceClass.POWER, None, UnitOfPower.WATT, "mdi:flash-outline"),
    WARP3SensorDef("phase_switching_mode", "Phasenumschalt-Modus", lambda c: _int(_dict_val(c, "power_manager/config", "phase_switching_mode")), icon="mdi:sine-wave"),
    WARP3SensorDef("meter_slot_grid_power", "Zähler-Slot Netz", lambda c: _int(_dict_val(c, "power_manager/config", "meter_slot_grid_power")), icon="mdi:counter"),
    WARP3SensorDef("cloud_filter_mode", "Wolkenfilter-Modus", lambda c: _int(_dict_val(c, "power_manager/config", "cloud_filter_mode")), icon="mdi:weather-cloudy-clock"),
    WARP3SensorDef("charge_limit_start_energy", "Ladeplan Start Energie", lambda c: _num(_dict_val(c, "charge_limits/state", "start_energy_kwh"), 1, 3), SensorDeviceClass.ENERGY, None, UnitOfEnergy.KILO_WATT_HOUR, "mdi:battery-arrow-up"),
    WARP3SensorDef("charge_limit_target_energy", "Ladeplan Ziel Energie", lambda c: _num(_dict_val(c, "charge_limits/state", "target_energy_kwh"), 1, 3), SensorDeviceClass.ENERGY, None, UnitOfEnergy.KILO_WATT_HOUR, "mdi:battery-check"),
    WARP3SensorDef("charge_limit_start_time", "Ladeplan Startzeit ms", lambda c: _int(_dict_val(c, "charge_limits/state", "start_timestamp_ms")), icon="mdi:clock-start"),
    WARP3SensorDef("charge_limit_target_time", "Ladeplan Zielzeit ms", lambda c: _int(_dict_val(c, "charge_limits/state", "target_timestamp_ms")), icon="mdi:clock-end"),
    WARP3SensorDef("default_limit_duration", "Standard-Ladedauer-Code", lambda c: _int(_dict_val(c, "charge_limits/default_limits", "duration")), icon="mdi:timer-cog"),
    WARP3SensorDef("default_limit_energy", "Standard-Energielimit", lambda c: _num(_dict_val(c, "charge_limits/default_limits", "energy_wh"), 0.001, 3), SensorDeviceClass.ENERGY, None, UnitOfEnergy.KILO_WATT_HOUR, "mdi:battery-cog"),
    WARP3SensorDef("override_duration", "Aktuelle Ladedauer-Code", lambda c: _int(_dict_val(c, "charge_limits/active_limits", "duration")), icon="mdi:timer-edit"),
    WARP3SensorDef("override_energy", "Aktuelles Energielimit", lambda c: _num(_dict_val(c, "charge_limits/active_limits", "energy_wh"), 0.001, 3), SensorDeviceClass.ENERGY, None, UnitOfEnergy.KILO_WATT_HOUR, "mdi:battery-edit"),
    WARP3SensorDef("tracked_charges", "Ladevorgänge", lambda c: _int(_dict_val(c, "charge_tracker/state", "tracked_charges")), icon="mdi:history"),
    WARP3SensorDef("current_charge_user", "Aktueller Ladevorgang Benutzer", lambda c: _int(_dict_val(c, "charge_tracker/current_charge", "user_id")), icon="mdi:account"),
    WARP3SensorDef("current_charge_meter_start", "Aktueller Ladevorgang Startzähler", lambda c: _num(_dict_val(c, "charge_tracker/current_charge", "meter_start"), 1, 3), SensorDeviceClass.ENERGY, None, UnitOfEnergy.KILO_WATT_HOUR, "mdi:counter"),
    WARP3SensorDef("current_charge_authorization_type", "Autorisierungstyp", lambda c: _int(_dict_val(c, "charge_tracker/current_charge", "authorization_type")), icon="mdi:shield-account"),
    WARP3SensorDef("last_charge_energy", "Letzter Ladevorgang Energie", _last_charge_energy, SensorDeviceClass.ENERGY, None, UnitOfEnergy.KILO_WATT_HOUR, "mdi:history"),
    WARP3SensorDef("last_charge_duration", "Letzter Ladevorgang Dauer", _last_charge_duration, SensorDeviceClass.DURATION, None, UnitOfTime.SECONDS, "mdi:timer-outline"),
    WARP3SensorDef("led_state", "LED-Status", lambda c: _map(_dict_val(c, "evse/low_level_state", "led_state"), LED_STATES), icon="mdi:led-on"),
    WARP3SensorDef("cp_pwm", "CP PWM", lambda c: _num(_dict_val(c, "evse/low_level_state", "cp_pwm_duty_cycle"), 0.1, 1), None, SensorStateClass.MEASUREMENT, PERCENTAGE, "mdi:pulse"),
    WARP3SensorDef("cp_voltage", "CP-Spannung", lambda c: _num(_dict_list_val(c, "evse/low_level_state", "voltages", 0), 0.001, 3), SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT, UnitOfElectricPotential.VOLT, "mdi:sine-wave"),
    WARP3SensorDef("pp_voltage", "PP-Spannung", lambda c: _num(_dict_list_val(c, "evse/low_level_state", "voltages", 1), 0.001, 3), SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT, UnitOfElectricPotential.VOLT, "mdi:sine-wave"),
    WARP3SensorDef("cp_max_voltage", "CP Max-Spannung", lambda c: _num(_dict_list_val(c, "evse/low_level_state", "voltages", 2), 0.001, 3), SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT, UnitOfElectricPotential.VOLT, "mdi:sine-wave"),
    WARP3SensorDef("cp_resistance", "CP-Widerstand", lambda c: _num(_dict_list_val(c, "evse/low_level_state", "resistances", 0), 1, 0), None, SensorStateClass.MEASUREMENT, "Ω", "mdi:omega"),
    WARP3SensorDef("pp_resistance", "PP-Widerstand", lambda c: _num(_dict_list_val(c, "evse/low_level_state", "resistances", 1), 1, 0), None, SensorStateClass.MEASUREMENT, "Ω", "mdi:omega"),
    WARP3SensorDef("charging_time", "Ladedauer aktuell", lambda c: _duration_ms(c, "evse/low_level_state", "charging_time"), SensorDeviceClass.DURATION, None, UnitOfTime.SECONDS, "mdi:timer"),
    WARP3SensorDef("time_since_state_change", "Zeit seit Statuswechsel", lambda c: _duration_ms(c, "evse/low_level_state", "time_since_state_change"), SensorDeviceClass.DURATION, None, UnitOfTime.SECONDS, "mdi:timer-sync"),
    WARP3SensorDef("uptime", "Laufzeit", lambda c: _duration_ms(c, "evse/low_level_state", "uptime"), SensorDeviceClass.DURATION, None, UnitOfTime.SECONDS, "mdi:clock-outline"),
    WARP3SensorDef("firmware", "Firmware", _firmware, icon="mdi:chip"),
    WARP3SensorDef("features", "Features", _features, icon="mdi:puzzle"),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: WARP3Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([WARP3Sensor(coordinator, d) for d in SENSORS])

    # The per-phase sensors appear when the wallbox reports a meter that
    # measures them; a wallbox without meter gets none.
    added: set[str] = set()

    @callback
    def _add_meter_sensors() -> None:
        new = [
            d for d in METER_SENSORS
            if d.key not in added and coordinator.has_meter_value(d.meter_value_id)
        ]
        if new:
            added.update(d.key for d in new)
            async_add_entities([WARP3Sensor(coordinator, d) for d in new])

    _add_meter_sensors()
    entry.async_on_unload(
        async_dispatcher_connect(hass, coordinator.signal_update(), _add_meter_sensors)
    )


class WARP3Sensor(WARP3Availability, SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, coordinator: WARP3Coordinator, defn: WARP3SensorDef) -> None:
        self.coordinator = coordinator
        self.defn = defn
        self._attr_unique_id = f"{coordinator.uid}_{defn.key}"
        # name from translations/<language>.json (entity.<platform>.<key>), German in de.json
        self._attr_translation_key = defn.key
        self._attr_device_class = defn.device_class
        self._attr_state_class = defn.state_class
        self._attr_native_unit_of_measurement = defn.unit
        self._attr_icon = defn.icon
        if defn.key in DIAGNOSTIC_KEYS:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if defn.key in OFF_BY_DEFAULT_KEYS:
            self._attr_entity_registry_enabled_default = False
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))


    @property
    def native_value(self) -> Any:
        try:
            return self.defn.extractor(self.coordinator)
        except Exception as err:
            _LOGGER.debug("Sensor %s extraction failed: %s", self.defn.key, err)
            return None
