"""Select platform for WARP3 Charger."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WARP3Coordinator
from .entity import WARP3Availability, reported_object
from .const import (
    DOMAIN,
    DURATION_CODE_LABELS,
    WARP_CHARGE_MODES,
    offered_charge_modes,
    parse_charge_mode,
)

_LOGGER = logging.getLogger(__name__)

DURATION_OPTIONS = [DURATION_CODE_LABELS[i] for i in sorted(DURATION_CODE_LABELS)]
LABEL_TO_DURATION = {v: k for k, v in DURATION_CODE_LABELS.items()}
DEPARTURE_LABELS = {0: "Heute", 1: "Morgen", 2: "Täglich"}
DEPARTURE_TO_VALUE = {v: k for k, v in DEPARTURE_LABELS.items()}


@dataclass(frozen=True)
class SelectDef:
    key: str
    name: str
    icon: str
    topic: str            # state topic the current value is read from
    field: str
    kind: str             # mode | duration | departure
    config_topic: bool = False      # write the whole config object back
    command_topic: str | None = None  # written as it is, without "_update"


SELECTS = [
    SelectDef("charge_mode", "Lademodus", "mdi:car-electric", "power_manager/charge_mode", "mode", "mode"),
    SelectDef("default_mode", "Standard-Lademodus", "mdi:car-electric", "power_manager/config", "default_mode", "mode", config_topic=True),
    SelectDef("default_duration", "Standard-Ladedauer", "mdi:timer-cog", "charge_limits/default_limits", "duration", "duration", config_topic=True),
    SelectDef("override_duration", "Aktuelle Ladedauer", "mdi:timer-edit", "charge_limits/active_limits", "duration", "duration", command_topic="charge_limits/override_duration"),
    SelectDef("eco_departure", "Eco-Ladeplan Abfahrt", "mdi:calendar-clock", "eco/charge_plan", "departure", "departure"),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: WARP3Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([WARP3Select(coordinator, d) for d in SELECTS])


class WARP3Select(WARP3Availability, SelectEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, coordinator: WARP3Coordinator, defn: SelectDef) -> None:
        self.coordinator = coordinator
        self.defn = defn
        self._attr_unique_id = f"{coordinator.uid}_{defn.key}_select"
        # name from translations/<language>.json (entity.<platform>.<key>), German in de.json
        self._attr_translation_key = defn.key
        self._attr_icon = defn.icon
        self._attr_device_info = coordinator.device_info()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.coordinator.signal_update(), self._handle_update))


    def _raw(self):
        return self.coordinator.get_path(self.defn.topic, self.defn.field)

    @property
    def options(self) -> list[str]:
        if self.defn.kind == "mode":
            # only what this wallbox offers (depends on PV excess / Eco)
            modes = offered_charge_modes(
                self.coordinator.get("charge_manager/supported_charge_modes"),
                parse_charge_mode(self._raw()),
            )
            return [WARP_CHARGE_MODES[m] for m in modes]
        if self.defn.kind == "duration":
            return DURATION_OPTIONS
        return list(DEPARTURE_LABELS.values())

    @property
    def current_option(self) -> str | None:
        val = self._raw()
        if self.defn.kind == "mode":
            mode = parse_charge_mode(val)
            return None if mode is None else WARP_CHARGE_MODES[mode]
        try:
            code = int(val)
        except (TypeError, ValueError):
            return None
        labels = DURATION_CODE_LABELS if self.defn.kind == "duration" else DEPARTURE_LABELS
        return labels.get(code)

    async def async_select_option(self, option: str) -> None:
        if self.defn.kind == "mode":
            raw = parse_charge_mode(option)
        elif self.defn.kind == "duration":
            raw = LABEL_TO_DURATION.get(option)
        else:
            raw = DEPARTURE_TO_VALUE.get(option)
        if raw is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_option",
                translation_placeholders={"option": option},
            )

        if self.defn.kind == "departure":
            payload = reported_object(self.coordinator, "eco/charge_plan")
            payload["departure"] = raw
            await self.coordinator.async_publish_direct("eco/charge_plan_update", payload)
            return

        if self.defn.command_topic:
            await self.coordinator.async_publish_direct(self.defn.command_topic, {self.defn.field: raw})
            if self.defn.kind == "duration" and raw:
                self.coordinator.local_settings["last_duration_code"] = raw
            return

        if self.defn.config_topic:
            payload = reported_object(self.coordinator, self.defn.topic)
            payload[self.defn.field] = raw
        else:
            payload = {self.defn.field: raw}
        await self.coordinator.async_publish(self.defn.topic, payload)
