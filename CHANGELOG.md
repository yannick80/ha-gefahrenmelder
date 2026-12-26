# Changelog

## [Unreleased]

## [0.11.0] - 2026-12-26

### Added

- A UGREEN NAS that reports over MQTT (`ugreen2mqtt` on the NAS, no NAS account in Home
  Assistant) is monitored like one read by the UGREEN NAS integration: CPU, hard disk and
  SSD temperatures with the same thresholds, and reachability after 5 minutes. Faults of
  disks, pools, volumes and fans come as problem sensors and show as a device fault.

## [0.10.0] - 2026-12-24

### Changed

- A window opened during an official warning is reported only after 15 minutes (new option
  *Offene Fenster bei Warnung melden nach*, 0 = at once). Until now every airing of a room
  during a warning was a new warning. Windows that are open when the warning begins are still
  reported at once; the *Wetter* tile keeps counting every open window.

## [0.9.1] - 2026-12-23

### Changed

- The consumables tile is labelled *Drucker* instead of *Verbrauchsmaterial*: the long word
  cost the row of small tiles a line.

## [0.9.0] - 2026-12-22

### Added

- Category *Verbrauchsmaterial* (consumables): ink and toner of printers, from the cartridge
  sensors of the IPP integration and from sensors of other printer integrations named after ink,
  toner or cartridge. A cartridge below 15 % (option *Consumables low below*) is a hint under
  *Wartung* and an item on the to-do list. The tile shows the lowest level.

## [0.8.0] - 2026-12-22

### Changed

- Card, `layout: mini`: a tap opens the details, the full card with the list and the acknowledge
  button in a window over the dashboard, instead of the history of the status sensor.
  `navigation_path` still opens a page instead.

## [0.7.1] - 2026-12-22

### Changed

- An alarm of a smoke, gas or water detector stays for 3 minutes after the detector went quiet.
  A detector that reports again within that time is the same alarm and fires no second event.
- A low-battery warning clears only 10 points above the threshold (30 % at the default of 20 %).
- A NAS is reported as unreachable after 5 minutes instead of 15.

### Fixed

- A NAS that could not be read (network cable unplugged) was reported as a fault of every disk,
  pool, volume and the fan, because the UGREEN integration shows placeholders such as
  "Invalid value: None" instead of making its entities unavailable. Placeholders are no faults
  any more; a NAS without any real value is reported once: "NAS liefert keine Daten".

## [0.7.0] - 2026-12-22

### Added

- Card: `layout: mini`, a small status card as big as two tiles side by side. It shows *Alles ok*,
  the number of hints or *ALARM*, the most urgent hint and one icon per area concerned; a tap
  opens the status sensor or the page set in `navigation_path`.

## [0.6.1] - 2026-12-19

### Changed

- Updates of Docker containers (Home Assistant's Portainer integration) have their own group and
  show the image and its tag ("Neues Image für influxdb:2") instead of image digests.

## [0.6.0] - 2026-12-19

### Added

- New category "Updates": every pending update known to Home Assistant (Home Assistant itself,
  apps, HACS, device firmware) with the installed and the new version. Firmware is grouped on its
  own. Updates are hints under "Wartung"; they fire no events and are not on the to-do list.

## [0.5.1] - 2026-12-19

### Fixed

- A device already reported as offline no longer vanishes for the offline delay (15 minutes) after
  a restart of Home Assistant. The outage keeps its real start time and is not reported a second
  time.

## [0.5.0] - 2026-12-17

### Added

- NAS monitoring for the UGREEN NAS integration: hard disks from 55 °C, SSDs from 70 °C and the
  CPU from 90 °C are a warning (options; a warning clears 3 K below), and so are disks, pools and
  volumes that are not "Normal", a fan fault and the NAS's own temperature or system status code.
  All on the "Geräte" tile.
- The NAS is always checked for reachability, counted once: its disks, pools and volumes (devices
  of their own) are not reported separately.

## [0.4.0] - 2026-12-16

### Changed

- The card is compact by default: only areas with a warning or alarm keep a big tile; areas that
  are fine become small chips (blue icon when maintenance is due). Tap a chip to see its line and
  its messages. `layout: tiles` brings back a tile for every area.

### Documentation

- README: six example automations (critical push with acknowledge button, acknowledge from the
  notification, warning push, light the way out on smoke/fire, outdoor siren after 5 unacknowledged
  minutes, siren off) and how to test them with an event.

## [0.3.0] - 2026-12-16

### Added

- Device faults: every `problem` sensor that is on, on a new tile and sensor "Geräte". Faults of a
  water detector (e.g. cable unplugged) count for water; smoke detectors keep their own rules.
  Excluded devices are skipped (e.g. a coffee machine's refill prompts).
- Damp rooms: a heated room at or above 70 % humidity for 12 hours in a row (hourly means from the
  recorder) is a water warning. Options for the threshold and the hours.
- Official warnings (NINA, moderate or worse) while windows are open: a warning on a new tile and
  sensor "Wetter" with the rooms; the tile also shows the current warning and open windows.

## [0.2.1] - 2026-12-16

### Changed

- "Too hot" now starts at 40 °C instead of 35 °C: living rooms can reach 38 °C on summer days.
  Setups still on the old 35 °C move to 40 °C; a value you chose yourself stays.

## [0.2.0] - 2026-12-16

### Added

- Room temperatures from the temperature sensor chosen in each area's settings: fast rise
  (warning; with smoke or an overheated detector in the same room a fire alarm), fire suspected
  from 50 °C, too hot from 35 °C (not in rooms that get hot in summer), frost below 10 °C in heated
  and below 3 °C in unheated rooms. An area with a thermostat counts as heated; outdoor areas are
  skipped. New tile and sensor "Temperatur".
- Options for all thresholds, outdoor areas and rooms that get hot in summer. Existing setups get
  outdoor areas and the attic suggested by area name once.

## [0.1.0] - 2026-12-16

### Added

- Integration **Gefahrenmelder**: finds smoke, gas, CO and water detectors, batteries and devices by
  device class and translation key, without entity ID lists.
- Alarm for smoke, gas, CO and water, with the room; updated the moment a detector changes.
- Smoke detector maintenance from the detectors' diagnostics (Homematic IP HCU and others with the
  same keys): replacement after the lifetime (default 10 years) with a configurable lead time
  (default 6 months), yearly function and communication test, faults, overheating, dirt.
- Home battery temperature: warning and alarm thresholds.
- Low batteries of all devices (percentage or low flag), with platforms and devices to ignore.
- Unreachable devices: detectors, cameras, sirens and alarm panels always, other devices of the
  chosen integrations; reported after a delay (default 15 minutes).
- Entities: status sensor (all messages for the card), one sensor per category, to-do list
  "Wartung" that ticks itself off, acknowledge button; events `gefahrenmelder_meldung`,
  `gefahrenmelder_erledigt`, `gefahrenmelder_quittiert`.
- Built-in dashboard card `custom:gefahrenmelder-card`: tiles per category (tap to filter),
  sections Alarm / Jetzt / Wartung / Demnächst, groups of the same kind collapse into one row,
  alarms can be acknowledged.
