"""Time platform for WARP3 Charger."""
from __future__ import annotations

from datetime import time
import logging

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import WARP3Coordinator
from .entity import WARP3Availability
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


class WARP3DepartureTime(WARP3Availability, TimeEntity, RestoreEntity):
    """Native WARP Eco charge-plan departure time.

    WARP stores the departure time as minutes since midnight in `eco/charge_plan.time`.
    Updates are written to `eco/charge_plan_update` with the full charge-plan object.
    """

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_name = "Eco-Ladeplan Abfahrtszeit"
    _attr_icon = "mdi:clock-end"

    def __init__(self, coordinator: WARP3Coordinator) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.uid}_eco_charge_plan_departure_time"
        self._attr_native_value: time | None = None
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))
        if self._attr_native_value is None:
            last = await self.async_get_last_state()
            if last and last.state not in ("unknown", "unavailable"):
                try:
                    h, m, *_ = [int(x) for x in last.state.split(":")]
                    self._attr_native_value = time(hour=h, minute=m)
                except Exception:
                    pass

    @callback
    def _handle_update(self) -> None:
        t = _minutes_to_time(self.coordinator.get_path("eco/charge_plan", "time"))
        if t is not None:
            self._attr_native_value = t
        WARP3Availability._handle_update(self)

    @property
    def native_value(self) -> time | None:
        t = _minutes_to_time(self.coordinator.get_path("eco/charge_plan", "time"))
        return t if t is not None else self._attr_native_value

    async def async_set_value(self, value: time) -> None:
        self._attr_native_value = value
        minutes = _time_to_minutes(value)
        plan = self.coordinator.get("eco/charge_plan")
        payload = dict(plan) if isinstance(plan, dict) else {"enable": True, "departure": 2, "time": 8 * 60, "amount": 4}
        payload["time"] = minutes
        await self.coordinator.async_publish_direct("eco/charge_plan_update", payload)
        self.async_write_ha_state()
