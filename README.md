# Gefahrenmelder

A Home Assistant integration that puts **everything that protects your home on one card**: smoke, gas and water detectors, the maintenance they need, the home battery, low batteries and devices that dropped off the network.

![The card: hints and maintenance, a smoke alarm, upcoming replacements](docs/preview.png)

> Status: **0.3.0, in development.** Runs in a real Home Assistant since 0.1.0.

## What you get

- **Finds everything on its own.** Detectors by device class (`smoke`, `gas`, `carbon_monoxide`, `moisture`), batteries by device class `battery`, detector diagnostics by their translation keys. No entity lists to maintain.
- **Alarm the moment a detector reports**, with the room.
- **Smoke detector maintenance** from the detectors' own data (Homematic IP via the HCU integration, or any integration with the same keys):
  - **Replacement** after the lifetime (default 10 years, DIN 14676), shown in advance by a lead time you choose (default 6 months).
  - **Function test** (test button) and **communication test** once a year; due tests show up a month in advance.
  - **Faults** (worn chamber, processor), **overheating** and **dirt**.
- **Room temperatures** from the sensor chosen in each area's settings in Home Assistant (no list to maintain):
  - **Fast rise** (default 3 K in 10 minutes, from 28 °C) is a warning; together with smoke or an overheated detector in the same room it is a **fire alarm**. In a real house, indoor rooms rose at most 1.5 K in 10 minutes over 10 days.
  - **Fire suspected** from 50 °C, always an alarm. **Too hot** from 40 °C (rooms can reach 38 °C on summer days), except in rooms that get hot in summer (attic).
  - **Frost**: below 10 °C in heated rooms (an area with a thermostat), below 3 °C in unheated ones.
  - Outdoor areas are skipped.
- **Damp rooms**: a heated room above 70 % humidity for 12 hours in a row (hourly means from the recorder) hints at a leak or mould. A shower keeps a bathroom this damp for a few hours only.
- **Device faults**: every `problem` sensor (heat pump, appliances, air conditioners …) on its own tile. Faults of detectors (e.g. a leak sensor's cable unplugged) count for their detector's category. Noisy devices (e.g. a coffee machine's "empty the grounds") go into *Exclude devices*.
- **Official warnings and open windows**: a warning from NINA (moderate or worse) while windows are open is a warning on the *Wetter* tile, with the rooms.
- **Home battery temperature** with warning and alarm thresholds.
- **Low batteries** of all devices, as a percentage or a low flag. Phones, speakers and the charge of a home battery are ignored by default.
- **Unreachable devices.** Detectors, cameras, sirens and alarm panels are always checked; other devices only for the integrations you pick, because TVs and consoles are "unavailable" all the time. A device is reported after 15 minutes (configurable).
- **A dashboard card**, shipped and loaded by the integration: no resource to add.

No cloud, no polling: everything is calculated in Home Assistant once a minute and right away when a detector changes.

<!-- ha-marketplace:exclude-start -->
## Installation

In HACS, add `https://github.com/yannick80/ha-gefahrenmelder` as a custom repository of type **Integration**, download it, and restart Home Assistant. Or copy `custom_components/gefahrenmelder` to `config/custom_components/` and restart.
<!-- ha-marketplace:exclude-end -->

## Set up

**Settings** > **Devices & services** > **Add integration** > **Gefahrenmelder**. The form shows the defaults and suggests the home battery's cell temperature sensors if it finds any. Everything can be changed later under **Configure**.

| Option | Default | Meaning |
|---|---|---|
| Lead time for detector replacement | 6 months | How long before the due date a replacement shows under *Demnächst*. |
| Smoke detector lifetime | 10 years | |
| Function test interval | 12 months | |
| Reminder before a test | 30 days | |
| Battery low below | 20 % | |
| Unreachable after | 15 min | |
| Check reachability for | deCONZ, ESPHome, HCU, Homematic IP, Matter, Shelly, ZHA, Z-Wave | Integrations whose devices are reported when unreachable. |
| Ignore batteries of | AlphaESS, Mobile app, Sonos | |
| Exclude devices | – | Never reported for batteries, reachability or device faults. |
| Home battery temperature sensors | suggested | |
| Home battery warning / alarm from | 45 °C / 55 °C | |
| Temperature rise from / within / counted from | 3 K / 10 min / 28 °C | |
| Too hot from | 40 °C | |
| Fire suspected from | 50 °C | |
| Frost warning heated / unheated rooms below | 10 °C / 3 °C | |
| Outdoor areas | suggested by name | Not checked for temperature. |
| Rooms that get hot in summer | suggested by name | No too-hot warning. |
| Humidity high from / for at least | 70 % / 12 h | Heated rooms only. |

## Entities

| Entity | State | Content |
|---|---|---|
| `sensor.gefahrenmelder_status` | `ok`, `wartung`, `warnung`, `alarm` | Attributes `messages` (all messages), `categories` (the tiles), counts per level, `history` (done work). |
| One sensor per category (smoke, water, temperature, home battery, batteries, reachability, devices, weather) | `ok`, `info`, `warnung`, `alarm` | `value`, `detail`, `count` as on the tile. |
| `todo.gefahrenmelder_wartung` | open items | Due and upcoming maintenance and low batteries. Ticks itself off when the work is done (e.g. the test button was pressed). |
| `button.gefahrenmelder_quittieren` | | Acknowledges the current alarms. |

Entity IDs follow the language of your Home Assistant; the IDs above are those of a German installation.

A message has `key`, `category`, `level` (`alarm`, `warnung`, `wartung`, `demnaechst`), `kind` (`smoke`, `gas`, `carbon_monoxide`, `moisture`, `replace`, `smoke_test`, `comm_test`, `fault`, `overheated`, `dirt`, `fire`, `temp_rise`, `heat`, `frost`, `humid`, `water_fault`, `device_fault`, `storm`, `home_battery`, `battery`, `offline`), `title`, `detail`, `area`, `device`, `entity_id`, `since`, `due`.

## Events for your automations

| Event | When | Data |
|---|---|---|
| `gefahrenmelder_meldung` | a new message, or one got worse (e.g. upcoming → due) | the message |
| `gefahrenmelder_erledigt` | a message is gone | the message |
| `gefahrenmelder_quittiert` | alarms were acknowledged | `keys` |

Upcoming work never fires `gefahrenmelder_meldung`. Example: a critical push for every alarm.

```yaml
triggers:
  - trigger: event
    event_type: gefahrenmelder_meldung
    event_data:
      level: alarm
actions:
  - action: notify.mobile_app_phone
    data:
      title: "{{ trigger.event.data.title }}"
      message: "{{ trigger.event.data.detail }}"
      data:
        push:
          sound: { name: default, critical: 1, volume: 1.0 }
```

## Dashboard card

```yaml
type: custom:gefahrenmelder-card
```

| Option | Default | Meaning |
|---|---|---|
| `entity` | found by itself | The status sensor. |
| `title` | `Gefahrenmelder` | |

Tap a tile to show only its messages. Three or more messages of the same kind (e.g. function tests) become one row; tap it to open it.

## Good to know

- Room temperature and humidity come from **Settings > Areas > (area) > Temperature / Humidity sensor**. Areas without one are not checked; set one there to add a room.
- Official warnings are read from the **NINA** integration (warning, headline and severity of each slot).

- On Homematic IP smoke detectors, pressing the test button of **one** detector sends a test alarm to all others: they record a **communication test**, but only the pressed one records a **function test**. For the yearly check, press the button on every detector.
- The detector diagnostics of the HCU integration are disabled by default. Enable *Operation days*, *Last smoke test*, *Last communication test* and the fault sensors on each detector.
- The replacement date is calculated from the operation days. The date printed on the detector decides.
- This integration adds a layer on top of your detectors; it does not replace them. If Home Assistant is down, it cannot warn you.

## License

MIT
