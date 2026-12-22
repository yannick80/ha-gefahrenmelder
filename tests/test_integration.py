"""Home Assistant tests: flows, entities, events, acknowledge, to-do list, card.

Needs pytest-homeassistant-custom-component (runs in CI).
"""

from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from homeassistant.components.todo import DOMAIN as TODO_DOMAIN
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.gefahrenmelder.const import (
    CONF_HEAT_WARNING,
    CONF_HOME_BATTERY_ALARM,
    CONF_HOME_BATTERY_ENTITIES,
    CONF_HOME_BATTERY_WARNING,
    CONF_HOT_AREAS,
    CONF_OUTDOOR_AREAS,
    DEFAULTS,
    DOMAIN,
    EVENT_ACKNOWLEDGED,
    EVENT_MESSAGE,
    EVENT_RESOLVED,
)

ROOT = Path(__file__).resolve().parent.parent / "custom_components" / DOMAIN


def entity_id(hass: HomeAssistant, domain: str, key: str) -> str:
    registry = er.async_get(hass)
    for entry in registry.entities.values():
        if entry.platform == DOMAIN and entry.domain == domain and entry.translation_key == key:
            return entry.entity_id
    raise AssertionError(f"no {domain} with key {key}")


async def add_detector(
    hass: HomeAssistant, smoke: str = "off", smoke_test: str = "unknown"
) -> None:
    """A smoke detector of another integration, with HCU-style translation keys."""
    source = MockConfigEntry(domain="hcu_integration")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("hcu_integration", "swsd1")},
        name="Rauchmelder Flur",
    )
    ent_reg = er.async_get(hass)
    for eid, key, state, attrs in (
        ("binary_sensor.flur_smoke", "smoke_detector_alarm_type", smoke, {"device_class": "smoke"}),
        (
            "sensor.flur_letzter_rauchtest",
            "last_smoke_test_timestamp",
            smoke_test,
            {"device_class": "timestamp"},
        ),
        ("binary_sensor.flur_low_battery", "low_bat", "off", {"device_class": "battery"}),
    ):
        domain, object_id = eid.split(".")
        ent_reg.async_get_or_create(
            domain,
            "hcu_integration",
            object_id,
            suggested_object_id=object_id,
            config_entry=source,
            device_id=device.id,
            translation_key=key,
        )
        hass.states.async_set(eid, state, attrs)


async def setup(hass: HomeAssistant, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Gefahrenmelder", options={**DEFAULTS, **(options or {})}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_user_flow_creates_one_entry(hass: HomeAssistant) -> None:
    er.async_get(hass).async_get_or_create(
        "sensor", "alphaess", "cell", suggested_object_id="speicher_battery_max_cell_temp"
    )
    hass.states.async_set(
        "sensor.speicher_battery_max_cell_temp", "18", {"device_class": "temperature"}
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM
    schema_keys = {str(k): k for k in result["data_schema"].schema}
    default = schema_keys[CONF_HOME_BATTERY_ENTITIES].default()
    assert default == ["sensor.speicher_battery_max_cell_temp"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**DEFAULTS, CONF_HOME_BATTERY_ENTITIES: default}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_HOME_BATTERY_ENTITIES] == default
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert again["type"] is FlowResultType.ABORT
    assert again["reason"] == "single_instance_allowed"


async def test_options_flow_checks_the_temperatures(hass: HomeAssistant) -> None:
    entry = await setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    bad = {**DEFAULTS, CONF_HOME_BATTERY_WARNING: 50, CONF_HOME_BATTERY_ALARM: 40}
    result = await hass.config_entries.options.async_configure(result["flow_id"], bad)
    assert result["errors"] == {CONF_HOME_BATTERY_ALARM: "alarm_below_warning"}
    good = {**DEFAULTS, "replacement_lead_months": 9.0}
    result = await hass.config_entries.options.async_configure(result["flow_id"], good)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["replacement_lead_months"] == 9


async def test_status_tiles_and_maintenance(hass: HomeAssistant) -> None:
    await add_detector(hass)
    await setup(hass)
    status = hass.states.get(entity_id(hass, "sensor", "status"))
    assert status.state == "wartung"
    (message,) = status.attributes["messages"]
    assert message["kind"] == "smoke_test"
    assert message["acknowledged"] is False
    tiles = {t["key"]: t for t in status.attributes["categories"]}
    assert tiles["rauch"]["value"] == "1 Melder ok"
    assert tiles["batterien"]["detail"] == "1 überwacht"
    assert hass.states.get(entity_id(hass, "sensor", "rauch")).state == "info"
    # No home battery configured: its sensor is unavailable
    assert hass.states.get(entity_id(hass, "sensor", "hausakku")).state == "unavailable"


async def test_smoke_alarm_is_immediate_and_can_be_acknowledged(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    await add_detector(hass, smoke_test="2026-06-01T13:16:14+00:00")
    await setup(hass)
    status_id = entity_id(hass, "sensor", "status")
    assert hass.states.get(status_id).state == "ok"
    messages = async_capture_events(hass, EVENT_MESSAGE)
    acks = async_capture_events(hass, EVENT_ACKNOWLEDGED)
    resolved = async_capture_events(hass, EVENT_RESOLVED)

    hass.states.async_set("binary_sensor.flur_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    status = hass.states.get(status_id)
    assert status.state == "alarm"
    assert [e.data["title"] for e in messages] == ["Rauch: Rauchmelder Flur"]

    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id(hass, "button", "acknowledge")}, blocking=True
    )
    await hass.async_block_till_done()
    status = hass.states.get(status_id)
    assert status.attributes["messages"][0]["acknowledged"] is True
    assert len(acks) == 1

    hass.states.async_set("binary_sensor.flur_smoke", "off", {"device_class": "smoke"})
    await hass.async_block_till_done()
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    await coordinator.async_refresh()
    # Held for a while: a detector that reports again is the same alarm, without an event.
    assert hass.states.get(status_id).state == "alarm"
    assert resolved == []
    hass.states.async_set("binary_sensor.flur_smoke", "on", {"device_class": "smoke"})
    await hass.async_block_till_done()
    hass.states.async_set("binary_sensor.flur_smoke", "off", {"device_class": "smoke"})
    await hass.async_block_till_done()
    assert len(messages) == 1

    freezer.tick(timedelta(minutes=4))
    await coordinator.async_refresh()
    assert hass.states.get(status_id).state == "ok"
    assert hass.states.get(status_id).attributes["acknowledged"] == []
    assert [e.data["kind"] for e in resolved] == ["smoke"]


async def test_todo_list_ticks_off_done_work(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-16T12:00:00+00:00")
    await add_detector(hass)
    await setup(hass)
    todo_id = entity_id(hass, "todo", "maintenance")

    async def items() -> list[dict]:
        result = await hass.services.async_call(
            TODO_DOMAIN, "get_items", {"entity_id": todo_id}, blocking=True, return_response=True
        )
        return result[todo_id]["items"]

    (item,) = await items()
    assert item["status"] == "needs_action"
    assert item["summary"] == "Funktionstest: Rauchmelder Flur"

    hass.states.async_set(
        "sensor.flur_letzter_rauchtest", "2026-12-16T11:59:00+00:00", {"device_class": "timestamp"}
    )
    await hass.config_entries.async_entries(DOMAIN)[0].runtime_data.async_refresh()
    (item,) = await items()
    assert item["status"] == "completed"
    assert item["description"] == "erledigt am 16.12.2026"


async def test_card_version_matches_the_manifest() -> None:
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    card = (ROOT / "frontend" / "gefahrenmelder-card.js").read_text(encoding="utf-8")
    assert re.search(r'const VERSION = "([^"]+)"', card).group(1) == manifest["version"]


@pytest.mark.parametrize("path", ["strings.json", "translations/en.json"])
async def test_strings_equal_english(path: str) -> None:
    assert json.loads((ROOT / path).read_text()) == json.loads(
        (ROOT / "translations/en.json").read_text()
    )


async def add_room(hass: HomeAssistant, name: str, value: str, thermostat: bool = True) -> str:
    """An area with a temperature sensor set in its settings, optionally with a thermostat."""
    area = ar.async_get(hass).async_create(name)
    source = MockConfigEntry(domain="zha")
    source.add_to_hass(hass)
    object_id = f"{area.id}_temperature"
    entry = er.async_get(hass).async_get_or_create(
        "sensor", "zha", object_id, suggested_object_id=object_id, config_entry=source
    )
    er.async_get(hass).async_update_entity(entry.entity_id, area_id=area.id)
    hass.states.async_set(
        entry.entity_id, value, {"device_class": "temperature", "unit_of_measurement": "°C"}
    )
    ar.async_get(hass).async_update(area.id, temperature_entity_id=entry.entity_id)
    if thermostat:
        climate = er.async_get(hass).async_get_or_create("climate", "zha", f"{area.id}_climate")
        er.async_get(hass).async_update_entity(climate.entity_id, area_id=area.id)
    return entry.entity_id


async def test_room_temperature_rise_and_frost(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-16T12:00:00+00:00")
    kitchen = await add_room(hass, "Küche", "26")
    await add_room(hass, "Garage", "2", thermostat=False)
    await add_room(hass, "Terrasse", "-5", thermostat=False)
    await setup(hass, {CONF_OUTDOOR_AREAS: ["terrasse"]})
    status_id = entity_id(hass, "sensor", "status")
    kinds = lambda: sorted(m["kind"] for m in hass.states.get(status_id).attributes["messages"])  # noqa: E731
    assert kinds() == ["frost"]
    assert hass.states.get(entity_id(hass, "sensor", "temperatur")).state == "warnung"

    freezer.tick(240)
    hass.states.async_set(
        kitchen, "28.5", {"device_class": "temperature", "unit_of_measurement": "°C"}
    )
    await hass.async_block_till_done()
    freezer.tick(240)
    hass.states.async_set(
        kitchen, "30.5", {"device_class": "temperature", "unit_of_measurement": "°C"}
    )
    await hass.async_block_till_done()
    await hass.config_entries.async_entries(DOMAIN)[0].runtime_data.async_refresh()
    assert kinds() == ["frost", "temp_rise"]


async def test_migration_suggests_outdoor_and_hot_areas(hass: HomeAssistant) -> None:
    ar.async_get(hass).async_create("Terrasse")
    ar.async_get(hass).async_create("Dachboden")
    ar.async_get(hass).async_create("Küche")
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        minor_version=1,
        options={
            **{k: v for k, v in DEFAULTS.items() if k not in (CONF_OUTDOOR_AREAS, CONF_HOT_AREAS)}
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 3
    assert entry.options[CONF_OUTDOOR_AREAS] == ["terrasse"]
    assert entry.options[CONF_HOT_AREAS] == ["dachboden"]


@pytest.mark.parametrize(("stored", "expected"), [(35, 40), (33, 33), (None, None)])
async def test_migration_moves_only_the_old_heat_default(
    hass: HomeAssistant, stored: int | None, expected: int | None
) -> None:
    options = {k: v for k, v in DEFAULTS.items() if k != CONF_HEAT_WARNING}
    if stored is not None:
        options[CONF_HEAT_WARNING] = stored
    entry = MockConfigEntry(domain=DOMAIN, version=1, minor_version=2, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 3
    assert entry.options.get(CONF_HEAT_WARNING) == expected


def test_humid_streak_counts_trailing_hours() -> None:
    from datetime import UTC, datetime, timedelta

    from custom_components.gefahrenmelder.coordinator import humid_streak

    now = datetime(2026, 12, 16, 12, 30, tzinfo=UTC)
    rows = [
        {"start": (now - timedelta(hours=h)).timestamp(), "mean": m}
        for h, m in ((5, 60), (4, 72), (3, 75), (2, 71), (1, 73))
    ]
    assert humid_streak(rows, 70, now) == 4
    assert humid_streak(rows, 74, now) == 0
    old = [{"start": now - timedelta(hours=6), "mean": 90}]
    assert humid_streak(old, 70, now) == 0


async def test_offline_device_survives_a_restart(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hass_storage: dict
) -> None:
    freezer.move_to("2026-12-19T20:12:00+00:00")
    source = MockConfigEntry(domain="shelly")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("shelly", "d1")}, name="Display"
    )
    registered = er.async_get(hass).async_get_or_create(
        "switch", "shelly", "d1", config_entry=source, device_id=device.id
    )
    entry = MockConfigEntry(domain=DOMAIN, options={**DEFAULTS, "monitored_platforms": ["shelly"]})
    entry.add_to_hass(hass)
    store_key = f"{DOMAIN}.{entry.entry_id}"
    since = "2026-12-19T11:20:28+00:00"
    hass_storage[store_key] = {
        "version": 1,
        "minor_version": 1,
        "key": store_key,
        "data": {"acknowledged": [], "history": [], "offline": {device.id: since}},
    }
    messages = async_capture_events(hass, EVENT_MESSAGE)
    resolved = async_capture_events(hass, EVENT_RESOLVED)

    # While Home Assistant starts, the device has no states yet.
    hass.set_state(CoreState.not_running)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    status_id = entity_id(hass, "sensor", "status")
    assert hass.states.get(status_id).attributes["messages"] == []

    # Then its restored states appear, "changed" just now: shown at once, not reported again.
    hass.set_state(CoreState.running)
    hass.states.async_set(registered.entity_id, "unavailable")
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    (message,) = hass.states.get(status_id).attributes["messages"]
    assert message["kind"] == "offline"
    assert message["since"] == since
    assert messages == []

    # Back online: resolved. The next outage waits for the delay and is reported.
    hass.states.async_set(registered.entity_id, "on")
    await entry.runtime_data.async_refresh()
    assert [e.data["kind"] for e in resolved] == ["offline"]
    hass.states.async_set(registered.entity_id, "unavailable")
    await entry.runtime_data.async_refresh()
    assert messages == []
    freezer.tick(16 * 60)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert [e.data["kind"] for e in messages] == ["offline"]


async def test_low_cartridge_is_a_to_do_item(hass: HomeAssistant) -> None:
    source = MockConfigEntry(domain="ipp")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("ipp", "p1")}, name="Drucker"
    )
    registered = er.async_get(hass).async_get_or_create(
        "sensor",
        "ipp",
        "p1_marker_0",
        config_entry=source,
        device_id=device.id,
        translation_key="marker",
    )
    attrs = {"friendly_name": "Drucker black cartridge", "unit_of_measurement": "%"}
    hass.states.async_set(registered.entity_id, "60", attrs)
    entry = await setup(hass)
    messages = async_capture_events(hass, EVENT_MESSAGE)
    tile_id = entity_id(hass, "sensor", "verbrauchsmaterial")
    assert hass.states.get(tile_id).state == "ok"
    assert hass.states.get(tile_id).attributes["detail"] == "Schwarz 60 %"

    hass.states.async_set(registered.entity_id, "10", attrs)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(tile_id).state == "info"
    assert [(e.data["level"], e.data["detail"]) for e in messages] == [("wartung", "Schwarz 10 %")]
    assert hass.states.get(entity_id(hass, "todo", "maintenance")).state == "1"


async def test_updates_are_shown_without_events_or_to_do_items(hass: HomeAssistant) -> None:
    source = MockConfigEntry(domain="shelly")
    source.add_to_hass(hass)
    registered = er.async_get(hass).async_get_or_create(
        "update", "shelly", "u1", config_entry=source
    )
    attrs = {"friendly_name": "Plug", "installed_version": "1.0", "latest_version": "1.1"}
    hass.states.async_set(registered.entity_id, "off", attrs)
    entry = await setup(hass)
    messages = async_capture_events(hass, EVENT_MESSAGE)
    resolved = async_capture_events(hass, EVENT_RESOLVED)
    updates_id = entity_id(hass, "sensor", "updates")
    assert hass.states.get(updates_id).attributes["value"] == "alles aktuell"

    hass.states.async_set(registered.entity_id, "on", attrs)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(updates_id).state == "info"
    (message,) = hass.states.get(entity_id(hass, "sensor", "status")).attributes["messages"]
    assert (message["title"], message["detail"]) == ("Plug", "1.0 → 1.1")
    assert hass.states.get(entity_id(hass, "todo", "maintenance")).state == "0"

    hass.states.async_set(registered.entity_id, "off", attrs)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(updates_id).state == "ok"
    assert entry.runtime_data.data.history == []
    assert messages == []
    assert resolved == []
