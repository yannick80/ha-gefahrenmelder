# Changelog

## [Unreleased]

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
