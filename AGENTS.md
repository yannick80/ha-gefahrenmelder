# Notes for contributors and coding agents

## Project structure

```text
custom_components/gefahrenmelder/
  __init__.py      setup, serves and loads the card, re-evaluates on option changes
  analysis.py      pure: rules, messages, tiles (no Home Assistant imports)
                   room temperatures come as Room objects + an in-memory history;
                   humidity streaks (hours) are computed by the coordinator from recorder
                   statistics; official warnings come from NINA by translation key/unique ID;
                   NAS values (UGREEN) by the key after the entry ID in the unique ID, or from
                   MQTT entities with unique IDs "ugreen2mqtt_<device>_<key>"
  coordinator.py   snapshot of registries + states, rooms from the area settings, last hour of
                   room temperatures from state events, runs the analysis every minute and on
                   detector/temperature changes, events, acknowledgements, done history (Store)
  config_flow.py   single entry; all settings in one form (also the options)
  entity.py        base entity on the service device "Gefahrenmelder"
  sensor.py        status (messages for the card) and one sensor per category
  button.py        acknowledge the current alarms
  todo.py          read-only maintenance list, completed items from the history
  frontend/gefahrenmelder-card.js  the dashboard card (plain custom element, no build step)
docs/
  preview.html     the real card with mocked ha-card/ha-icon; ?data=live reads docs/live.json
tests/
  test_analysis.py    rules without Home Assistant (detectors, batteries, reachability, temperatures,
                      device faults, humidity, warnings and windows, NAS, NAS over MQTT, updates)
  test_integration.py (Home Assistant) flows, entities, alarm + acknowledge, events, to-do list,
                      room temperatures, entry migration, humidity streak,
                      outage over a restart, updates
  card.test.mjs       card model, badge, grouping, filter, acknowledge, escaping, ES2019,
                      compact layout (chips), layout: tiles and layout: mini
```

## Rules

- **Rooms come from the area settings** (`temperature_entity_id`); heated = the area has a climate
  entity. Area-name patterns are only suggestions in the config flow and the 1.1 → 1.2 migration.
- **Discovery without entity IDs:** detectors by `device_class`, detector diagnostics by
  `translation_key` (`operation_days`, `last_smoke_test_timestamp`, …). Never match entity ID
  patterns, except the home battery suggestion in the config flow.
- **`analysis.py` stays pure** and Python 3.9 compatible (`from __future__ import annotations`,
  typing aliases from `typing`, no `match`).
- **The status sensor's attributes are an interface** to the card (`messages`, `categories`,
  counts). Add fields freely; rename or remove only with a major version. Message `key`s are
  stable: acknowledgements, events and the to-do list rely on them.
- **Card version = manifest version** (a test checks it). Card syntax ≤ ES2019, no `gap`,
  texts only via `textContent` (Shelly wall displays run old WebViews).
- **The details of `layout: mini`** are a sheet appended to `document.body` with a second card
  element in it. It is outside the dashboard: the mini card passes `hass` on and re-dispatches
  `hass-more-info`; it needs its own solid background and is removed with the card.
- **No network access.** User-facing texts are German. `strings.json` equals
  `translations/en.json`.
- **Local data stays local:** `KONZEPT.md` and `docs/live.json` describe a real home and are
  git-ignored.

## Tests

```bash
pytest
ruff check custom_components tests
ruff format --check custom_components tests
node --test tests/*.mjs
```

On a Mac without Node: `ELECTRON_RUN_AS_NODE=1 "/Applications/Visual Studio Code.app/Contents/MacOS/Code" --test tests/*.mjs`.

## Docs to update with every change

- **README:** rules, options, entities, events, card.
- **CHANGELOG:** entries under `[Unreleased]`, describing what the user sees.
- **This file:** the structure and the test list.
