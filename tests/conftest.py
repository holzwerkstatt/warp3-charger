"""Fixtures: a config entry and a fake MQTT client in place of paho."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.warp3_charger.const import DOMAIN

UID = "X1y"                      # made up
BASE = f"warp3/{UID}"


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    yield


class FakeClient:
    """Stands in for paho.mqtt.client.Client."""

    instances: list["FakeClient"] = []
    connect_ok = True
    publish_rc = 0                 # paho's MQTT_ERR_SUCCESS; anything else: publish failed

    def __init__(self, *args, **kwargs):
        self.client_id = kwargs.get("client_id")
        self.published: list[tuple[str, object, bool]] = []
        self.subscriptions: list[str] = []
        self.loop_running = False
        self.disconnected = False
        self.on_connect = self.on_disconnect = self.on_message = None
        FakeClient.instances.append(self)

    def username_pw_set(self, *args): pass
    def reconnect_delay_set(self, **kwargs): pass

    def connect(self, host, port, keepalive=60):
        if not FakeClient.connect_ok:
            raise OSError("connection refused")

    def loop_start(self):
        self.loop_running = True
        if FakeClient.connect_ok:
            self.on_connect(self, None, {}, 0, None)

    def loop_stop(self):
        self.loop_running = False

    def disconnect(self):
        self.disconnected = True

    def subscribe(self, topic, qos=0):
        self.subscriptions.append(topic)
        return 0, 1

    def publish(self, topic, payload, qos=0, retain=False):
        if FakeClient.publish_rc == 0:
            self.published.append((topic, json.loads(payload), retain))
        return SimpleNamespace(rc=FakeClient.publish_rc)

    # helpers for the tests
    def deliver(self, rel_topic: str, value) -> None:
        self.on_message(self, None, SimpleNamespace(
            topic=f"{BASE}/{rel_topic}", payload=json.dumps(value).encode()))

    def drop_connection(self) -> None:
        self.on_disconnect(self, None, None, 7, None)


@pytest.fixture
def mqtt():
    FakeClient.instances = []
    FakeClient.connect_ok = True
    FakeClient.publish_rc = 0
    with patch("custom_components.warp3_charger.mqtt.Client", FakeClient):
        yield FakeClient


@pytest.fixture
def entry(hass):
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"warp3_{UID}",
        title="WARP3 Charger",
        data={
            "uid": UID,
            "name": "WARP3 Charger",
            "topic_prefix": "warp3",
            "broker_host": "broker.test",
            "broker_port": 1883,
            "broker_username": "",
            "broker_password": "",
        },
    )
    config_entry.add_to_hass(hass)
    return config_entry
