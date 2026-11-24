"""Shared behaviour of all WARP3 entities."""
from __future__ import annotations


class WARP3Availability:
    """Entities are unavailable while the MQTT broker cannot be reached."""

    @property
    def available(self) -> bool:
        return self.coordinator.connected
