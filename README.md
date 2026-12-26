# Gefahrenmelder

A Home Assistant integration that puts **everything that protects your home on one card**: smoke, gas and water detectors, the maintenance they need, the home battery, low batteries and devices that dropped off the network.

![The card: hints and maintenance, a smoke alarm, upcoming replacements](docs/preview.png)

> Status: **0.11.0, in development.** Runs in a real Home Assistant since 0.1.0.

## What you get

- **Finds everything on its own.** Detectors by device class (`smoke`, `gas`, `carbon_monoxide`, `moisture`), batteries by device class `battery`, detector diagnostics by their translation keys. No entity lists to maintain.
- **Alarm the moment a detector reports**, with the room. The alarm stays for 3 minutes after the detector went quiet, so water that comes and goes is one alarm and not one per contact.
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
- **NAS** ([UGREEN NAS](https://github.com/Tom-Bom-badil/home-assistant_ugreen-nas) integration): too-hot hard disks, SSDs and CPU, disks, pools or volumes that are not *Normal*, a fan fault and the NAS's own temperature and system warnings, all on the *Geräte* tile. A temperature warning clears only 3 K below its threshold. The NAS counts once for reachability, not each of its disks, and is reported after 5 minutes. While the integration cannot read the NAS (network cable unplugged), its placeholder values are not taken for faults: the NAS is reported once as delivering no data.
- **NAS over MQTT**: a UGREEN NAS can also report by itself over MQTT (a small `ugreen2mqtt` container on the NAS, unique IDs `ugreen2mqtt_…`), so Home Assistant needs no NAS account. Its CPU, hard disk and SSD temperatures use the same thresholds; faults of disks, pools, volumes and fans arrive as problem sensors and show as a device fault. The NAS is always checked for reachability and reported after 5 minutes without values.
- **Official warnings and open windows**: a warning from NINA (moderate or worse) while windows are open is a warning on the *Wetter* tile, with the rooms. A window opened during a warning counts only after 15 minutes (option), so airing a room stays quiet; windows that are open when the warning begins count at once.
- **Updates**: every pending update Home Assistant knows about (Home Assistant itself, apps, HACS, device firmware) with the installed and the new version, as a hint under *Wartung*. Docker containers come from Home Assistant's [Portainer](https://www.home-assistant.io/integrations/portainer/) integration and show the image and tag; a new image is found for the tag in use, not for a newer tag. Skipped versions are left out; devices under *Exclude devices* too.
- **Home battery temperature** with warning and alarm thresholds.
- **Low batteries** of all devices, as a percentage or a low flag. A warning clears only 10 points above the threshold, because weak batteries report values that jump. Phones, speakers and the charge of a home battery are ignored by default.
- **Consumables** (tile *Drucker*): ink and toner of printers, found on their own from the [IPP](https://www.home-assistant.io/integrations/ipp/) integration's cartridge sensors and from sensors of other printer integrations named after ink, toner or cartridge. A cartridge below 15 % is a hint under *Wartung* and an item on the to-do list, not a warning: there is time to buy a new one. The hint clears 5 points higher and stays while the printer is switched off. The tile shows the lowest level.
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
| Consumables low below | 15 % | Ink and toner of printers. |
| Unreachable after | 15 min | |
| Open windows during a warning after | 15 min | A window opened during an official warning is reported after this time; 0 = at once. |
| Check reachability for | deCONZ, ESPHome, HCU, Homematic IP, Matter, Shelly, ZHA, Z-Wave | Integrations whose devices are reported when unreachable. |
| Ignore batteries of | AlphaESS, Mobile app, Sonos | |
| Exclude devices | – | Never reported for batteries, consumables, reachability, device faults or updates. |
| Home battery temperature sensors | suggested | |
| Home battery warning / alarm from | 45 °C / 55 °C | |
| Temperature rise from / within / counted from | 3 K / 10 min / 28 °C | |
| Too hot from | 40 °C | |
| Fire suspected from | 50 °C | |
| Frost warning heated / unheated rooms below | 10 °C / 3 °C | |
| Outdoor areas | suggested by name | Not checked for temperature. |
| Rooms that get hot in summer | suggested by name | No too-hot warning. |
| Humidity high from / for at least | 70 % / 12 h | Heated rooms only. |
| NAS hard disk / SSD / CPU too hot from | 55 °C / 70 °C / 90 °C | Most hard disks are rated up to 60 °C. |

## Entities

| Entity | State | Content |
|---|---|---|
| `sensor.gefahrenmelder_status` | `ok`, `wartung`, `warnung`, `alarm` | Attributes `messages` (all messages), `categories` (the tiles), counts per level, `history` (done work). |
| One sensor per category (smoke, water, temperature, home battery, batteries, consumables, reachability, devices, weather, updates) | `ok`, `info`, `warnung`, `alarm` | `value`, `detail`, `count` as on the tile. |
| `todo.gefahrenmelder_wartung` | open items | Due and upcoming maintenance and low batteries. Ticks itself off when the work is done (e.g. the test button was pressed). |
| `button.gefahrenmelder_quittieren` | | Acknowledges the current alarms. |

Entity IDs follow the language of your Home Assistant; the IDs above are those of a German installation.

A message has `key`, `category`, `level` (`alarm`, `warnung`, `wartung`, `demnaechst`), `kind` (`smoke`, `gas`, `carbon_monoxide`, `moisture`, `replace`, `smoke_test`, `comm_test`, `fault`, `overheated`, `dirt`, `fire`, `temp_rise`, `heat`, `frost`, `humid`, `water_fault`, `device_fault`, `storm`, `home_battery`, `battery`, `offline`, `update`, `container_update`, `firmware_update`), `title`, `detail`, `area`, `device`, `entity_id`, `since`, `due`.

## Events for your automations

| Event | When | Data |
|---|---|---|
| `gefahrenmelder_meldung` | a new message, or one got worse (e.g. upcoming → due) | the message |
| `gefahrenmelder_erledigt` | a message is gone | the message |
| `gefahrenmelder_quittiert` | alarms were acknowledged | `keys` |

Upcoming work never fires `gefahrenmelder_meldung`, and updates fire no events at all: use Home Assistant's own `update` entities for that. Events fire only for changes, not at every restart.

## Example automations

The integration only detects and reports; what happens next is up to your automations. These six are what the author runs. Paste each one in **Settings > Automations > Create automation > ⋮ > Edit in YAML** and replace the example entities with yours. The IDs of the Gefahrenmelder's own entities follow your language: `sensor.gefahrenmelder_status` and `button.gefahrenmelder_quittieren` in German.

### 1. Alarm: critical push with an acknowledge button

A critical alert also comes through *Do not disturb* on iOS. The `tag` replaces an earlier notification for the same message.

```yaml
alias: "Gefahrenmelder: Alarm melden"
mode: parallel
max: 20
triggers:
  - trigger: event
    event_type: gefahrenmelder_meldung
    event_data:
      level: alarm
actions:
  - parallel:
      - action: notify.mobile_app_phone_1
        continue_on_error: true
        data: &alarm_push
          title: "🚨 {{ trigger.event.data.title }}"
          message: "{{ trigger.event.data.detail }}"
          data:
            tag: "{{ trigger.event.data.key }}"
            group: gefahrenmelder
            push:
              sound: { name: default, critical: 1, volume: 1.0 }
            actions:
              - action: GEFAHRENMELDER_QUITTIEREN
                title: Quittieren
      - action: notify.mobile_app_phone_2
        continue_on_error: true
        data: *alarm_push
```

### 2. Acknowledge from the notification

```yaml
alias: "Gefahrenmelder: Quittieren vom Handy"
triggers:
  - trigger: event
    event_type: mobile_app_notification_action
    event_data:
      action: GEFAHRENMELDER_QUITTIEREN
actions:
  - action: button.press
    target:
      entity_id: button.gefahrenmelder_quittieren
```

### 3. Warnings: a normal push

Low batteries, unreachable devices, device faults, damp rooms, storms with open windows, …

```yaml
alias: "Gefahrenmelder: Warnung melden"
mode: parallel
max: 20
triggers:
  - trigger: event
    event_type: gefahrenmelder_meldung
    event_data:
      level: warnung
actions:
  - action: notify.mobile_app_phone_1
    data:
      title: "⚠️ {{ trigger.event.data.title }}"
      message: "{{ trigger.event.data.detail }}"
      data:
        tag: "{{ trigger.event.data.key }}"
        group: gefahrenmelder
```

### 4. Smoke or fire: light the way out

Only for `smoke` and `fire`: on a gas or CO alarm, do **not** switch lights (sparks). Lights by floor leave garages and outdoor areas alone; list the shutters one by one so garage doors and awnings stay closed. Turn off air conditioning so it does not spread smoke, and heaters, including any automation that would switch them on again.

```yaml
alias: "Gefahrenmelder: Brand – Fluchtweg"
triggers:
  - trigger: event
    event_type: gefahrenmelder_meldung
    event_data: { level: alarm, kind: smoke }
  - trigger: event
    event_type: gefahrenmelder_meldung
    event_data: { level: alarm, kind: fire }
actions:
  - parallel:
      - action: light.turn_on
        continue_on_error: true
        target:
          floor_id: [basement, ground_floor, first_floor]
        data:
          brightness_pct: 100
      - action: cover.open_cover
        continue_on_error: true
        target:
          entity_id:
            - cover.living_room_shutter
            - cover.kitchen_shutter
      - action: climate.turn_off
        continue_on_error: true
        target:
          entity_id: climate.air_conditioner
      - action: switch.turn_off
        continue_on_error: true
        target:
          entity_id: switch.infrared_heater
```

### 5. Not acknowledged after 5 minutes: outdoor siren

Checks the status sensor, so a test event or an alarm that ended in the meantime does not sound the siren. In Germany an outdoor siren may sound for at most 3 minutes.

```yaml
alias: "Gefahrenmelder: Eskalation Außensirene"
triggers:
  - trigger: event
    event_type: gefahrenmelder_meldung
    event_data:
      level: alarm
actions:
  - delay: { minutes: 5 }
  - condition: template
    value_template: >-
      {{ state_attr('sensor.gefahrenmelder_status', 'messages') | default([], true)
         | selectattr('level', 'eq', 'alarm') | rejectattr('acknowledged') | list | count > 0 }}
  - action: siren.turn_on
    target:
      entity_id: siren.outdoor
    data:
      duration: 180
```

### 6. Acknowledged: siren off

```yaml
alias: "Gefahrenmelder: Quittiert – Sirene aus"
triggers:
  - trigger: event
    event_type: gefahrenmelder_quittiert
actions:
  - action: siren.turn_off
    target:
      entity_id: siren.outdoor
```

### Testing

Fire a test event under **Developer tools > Events**: event type `gefahrenmelder_meldung`, data
`{"key": "test", "level": "alarm", "kind": "test", "title": "Test-Alarm", "detail": "Nur ein Test"}`.
Automation 1 sends the push; automation 4 does not react to `kind: test`, and automation 5 finds no open alarm after 5 minutes, so the siren stays off.

## Dashboard card

```yaml
type: custom:gefahrenmelder-card
```

| Option | Default | Meaning |
|---|---|---|
| `entity` | found by itself | The status sensor. |
| `title` | `Gefahrenmelder` | |
| `layout` | `compact` | `compact`: only areas with a warning or alarm get a big tile, the others are chips. `tiles`: a tile for every area. `mini`: a small status card, see below. |
| `navigation_path` | – | Only `mini`: a page a tap opens instead of the details, e.g. `/lovelace/sicherheit`. |

Tap a tile or chip to show only its messages; a chip also shows its line (e.g. *Rauch: 15 Melder ok · Tausch ab 01/2028*). Three or more messages of the same kind (e.g. function tests) become one row; tap it to open it.

### The small card (`layout: mini`)

```yaml
type: custom:gefahrenmelder-card
layout: mini
```

As big as two tiles side by side (6 columns, 2 rows of a section), for a wall panel that has no room for the list. It shows a shield with *Alles ok*, *3 Hinweise* or *ALARM*, below it the most urgent hint, and one icon for every area with a hint (red alarm, amber warning, blue maintenance) with the number of further hints. While an alarm is not acknowledged the whole card is red. Upcoming work (*Demnächst*) is left out.

A tap opens the details: the full card in a window over the dashboard, with the list, the filter by area and the acknowledge button. Close it with the cross or a tap beside it. A tap on a row closes it and opens that entity. With `navigation_path` a tap opens that page instead.

## Good to know

- Room temperature and humidity come from **Settings > Areas > (area) > Temperature / Humidity sensor**. Areas without one are not checked; set one there to add a room.
- Official warnings are read from the **NINA** integration (warning, headline and severity of each slot).

- On Homematic IP smoke detectors, pressing the test button of **one** detector sends a test alarm to all others: they record a **communication test**, but only the pressed one records a **function test**. For the yearly check, press the button on every detector.
- The detector diagnostics of the HCU integration are disabled by default. Enable *Operation days*, *Last smoke test*, *Last communication test* and the fault sensors on each detector.
- The replacement date is calculated from the operation days. The date printed on the detector decides.
- This integration adds a layer on top of your detectors; it does not replace them. If Home Assistant is down, it cannot warn you.

## License

MIT
