"""Config flow for WARP3 Charger."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_BROKER_HOST,
    CONF_BROKER_PASSWORD,
    CONF_BROKER_PORT,
    CONF_BROKER_USERNAME,
    CONF_NAME,
    CONF_TOPIC_PREFIX,
    CONF_UID,
    DEFAULT_BROKER_PORT,
    DEFAULT_NAME,
    DEFAULT_TOPIC_PREFIX,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


async def _validate_broker(
    host: str,
    port: int,
    username: str | None,
    password: str | None,
) -> tuple[bool, str]:
    """Test the connection to the MQTT broker.

    Returns (success, error_message).
    """
    import paho.mqtt.client as mqtt
    import asyncio
    import threading

    connected = threading.Event()
    error_msg = [""]

    def on_connect(client, userdata, flags, rc, properties=None):
        rc = getattr(rc, "value", rc)   # paho 2 hands over a ReasonCode object
        if rc == 0:
            connected.set()
        else:
            error_codes = {
                1: "Falsche Protokoll-Version",
                2: "Ungültige Client-ID",
                3: "Server nicht verfügbar",
                4: "Falscher Username/Passwort",
                5: "Nicht autorisiert",
                134: "Falscher Username/Passwort",
                135: "Nicht autorisiert",
            }
            error_msg[0] = error_codes.get(rc, f"Fehler {rc}")
            connected.set()  # Set even on failure to break the wait

    def test_connection():
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            client.on_connect = on_connect
            if username:
                client.username_pw_set(username, password or "")
            client.connect(host, port, keepalive=30)
            client.loop_start()
            connected.wait(timeout=10)
            client.loop_stop()
            client.disconnect()
        except Exception as err:  # noqa: BLE001
            error_msg[0] = str(err)

    # Run in executor
    await asyncio.get_event_loop().run_in_executor(None, test_connection)

    if connected.is_set() and not error_msg[0]:
        return True, ""
    return False, error_msg[0] or "Timeout - Broker nicht erreichbar"


_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _broker_fields(defaults: dict[str, Any]) -> dict:
    """Schema fields for the broker connection.

    The password is entered hidden and never filled in again, so it does
    not show up in the form.
    """
    return {
        vol.Required(
            CONF_BROKER_HOST, default=defaults.get(CONF_BROKER_HOST, "")
        ): str,
        vol.Required(
            CONF_BROKER_PORT,
            default=defaults.get(CONF_BROKER_PORT, DEFAULT_BROKER_PORT),
        ): int,
        vol.Optional(
            CONF_BROKER_USERNAME, default=defaults.get(CONF_BROKER_USERNAME, "")
        ): str,
        vol.Optional(CONF_BROKER_PASSWORD): _PASSWORD,
    }


class WARP3ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """WARP3 Charger config flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle user step."""
        errors: dict[str, str] = {}
        description_placeholders: dict[str, str] = {}

        if user_input is not None:
            uid = user_input[CONF_UID].strip()
            name = user_input[CONF_NAME].strip()
            prefix = user_input[CONF_TOPIC_PREFIX].strip().rstrip("/")
            host = user_input[CONF_BROKER_HOST].strip()
            port = user_input[CONF_BROKER_PORT]
            username = user_input.get(CONF_BROKER_USERNAME, "").strip() or None
            password = user_input.get(CONF_BROKER_PASSWORD, "") or None

            # Test broker connection
            success, error = await _validate_broker(host, port, username, password)
            if not success:
                errors["base"] = "broker_connection_failed"
                description_placeholders["error"] = error
            else:
                await self.async_set_unique_id(f"{prefix}_{uid}")
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_UID: uid,
                        CONF_NAME: name,
                        CONF_TOPIC_PREFIX: prefix,
                        CONF_BROKER_HOST: host,
                        CONF_BROKER_PORT: port,
                        CONF_BROKER_USERNAME: username or "",
                        CONF_BROKER_PASSWORD: password or "",
                    },
                )

        # Default values - prefill if user_input came back with errors
        defaults = user_input or {}

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_NAME,
                    default=defaults.get(CONF_NAME, DEFAULT_NAME),
                ): str,
                vol.Required(
                    CONF_UID,
                    default=defaults.get(CONF_UID, ""),
                ): str,
                vol.Required(
                    CONF_TOPIC_PREFIX,
                    default=defaults.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX),
                ): str,
                **_broker_fields(defaults),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders=description_placeholders,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Change the broker connection without setting the wallbox up again.

        An empty password field keeps the stored password.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        description_placeholders: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_BROKER_HOST].strip()
            port = user_input[CONF_BROKER_PORT]
            username = user_input.get(CONF_BROKER_USERNAME, "").strip()
            password = user_input.get(CONF_BROKER_PASSWORD) or (
                entry.data.get(CONF_BROKER_PASSWORD, "") if username else ""
            )
            success, error = await _validate_broker(
                host, port, username or None, password or None
            )
            if success:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_BROKER_HOST: host,
                        CONF_BROKER_PORT: port,
                        CONF_BROKER_USERNAME: username,
                        CONF_BROKER_PASSWORD: password,
                    },
                )
            errors["base"] = "broker_connection_failed"
            description_placeholders["error"] = error

        defaults = user_input or dict(entry.data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(_broker_fields(defaults)),
            errors=errors,
            description_placeholders=description_placeholders,
        )
