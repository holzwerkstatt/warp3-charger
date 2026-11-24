"""Switch platform for WARP3 Charger."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability
from .const import DOMAIN, parse_charge_mode

# Eco+PV first: it is what the WARP web interface uses with PV and Eco enabled
ECO_MODES: tuple[int, ...] = (7, 6, 8, 9)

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
    SwitchDef("power_manager_enabled", "Power Manager aktiv", "power_manager/config", "enabled", "mdi:solar-power", True),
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

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class WARP3GenericSwitch(WARP3BaseSwitch):
    def __init__(self, coordinator: WARP3Coordinator, defn: SwitchDef) -> None:
        super().__init__(coordinator)
        self.defn = defn
        self._attr_unique_id = f"{coordinator.uid}_{defn.key}_switch"
        self._attr_name = defn.name
        self._attr_icon = defn.icon

    @property
    def is_on(self) -> bool | None:
        v = self.coordinator.get_path(self.defn.topic, self.defn.field)
        return None if v is None else bool(v)

    async def _set(self, value: Any) -> None:
        if self.defn.config_topic:
            cfg = self.coordinator.get(self.defn.topic)
            if not isinstance(cfg, dict):
                _LOGGER.warning("No config available for %s", self.defn.topic)
                return
            payload = dict(cfg)
            payload[self.defn.field] = value
        else:
            payload = {self.defn.field: value}
        await self.coordinator.async_publish(self.defn.topic, payload)

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(self.defn.on_payload)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(self.defn.off_payload)


class WARP3ThreePhaseSwitch(WARP3BaseSwitch):
    _attr_name = "3-phasig laden"
    _attr_icon = "mdi:sine-wave"

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_three_phase_switch"

    @property
    def is_on(self) -> bool | None:
        wanted = self.coordinator.get_path("power_manager/external_control", "phases_wanted")
        if wanted is not None:
            return int(wanted) == 3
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
    It is written via MQTT topic `eco/charge_plan_update`.
    """

    _attr_name = "Eco-Ladeplan aktiv"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_eco_charge_plan_switch"

    @property
    def is_on(self) -> bool | None:
        val = self.coordinator.get_path("eco/charge_plan", "enable")
        return None if val is None else bool(val)

    def _plan_payload(self, enable: bool) -> dict[str, Any]:
        plan = self.coordinator.get("eco/charge_plan")
        payload = dict(plan) if isinstance(plan, dict) else {}
        payload.setdefault("departure", 2)  # Daily
        payload.setdefault("time", 8 * 60)  # 08:00
        payload.setdefault("amount", 4)     # 4 h
        payload["enable"] = enable
        return payload

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_publish_direct("eco/charge_plan_update", self._plan_payload(True))
        # The plan only has an effect in an Eco mode. Switch to one the
        # wallbox offers, unless it is in an Eco mode already.
        current = parse_charge_mode(self.coordinator.get_path("power_manager/charge_mode", "mode"))
        if current in ECO_MODES:
            return
        supported = self.coordinator.get("charge_manager/supported_charge_modes")
        offered = [m for m in ECO_MODES if isinstance(supported, list) and m in supported]
        if offered:
            await self.coordinator.async_publish("power_manager/charge_mode", {"mode": offered[0]})
        else:
            _LOGGER.warning("Eco charge plan enabled, but the wallbox offers no Eco charge mode")

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_publish_direct("eco/charge_plan_update", self._plan_payload(False))

class WARP3TimeLimitSwitch(WARP3BaseSwitch):
    """Enable/disable the WARP session time limit."""

    _attr_name = "Ladezeitlimit aktiv"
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
        duration = self.coordinator.local_settings.get("last_duration_code")
        if not duration:
            duration = self.coordinator.get_path("charge_limits/default_limits", "duration", default=8) or 8
        await self.coordinator.async_publish_direct("charge_limits/override_duration", {"duration": int(duration)})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_publish_direct("charge_limits/override_duration", {"duration": 0})
