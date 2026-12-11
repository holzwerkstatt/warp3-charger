"""Binary sensor platform for WARP3 Charger."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def _val(c: WARP3Coordinator, topic: str, key: str) -> Any:
    v = c.get(topic)
    if isinstance(v, dict):
        return v.get(key)
    if isinstance(v, bool):
        return v
    return None


def _bool(c: WARP3Coordinator, topic: str, key: str) -> bool | None:
    v = _val(c, topic, key)
    return None if v is None else bool(v)


def _list_bool(c: WARP3Coordinator, topic: str, key: str, idx: int) -> bool | None:
    v = c.get_path(topic, key)
    if isinstance(v, list) and len(v) > idx:
        return bool(v[idx])
    return None


WARP3_GPIO_COUNT = 24


def _gpio(c: WARP3Coordinator, idx: int) -> bool | None:
    """A GPIO signal; None on hardware with a different pin assignment."""
    v = c.get_path("evse/low_level_state", "gpio")
    if isinstance(v, list) and len(v) == WARP3_GPIO_COUNT:
        return bool(v[idx])
    return None


def _connected(c: WARP3Coordinator) -> bool | None:
    s = c.get_path("evse/state", "iec61851_state")
    return None if s is None else int(s) >= 1


def _charging(c: WARP3Coordinator) -> bool | None:
    s = c.get_path("evse/state", "iec61851_state")
    return None if s is None else int(s) in (2, 3)   # C, or D (with ventilation)


def _problem(c: WARP3Coordinator) -> bool | None:
    e = c.get_path("evse/state", "error_state")
    ce = c.get_path("evse/state", "contactor_error")
    if e is None and ce is None:
        return None
    return bool(e or ce)


def _charge_limit_active(c: WARP3Coordinator) -> bool | None:
    st = c.get("charge_limits/state")
    if not isinstance(st, dict):
        return None
    target_t = st.get("target_timestamp_ms")
    start_t = st.get("start_timestamp_ms")
    target_e = st.get("target_energy_kwh")
    start_e = st.get("start_energy_kwh")
    return bool((target_t and target_t != start_t) or (target_e is not None and start_e is not None and target_e != start_e))


def _three_phase_active(c: WARP3Coordinator) -> bool | None:
    phases = c.get_path("evse/low_level_state", "phases_current")
    if phases:
        return int(phases) == 3
    return _bool(c, "power_manager/low_level_state", "is_3phase")


def _three_phase_wanted(c: WARP3Coordinator) -> bool | None:
    phases = c.get_path("evse/low_level_state", "phases_requested")
    if phases:
        return int(phases) == 3
    wanted = c.get_path("power_manager/external_control", "phases_wanted")
    return None if wanted is None else int(wanted) == 3


DIAGNOSTIC_KEYS = frozenset({"contactor_0", "contactor_1", "dc_fault", "shutdown_input", "cp_disconnect"})


@dataclass(frozen=True)
class WARP3BinarySensorDef:
    key: str
    name: str
    extractor: Callable[[WARP3Coordinator], bool | None]
    device_class: Any = None
    icon: str | None = None


BINARY_SENSORS = [
    WARP3BinarySensorDef("vehicle_connected", "Fahrzeug verbunden", _connected, BinarySensorDeviceClass.PLUG, "mdi:ev-plug-type2"),
    WARP3BinarySensorDef("charging", "Lädt", _charging, BinarySensorDeviceClass.BATTERY_CHARGING, "mdi:battery-charging"),
    WARP3BinarySensorDef("error", "Fehler", _problem, BinarySensorDeviceClass.PROBLEM, "mdi:alert"),
    WARP3BinarySensorDef("external_enabled", "Externe Freigabe aktiv", lambda c: _bool(c, "evse/external_enabled", "enabled"), icon="mdi:power"),
    WARP3BinarySensorDef("auto_start", "Autostart aktiv", lambda c: _bool(c, "evse/auto_start_charging", "auto_start_charging"), icon="mdi:play-circle"),
    WARP3BinarySensorDef("clear_on_disconnect", "Externes Limit löschen bei Abstecken", lambda c: _bool(c, "evse/external_clear_on_disconnect", "clear_on_disconnect"), icon="mdi:ev-plug-type2-off"),
    WARP3BinarySensorDef("management_enabled", "Lastmanagement aktiv", lambda c: _bool(c, "evse/management_enabled", "enabled"), icon="mdi:account-hard-hat"),
    WARP3BinarySensorDef("user_enabled", "Benutzerfreigabe aktiv", lambda c: _bool(c, "evse/user_enabled", "enabled"), icon="mdi:account-check"),
    WARP3BinarySensorDef("three_phase_active", "3-phasig aktiv", _three_phase_active, icon="mdi:sine-wave"),
    WARP3BinarySensorDef("three_phase_wanted", "3-phasig gewünscht", _three_phase_wanted, icon="mdi:sine-wave"),
    WARP3BinarySensorDef("power_manager_enabled", "Power Manager aktiv", lambda c: _bool(c, "power_manager/config", "enabled"), icon="mdi:solar-power"),
    WARP3BinarySensorDef("excess_charging_enabled", "PV-Überschuss aktiv", lambda c: _bool(c, "power_manager/config", "excess_charging_enable"), icon="mdi:solar-power"),
    WARP3BinarySensorDef("eco_enabled", "Eco-Modus aktiv", lambda c: _bool(c, "eco/config", "enable"), icon="mdi:leaf-clock"),
    WARP3BinarySensorDef("eco_charge_plan_enabled", "Eco-Ladeplan aktiv", lambda c: _bool(c, "eco/charge_plan", "enable"), icon="mdi:calendar-clock"),
    WARP3BinarySensorDef("charge_limit_active", "Ladeplan aktiv", _charge_limit_active, icon="mdi:calendar-clock"),
    WARP3BinarySensorDef("front_button_pressed", "Fronttaster gedrückt", lambda c: _bool(c, "evse/button_state", "button_pressed"), icon="mdi:gesture-tap-button"),
    # GPIO numbers of the WARP3/WARP4 charge controller (API reference, evse/low_level_state)
    WARP3BinarySensorDef("contactor_0", "Schütz L1+N", lambda c: _gpio(c, 11), icon="mdi:electric-switch"),
    WARP3BinarySensorDef("contactor_1", "Schütz L2+L3", lambda c: _gpio(c, 10), icon="mdi:electric-switch"),
    WARP3BinarySensorDef("dc_fault", "DC-Fehler", lambda c: _gpio(c, 2), BinarySensorDeviceClass.PROBLEM, "mdi:alert"),
    WARP3BinarySensorDef("shutdown_input", "Abschalteingang", lambda c: _gpio(c, 18), icon="mdi:electric-switch"),
    WARP3BinarySensorDef("cp_disconnect", "CP-Trennung", lambda c: _gpio(c, 16), icon="mdi:ev-plug-type2-off"),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: WARP3Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([WARP3BinarySensor(coordinator, d) for d in BINARY_SENSORS])


class WARP3BinarySensor(WARP3Availability, BinarySensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, coordinator: WARP3Coordinator, defn: WARP3BinarySensorDef) -> None:
        self.coordinator = coordinator
        self.defn = defn
        self._attr_unique_id = f"{coordinator.uid}_{defn.key}"
        # name from translations/<language>.json (entity.<platform>.<key>), German in de.json
        self._attr_translation_key = defn.key
        self._attr_device_class = defn.device_class
        self._attr_icon = defn.icon
        if defn.key in DIAGNOSTIC_KEYS:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))


    @property
    def is_on(self) -> bool | None:
        try:
            return self.defn.extractor(self.coordinator)
        except Exception as err:
            _LOGGER.debug("Binary sensor %s extraction failed: %s", self.defn.key, err)
            return None
