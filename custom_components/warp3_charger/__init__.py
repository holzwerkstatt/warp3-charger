"""WARP3 Charger integration with own MQTT client."""
from __future__ import annotations

import json
import logging
import secrets
import threading
from typing import Any

import paho.mqtt.client as mqtt

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import (
    CONF_BROKER_HOST,
    CONF_BROKER_PASSWORD,
    CONF_BROKER_PORT,
    CONF_BROKER_USERNAME,
    CONF_NAME,
    CONF_TOPIC_PREFIX,
    CONF_UID,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.TIME,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up WARP3 Charger."""
    hass.data.setdefault(DOMAIN, {})

    coordinator = WARP3Coordinator(hass, entry)

    try:
        await coordinator.async_setup()
    except Exception as err:
        _LOGGER.error("Setup failed: %s", err)
        raise ConfigEntryNotReady from err

    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Home Assistant does not unload entries when it stops (it only cancels setup
    # retries). Without this, paho's thread keeps delivering messages and hands them
    # to an event loop that is already closed ("Event loop is closed" on every
    # restart). A once-listener that has fired must not be removed again: Home
    # Assistant logs "Unable to remove unknown job listener" for that.
    remove_stop_listener: Any = None

    async def _stop(_event: Event) -> None:
        nonlocal remove_stop_listener
        remove_stop_listener = None
        await coordinator.async_shutdown()

    @callback
    def _remove_stop_listener() -> None:
        if remove_stop_listener is not None:
            remove_stop_listener()

    remove_stop_listener = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _stop)
    entry.async_on_unload(_remove_stop_listener)

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        # the client is already connected: do not leave it running behind a failed entry
        hass.data[DOMAIN].pop(entry.entry_id, None)
        await coordinator.async_shutdown()
        raise

    # No update listener: the reconfigure step reloads the entry itself
    # (async_update_reload_and_abort); a listener would reload a second time.
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: WARP3Coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()
    return unload_ok


class WARP3Coordinator:
    """Coordinator with own MQTT client."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        self.hass = hass
        self.entry = entry

        self.uid: str = entry.data[CONF_UID]
        self.name: str = entry.data[CONF_NAME]
        self.prefix: str = entry.data[CONF_TOPIC_PREFIX]

        self.broker_host: str = entry.data[CONF_BROKER_HOST]
        self.broker_port: int = entry.data[CONF_BROKER_PORT]
        self.broker_username: str = entry.data.get(CONF_BROKER_USERNAME, "")
        self.broker_password: str = entry.data.get(CONF_BROKER_PASSWORD, "")

        self.topic_base = f"{self.prefix}/{self.uid}"

        # Cached state per relative topic
        self.data: dict[str, Any] = {}

        self._client: mqtt.Client | None = None
        self._connected = False
        self._message_count = 0
        self._lock = threading.Lock()
        self._check_unsub: Any = None
        self._stopping = False   # set by async_shutdown; read from the MQTT thread
        self.local_settings: dict[str, Any] = {}

    @property
    def connected(self) -> bool:
        """True while the MQTT connection is up."""
        return self._connected

    def _model(self) -> str:
        """Model the wallbox reports, the generic name until it has."""
        info = self.data.get("info/name")
        model = info.get("display_type") if isinstance(info, dict) else None
        return model or "WARP3 Charger"

    def _firmware(self) -> str | None:
        """Firmware the wallbox reports, None until it has."""
        version = self.data.get("info/version")
        return version.get("firmware") if isinstance(version, dict) else None

    def device_info(self) -> DeviceInfo:
        """Device description shared by all entities."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.uid)},
            name=self.name,
            manufacturer="Tinkerforge",
            model=self._model(),
            sw_version=self._firmware(),
            serial_number=self.uid,
        )

    def _meter_lists(self) -> tuple[list, list]:
        """Value ids and values of the wallbox's own meter (meters API)."""
        slot = self.get_path("evse/meter_config", "slot", default=0)
        ids = self.data.get(f"meters/{slot}/value_ids")
        values = self.data.get(f"meters/{slot}/values")
        if isinstance(ids, list) and isinstance(values, list):
            return ids, values
        return [], []

    def has_meter_value(self, value_id: int) -> bool:
        """True if the wallbox's meter measures this MeterValueID."""
        return value_id in self._meter_lists()[0]

    def meter_value(self, value_id: int) -> float | None:
        """A measurement of the wallbox's meter, None if it has none."""
        ids, values = self._meter_lists()
        try:
            value = values[ids.index(value_id)]
        except (ValueError, IndexError):
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            return None
        return float(value)

    def reported_max_current_a(self) -> float | None:
        """Current the installation allows (slot 0, set on the charge controller), None until reported.

        16 A on an 11 kW wallbox, up to 32 A on a 22 kW one.
        """
        slots = self.data.get("evse/slots")
        if isinstance(slots, list) and slots and isinstance(slots[0], dict):
            limit = slots[0].get("max_current")
            if isinstance(limit, (int, float)) and not isinstance(limit, bool) and 6000 <= limit <= 32000:
                return limit / 1000
        return None

    def max_current_a(self) -> float:
        """Upper end of the current sliders; 32 A until the wallbox has reported its limit.

        Only for display and clamping: the wallbox caps anything above its own limit.
        """
        return self.reported_max_current_a() or 32.0

    def _update_device(self) -> None:
        """Keep model and firmware in the device registry up to date."""
        # Looked up through the config entry: async_get_device(identifiers=...) is
        # deprecated (identifiers are no longer unique across config entries), and
        # DeviceInfo is read through plain values, not as a dict, because it turns
        # into a dataclass in newer Home Assistant versions.
        registry = dr.async_get(self.hass)
        device = next(
            (
                device
                for device in dr.async_entries_for_config_entry(registry, self.entry.entry_id)
                if (DOMAIN, self.uid) in device.identifiers
            ),
            None,
        )
        if device is None:
            return
        wanted = {"model": self._model(), "sw_version": self._firmware()}
        changes = {
            key: value
            for key, value in wanted.items()
            if value is not None and getattr(device, key) != value
        }
        if changes:
            registry.async_update_device(device.id, **changes)

    def _call_in_loop(self, func: Any, *args: Any) -> None:
        """Hand a call from the MQTT thread to the event loop - unless shutting down.

        The only way from the MQTT thread into Home Assistant; after shutdown, or
        once the loop is closed, calls are dropped instead of raising.
        """
        loop = self.hass.loop
        if self._stopping or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(func, *args)
        except RuntimeError:
            pass    # closed between the check and the call

    def _notify(self) -> None:
        """Tell the entities to refresh (callable from the MQTT thread)."""
        self._call_in_loop(async_dispatcher_send, self.hass, self.signal_update())

    def signal_update(self) -> str:
        """Signal name for entity updates."""
        return f"{DOMAIN}_update_{self.uid}"

    async def async_setup(self) -> None:
        """Connect to broker and subscribe."""
        def _connect_blocking() -> bool:
            """Synchronous connect (runs in executor)."""
            try:
                # random per start: two Home Assistant instances on one broker (e.g. a
                # test instance restored from a backup, same entry_id) would otherwise
                # disconnect each other. MQTT 3.1.1 with clean session (paho's default),
                # so no broker session depends on the id.
                client_id = f"ha-warp3-{self.uid}-{secrets.token_hex(4)}"
                self._client = mqtt.Client(
                    mqtt.CallbackAPIVersion.VERSION2,
                    client_id=client_id,
                    transport="tcp",
                    protocol=mqtt.MQTTv311,
                )

                # Auth
                if self.broker_username:
                    self._client.username_pw_set(
                        self.broker_username, self.broker_password
                    )

                # Auto-reconnect
                self._client.reconnect_delay_set(min_delay=1, max_delay=60)

                self._client.on_connect = self._on_connect
                self._client.on_disconnect = self._on_disconnect
                self._client.on_message = self._on_message

                _LOGGER.info(
                    "Connecting to MQTT broker %s:%d", self.broker_host, self.broker_port
                )
                _LOGGER.debug("MQTT user: %s", self.broker_username or "(anonymous)")

                self._client.connect(
                    self.broker_host,
                    self.broker_port,
                    keepalive=60,
                )
                self._client.loop_start()

                # Wait for connection
                import time

                start = time.time()
                while not self._connected and (time.time() - start) < 10:
                    time.sleep(0.1)

                return self._connected
            except Exception as err:
                _LOGGER.error("MQTT connection failed: %s", err)
                return False

        success = await self.hass.async_add_executor_job(_connect_blocking)

        if not success:
            # stop the client: its loop would keep reconnecting in the
            # background while the next attempt starts another one
            await self.hass.async_add_executor_job(self._disconnect_blocking)
            self._client = None
            self._connected = False
            raise ConfigEntryNotReady(
                f"Could not connect to MQTT broker {self.broker_host}:{self.broker_port}"
            )

        _LOGGER.info("✓ WARP3 MQTT connected and subscribed")

        # Diagnostic timer
        from homeassistant.helpers.event import async_call_later

        async def _check_messages(_now) -> None:
            if self._message_count == 0:
                _LOGGER.warning(
                    "⚠️ No MQTT messages received after 30s on '%s/#'. "
                    "Check WARP3 MQTT settings: topic prefix must be '%s'",
                    self.topic_base,
                    self.topic_base,
                )
            else:
                _LOGGER.info(
                    "✓ Received %d MQTT messages so far", self._message_count
                )

        self._check_unsub = async_call_later(self.hass, 30, _check_messages)

    async def async_shutdown(self) -> None:
        """Disconnect. Safe to call twice (Home Assistant stop, then unload)."""
        self._stopping = True
        if self._check_unsub:
            self._check_unsub()
            self._check_unsub = None
        if self._client:
            try:
                await self.hass.async_add_executor_job(self._disconnect_blocking)
            except Exception as err:
                _LOGGER.warning("Error during shutdown: %s", err)
            finally:
                self._client = None
                self._connected = False

    def _disconnect_blocking(self) -> None:
        """Sync disconnect."""
        if self._client:
            try:
                # disconnect first, so the loop still sends the DISCONNECT packet
                self._client.disconnect()
                self._client.loop_stop()
            except Exception:
                pass

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        """MQTT connected."""
        rc = self._reason_code_int(reason_code)
        if rc == 0:
            self._connected = True
            _LOGGER.info("✓ Connected to MQTT broker (uid=%s)", self.uid)
            self._notify()

            # Subscribe to all WARP3 topics
            topic = f"{self.topic_base}/#"
            result, _mid = client.subscribe(topic, qos=0)
            if result == mqtt.MQTT_ERR_SUCCESS:
                _LOGGER.info("✓ Subscribed to '%s'", topic)
            else:
                _LOGGER.error("✗ Subscribe failed: %s", result)
        else:
            # paho 2 reports MQTT 3.1.1 refusals as MQTT 5 reason codes (134/135)
            error_msg = {
                1: "incorrect protocol version",
                2: "invalid client ID",
                3: "server unavailable",
                4: "bad username or password",
                5: "not authorised",
                128: "unspecified error",
                132: "unsupported protocol version",
                133: "client identifier not valid",
                134: "bad username or password",
                135: "not authorised",
                136: "server unavailable",
            }.get(rc, f"unknown error {rc}")
            _LOGGER.error("✗ MQTT connect failed: %s (rc=%s)", error_msg, rc)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        """MQTT disconnected."""
        self._connected = False
        self._notify()
        rc = self._reason_code_int(reason_code)
        if rc != 0:
            _LOGGER.warning("MQTT disconnected (rc=%s) - auto-reconnect", rc)
        else:
            _LOGGER.debug("MQTT disconnected normally")

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        """MQTT message received (called from MQTT thread)."""
        if self._stopping:
            return
        try:
            self._message_count += 1
            topic = msg.topic
            payload = msg.payload

            # Log first 5 messages (debug: payloads may contain network details)
            if self._message_count <= 5:
                preview = payload[:200] if payload else b"(empty)"
                _LOGGER.debug(
                    "📨 MQTT msg #%d: '%s' = %s",
                    self._message_count,
                    topic,
                    preview,
                )

            # Strip prefix
            if not topic.startswith(self.topic_base + "/"):
                return
            rel_topic = topic[len(self.topic_base) + 1 :]

            # Parse payload
            try:
                if isinstance(payload, bytes):
                    payload = payload.decode("utf-8")
                data = json.loads(payload)
            except (ValueError, UnicodeDecodeError):
                data = payload

            with self._lock:
                if rel_topic in self.data and self.data[rel_topic] == data:
                    return   # the wallbox repeats unchanged states
                self.data[rel_topic] = data

            if rel_topic in ("info/name", "info/version"):
                # model and firmware usually arrive after the entities were set up
                self._call_in_loop(self._update_device)
            self._notify()

        except Exception as err:
            _LOGGER.error("Error processing message %s: %s", msg.topic, err)

    @staticmethod
    def _reason_code_int(rc: Any) -> int:
        """Convert ReasonCode to int."""
        if isinstance(rc, int):
            return rc
        try:
            return int(rc.value) if hasattr(rc, "value") else int(rc)
        except (TypeError, ValueError, AttributeError):
            return -1

    def get(self, rel_topic: str, default: Any = None) -> Any:
        """Get cached value."""
        return self.data.get(rel_topic, default)

    def get_path(self, rel_topic: str, *path: str, default: Any = None) -> Any:
        """Get nested value."""
        value = self.data.get(rel_topic)
        for key in path:
            if not isinstance(value, dict):
                return default
            value = value.get(key)
            if value is None:
                return default
        return value if value is not None else default

    def _ensure_connected(self) -> None:
        """Commands fail visibly instead of being dropped without notice."""
        if not self._client or not self._connected:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_connected"
            )

    async def async_publish(
        self,
        rel_topic: str,
        payload: Any,
        retain: bool = False,
    ) -> None:
        """Publish to MQTT.

        Adds '_update' suffix to topic - used for state updates.
        Example: rel_topic='evse/external_current' → 'warp3/X1y/evse/external_current_update'
        """
        self._ensure_connected()

        topic = f"{self.topic_base}/{rel_topic}_update"
        await self._publish_raw(topic, payload, retain)


    async def async_publish_direct(
        self,
        rel_topic: str,
        payload: Any,
        retain: bool = False,
    ) -> None:
        """Publish to MQTT without adding an '_update' suffix.

        WARP uses direct write topics for command-like endpoints such as
        charge_limits/override_duration and charge_limits/override_energy.
        """
        self._ensure_connected()

        topic = f"{self.topic_base}/{rel_topic}"
        await self._publish_raw(topic, payload, retain)

    async def async_publish_action(
        self,
        rel_topic: str,
        payload: Any,
    ) -> None:
        """Publish a one-time action (no '_update' suffix, no retain).

        Used for actions like evse/start_charging, evse/stop_charging.
        """
        self._ensure_connected()

        topic = f"{self.topic_base}/{rel_topic}"
        await self._publish_raw(topic, payload, retain=False)

    async def _publish_raw(
        self,
        topic: str,
        payload: Any,
        retain: bool,
    ) -> None:
        """Publish to absolute topic."""
        if isinstance(payload, (dict, list)):
            payload = json.dumps(payload)
        elif isinstance(payload, bool):
            payload = "true" if payload else "false"
        elif not isinstance(payload, str):
            payload = json.dumps(payload)

        _LOGGER.debug("Publishing to %s: %s", topic, payload)

        client = self._client

        def _publish() -> int:
            info = client.publish(topic, payload, qos=0, retain=retain)
            return getattr(info, "rc", mqtt.MQTT_ERR_SUCCESS)

        try:
            rc = await self.hass.async_add_executor_job(_publish)
        except Exception as err:  # noqa: BLE001 - report every failure to the user
            _LOGGER.error("Publish to %s failed: %s", topic, err)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="publish_failed"
            ) from err
        if rc != mqtt.MQTT_ERR_SUCCESS:
            _LOGGER.error("Publish to %s failed: rc=%s", topic, rc)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="publish_failed"
            )
