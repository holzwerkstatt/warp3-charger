"""Entity names come from translations/<language>.json; German must stay exactly as before."""
from __future__ import annotations

import json
import pathlib

import pytest
from homeassistant.helpers import entity_registry as er

from .test_integration import _deliver, _setup

HERE = pathlib.Path(__file__).parent
COMPONENT = HERE.parent / "custom_components" / "warp3_charger"
METER = {"evse/meter_config": {"slot": 0},
         "meters/0/value_ids": [1, 2, 3, 13, 17, 21, 39, 48, 57, 74, 209], "meters/0/values": [230.0] * 11}


async def _all_entities(hass, entry, mqtt):
    client = await _setup(hass, entry, mqtt)
    await _deliver(hass, client, METER)          # per-phase sensors appear with a meter
    return [e for e in er.async_get(hass).entities.values() if e.config_entry_id == entry.entry_id]


async def test_german_entity_ids_are_unchanged(hass, entry, mqtt):
    """Entity ids a German Home Assistant gave in 3.4 (snapshot tests/entity_ids_3_4.json)."""
    hass.config.language = "de"
    entities = await _all_entities(hass, entry, mqtt)
    before = [tuple(x) for x in json.loads((HERE / "entity_ids_3_4.json").read_text())]
    assert sorted((e.unique_id, e.entity_id) for e in entities) == before


@pytest.mark.parametrize("language", ["en", "de", "fr", "es"])
async def test_every_entity_has_a_name(hass, entry, mqtt, language):
    hass.config.language = language
    entities = await _all_entities(hass, entry, mqtt)
    assert len(entities) == 115
    # disabled by default, no state to read the name from; covered by the key test below
    disabled = sorted(e.unique_id for e in entities if e.disabled_by)
    assert disabled == ["X1y_time_since_state_change", "X1y_uptime"]
    for e in entities:
        if e.disabled_by:
            continue
        name = hass.states.get(e.entity_id).attributes.get("friendly_name", "")
        assert name.startswith("WARP3 Charger ") and len(name) > len("WARP3 Charger "), (language, e.entity_id, name)


def test_translation_files_cover_the_same_keys():
    keys = {}
    for lang in ("en", "de", "fr", "es"):
        data = json.loads((COMPONENT / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
        keys[lang] = {(p, k) for p, v in data["entity"].items() for k in v}
    assert keys["en"] == keys["de"] == keys["fr"] == keys["es"]
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    en = json.loads((COMPONENT / "translations" / "en.json").read_text(encoding="utf-8"))
    assert strings == en
