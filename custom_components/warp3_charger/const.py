"""Constants for WARP3 Charger integration."""
from typing import Final

DOMAIN: Final = "warp3_charger"

# Config keys
CONF_UID: Final = "uid"
CONF_NAME: Final = "name"
CONF_TOPIC_PREFIX: Final = "topic_prefix"
CONF_BROKER_HOST: Final = "broker_host"
CONF_BROKER_PORT: Final = "broker_port"
CONF_BROKER_USERNAME: Final = "broker_username"
CONF_BROKER_PASSWORD: Final = "broker_password"

DEFAULT_NAME: Final = "WARP3 Charger"
DEFAULT_TOPIC_PREFIX: Final = "warp3"
DEFAULT_BROKER_PORT: Final = 1883

# Charge modes of the WARP power manager (power_manager/charge_mode).
# Which of them a wallbox offers depends on its configuration (PV excess
# charging, Eco); the list comes from charge_manager/supported_charge_modes.
WARP_CHARGE_MODES: dict[int, str] = {
    0: "Schnell",
    1: "Aus",
    2: "PV",
    3: "Min+PV",
    4: "Standard",
    5: "Min",
    6: "Eco",
    7: "Eco+PV",
    8: "Eco+Min",
    9: "Eco+Min+PV",
}

# Offered when the wallbox has not reported its list yet
FALLBACK_CHARGE_MODES: tuple[int, ...] = (1, 0)

# Order in which the modes are listed in Home Assistant
CHARGE_MODE_ORDER: tuple[int, ...] = (1, 2, 3, 5, 6, 7, 8, 9, 4, 0)

_LABEL_TO_MODE: dict[str, int] = {
    label.lower().replace(" ", ""): mode for mode, label in WARP_CHARGE_MODES.items()
}


def parse_charge_mode(value) -> int | None:
    """WARP mode number from a number, numeric text or label; None if unknown."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, int):
        return value if value in WARP_CHARGE_MODES else None
    if isinstance(value, str):
        raw = value.strip()
        if raw.isdigit():
            return parse_charge_mode(int(raw))
        return _LABEL_TO_MODE.get(raw.lower().replace(" ", ""))
    return None


def charge_mode_label(value) -> str | None:
    """Label for what the wallbox reports; unknown numbers stay visible."""
    if value is None:
        return None
    mode = parse_charge_mode(value)
    return WARP_CHARGE_MODES[mode] if mode is not None else f"Unbekannt ({value})"


def offered_charge_modes(supported, current=None) -> list[int]:
    """Modes to offer: what the wallbox supports, plus the one it is in."""
    modes = [m for m in supported if m in WARP_CHARGE_MODES] if isinstance(supported, list) else []
    if not modes:
        modes = list(FALLBACK_CHARGE_MODES)
    if current is not None and current not in modes:
        modes.append(current)
    return sorted(set(modes), key=CHARGE_MODE_ORDER.index)


# IEC 61851 EVSE states (from evse/state.iec61851_state)
EVSE_STATES: dict[int, str] = {
    0: "Nicht verbunden",          # A
    1: "Verbunden",                # B
    2: "Lädt",                     # C
    3: "Lädt (mit Belüftung)",     # D
    4: "Fehler",                   # E/F
}

# Charger states (from evse/state.charger_state)
CHARGER_STATES: dict[int, str] = {
    0: "Nicht verbunden",
    1: "Wartet auf Freigabe",
    2: "Bereit",
    3: "Lädt",
    4: "Fehler",
}

CONTACTOR_STATES: dict[int, str] = {
    0: "Spannungsfrei vor/nach Schütz",
    1: "Spannung vor Schütz",
    2: "Spannung nach Schütz",
    3: "Spannung vor/nach Schütz",
}

ERROR_STATES: dict[int, str] = {
    0: "OK",
    2: "Schalterfehler",
    3: "DC-Fehlerstromüberwachung",
    4: "Schützfehler",
    5: "Kommunikationsfehler",
}

LOCK_STATES: dict[int, str] = {
    0: "Initialisierung",
    1: "Offen",
    2: "Schließt",
    3: "Geschlossen",
    4: "Öffnet",
    5: "Fehler",
}

LED_STATES: dict[int, str] = {
    0: "Aus",
    1: "Ein",
    2: "Blinkt",
    3: "Flackert",
    4: "Atmet",
    5: "API",
}

DURATION_CODE_LABELS: dict[int, str] = {
    0: "Unbegrenzt",
    1: "15 min",
    2: "30 min",
    3: "45 min",
    4: "1 h",
    5: "2 h",
    6: "3 h",
    7: "4 h",
    8: "6 h",
    9: "8 h",
    10: "12 h",
}
