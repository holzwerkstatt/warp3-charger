"""Shared behaviour of all WARP3 entities."""
from __future__ import annotations

from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

_UNSET = object()


def config_missing(topic: str) -> HomeAssistantError:
    """Error shown when a setting cannot be written yet.

    Settings such as the power manager configuration are written back as a
    whole object; until the wallbox has sent it once, there is nothing to
    change.
    """
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="config_missing",
        translation_placeholders={"topic": topic},
    )


def reported_object(coordinator, topic: str) -> dict[str, Any]:
    """Copy of a settings object the wallbox has sent; raises config_missing otherwise.

    Writes only change the field the user touched on this copy, never fill in
    defaults: until the wallbox has reported the object, nothing is written.
    """
    value = coordinator.get(topic)
    if not isinstance(value, dict):
        raise config_missing(topic)
    return dict(value)


class WARP3Availability:
    """Entities are unavailable while the MQTT broker cannot be reached.

    The wallbox sends some topics every second. Every message notifies all
    entities; each one only writes its state when something it shows has
    changed, which keeps the load low.
    """

    _warp3_last: Any = _UNSET

    @property
    def available(self) -> bool:
        return self.coordinator.connected

    def _warp3_snapshot(self) -> Any:
        return (
            self.available,
            self.state,
            repr(self.capability_attributes),
            repr(self.extra_state_attributes),
            self.icon,
        )

    @callback
    def _handle_update(self) -> None:
        try:
            snapshot = self._warp3_snapshot()
        except Exception:  # noqa: BLE001 - let Home Assistant report it
            snapshot = _UNSET
        if snapshot is not _UNSET and snapshot == self._warp3_last:
            return
        self._warp3_last = snapshot
        self.async_write_ha_state()
