"""Number platform for WARP3 Charger."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfElectricCurrent, UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# WARP exposes Eco/Ladezeit as fixed duration codes in the API.
# Home Assistant shows the user-facing value in hours.
DURATION_CODE_TO_HOURS = {0: 0.0, 1: 0.25, 2: 0.5, 3: 0.75, 4: 1.0, 5: 2.0, 6: 3.0, 7: 4.0, 8: 6.0, 9: 8.0, 10: 12.0}

def hours_to_duration_code(hours: float) -> int:
    h = max(0.0, float(hours))
    return min(DURATION_CODE_TO_HOURS, key=lambda code: abs(DURATION_CODE_TO_HOURS[code] - h))

def duration_code_to_hours(code: Any) -> float | None:
    try:
        return DURATION_CODE_TO_HOURS.get(int(code))
    except (TypeError, ValueError):
        return None



@dataclass(frozen=True)
class NumberDef:
    key: str
    name: str
    topic: str
    field: str
    min_value: float
    max_value: float
    step: float
    unit: str | None
    icon: str
    scale_read: float = 1.0
    scale_write: float = 1.0
    config_topic: bool = False
    mode: NumberMode = NumberMode.BOX
    # state topic, if the value is written to a command topic (no "_update")
    read_topic: str | None = None
    # charging currents: 0 blocks, otherwise the standard demands at least 6 A
    min_nonzero: float | None = None


NUMBERS = [
    NumberDef("external_current", "Externes Strom-Limit", "evse/external_current", "current", 0, 32, 1, UnitOfElectricCurrent.AMPERE, "mdi:current-ac", 0.001, 1000, False, NumberMode.SLIDER, min_nonzero=6),
    NumberDef("global_current", "Globales Strom-Limit", "evse/global_current", "current", 0, 32, 1, UnitOfElectricCurrent.AMPERE, "mdi:current-ac", 0.001, 1000, False, NumberMode.SLIDER, min_nonzero=6),
    NumberDef("target_power_from_grid", "Ziel Netzbezug", "power_manager/config", "target_power_from_grid", -22000, 22000, 50, UnitOfPower.WATT, "mdi:transmission-tower-export", 1, 1, True),
    NumberDef("guaranteed_power", "Garantierte Eco-Leistung", "power_manager/config", "guaranteed_power", 0, 22000, 10, UnitOfPower.WATT, "mdi:flash-outline", 1, 1, True),
    NumberDef("default_energy_limit", "Standard-Energielimit", "charge_limits/default_limits", "energy_wh", 0, 200, 0.5, UnitOfEnergy.KILO_WATT_HOUR, "mdi:battery-cog", 0.001, 1000, True),
    NumberDef("override_energy_limit", "Aktuelles Energielimit", "charge_limits/override_energy", "energy_wh", 0, 200, 0.5, UnitOfEnergy.KILO_WATT_HOUR, "mdi:battery-edit", 0.001, 1000, read_topic="charge_limits/active_limits"),
]



async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: WARP3Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [WARP3Number(coordinator, d) for d in NUMBERS]
        + [
            WARP3DurationNumber(coordinator, False),
            WARP3DurationNumber(coordinator, True),
            WARP3EcoChargeAmountNumber(coordinator),
        ]
    )


class WARP3Number(WARP3Availability, NumberEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, coordinator: WARP3Coordinator, defn: NumberDef) -> None:
        self.coordinator = coordinator
        self.defn = defn
        self._attr_unique_id = f"{coordinator.uid}_{defn.key}_number"
        self._attr_name = defn.name
        self._attr_native_min_value = defn.min_value
        self._attr_native_max_value = defn.max_value
        self._attr_native_step = defn.step
        self._attr_native_unit_of_measurement = defn.unit
        self._attr_icon = defn.icon
        self._attr_mode = defn.mode
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def native_max_value(self) -> float:
        # charging currents end at what the installation allows (16 A on an
        # 11 kW wallbox), not at a fixed 32 A
        if self.defn is not None and self.defn.min_nonzero:
            return self.coordinator.max_current_a()
        return self._attr_native_max_value

    @property
    def native_value(self) -> float | None:
        v = self.coordinator.get_path(self.defn.read_topic or self.defn.topic, self.defn.field)
        if v is None:
            return None
        try:
            return round(float(v) * self.defn.scale_read, 3)
        except (TypeError, ValueError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        if self.defn.min_nonzero:
            value = min(value, self.coordinator.max_current_a())
            if 0 < value < self.defn.min_nonzero:
                value = self.defn.min_nonzero
        raw = int(round(value * self.defn.scale_write))
        if self.defn.read_topic:
            # command topic: written as it is, without "_update"
            await self.coordinator.async_publish_direct(self.defn.topic, {self.defn.field: raw})
            return
        if self.defn.config_topic:
            cfg = self.coordinator.get(self.defn.topic)
            if not isinstance(cfg, dict):
                _LOGGER.warning("No config available for %s", self.defn.topic)
                return
            payload = dict(cfg)
            payload[self.defn.field] = raw
        else:
            payload = {self.defn.field: raw}
        await self.coordinator.async_publish(self.defn.topic, payload)


class WARP3DurationNumber(WARP3Number):
    """Set WARP Eco/charge-plan duration in hours while writing WARP duration codes."""

    def __init__(self, coordinator: WARP3Coordinator, override: bool) -> None:
        self.coordinator = coordinator
        self.override = override
        self.defn = None
        suffix = "override" if override else "default"
        self._attr_unique_id = f"{coordinator.uid}_{suffix}_duration_hours_number"
        self._attr_name = "Aktuelle Ladedauer" if override else "Standard-Ladedauer"
        self._attr_native_min_value = 0
        self._attr_native_max_value = 12
        self._attr_native_step = 0.25
        self._attr_native_unit_of_measurement = UnitOfTime.HOURS
        self._attr_icon = "mdi:timer-edit" if override else "mdi:timer-cog"
        self._attr_mode = NumberMode.SLIDER
        self._attr_device_info = coordinator.device_info()

    @property
    def native_value(self) -> float | None:
        topic = "charge_limits/active_limits" if self.override else "charge_limits/default_limits"
        val = self.coordinator.get_path(topic, "duration")
        return duration_code_to_hours(val)

    async def async_set_native_value(self, value: float) -> None:
        code = hours_to_duration_code(value)
        self.coordinator.local_settings["last_duration_code"] = code
        if self.override:
            await self.coordinator.async_publish_direct("charge_limits/override_duration", {"duration": code})
        else:
            cfg = self.coordinator.get("charge_limits/default_limits")
            payload = dict(cfg) if isinstance(cfg, dict) else {}
            payload["duration"] = code
            payload.setdefault("energy_wh", int(self.coordinator.get_path("charge_limits/default_limits", "energy_wh", default=0) or 0))
            await self.coordinator.async_publish("charge_limits/default_limits", payload)


class WARP3EcoChargeAmountNumber(WARP3Availability, NumberEntity):
    """Eco-Ladeplan: gewünschte Ladedauer in Stunden.

    WARP firmware module `eco` stores this in `eco/charge_plan.amount`.
    The firmware comment says: amount is hours (kWh may be added later).
    The plan must be written to `eco/charge_plan_update`.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Eco-Ladeplan Ladedauer"
    _attr_icon = "mdi:timer-star"
    _attr_native_min_value = 1
    _attr_native_max_value = 48
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.uid}_eco_charge_plan_amount_hours"
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        value = self.coordinator.get_path("eco/charge_plan", "amount")
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    async def async_set_native_value(self, value: float) -> None:
        plan = self.coordinator.get("eco/charge_plan")
        payload = dict(plan) if isinstance(plan, dict) else {"enable": True, "departure": 2, "time": 8 * 60, "amount": 4}
        payload["amount"] = int(round(value))
        await self.coordinator.async_publish_direct("eco/charge_plan_update", payload)
