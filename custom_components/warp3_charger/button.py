"""Button platform for WARP3 Charger."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ButtonDef:
    key: str
    name: str
    icon: str
    topic: str
    payload: Any = None
    action: bool = True
    direct: bool = False


BUTTONS = [
    ButtonDef("start_charging", "Laden starten", "mdi:play", "evse/start_charging", None, True),
    ButtonDef("stop_charging", "Laden stoppen", "mdi:stop", "evse/stop_charging", None, True),
    ButtonDef("reset_current_limits", "Externe Begrenzung aufheben", "mdi:current-ac", "evse/external_current", {"current": 32000}, False),
    ButtonDef("disable_charge_plan", "Ladeplan deaktivieren", "mdi:calendar-remove", "charge_limits/override_duration", {"duration": 0}, False, True),
    ButtonDef("disable_energy_limit", "Energielimit deaktivieren", "mdi:battery-remove", "charge_limits/override_energy", {"energy_wh": 0}, False, True),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: WARP3Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([WARP3Button(coordinator, d) for d in BUTTONS])


class WARP3Button(WARP3Availability, ButtonEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, coordinator: WARP3Coordinator, defn: ButtonDef) -> None:
        self.coordinator = coordinator
        self.defn = defn
        self._attr_unique_id = f"{coordinator.uid}_{defn.key}_button"
        self._attr_name = defn.name
        self._attr_icon = defn.icon
        self._attr_device_info = coordinator.device_info()

    async def async_press(self) -> None:
        if self.defn.action:
            await self.coordinator.async_publish_action(self.defn.topic, self.defn.payload)
        elif self.defn.direct:
            await self.coordinator.async_publish_direct(self.defn.topic, self.defn.payload)
        else:
            await self.coordinator.async_publish(self.defn.topic, self.defn.payload)
