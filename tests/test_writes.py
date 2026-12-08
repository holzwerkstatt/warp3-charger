"""What the integration writes to the wallbox.

Rule (HACS review, hacs/default#15343): only what the user changed is written, on a copy of
what the wallbox reported. Until the wallbox has reported a settings object, writing it is
refused with an error – never filled in with defaults.
"""
from __future__ import annotations

from datetime import time

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.warp3_charger.const import DOMAIN

from .conftest import BASE
from .test_integration import _deliver, _entity, _setup

PLAN = {"enable": False, "departure": 1, "time": 390, "amount": 3}
DEFAULT_LIMITS = {"duration": 5, "energy_wh": 12000}


def _calls(hass, entity_id):
    """Every write a user can trigger on this entity, with the value the user sets."""
    domain = entity_id.split(".")[0]
    state = hass.states.get(entity_id)
    if domain == "number":
        low = float(state.attributes.get("min", 0))
        return [("set_value", {"value": max(low, 1.0)})]
    if domain == "select":
        options = state.attributes.get("options") or []
        return [("select_option", {"option": o}) for o in options[:1]]
    if domain == "switch":
        return [("turn_on", {}), ("turn_off", {})]
    if domain == "time":
        return [("set_value", {"time": time(7, 30)})]
    if domain == "button":
        return [("press", {})]
    return []


async def test_nothing_is_filled_in_before_the_wallbox_reported(hass, entry, mqtt):
    """No reported state at all: each write either fails or carries only the user's one value."""
    client = await _setup(hass, entry, mqtt)
    entities = [e.entity_id for e in er.async_get(hass).entities.values()
                if e.platform == DOMAIN and e.domain in ("number", "select", "switch", "time", "button")]
    assert len(entities) > 20

    for entity_id in entities:
        for service, data in _calls(hass, entity_id):
            client.published.clear()
            try:
                await hass.services.async_call(entity_id.split(".")[0], service,
                                               {"entity_id": entity_id, **data}, blocking=True)
            except HomeAssistantError:
                assert client.published == [], f"{entity_id} {service}: wrote and failed"
                continue
            for topic, payload, _retain in client.published:
                assert payload is None or (isinstance(payload, dict) and len(payload) == 1), (
                    f"{entity_id} {service}: filled in {payload} on {topic}")


@pytest.mark.parametrize(("platform", "key", "suffix", "service", "data", "field", "value"), [
    ("number", "eco_charge_plan_amount_hours", "", "set_value", {"value": 5}, "amount", 5),
    ("select", "eco_departure", "_select", "select_option", {"option": "Täglich"}, "departure", 2),
    ("time", "eco_charge_plan_departure_time", "", "set_value", {"time": time(7, 30)}, "time", 450),
    ("switch", "eco_charge_plan", "_switch", "turn_on", {}, "enable", True),
])
async def test_eco_plan_writes_change_one_field(hass, entry, mqtt, platform, key, suffix, service, data, field, value):
    client = await _setup(hass, entry, mqtt)
    entity_id = _entity(hass, platform, key, suffix)

    with pytest.raises(HomeAssistantError, match="eco/charge_plan"):
        await hass.services.async_call(platform, service, {"entity_id": entity_id, **data}, blocking=True)
    assert client.published == []

    await _deliver(hass, client, {"eco/charge_plan": PLAN})
    await hass.services.async_call(platform, service, {"entity_id": entity_id, **data}, blocking=True)
    assert client.published == [(f"{BASE}/eco/charge_plan_update", {**PLAN, field: value}, False)]


async def test_default_duration_keeps_the_energy_limit(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    number = _entity(hass, "number", "default_duration_hours_number")

    with pytest.raises(HomeAssistantError, match="charge_limits/default_limits"):
        await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 1}, blocking=True)
    assert client.published == []

    await _deliver(hass, client, {"charge_limits/default_limits": DEFAULT_LIMITS})
    await hass.services.async_call("number", "set_value", {"entity_id": number, "value": 1}, blocking=True)
    assert client.published == [(f"{BASE}/charge_limits/default_limits_update", {**DEFAULT_LIMITS, "duration": 4}, False)]


async def test_time_limit_switch_uses_a_known_duration(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    switch = _entity(hass, "switch", "time_limit", "_switch")

    # nothing known: no guessed duration
    with pytest.raises(HomeAssistantError, match="charge_limits/default_limits"):
        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    # standard duration "unlimited": nothing to switch on
    await _deliver(hass, client, {"charge_limits/default_limits": {"duration": 0, "energy_wh": 0}})
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert err.value.translation_key == "duration_not_set"
    assert client.published == []

    # the wallbox's standard duration
    await _deliver(hass, client, {"charge_limits/default_limits": DEFAULT_LIMITS})
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert client.published[-1] == (f"{BASE}/charge_limits/override_duration", {"duration": 5}, False)

    # the last duration chosen in Home Assistant wins
    select = _entity(hass, "select", "override_duration", "_select")
    await hass.services.async_call("select", "select_option", {"entity_id": select, "option": "30 min"}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert client.published[-1] == (f"{BASE}/charge_limits/override_duration", {"duration": 2}, False)


async def test_lifting_the_external_limit_needs_the_installation_limit(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    button = _entity(hass, "button", "reset_current_limits", "_button")
    with pytest.raises(HomeAssistantError, match="evse/slots"):
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert client.published == []


async def test_departure_time_shows_only_what_the_wallbox_reported(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    entity_id = _entity(hass, "time", "eco_charge_plan_departure_time")
    assert hass.states.get(entity_id).state == "unknown"
    await _deliver(hass, client, {"eco/charge_plan": PLAN})
    assert hass.states.get(entity_id).state == "06:30:00"


async def test_failed_publish_is_reported(hass, entry, mqtt):
    await _setup(hass, entry, mqtt)
    mqtt.publish_rc = 4                     # paho: MQTT_ERR_NO_CONN
    button = _entity(hass, "button", "start_charging", "_button")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert err.value.translation_key == "publish_failed"


async def test_unknown_option_is_an_error(hass, entry, mqtt):
    from homeassistant.exceptions import ServiceValidationError
    client = await _setup(hass, entry, mqtt)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    select = next(e for e in hass.data["entity_components"]["select"].entities
                  if e.unique_id.endswith("override_duration_select"))
    with pytest.raises(ServiceValidationError):
        await select.async_select_option("99 h")
    assert client.published == [] and coordinator.connected


async def test_energy_total_keeps_its_source(hass, entry, mqtt):
    """A meter that measures import (209) never falls back to import+export (213)."""
    client = await _setup(hass, entry, mqtt)
    await _deliver(hass, client, {"evse/meter_config": {"slot": 0},
                                  "meters/0/value_ids": [74, 209, 213],
                                  "meters/0/values": [1000.0, 50.0, 60.0]})
    entity_id = _entity(hass, "sensor", "energy_total")
    assert float(hass.states.get(entity_id).state) == 50.0
    await _deliver(hass, client, {"meters/0/values": [1000.0, float("nan"), 61.0]})
    assert hass.states.get(entity_id).state == "unknown"


async def test_client_id_differs_per_start(hass, entry, mqtt):
    import re
    first = (await _setup(hass, entry, mqtt)).client_id
    assert re.fullmatch(r"ha-warp3-X1y-[0-9a-f]{8}", first)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert mqtt.instances[-1].client_id != first
