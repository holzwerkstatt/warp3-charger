"""Time platform for WARP3 Charger."""
from __future__ import annotations

from datetime import time
import logging

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability, reported_object
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


def _minutes_to_time(value) -> time | None:
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return None
    minutes %= 24 * 60
    return time(hour=minutes // 60, minute=minutes % 60)


def _time_to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: WARP3Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([WARP3DepartureTime(coordinator)])


class WARP3DepartureTime(WARP3Availability, TimeEntity):
    """Native WARP Eco charge-plan departure time.

    WARP stores the departure time as minutes since midnight in `eco/charge_plan.time`.
    Updates are written to `eco/charge_plan_update` with a copy of the reported plan
    in which only `time` is changed. The state is always what the wallbox reported.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "eco_charge_plan_departure_time"
    _attr_icon = "mdi:clock-end"

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.uid}_eco_charge_plan_departure_time"
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))

    @property
    def native_value(self) -> time | None:
        return _minutes_to_time(self.coordinator.get_path("eco/charge_plan", "time"))

    async def async_set_value(self, value: time) -> None:
        payload = reported_object(self.coordinator, "eco/charge_plan")
        payload["time"] = _time_to_minutes(value)
        await self.coordinator.async_publish_direct("eco/charge_plan_update", payload)
