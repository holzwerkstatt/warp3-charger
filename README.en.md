# WARP3 Charger for Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

> **Note:** this text is an AI-generated translation of the German
> documentation. If in doubt, the [German version](README.md) applies.

Unofficial Home Assistant integration for the **Tinkerforge WARP3 Charger**
wallbox. It reads the wallbox's state via MQTT and can control it: charge
mode, charging current, charge limits, Eco charge plan, start and stop.

Entity names follow the Home Assistant language (English, German, French,
Spanish). State texts and select options are in German (for example
„Schnell" = fast, „Täglich" = daily).

## ⚠️ Use at your own risk

This is a private hobby project. It is not affiliated with Tinkerforge GmbH
and is neither supported nor reviewed by it.

* **No warranty, no liability.** The software is provided without any
  guarantee. The author is not liable for damage to vehicle, wallbox or
  electrical installation, for costs, wrong values or any consequences.
* **The integration controls charging at up to 22 kW.** It is not a
  protective device. Fusing, cable protection and load management must be
  designed correctly independently of Home Assistant.
* **It changes wallbox settings permanently.** Several switches and sliders
  write to the wallbox configuration (flash memory), for example
  „Globales Strom-Limit" (global current limit), „Power Manager aktiv" or
  „Benutzerfreigabe" (user release). An automation that keeps changing such
  values wears out the memory.
* **Releases can enable or block charging for everyone.**
  „Benutzerfreigabe", „Lastmanagement-Freigabe" and „Externe Freigabe"
  affect the wallbox's charge release. If you do not know what they do,
  leave them unchanged.
* **Barely tested.** The integration is designed for all WARP3 variants
  (Smart and Pro, 11 kW and 22 kW), but has only been run with a WARP3
  Charger Smart 22 kW without meter. Support for wallboxes with meter and
  for 11 kW models follows the documentation and is only tested with
  simulated data.
* **Credentials.** User name and password of the MQTT broker are stored
  unencrypted in Home Assistant's configuration.

If you do not agree, do not install the integration.

### No support

There is no entitlement to help, bug fixes or further development. I read
issues and questions on GitHub only occasionally and do not answer them
reliably. If you need something, you may adapt the code under the license.

## Requirements

* Home Assistant 2025.3 or newer; the integration icon is shown from 2026.3
* An MQTT broker on the network (for example the "Mosquitto broker" add-on)
* WARP3 Charger with the MQTT interface enabled

The integration has its own MQTT client. Home Assistant's MQTT integration
is neither needed nor used.

### Set up the wallbox

In the wallbox web interface under **Interfaces → MQTT**:

1. Enable MQTT and enter address, port and credentials of the broker.
2. The **topic prefix** must have the form `<prefix>/<UID>`. The wallbox
   default is `warp3/<UID>`, for example `warp3/X1y`. The UID is shown in
   the wallbox web interface and on the type plate.
3. If Home Assistant is to control the wallbox, "read only" must not be
   active.
4. Save and restart the wallbox.

## Installation

By installing you confirm that you have read "Use at your own risk".

1. In HACS, search for "WARP3 Charger" and download it.

   If HACS does not find it: add this repository as a custom repository of
   type "Integration" and download it from there. Without HACS: copy the
   folder `custom_components/warp3_charger` to
   `<config>/custom_components/warp3_charger`. `<config>` is the folder that
   contains `configuration.yaml`.
2. Restart Home Assistant.
3. Settings → Devices & services → Add integration → "WARP3 Charger".

| Field | Meaning |
|---|---|
| Name | Device name in Home Assistant. The entity IDs are derived from it; with the default "WARP3 Charger" the example dashboards work unchanged. |
| UID | UID of the wallbox, the second part of the topic prefix |
| MQTT Topic Prefix | first part of the topic prefix, default `warp3` |
| MQTT Broker Host/IP, Port | address of the broker |
| MQTT user name, password | only if the broker requires a login |

If no values appear after 30 seconds, Home Assistant's log contains a hint
with the expected topic.

**Change the broker later:** Settings → Devices & services → WARP3 Charger →
⋮ → **Reconfigure**. If the password field is left empty, the stored
password is kept.

## Features

| Type | Entities |
|---|---|
| Select | charge mode, default charge mode, default and current charge duration, departure of the Eco charge plan |
| Switch | external release, auto start, load management release, user release, PV excess charging, Eco mode, 3-phase charging, Eco charge plan, charge time limit |
| Number | external and global current limit, target grid power, guaranteed Eco power, energy limits, charge durations, duration of the Eco charge plan |
| Button | start charging, stop charging, remove external limit, disable charge plan and energy limit |
| Time | departure time of the Eco charge plan |
| Sensor | state (IEC, charge controller, contactor, error), charge mode, power and energy as well as power, current and voltage per phase (only with meter), current limits, phases, grid power, PV excess, charge limits, charge sessions, diagnostics |

While the MQTT broker cannot be reached, all entities are "unavailable".

### Charge modes

Which charge modes a wallbox offers depends on its settings (PV excess
charging, Eco). The selection in Home Assistant shows exactly the modes the
wallbox reports:

| active on the wallbox | offered modes |
|---|---|
| neither PV excess nor Eco | Aus (off), Schnell (fast) |
| PV excess | Aus, PV, Min+PV, Schnell |
| Eco | Aus, Eco, Eco+Min, Schnell |
| PV excess and Eco | Aus, PV, Eco+PV, Schnell |

### Notes on operation

* **Stop charging** only works while a vehicle is connected. As a permanent
  main switch, use charge mode „Aus" (off).
* **Current limits:** 0 A blocks charging, otherwise at least 6 A are
  needed; values in between are raised to 6 A. The upper end of the sliders
  is the current the wallbox is set to (16 A at 11 kW, up to 32 A at 22 kW).
  The global limit is stored in the wallbox, the external one is not. The
  external limit is meant for automations; it only works while „Externe
  Freigabe" (external release) is on.
* **Wallbox settings:** „PV-Überschuss-Laden aktiv", „Eco-Modus aktiv",
  „Ziel Netzbezug", „Garantierte Eco-Leistung" and „Standard-Lademodus"
  write to the wallbox configuration. Whether the wallbox applies them
  immediately or only after a restart is not documented; if in doubt,
  restart the wallbox.
* **3-phase charging** („3-phasig laden") only works if the wallbox's phase
  switching is set to "external control".
* **Eco charge plan active** only switches the charge plan on or off. It
  takes effect in an Eco charge mode. Choose the mode under „Lademodus".
* **Only what you change is written.** If the wallbox has not reported a
  setting yet (e.g. the Eco charge plan), Home Assistant reports an error
  instead of writing default values.
* **Power and energy** are only provided by a wallbox with meter (WARP3 Pro
  or retrofitted). Then sensors for power, current and voltage per phase
  appear as well. On the WARP3 Smart, power and energy stay "unknown" and
  the per-phase sensors are not created.
* **Contactor, DC fault, shutdown input, CP disconnect** read the charge
  controller signals according to the WARP3 and WARP4 pin assignment. On
  older hardware they stay "unknown".
* **Commands that cannot be sent** (no broker connection, wallbox settings
  not received yet) show an error in Home Assistant.

## Dashboards

The folder [`dashboards`](dashboards) contains two Lovelace examples:

* `warp3_dashboard.yaml`: separate dashboard with a complete view
* `warp3_ansicht.yaml`: a single view to add to an existing dashboard

Both use the entity IDs created with the device name "WARP3 Charger"
(`sensor.warp3_charger_…`), namely the German ones. With a different name,
adjust the prefix by search and replace. If Home Assistant was set to another
language during setup, new entities are named in that language. Then adjust
the IDs in the dashboard.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Setup reports "Could not connect to MQTT broker" | Address, port or credentials of the broker are wrong |
| Integration loads, but all values stay "unknown" | Topic prefix or UID do not match the wallbox; MQTT not enabled on the wallbox |
| Switching has no effect | MQTT on the wallbox is set to "read only"; or the setting needs a wallbox restart |
| "No connection to the MQTT broker" when switching | The broker cannot be reached; the command was not sent |
| "The wallbox has not sent its settings … yet" | Shortly after Home Assistant started; wait a moment and try again |
| A charge mode cannot be selected | The wallbox does not offer it (PV excess or Eco not active) |
| All entities "unavailable" | The MQTT broker cannot be reached |

Detailed log in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.warp3_charger: debug
```

## Known limitations

* Entity names follow the Home Assistant language. State texts and select
  options are German.
* The integration does not detect whether the wallbox itself is still
  connected to the broker. If the wallbox fails, the last values remain.
* Two counters that change every second („Laufzeit" uptime, „Zeit seit
  Statuswechsel" time since state change) are disabled by default.
* Some features use topics that are not described in Tinkerforge's API
  documentation and may change with new firmware: the Eco charge plan
  (`eco/charge_plan`), the list of offered charge modes
  (`charge_manager/supported_charge_modes`) and grid power and PV excess
  (`power_manager/low_level_state`).
* Tests run against a simulated broker with data from a WARP3 Charger Smart
  (firmware 2.9).

## Tests

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

The tests start a Home Assistant test instance and replace the MQTT client
with a fake. They do not replace a test with real hardware.

## Origin and license

Own implementation based on the public API documentation of the WARP
Charger (<https://docs.warp-charger.com>), checked against its state of
8 November 2026.

License: MIT, see [LICENSE](LICENSE). WARP and Tinkerforge are trademarks
of Tinkerforge GmbH.
