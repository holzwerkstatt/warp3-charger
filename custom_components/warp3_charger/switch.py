"""Switch platform for WARP3 Charger."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability, reported_object
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class SwitchDef:
    key: str
    name: str
    topic: str
    field: str
    icon: str
    config_topic: bool = False
    on_payload: Any = True
    off_payload: Any = False


SWITCHES = [
    SwitchDef("external_enabled", "Externe Freigabe", "evse/external_enabled", "enabled", "mdi:power"),
    SwitchDef("auto_start_charging", "Autostart Laden", "evse/auto_start_charging", "auto_start_charging", "mdi:play-circle"),
    SwitchDef("external_clear_on_disconnect", "Externes Limit bei Abstecken löschen", "evse/external_clear_on_disconnect", "clear_on_disconnect", "mdi:ev-plug-type2-off"),
    SwitchDef("management_enabled", "Lastmanagement-Freigabe", "evse/management_enabled", "enabled", "mdi:account-hard-hat"),
    SwitchDef("user_enabled", "Benutzerfreigabe", "evse/user_enabled", "enabled", "mdi:account-check"),
    SwitchDef("excess_charging_enabled", "PV-Überschuss-Laden aktiv", "power_manager/config", "excess_charging_enable", "mdi:solar-power", True),
    SwitchDef("eco_enabled", "Eco-Modus aktiv", "eco/config", "enable", "mdi:leaf-clock", True),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: WARP3Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([WARP3GenericSwitch(coordinator, d) for d in SWITCHES] + [WARP3ThreePhaseSwitch(coordinator), WARP3ChargePlanSwitch(coordinator), WARP3TimeLimitSwitch(coordinator)])


class WARP3BaseSwitch(WARP3Availability, SwitchEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        self.coordinator = coordinator
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))



class WARP3GenericSwitch(WARP3BaseSwitch):
    def __init__(self, coordinator: WARP3Coordinator, defn: SwitchDef) -> None:
        super().__init__(coordinator)
        self.defn = defn
        self._attr_unique_id = f"{coordinator.uid}_{defn.key}_switch"
        # name from translations/<language>.json (entity.<platform>.<key>), German in de.json
        self._attr_translation_key = defn.key
        self._attr_icon = defn.icon

    @property
    def is_on(self) -> bool | None:
        v = self.coordinator.get_path(self.defn.topic, self.defn.field)
        return None if v is None else bool(v)

    async def _set(self, value: Any) -> None:
        if self.defn.config_topic:
            payload = reported_object(self.coordinator, self.defn.topic)
            payload[self.defn.field] = value
        else:
            payload = {self.defn.field: value}
        await self.coordinator.async_publish(self.defn.topic, payload)

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(self.defn.on_payload)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(self.defn.off_payload)


class WARP3ThreePhaseSwitch(WARP3BaseSwitch):
    _attr_translation_key = "three_phase"
    _attr_icon = "mdi:sine-wave"

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_three_phase_switch"

    @property
    def is_on(self) -> bool | None:
        wanted = self.coordinator.get_path("power_manager/external_control", "phases_wanted")
        if wanted is not None:
            try:
                return int(wanted) == 3
            except (TypeError, ValueError):
                return None
        is_3 = self.coordinator.get_path("power_manager/low_level_state", "is_3phase")
        return None if is_3 is None else bool(is_3)

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_publish("power_manager/external_control", {"phases_wanted": 3})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_publish("power_manager/external_control", {"phases_wanted": 1})


class WARP3ChargePlanSwitch(WARP3BaseSwitch):
    """Enable/disable the native WARP Eco charge plan.

    The native Eco plan is `eco/charge_plan`:
    {"enable": bool, "departure": 0/1/2, "time": minutes since midnight, "amount": hours}.
    It is written via MQTT topic `eco/charge_plan_update`. Only `enable` is changed,
    on a copy of the plan the wallbox reported. The plan takes effect in an Eco
    charge mode; the switch does not change the charge mode.
    """

    _attr_translation_key = "eco_charge_plan"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_eco_charge_plan_switch"

    @property
    def is_on(self) -> bool | None:
        val = self.coordinator.get_path("eco/charge_plan", "enable")
        return None if val is None else bool(val)

    def _plan_payload(self, enable: bool) -> dict[str, Any]:
        payload = reported_object(self.coordinator, "eco/charge_plan")
        payload["enable"] = enable
        return payload

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_publish_direct("eco/charge_plan_update", self._plan_payload(True))

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_publish_direct("eco/charge_plan_update", self._plan_payload(False))

class WARP3TimeLimitSwitch(WARP3BaseSwitch):
    """Enable/disable the WARP session time limit."""

    _attr_translation_key = "time_limit"
    _attr_icon = "mdi:timer-check"

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_time_limit_switch"

    @property
    def is_on(self) -> bool | None:
        val = self.coordinator.get_path("charge_limits/active_limits", "duration")
        if val is None:
            val = self.coordinator.get_path("charge_limits/default_limits", "duration")
        try:
            return int(val) > 0
        except (TypeError, ValueError):
            return None

    async def async_turn_on(self, **kwargs) -> None:
        # the last duration chosen in Home Assistant, else the wallbox's standard duration
        duration = self.coordinator.local_settings.get("last_duration_code")
        if not duration:
            duration = reported_object(self.coordinator, "charge_limits/default_limits").get("duration")
        try:
            duration = int(duration)
        except (TypeError, ValueError):
            duration = 0
        if duration <= 0:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="duration_not_set")
        await self.coordinator.async_publish_direct("charge_limits/override_duration", {"duration": duration})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_publish_direct("charge_limits/override_duration", {"duration": 0})
