"""Behaviour inside a Home Assistant test instance. The payloads are the ones
a WARP3 Charger Smart (firmware 2.9) publishes."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.helpers import entity_registry as er

from custom_components.warp3_charger import WARP3Coordinator
from custom_components.warp3_charger.const import DOMAIN, offered_charge_modes, parse_charge_mode

from .conftest import BASE, UID

STATE = {"iec61851_state": 2, "charger_state": 3, "contactor_state": 27, "contactor_error": 0,
         "allowed_charging_current": 6000, "error_state": 0, "lock_state": 0, "dc_fault_current_state": 0}
LOW_LEVEL = {"led_state": 4, "cp_pwm_duty_cycle": 100, "voltages": [12007, 6282, -11969],
             "resistances": [895, 221], "gpio": [False, False, False, True, False],
             "charging_time": 0, "time_since_state_change": 433842, "uptime": 585386,
             "phases_current": 3, "phases_requested": 1}
PM_CONFIG = {"enabled": True, "phase_switching_mode": 0, "excess_charging_enable": True, "default_mode": 2,
             "meter_slot_grid_power": 1, "target_power_from_grid": 0, "guaranteed_power": 1380, "cloud_filter_mode": 2}


async def _setup(hass, entry, mqtt):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return mqtt.instances[-1]


async def _deliver(hass, client, messages: dict):
    """Messages arrive on paho's thread, not in the event loop."""
    for topic, value in messages.items():
        await hass.async_add_executor_job(client.deliver, topic, value)
    await hass.async_block_till_done()


def _entity(hass, platform, key, suffix=""):
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{UID}_{key}{suffix}")
    assert entity_id, f"no {platform} {key}"
    return entity_id


def _state(hass, platform, key, suffix=""):
    return hass.states.get(_entity(hass, platform, key, suffix))


async def test_setup_subscribes_and_reads_states(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    assert entry.state is ConfigEntryState.LOADED
    assert client.subscriptions == [f"{BASE}/#"]

    await _deliver(hass, client, {
        "evse/state": STATE,
        "evse/low_level_state": LOW_LEVEL,
        "meter/values": {"power": 7234.6, "energy_rel": 12.5, "energy_abs": 1234.5678},
        "power_manager/low_level_state": {"power_at_meter": -1520, "power_available": 2300, "is_3phase": True},
        "power_manager/charge_mode": {"mode": 7},
        "charge_limits/active_limits": {"duration": 5, "energy_wh": 12000},
        "info/version": {"firmware": "2.9.0+69831bfb"},
    })

    assert _state(hass, "sensor", "evse_state").state == "Lädt"
    assert _state(hass, "sensor", "charger_state").state == "Lädt"
    assert float(_state(hass, "sensor", "power").state) == 7235              # meter/values is an object
    assert float(_state(hass, "sensor", "energy_total").state) == 1234.568
    assert float(_state(hass, "sensor", "power_at_meter").state) == -1520    # low_level_state
    assert float(_state(hass, "sensor", "power_available").state) == 2300
    assert _state(hass, "sensor", "phases_active").state == "3"
    assert _state(hass, "sensor", "phases_wanted").state == "1"
    assert _state(hass, "binary_sensor", "three_phase_active").state == "on"
    assert _state(hass, "binary_sensor", "three_phase_wanted").state == "off"
    assert _state(hass, "sensor", "charge_mode").state == "Eco+PV"
    assert float(_state(hass, "sensor", "override_energy").state) == 12.0    # active limits
    assert _state(hass, "binary_sensor", "charging").state == "on"
    assert float(_state(hass, "sensor", "allowed_current").state) == 6.0


async def test_wallbox_without_meter_has_no_power(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    await _deliver(hass, client, {"meter/values": {"power": None, "energy_rel": None, "energy_abs": None}})
    assert _state(hass, "sensor", "power").state == "unknown"


async def test_charge_modes_follow_the_wallbox(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    select = _entity(hass, "select", "charge_mode", "_select")

    await _deliver(hass, client, {"power_manager/charge_mode": {"mode": 0}})
    assert hass.states.get(select).attributes["options"] == ["Aus", "Schnell"]    # nothing reported yet

    await _deliver(hass, client, {"charge_manager/supported_charge_modes": [0, 1, 2, 7]})
    assert hass.states.get(select).attributes["options"] == ["Aus", "PV", "Eco+PV", "Schnell"]

    await _deliver(hass, client, {"charge_manager/supported_charge_modes": [0, 1, 2, 3],
                                  "power_manager/charge_mode": {"mode": 3}})
    state = hass.states.get(select)
    assert state.attributes["options"] == ["Aus", "PV", "Min+PV", "Schnell"]
    assert state.state == "Min+PV"                                             # not "Eco+PV"

    await hass.services.async_call("select", "select_option", {"entity_id": select, "option": "PV"}, blocking=True)
    assert client.published[-1] == (f"{BASE}/power_manager/charge_mode_update", {"mode": 2}, False)


def test_charge_mode_helpers():
    assert parse_charge_mode("7") == 7 and parse_charge_mode("Eco+PV") == 7 and parse_charge_mode(3.0) == 3
    assert parse_charge_mode(True) is None and parse_charge_mode(42) is None
    assert offered_charge_modes(None) == [1, 0]
    assert offered_charge_modes([0, 1], current=4) == [1, 4, 0]


async def test_writes_use_the_right_topics(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    await _deliver(hass, client, {
        "power_manager/config": PM_CONFIG,
        "charge_limits/default_limits": {"duration": 8, "energy_wh": 0},
        "charge_limits/active_limits": {"duration": 0, "energy_wh": 0},
        "evse/slots": [{"max_current": 16000, "active": True}],
    })

    async def call(domain, service, key, suffix, **data):
        await hass.services.async_call(domain, service, {"entity_id": _entity(hass, domain, key, suffix), **data}, blocking=True)
        return client.published[-1]

    # 3 A is not a valid charging current: at least 6 A
    assert await call("number", "set_value", "external_current", "_number", value=3) == (
        f"{BASE}/evse/external_current_update", {"current": 6000}, False)
    assert await call("number", "set_value", "external_current", "_number", value=0) == (
        f"{BASE}/evse/external_current_update", {"current": 0}, False)
    # command topics are written without "_update"
    assert await call("number", "set_value", "override_energy_limit", "_number", value=10) == (
        f"{BASE}/charge_limits/override_energy", {"energy_wh": 10000}, False)
    assert await call("select", "select_option", "override_duration", "_select", option="2 h") == (
        f"{BASE}/charge_limits/override_duration", {"duration": 5}, False)
    # config objects are written back as a whole
    assert await call("select", "select_option", "default_duration", "_select", option="1 h") == (
        f"{BASE}/charge_limits/default_limits_update", {"duration": 4, "energy_wh": 0}, False)
    assert await call("number", "set_value", "default_energy_limit", "_number", value=20) == (
        f"{BASE}/charge_limits/default_limits_update", {"duration": 8, "energy_wh": 20000}, False)
    assert await call("switch", "turn_off", "excess_charging_enabled", "_switch") == (
        f"{BASE}/power_manager/config_update", {**PM_CONFIG, "excess_charging_enable": False}, False)
    assert await call("switch", "turn_off", "auto_start_charging", "_switch") == (
        f"{BASE}/evse/auto_start_charging_update", {"auto_start_charging": False}, False)
    # buttons
    assert await call("button", "press", "start_charging", "_button") == (f"{BASE}/evse/start_charging", None, False)
    # lifting the external limit sets what the installation allows, not a fixed 32 A
    assert await call("button", "press", "reset_current_limits", "_button") == (
        f"{BASE}/evse/external_current_update", {"current": 16000}, False)


async def test_eco_plan_switch_changes_only_enable(hass, entry, mqtt):
    """The switch writes the reported plan with `enable` changed – and nothing else (no charge mode)."""
    client = await _setup(hass, entry, mqtt)
    switch = _entity(hass, "switch", "eco_charge_plan", "_switch")
    plan = {"enable": False, "departure": 1, "time": 390, "amount": 3}

    await _deliver(hass, client, {"eco/charge_plan": plan, "power_manager/charge_mode": {"mode": 0},
                                  "charge_manager/supported_charge_modes": [0, 1, 6, 8]})
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert client.published == [(f"{BASE}/eco/charge_plan_update", {**plan, "enable": True}, False)]


async def test_entities_are_unavailable_without_broker(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    await _deliver(hass, client, {"evse/state": STATE})
    assert _state(hass, "sensor", "evse_state").state == "Lädt"

    await hass.async_add_executor_job(client.drop_connection)
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "evse_state").state == "unavailable"

    await hass.async_add_executor_job(client.on_connect, client, None, {}, 0, None)
    await hass.async_block_till_done()
    assert _state(hass, "sensor", "evse_state").state == "Lädt"
    assert client.subscriptions == [f"{BASE}/#", f"{BASE}/#"]                   # subscribed again


async def test_failed_connection_leaves_no_client_behind(hass, entry, mqtt):
    mqtt.connect_ok = False
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not mqtt.instances[-1].loop_running


async def test_diagnostics_and_unload(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    registry = er.async_get(hass)
    uptime = registry.async_get(_entity(hass, "sensor", "uptime"))
    assert uptime.disabled_by is not None                                      # changes every second
    assert registry.async_get(_entity(hass, "sensor", "cp_pwm")).entity_category == "diagnostic"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert client.disconnected and not client.loop_running


async def test_warp3_contactor_and_gpio(hass, entry, mqtt):
    """WARP3 hardware: the contactor state is a bit mask, the GPIO list has 24 entries."""
    client = await _setup(hass, entry, mqtt)
    gpio = [False] * 24
    gpio[11] = gpio[10] = True                                   # both contactors
    await _deliver(hass, client, {
        "evse/hardware_configuration": {"evse_version": 30},
        "evse/state": STATE,                                     # contactor_state 27 = 0b11011
        "evse/low_level_state": {**LOW_LEVEL, "gpio": gpio},
    })
    assert _state(hass, "sensor", "contactor_state").state == "Geschlossen (3-phasig)"
    assert _state(hass, "binary_sensor", "contactor_0").state == "on"
    assert _state(hass, "binary_sensor", "dc_fault").state == "off"

    await _deliver(hass, client, {"evse/state": {**STATE, "contactor_state": 0b01001}})
    assert _state(hass, "sensor", "contactor_state").state == "Geschlossen (1-phasig)"
    await _deliver(hass, client, {"evse/state": {**STATE, "contactor_state": 0}})
    assert _state(hass, "sensor", "contactor_state").state == "Offen"
    await _deliver(hass, client, {"evse/state": {**STATE, "contactor_state": 0b00100}})
    assert _state(hass, "sensor", "contactor_state").state == "Fehler"

    # older hardware: plain states, other pin assignment
    await _deliver(hass, client, {
        "evse/hardware_configuration": {"evse_version": 20},
        "evse/state": {**STATE, "contactor_state": 3},
        "evse/low_level_state": {**LOW_LEVEL, "gpio": [True] * 20},
    })
    assert _state(hass, "sensor", "contactor_state").state == "Spannung vor/nach Schütz"
    assert _state(hass, "binary_sensor", "contactor_0").state == "unknown"


async def test_obsolete_power_manager_switch_is_gone(hass, entry, mqtt):
    await _setup(hass, entry, mqtt)
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("switch", DOMAIN, f"{UID}_power_manager_enabled_switch") is None
    assert registry.async_get_entity_id("binary_sensor", DOMAIN, f"{UID}_power_manager_enabled")


async def test_wallbox_with_meter_uses_the_meters_api(hass, entry, mqtt):
    """WARP3 Pro: totals and per-phase values from meters/<slot>/values."""
    client = await _setup(hass, entry, mqtt)
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{UID}_power_l1") is None   # no meter yet

    await _deliver(hass, client, {
        "evse/meter_config": {"slot": 0},
        "meters/0/value_ids": [1, 2, 3, 13, 17, 21, 39, 48, 57, 74, 209, 211],
        "meters/0/values": [230.1, 231.2, 229.8, 15.91, 15.87, 16.02, 3661.2, 3669.4, 3681.9, 11012.5, 4321.9876, 0.0],
        "meter/values": {"power": 1.0, "energy_rel": 1.0, "energy_abs": 1.0},        # legacy topic loses
    })
    assert float(_state(hass, "sensor", "power").state) == 11012
    assert float(_state(hass, "sensor", "energy_total").state) == 4321.988
    assert float(_state(hass, "sensor", "power_l2").state) == 3669
    assert float(_state(hass, "sensor", "current_l3").state) == 16.02
    assert float(_state(hass, "sensor", "voltage_l1").state) == 230.1

    # a meter in another slot (e.g. the grid meter) is not the wallbox's own
    await _deliver(hass, client, {"meters/1/value_ids": [74], "meters/1/values": [-5000.0],
                                  "meters/0/values": [230.0, 230.0, 230.0, 0, 0, 0, 0, 0, 0, 0.0, 4321.99, 0.0]})
    assert float(_state(hass, "sensor", "power").state) == 0


async def test_current_range_follows_the_installation(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    number = _entity(hass, "number", "external_current", "_number")
    await _deliver(hass, client, {"evse/external_current": {"current": 32000}})
    assert hass.states.get(number).attributes["max"] == 32                      # nothing known yet

    # 11 kW wallbox: slot 0 (supply cable) allows 16 A
    await _deliver(hass, client, {"evse/slots": [{"max_current": 16000, "active": True},
                                                 {"max_current": 32000, "active": True}],
                                  "evse/external_current": {"current": 16000}})
    assert hass.states.get(number).attributes["max"] == 16


async def test_dashboards_only_use_existing_entities(hass, entry, mqtt):
    """The example dashboards assume the default name "WARP3 Charger"."""
    import pathlib
    import re

    hass.config.language = "de"             # the dashboards use the German entity ids
    await _setup(hass, entry, mqtt)
    known = {e.entity_id for e in er.async_get(hass).entities.values()}
    pattern = re.compile(r"\b(?:sensor|binary_sensor|switch|select|number|button|time)\.warp3_charger_[a-z0-9_]+")
    for path in sorted((pathlib.Path(__file__).parent.parent / "dashboards").glob("*.yaml")):
        used = set(pattern.findall(path.read_text(encoding="utf-8")))
        assert used, path.name
        assert not sorted(used - known), f"{path.name}: {sorted(used - known)}"


async def test_commands_fail_visibly(hass, entry, mqtt):
    """A command that cannot be sent is reported, not silently dropped."""
    import pytest
    from homeassistant.exceptions import HomeAssistantError

    client = await _setup(hass, entry, mqtt)
    switch = _entity(hass, "switch", "excess_charging_enabled", "_switch")

    # the power manager configuration has not arrived yet
    with pytest.raises(HomeAssistantError, match="power_manager/config"):
        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)

    # broker gone: the button is unavailable, but a script may still press it
    await hass.async_add_executor_job(client.drop_connection)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_publish_action("evse/start_charging", None)
    assert err.value.translation_key == "not_connected"
    assert client.published == []


async def test_entities_only_write_changed_states(hass, entry, mqtt):
    """The wallbox sends low_level_state every second; only what changed is written."""
    from unittest.mock import patch
    from homeassistant.helpers.entity import Entity

    client = await _setup(hass, entry, mqtt)
    await _deliver(hass, client, {"evse/state": STATE, "evse/low_level_state": LOW_LEVEL})
    evse_state = _entity(hass, "sensor", "evse_state")
    cp_pwm = _entity(hass, "sensor", "cp_pwm")

    writes: list[str] = []
    original = Entity.async_write_ha_state

    def _count(self):
        writes.append(self.entity_id)
        return original(self)

    with patch.object(Entity, "async_write_ha_state", _count):
        for second in range(1, 4):           # only the uptime changes
            await _deliver(hass, client, {"evse/low_level_state": {**LOW_LEVEL, "uptime": 585386 + second * 1000}})
        assert evse_state not in writes and cp_pwm not in writes

        await _deliver(hass, client, {"evse/low_level_state": {**LOW_LEVEL, "cp_pwm_duty_cycle": 250}})
        assert cp_pwm in writes and evse_state not in writes
    assert float(hass.states.get(cp_pwm).state) == 25.0


async def test_charging_includes_state_d(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    await _deliver(hass, client, {"evse/state": {**STATE, "iec61851_state": 3}})
    assert _state(hass, "binary_sensor", "charging").state == "on"


def _device(hass, entry):
    from homeassistant.helpers import device_registry as dr

    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert (DOMAIN, UID) in device.identifiers
    return device


async def test_device_gets_model_and_firmware_later(hass, entry, mqtt, caplog):
    client = await _setup(hass, entry, mqtt)
    assert _device(hass, entry).sw_version is None

    await _deliver(hass, client, {"info/name": {"display_type": "WARP3 Charger Pro"},
                                  "info/version": {"firmware": "2.9.0+69831bfb"}})
    device = _device(hass, entry)
    assert device.model == "WARP3 Charger Pro" and device.sw_version == "2.9.0+69831bfb"
    # no deprecated device registry or DeviceInfo access on the way
    assert "Detected that custom integration 'warp3_charger'" not in caplog.text


async def test_stopping_home_assistant_stops_the_client(hass, entry, mqtt):
    """Home Assistant does not unload entries on stop; the client must stop anyway.

    Otherwise paho keeps handing messages to a closed event loop.
    """
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP

    client = await _setup(hass, entry, mqtt)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert client.disconnected and not client.loop_running


async def test_after_stop_messages_are_dropped_and_unload_stays_quiet(hass, entry, mqtt, caplog):
    """After the stop nothing reaches the (closing) loop; a later unload logs no error."""
    client = await _setup(hass, entry, mqtt)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()

    # called directly: an executor job would itself need call_soon_threadsafe
    with patch.object(hass.loop, "call_soon_threadsafe") as handed_over:
        client.deliver("evse/state", STATE)
    handed_over.assert_not_called()
    assert "evse/state" not in coordinator.data

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert "Unable to remove unknown job listener" not in caplog.text


async def test_unload_removes_the_stop_listener(hass, entry, mqtt):
    """Unloading without a stop removes the listener, so a later stop does nothing."""
    client = await _setup(hass, entry, mqtt)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    client.disconnected = False
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert not client.disconnected


async def test_stop_during_platform_setup_disconnects_mqtt(hass, entry, mqtt):
    """The stop listener exists as soon as the client is up, not only after the platforms."""
    async def _stop_while_forwarding(*_args):
        hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
        await hass.async_block_till_done()

    with patch.object(hass.config_entries, "async_forward_entry_setups", side_effect=_stop_while_forwarding):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    client = mqtt.instances[-1]
    assert client.disconnected and not client.loop_running


async def test_failed_platform_setup_leaves_no_client_behind(hass, entry, mqtt):
    """If forwarding to the platforms fails, the connected client is shut down."""
    with patch.object(hass.config_entries, "async_forward_entry_setups", side_effect=RuntimeError("boom")):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    client = mqtt.instances[-1]
    assert client.disconnected and not client.loop_running
    assert entry.entry_id not in hass.data[DOMAIN]

    # and the stop listener went with it
    client.disconnected = False
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert not client.disconnected


def test_mqtt_thread_tolerates_a_closed_loop(entry):
    """A message arriving after the loop has closed is dropped, not an error."""
    loop = asyncio.new_event_loop()
    loop.close()
    coordinator = WARP3Coordinator(SimpleNamespace(loop=loop), entry)
    coordinator._notify()                       # must not raise


def test_mqtt_thread_tolerates_a_loop_closing_during_the_call(entry):
    """The loop can close between the is_closed() check and the hand-over."""
    def _closed(*_args):
        raise RuntimeError("Event loop is closed")

    loop = SimpleNamespace(is_closed=lambda: False, call_soon_threadsafe=_closed)
    coordinator = WARP3Coordinator(SimpleNamespace(loop=loop), entry)
    coordinator._notify()                       # must not raise


async def test_reconfigure_changes_the_broker(hass, entry, mqtt):
    from unittest.mock import patch

    hass.config_entries.async_update_entry(entry, data={**entry.data, "broker_username": "ha", "broker_password": "secret"})
    await _setup(hass, entry, mqtt)

    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    with patch("custom_components.warp3_charger.config_flow._validate_broker", return_value=(True, "")) as check:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "broker_host": "new-broker.test", "broker_port": 1884, "broker_username": "ha"})
    await hass.async_block_till_done()

    assert result["type"] == "abort" and result["reason"] == "reconfigure_successful"
    check.assert_called_once_with("new-broker.test", 1884, "ha", "secret")       # password kept
    assert entry.data["broker_host"] == "new-broker.test" and entry.data["broker_password"] == "secret"
    assert entry.data["uid"] == UID
