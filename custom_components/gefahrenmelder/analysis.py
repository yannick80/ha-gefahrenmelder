"""Pure analysis: turns a snapshot of devices and entities into messages and tile summaries.

No Home Assistant imports here, so the rules can be tested without Home Assistant.
Every user-facing text is German, like the rest of the integration.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

# Levels, most severe first. "upcoming" never changes the overall status.
ALARM = "alarm"
WARNING = "warnung"
MAINTENANCE = "wartung"
UPCOMING = "demnaechst"
OK = "ok"
LEVELS = [ALARM, WARNING, MAINTENANCE, UPCOMING]
_RANK = {ALARM: 4, WARNING: 3, MAINTENANCE: 2, UPCOMING: 1, OK: 0}

# Categories = tiles on the card, in this order.
SMOKE = "rauch"
WATER = "wasser"
TEMPERATURE = "temperatur"
HOME_BATTERY = "hausakku"
BATTERIES = "batterien"
SUPPLIES = "verbrauchsmaterial"
CONNECTIVITY = "erreichbarkeit"
DEVICES = "geraete"
WEATHER = "wetter"
UPDATES = "updates"
CATEGORIES = [
    SMOKE,
    WATER,
    TEMPERATURE,
    HOME_BATTERY,
    BATTERIES,
    SUPPLIES,
    CONNECTIVITY,
    DEVICES,
    WEATHER,
    UPDATES,
]

# Official warnings (NINA): the warning, its headline and severity share the unique ID prefix.
TK_WARNING = "warning"
WARNING_PLATFORMS = {"nina"}
QUIET_SEVERITIES = {"minor"}
WINDOW_GRACE = timedelta(minutes=2)

# Container updates (Portainer): the versions are image digests; a sibling sensor has the image.
IMAGE_DIGEST = "sha256:"
TK_CONTAINER_IMAGE = "image"

UNAVAILABLE = "unavailable"
UNKNOWN = "unknown"

# Translation keys of detector diagnostics (Homematic IP HCU and others using the same keys).
TK_OPERATION_DAYS = "operation_days"
TK_INCLUSION = "inclusion_timestamp"
TK_SMOKE_TEST = "last_smoke_test_timestamp"
TK_COMM_TEST = "last_communication_test_timestamp"
TK_DIRT = "dirt_level"
TK_OVERHEATED = "device_overheated"
TK_FAULTS = {
    "chamber_degraded": "Messkammer verschlissen",
    "co_pro_faulty": "Prozessor defekt",
    "co_pro_update_failure": "Firmware-Update fehlgeschlagen",
    "temperature_out_of_range": "Temperatur außerhalb des Bereichs",
}

HAZARD_CLASSES = {
    "smoke": (SMOKE, "Rauch"),
    "gas": (SMOKE, "Gas"),
    "carbon_monoxide": (SMOKE, "Kohlenmonoxid"),
    "moisture": (WATER, "Wasser"),
}
# Devices of these domains are always checked for reachability.
ALWAYS_MONITORED_DOMAINS = {"camera", "siren", "alarm_control_panel"}

# NAS integrations, read by the key at the end of the unique id ("<entry id>_<key>").
NAS_PLATFORMS = {"ugreen"}
_NAS_PART = r"(?:cache_)?disk\d+_pool\d+|standalone_disk\d+|(?:cache_)?pool\d+|volume\d+_pool\d+"
NAS_DISK_TEMP_RE = re.compile(r"^((?:cache_)?disk\d+_pool\d+|standalone_disk\d+)_temperature$")
NAS_PART_STATUS_RE = re.compile(r"^(" + _NAS_PART + r")_(status|health)$")
NAS_SSD_TYPES = {"ssd", "m.2", "nvme"}
NAS_OK = {"normal"}
# Status codes of the NAS itself: "0" means normal; the message entity explains the rest.
NAS_CODES = {
    "status": ("System", "message"),
    "temperature_status": ("Temperatur", "temperature_message"),
    "cpu_status": ("CPU-Temperatur", None),
}
# Kelvin a temperature must fall below its threshold before a warning clears.
NAS_HYSTERESIS = 3.0
# What the integration shows instead of a state while it cannot read the NAS.
NAS_NO_VALUE = {"n/a", "none"}
NAS_NO_VALUE_PREFIX = "invalid value"
# The same NAS read on the NAS itself and sent over MQTT (ugreen2mqtt): no account in Home
# Assistant. Its unique ids are "ugreen2mqtt_<device>_<key>"; disk, pool and volume faults
# arrive as problem sensors, which the device fault rule reports.
NAS_MQTT_RE = re.compile(r"^ugreen2mqtt_[0-9a-f]+_(.+)$")
NAS_MQTT_DISK_TEMP_RE = re.compile(r"^(disk_.+)_temperature$")
# Percent a battery must rise above its threshold before a warning clears.
BATTERY_HYSTERESIS = 10
# Consumables: ink and toner. IPP calls each cartridge a "marker"; other printer integrations
# name the sensor after ink, toner or cartridge.
SUPPLY_PLATFORM_KEYS = {("ipp", "marker")}
SUPPLY_KEY_RE = re.compile(r"(?:^|_)(?:ink|toner|cartridge)(?:_|$)")
# Printers report levels in coarse steps: an open message clears a few points higher.
SUPPLY_HYSTERESIS = 5
SUPPLY_WORDS = {
    "black": "Schwarz",
    "cyan": "Cyan",
    "magenta": "Magenta",
    "yellow": "Gelb",
    "gray": "Grau",
    "grey": "Grau",
    "photo": "Foto",
    "light": "Hell",
    "color": "Farbe",
    "colour": "Farbe",
    "toner": "Toner",
    "ink": "",
    "cartridge": "",
    "remaining": "",
    "level": "",
}

# An alarm stays this long after its detector went quiet: a detector that reports again and
# again (water that comes and goes) is one alarm. Shorter than any sensible siren delay.
HAZARD_HOLD = timedelta(minutes=3)


@dataclass
class Entity:
    entity_id: str
    platform: str
    state: str
    device_class: Optional[str] = None
    translation_key: Optional[str] = None
    unit: Optional[str] = None
    last_changed: Optional[datetime] = None
    area: Optional[str] = None
    name: Optional[str] = None
    unique_id: Optional[str] = None
    # Update entities only
    installed_version: Optional[str] = None
    latest_version: Optional[str] = None

    @property
    def domain(self) -> str:
        return self.entity_id.split(".", 1)[0]

    @property
    def available(self) -> bool:
        return self.state not in (UNAVAILABLE, UNKNOWN, "")

    def number(self) -> Optional[float]:
        try:
            return float(self.state)
        except (TypeError, ValueError):
            return None

    def timestamp(self) -> Optional[datetime]:
        if not self.available:
            return None
        try:
            return datetime.fromisoformat(self.state)
        except ValueError:
            return None


@dataclass
class Device:
    id: str
    name: str
    area: Optional[str] = None
    entities: List[Entity] = field(default_factory=list)

    def by_key(self, key: str) -> Optional[Entity]:
        for entity in self.entities:
            if entity.translation_key == key:
                return entity
        return None

    def with_class(self, domain: str, *classes: str) -> List[Entity]:
        return [e for e in self.entities if e.domain == domain and e.device_class in classes]

    def place(self, entity: Optional[Entity] = None) -> str:
        return (entity.area if entity and entity.area else None) or self.area or self.name


@dataclass
class Settings:
    replacement_lead_days: int = 182
    lifetime_years: int = 10
    test_interval_days: int = 365
    test_lead_days: int = 30
    battery_threshold: int = 20
    supply_threshold: int = 15
    window_delay_minutes: int = 15
    offline_minutes: int = 15
    nas_offline_minutes: int = 5
    monitored_platforms: Set[str] = field(default_factory=set)
    battery_excluded_platforms: Set[str] = field(default_factory=set)
    excluded_devices: Set[str] = field(default_factory=set)
    home_battery_entities: List[str] = field(default_factory=list)
    home_battery_warning: float = 45.0
    home_battery_alarm: float = 55.0
    rise_kelvin: float = 3.0
    rise_minutes: int = 10
    rise_min_temp: float = 28.0
    heat_warning: float = 40.0
    fire_temp: float = 50.0
    frost_heated: float = 10.0
    frost_unheated: float = 3.0
    humidity_threshold: float = 70.0
    humidity_hours: int = 12
    nas_cpu_warning: float = 90.0
    nas_hdd_warning: float = 55.0
    nas_ssd_warning: float = 70.0


@dataclass
class Room:
    """An area with its temperature sensor (the one chosen in the area settings)."""

    name: str
    sensor: Optional[Entity] = None
    heated: bool = True
    outdoor: bool = False
    hot: bool = False  # gets hot in summer (attic): no heat warning
    humidity: Optional[Entity] = None
    humid_hours: float = 0.0  # full hours in a row with a mean at or above the threshold


@dataclass
class Result:
    status: str
    messages: List[Dict[str, Any]]
    categories: List[Dict[str, Any]]
    counts: Dict[str, int]
    trigger_entities: List[str]


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _message(
    key: str,
    category: str,
    level: str,
    kind: str,
    title: str,
    detail: str,
    *,
    group: str,
    unit: str,
    device: Optional[Device] = None,
    entity: Optional[Entity] = None,
    area: Optional[str] = None,
    since: Optional[datetime] = None,
    due: Optional[date] = None,
    due_format: str = "day",
) -> Dict[str, Any]:
    return {
        "key": key,
        "category": category,
        "level": level,
        "kind": kind,
        "title": title,
        "detail": detail,
        "group": group,
        "unit": unit,
        "area": area if area is not None else (device.place(entity) if device else None),
        "device": device.name if device else None,
        "device_id": device.id if device else None,
        "entity_id": entity.entity_id if entity else None,
        "since": _iso(since),
        "due": due.isoformat() if due else None,
        "due_format": due_format,
    }


def _month(d: date) -> str:
    return f"{d.month:02d}/{d.year}"


def _fmt_number(value: float) -> str:
    text = f"{value:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


# --- hazards -------------------------------------------------------------------------------


def _hazards(
    devices: List[Device], now: datetime, active: Set[str], out: List[Dict[str, Any]]
) -> Dict[str, Set[str]]:
    """R1/R2: smoke, gas, CO and water detectors that report. Returns the detector devices.

    An alarm that was open (``active``) is held for a while after the detector went quiet.
    """
    detectors: Dict[str, Set[str]] = {SMOKE: set(), WATER: set()}
    seen: Set[Tuple[str, str]] = set()
    held: List[Tuple[Device, Entity]] = []

    def add(device: Device, entity: Entity, reporting: bool) -> None:
        category, label = HAZARD_CLASSES[entity.device_class or ""]
        place = device.place(entity)
        # A leak sensor may show up twice (e.g. Shelly + Matter): one message per room.
        dedupe = (entity.device_class or "", place)
        if dedupe in seen:
            return
        key = f"{entity.device_class}:{place}"
        if not reporting and key not in active:
            return
        seen.add(dedupe)
        out.append(
            _message(
                key,
                category,
                ALARM,
                entity.device_class or "",
                f"{label}: {place}",
                device.name if reporting else f"{device.name} · meldet gerade nicht mehr",
                group=f"{label} gemeldet",
                unit="Melder",
                device=device,
                entity=entity,
                since=entity.last_changed if reporting else None,
            )
        )

    for device in devices:
        for entity in device.entities:
            if entity.domain != "binary_sensor" or entity.device_class not in HAZARD_CLASSES:
                continue
            detectors[HAZARD_CLASSES[entity.device_class][0]].add(device.id)
            if entity.state == "on":
                add(device, entity, True)
            elif entity.last_changed and now - entity.last_changed < HAZARD_HOLD:
                held.append((device, entity))
    for device, entity in held:
        add(device, entity, False)
    return detectors


# --- detector maintenance -------------------------------------------------------------------


def _detector_age_days(device: Device, now: datetime) -> Optional[float]:
    days = device.by_key(TK_OPERATION_DAYS)
    if days is not None and days.number() is not None:
        return days.number()
    included = device.by_key(TK_INCLUSION)
    stamp = included.timestamp() if included else None
    if stamp is not None:
        return (now - stamp).total_seconds() / 86400
    return None


def _test_due(
    device: Device,
    key: str,
    kind: str,
    title: str,
    now: datetime,
    settings: Settings,
    out: List[Dict[str, Any]],
) -> None:
    entity = device.by_key(key)
    if entity is None:  # the integration does not offer it or it is disabled
        return
    place = device.place()
    last = entity.timestamp()
    if last is None:
        out.append(
            _message(
                f"{kind}:{device.id}",
                SMOKE,
                MAINTENANCE,
                kind,
                f"{title}: {place}",
                "noch kein Test erfasst",
                group=f"{title} fällig",
                unit="Rauchmelder",
                device=device,
            )
        )
        return
    due = (last + timedelta(days=settings.test_interval_days)).date()
    last_text = f"letzter Test {last.date().strftime('%d.%m.%Y')}"
    if due <= now.date():
        level = MAINTENANCE
    elif due - timedelta(days=settings.test_lead_days) <= now.date():
        level = UPCOMING
    else:
        return
    out.append(
        _message(
            f"{kind}:{device.id}",
            SMOKE,
            level,
            kind,
            f"{title}: {place}",
            last_text,
            group=f"{title} fällig" if level == MAINTENANCE else title,
            unit="Rauchmelder",
            device=device,
            due=due,
        )
    )


def _detector_maintenance(
    devices: List[Device],
    detector_ids: Set[str],
    now: datetime,
    settings: Settings,
    out: List[Dict[str, Any]],
) -> Optional[date]:
    """W1–W7 for smoke detectors. Returns the earliest replacement date."""
    earliest: Optional[date] = None
    lifetime_days = settings.lifetime_years * 365.25
    for device in devices:
        if device.id not in detector_ids:
            continue
        place = device.place()
        age = _detector_age_days(device, now)
        if age is not None:
            due = (now + timedelta(days=lifetime_days - age)).date()
            earliest = due if earliest is None or due < earliest else earliest
            years = f"{settings.lifetime_years} Jahre"
            if due <= now.date():
                level = MAINTENANCE
            elif due - timedelta(days=settings.replacement_lead_days) <= now.date():
                level = UPCOMING
            else:
                level = None
            if level:
                out.append(
                    _message(
                        f"replace:{device.id}",
                        SMOKE,
                        level,
                        "replace",
                        f"Rauchmelder tauschen: {place}",
                        f"{years} erreicht" if level == MAINTENANCE else f"erreicht {years}",
                        group="Rauchmelder tauschen",
                        unit="Rauchmelder",
                        device=device,
                        due=due,
                        due_format="month",
                    )
                )
        _test_due(device, TK_SMOKE_TEST, "smoke_test", "Funktionstest", now, settings, out)
        _test_due(device, TK_COMM_TEST, "comm_test", "Kommunikationstest", now, settings, out)

        faults = [
            text
            for key, text in TK_FAULTS.items()
            if (e := device.by_key(key)) is not None and e.state == "on"
        ]
        if faults:
            out.append(
                _message(
                    f"fault:{device.id}",
                    SMOKE,
                    WARNING,
                    "fault",
                    f"Rauchmelder gestört: {place}",
                    ", ".join(faults),
                    group="Rauchmelder gestört",
                    unit="Rauchmelder",
                    device=device,
                )
            )
        hot = device.by_key(TK_OVERHEATED)
        if hot is not None and hot.state == "on":
            out.append(
                _message(
                    f"overheated:{device.id}",
                    SMOKE,
                    WARNING,
                    "overheated",
                    f"Rauchmelder überhitzt: {place}",
                    "Der Melder meldet zu hohe Temperatur",
                    group="Rauchmelder überhitzt",
                    unit="Rauchmelder",
                    device=device,
                    entity=hot,
                    since=hot.last_changed,
                )
            )
        dirt = device.by_key(TK_DIRT)
        if dirt is not None and dirt.number() is not None and dirt.number() >= 50:
            out.append(
                _message(
                    f"dirt:{device.id}",
                    SMOKE,
                    MAINTENANCE,
                    "dirt",
                    f"Rauchmelder verschmutzt: {place}",
                    f"Verschmutzung {_fmt_number(dirt.number())} %",
                    group="Rauchmelder verschmutzt",
                    unit="Rauchmelder",
                    device=device,
                )
            )
    return earliest


# --- home battery ---------------------------------------------------------------------------


def _home_battery(
    entities: Dict[str, Entity], settings: Settings, out: List[Dict[str, Any]]
) -> Optional[Tuple[float, float]]:
    values = []
    for entity_id in settings.home_battery_entities:
        entity = entities.get(entity_id)
        value = entity.number() if entity else None
        if value is None:
            continue
        values.append(value)
        if value >= settings.home_battery_warning:
            level = ALARM if value >= settings.home_battery_alarm else WARNING
            out.append(
                _message(
                    f"home_battery:{entity_id}",
                    HOME_BATTERY,
                    level,
                    "home_battery",
                    "Hausakku zu heiß",
                    f"{_fmt_number(value)} °C",
                    group="Hausakku zu heiß",
                    unit="Sensoren",
                    entity=entity,
                    area=entity.area,
                    since=entity.last_changed,
                )
            )
    if not values:
        return None
    return min(values), max(values)


# --- room temperatures ----------------------------------------------------------------------


def _rise(
    history: List[Tuple[datetime, float]], value: float, now: datetime, minutes: int
) -> Tuple[float, int]:
    """Rise of ``value`` over the lowest value of the last ``minutes``, and since when."""
    start = now - timedelta(minutes=minutes)
    window = [(t, v) for t, v in history if t >= start]
    if not window:
        return 0.0, 0
    low_time, low = min(window, key=lambda p: (p[1], p[0]))
    return value - low, max(1, round((now - low_time).total_seconds() / 60))


def _temperatures(
    rooms: List[Room],
    history: Dict[str, List[Tuple[datetime, float]]],
    now: datetime,
    settings: Settings,
    out: List[Dict[str, Any]],
) -> int:
    """R3–R5 and R7. Returns the number of rooms checked."""
    # Smoke or an overheated detector in the same room confirms a fire suspicion.
    confirmed = {m["area"] for m in out if m["kind"] in ("smoke", "overheated") and m["area"]}
    checked = 0
    for room in rooms:
        sensor = room.sensor
        value = sensor.number() if sensor else None
        if room.outdoor or sensor is None or value is None:
            continue
        checked += 1
        temp = f"{_fmt_number(value)} °C"
        rise, minutes = _rise(history.get(sensor.entity_id, []), value, now, settings.rise_minutes)
        rising = rise >= settings.rise_kelvin and value >= settings.rise_min_temp
        rise_text = f"+{_fmt_number(rise)} K in {minutes} min · {temp}"

        def add(
            kind: str,
            level: str,
            title: str,
            detail: str,
            group: str,
            room: Room = room,
            sensor: Entity = sensor,
        ) -> None:
            out.append(
                _message(
                    f"{kind}:{room.name}",
                    TEMPERATURE,
                    level,
                    kind,
                    f"{title}: {room.name}",
                    detail,
                    group=group,
                    unit="Räume",
                    entity=sensor,
                    area=room.name,
                    since=sensor.last_changed,
                )
            )

        if value >= settings.fire_temp:
            add("fire", ALARM, "Brandverdacht", f"{temp} gemessen", "Brandverdacht")
        elif rising and room.name in confirmed:
            add("fire", ALARM, "Brandverdacht", rise_text, "Brandverdacht")
        elif rising:
            add("temp_rise", WARNING, "Temperaturanstieg", rise_text, "Temperaturanstieg")
        elif not room.hot and value >= settings.heat_warning:
            add("heat", WARNING, "Übertemperatur", temp, "Übertemperatur")
        limit = settings.frost_heated if room.heated else settings.frost_unheated
        if value < limit:
            add(
                "frost",
                WARNING,
                "Frostgefahr",
                f"{temp} · unter {_fmt_number(limit)} °C",
                "Frostgefahr",
            )
    return checked


def _humidity(rooms: List[Room], settings: Settings, out: List[Dict[str, Any]]) -> None:
    """R9: a heated room that stays damp for hours hints at a leak or mould."""
    for room in rooms:
        sensor = room.humidity
        value = sensor.number() if sensor else None
        if room.outdoor or not room.heated or sensor is None or value is None:
            continue
        if value < settings.humidity_threshold or room.humid_hours < settings.humidity_hours:
            continue
        out.append(
            _message(
                f"humid:{room.name}",
                WATER,
                WARNING,
                "humid",
                f"Feuchtigkeit hoch: {room.name}",
                f"{_fmt_number(value)} % · seit {int(room.humid_hours)} h über "
                f"{_fmt_number(settings.humidity_threshold)} %",
                group="Feuchtigkeit hoch",
                unit="Räume",
                entity=sensor,
                area=room.name,
            )
        )


# --- device faults --------------------------------------------------------------------------


def _short(entity: Entity, device: Device) -> str:
    """The problem's own name: "Wärmepumpe Störung" on device "Wärmepumpe" → "Störung"."""
    name = entity.name or entity.entity_id
    if name.startswith(device.name + " "):
        return name[len(device.name) + 1 :]
    return name


def _device_faults(
    devices: List[Device],
    detectors: Dict[str, Set[str]],
    settings: Settings,
    out: List[Dict[str, Any]],
) -> int:
    """R8: problem sensors that are on. Detectors report into their own category.

    Returns the number of (non-detector) devices with problem sensors.
    """
    checked = 0
    for device in devices:
        if device.id in settings.excluded_devices or device.id in detectors[SMOKE]:
            continue  # smoke detector faults come from the maintenance rules
        problems = device.with_class("binary_sensor", "problem")
        if not problems:
            continue
        is_water = device.id in detectors[WATER]
        if not is_water:
            checked += 1
        on = [p for p in problems if p.state == "on"]
        if not on:
            continue
        category = WATER if is_water else DEVICES
        out.append(
            _message(
                f"device_fault:{device.id}",
                category,
                WARNING,
                "water_fault" if is_water else "device_fault",
                f"Wassermelder gestört: {device.place()}" if is_water else device.name,
                ", ".join(_short(p, device) for p in on),
                group="Wassermelder gestört" if is_water else "Gerätestörung",
                unit="Geräte",
                device=device,
                entity=on[0],
                since=max((p.last_changed for p in on if p.last_changed), default=None),
            )
        )
    return checked


# --- NAS --------------------------------------------------------------------------------------


def _nas_key(entity: Entity) -> Optional[str]:
    if entity.platform not in NAS_PLATFORMS or not entity.unique_id or "_" not in entity.unique_id:
        return None
    return entity.unique_id.split("_", 1)[1]


def _nas_no_value(state: str) -> bool:
    text = state.strip().lower()
    return text in NAS_NO_VALUE or text.startswith(NAS_NO_VALUE_PREFIX)


def _nas_hot(
    out: List[Dict[str, Any]],
    active: Set[str],
    device: Device,
    entity: Entity,
    label: str,
    threshold: float,
    what: str,
    nas: str,
) -> None:
    """A NAS temperature at or above its threshold; it clears NAS_HYSTERESIS below it."""
    value = entity.number()
    if value is None or value <= 0:
        return
    msg_key = f"nas_temp:{entity.entity_id}"
    limit = threshold - NAS_HYSTERESIS if msg_key in active else threshold
    if value < limit:
        return
    out.append(
        _message(
            msg_key,
            DEVICES,
            WARNING,
            "nas_temperature",
            f"{label} zu heiß",
            f"{_fmt_number(value)} °C, Warnung ab {_fmt_number(threshold)} °C · {nas}",
            group=f"{what} zu heiß",
            unit="Meldungen",
            device=device,
            entity=entity,
            since=entity.last_changed,
        )
    )


def _nas_mqtt(
    devices: List[Device],
    settings: Settings,
    active: Set[str],
    out: List[Dict[str, Any]],
) -> Set[str]:
    """N2: temperatures of a NAS that reports over MQTT (ugreen2mqtt). Returns its device ids.

    Faults of disks, pools, volumes and fans are problem sensors there and reported as
    device faults; a NAS that stops sending turns unavailable and counts as unreachable.
    """
    found: Set[str] = set()
    for device in devices:
        if device.id in settings.excluded_devices:
            continue
        keyed: Dict[str, Entity] = {}
        for entity in device.entities:
            match = NAS_MQTT_RE.match(entity.unique_id or "") if entity.platform == "mqtt" else None
            if match:
                keyed[match.group(1)] = entity
        if not keyed:
            continue
        found.add(device.id)
        for key, entity in keyed.items():
            if not entity.available:
                continue
            if key == "cpu_temperature":
                _nas_hot(
                    out,
                    active,
                    device,
                    entity,
                    "NAS-CPU",
                    settings.nas_cpu_warning,
                    "NAS",
                    device.name,
                )
                continue
            match = NAS_MQTT_DISK_TEMP_RE.match(key)
            if not match:
                continue
            kind = keyed.get(f"{match.group(1)}_type")
            is_ssd = kind is not None and kind.state.lower() in NAS_SSD_TYPES
            threshold = settings.nas_ssd_warning if is_ssd else settings.nas_hdd_warning
            label = _short(entity, device)
            if label.endswith(" Temperatur"):
                label = label[: -len(" Temperatur")]
            _nas_hot(out, active, device, entity, label, threshold, "NAS-Platte", device.name)
    return found


def _nas(
    devices: List[Device],
    settings: Settings,
    active: Set[str],
    out: List[Dict[str, Any]],
) -> Tuple[int, Set[str], Set[str], Dict[str, Optional[datetime]]]:
    """N1: NAS temperatures (CPU, hard disks, SSDs) and the NAS's own health states.

    Returns (NAS checked, main device ids, part device ids, silent NAS → since). Disks,
    pools and volumes are devices of their own below the NAS; only the NAS itself counts for
    reachability. A NAS that cannot be read keeps its entities available and shows
    placeholders ("Invalid value: None", 0 °C): that is no fault of a disk but a NAS that
    delivers no data, which the reachability check reports.
    """
    keyed: Dict[str, Tuple[Device, Entity]] = {}
    for device in devices:
        if device.id in settings.excluded_devices:
            continue
        for entity in device.entities:
            key = _nas_key(entity)
            if key is not None and entity.unique_id:
                keyed[entity.unique_id] = (device, entity)
    if not keyed:
        return 0, set(), set(), {}

    mains: Dict[str, Device] = {}
    parts: Set[str] = set()
    for device, entity in keyed.values():
        key = _nas_key(entity) or ""
        if key == "cpu_temperature" or key in NAS_CODES:
            mains[device.id] = device
    for device, _entity in keyed.values():
        if device.id not in mains:
            parts.add(device.id)

    def sibling(entity: Entity, key: str) -> Optional[Entity]:
        prefix = (entity.unique_id or "").split("_", 1)[0]
        found = keyed.get(f"{prefix}_{key}")
        return found[1] if found and found[1].available else None

    def nas_name(entity: Entity) -> str:
        prefix = (entity.unique_id or "").split("_", 1)[0]
        for device in mains.values():
            if any((e.unique_id or "").startswith(prefix + "_") for e in device.entities):
                return device.name
        return "NAS"

    def hot(device: Device, entity: Entity, label: str, threshold: float, what: str) -> None:
        _nas_hot(out, active, device, entity, label, threshold, what, nas_name(entity))

    def vital(entity: Entity) -> Optional[bool]:
        """None: says nothing about the link; else whether it carries a real value."""
        key = _nas_key(entity) or ""
        if key == "cpu_temperature" or NAS_DISK_TEMP_RE.match(key):
            value = entity.number()
            return entity.available and value is not None and value > 0
        if NAS_PART_STATUS_RE.match(key) or key == "fan_status_overall":
            return entity.available and not _nas_no_value(entity.state)
        return None

    vitals: Dict[str, List[Entity]] = {}
    for _device, entity in keyed.values():
        if vital(entity) is not None:
            vitals.setdefault((entity.unique_id or "").split("_", 1)[0], []).append(entity)
    silent_prefixes = {p for p, group in vitals.items() if not any(vital(e) for e in group)}
    silent: Dict[str, Optional[datetime]] = {}
    for device in mains.values():
        for prefix in silent_prefixes:
            if any((e.unique_id or "").startswith(prefix + "_") for e in device.entities):
                silent[device.id] = max(
                    (e.last_changed for e in vitals[prefix] if e.last_changed), default=None
                )

    for device, entity in keyed.values():
        key = _nas_key(entity) or ""
        if not entity.available or (entity.unique_id or "").split("_", 1)[0] in silent_prefixes:
            continue
        if key == "cpu_temperature":
            hot(device, entity, "NAS-CPU", settings.nas_cpu_warning, "NAS")
            continue
        match = NAS_DISK_TEMP_RE.match(key)
        if match:
            part = match.group(1)
            kind = sibling(entity, f"{part}_type")
            label_entity = sibling(entity, f"{part}_label")
            label = label_entity.state if label_entity else device.name
            is_ssd = kind is not None and kind.state.lower() in NAS_SSD_TYPES
            threshold = settings.nas_ssd_warning if is_ssd else settings.nas_hdd_warning
            hot(device, entity, label, threshold, "NAS-Platte")
            continue
        match = NAS_PART_STATUS_RE.match(key)
        if match and _nas_no_value(entity.state):
            continue
        if match and entity.state.lower() not in NAS_OK:
            part = match.group(1)
            label_entity = sibling(entity, f"{part}_label")
            label = label_entity.state if label_entity else device.name
            what = "Zustand" if match.group(2) == "health" else "Status"
            out.append(
                _message(
                    f"nas_state:{entity.entity_id}",
                    DEVICES,
                    WARNING,
                    "nas_state",
                    f"{label}: {entity.state}",
                    f"{what} nicht normal · {nas_name(entity)}",
                    group="NAS-Speicher gestört",
                    unit="Meldungen",
                    device=device,
                    entity=entity,
                    since=entity.last_changed,
                )
            )
            continue
        if key == "fan_status_overall" and _nas_no_value(entity.state):
            continue
        if key == "fan_status_overall" and entity.state.lower() not in NAS_OK:
            out.append(
                _message(
                    f"nas_state:{entity.entity_id}",
                    DEVICES,
                    WARNING,
                    "nas_state",
                    f"NAS-Lüfter: {entity.state}",
                    f"Lüfter nicht normal · {device.name}",
                    group="NAS gestört",
                    unit="Meldungen",
                    device=device,
                    entity=entity,
                    since=entity.last_changed,
                )
            )
            continue
        if key in NAS_CODES and entity.state not in ("0", "0.0"):
            label, message_key = NAS_CODES[key]
            text = sibling(entity, message_key) if message_key else None
            out.append(
                _message(
                    f"nas_state:{entity.entity_id}",
                    DEVICES,
                    WARNING,
                    "nas_state",
                    f"NAS meldet {label}",
                    text.state if text else f"Statuscode {entity.state} · {device.name}",
                    group="NAS gestört",
                    unit="Meldungen",
                    device=device,
                    entity=entity,
                    since=entity.last_changed,
                )
            )
    return len(mains), set(mains), parts, silent


# --- official warnings and open windows ----------------------------------------------------


def _weather(
    devices: List[Device],
    rooms: List[Room],
    now: datetime,
    settings: Settings,
    out: List[Dict[str, Any]],
) -> Optional[Tuple[List[str], List[Entity]]]:
    """R10: an official warning while windows are open. None when no warning service exists.

    A window opened during a warning counts only after the delay (airing a room is no news);
    windows that were open when the warning began count at once.
    """
    entities = [e for d in devices for e in d.entities]
    by_uid = {e.unique_id: e for e in entities if e.unique_id}
    slots = [
        e
        for e in entities
        if e.platform in WARNING_PLATFORMS
        and e.domain == "binary_sensor"
        and e.translation_key == TK_WARNING
    ]
    if not slots:
        return None
    headlines: List[str] = []
    began: Optional[datetime] = None
    for slot in slots:
        if slot.state != "on":
            continue
        severity = by_uid.get(f"{slot.unique_id}-severity")
        if severity is not None and severity.state in QUIET_SEVERITIES:
            continue
        if slot.last_changed and (began is None or slot.last_changed < began):
            began = slot.last_changed
        headline = by_uid.get(f"{slot.unique_id}-headline")
        text = headline.state if headline is not None and headline.available else "Amtliche Warnung"
        if text not in headlines:
            headlines.append(text)
    outdoor = {r.name for r in rooms if r.outdoor}
    delay = timedelta(minutes=settings.window_delay_minutes)
    windows: List[Entity] = []
    reported: List[Entity] = []
    places: List[str] = []
    for device in devices:
        for e in device.entities:
            if e.domain != "binary_sensor" or e.device_class != "window" or e.state != "on":
                continue
            place = device.place(e)
            if place in outdoor:
                continue
            windows.append(e)
            if (
                e.last_changed is not None
                and now - e.last_changed < delay
                # Open before the warning (or restored with it at a restart): no waiting.
                and not (began is not None and e.last_changed <= began + WINDOW_GRACE)
            ):
                continue
            reported.append(e)
            if place not in places:
                places.append(place)
    if headlines and reported:
        count = len(reported)
        out.append(
            _message(
                "storm",
                WEATHER,
                WARNING,
                "storm",
                f"{headlines[0]}: {count} Fenster offen",
                ", ".join(places),
                group="Unwetter",
                unit="Warnungen",
                entity=reported[0],
                area=None,
                since=max((w.last_changed for w in reported if w.last_changed), default=None),
            )
        )
    return headlines, windows


# --- batteries ------------------------------------------------------------------------------


def _container_detail(device: Device) -> str:
    """A container's versions are image digests; the image and tag say more."""
    image = device.by_key(TK_CONTAINER_IMAGE)
    if image is None or not image.available:
        return "Neues Image verfügbar"
    return f"Neues Image für {image.state.rsplit('/', 1)[-1]}"


def _updates(devices: List[Device], settings: Settings, out: List[Dict[str, Any]]) -> int:
    """U1: one message per pending update. Returns the number of update entities checked.

    A version skipped in Home Assistant is off there and so not reported here either.
    Firmware and containers get their own kinds: many of them often get theirs together
    and would bury an update of Home Assistant in the same group.
    """
    checked = 0
    for device in devices:
        if device.id in settings.excluded_devices:
            continue
        for entity in device.entities:
            if entity.domain != "update":
                continue
            checked += 1
            if entity.state != "on":
                continue
            kind, group, unit = "update", "Updates", "verfügbar"
            if entity.device_class == "firmware":
                kind, group, unit = "firmware_update", "Firmware-Updates", "Geräte"
            elif (entity.latest_version or "").startswith(IMAGE_DIGEST):
                kind, group, unit = "container_update", "Container-Updates", "Container"
            if kind == "container_update":
                detail = _container_detail(device)
            elif entity.installed_version and entity.latest_version:
                detail = f"{entity.installed_version} → {entity.latest_version}"
            else:
                detail = entity.latest_version or "Update verfügbar"
            area = entity.area or device.area
            out.append(
                _message(
                    f"update:{entity.entity_id}",
                    UPDATES,
                    MAINTENANCE,
                    kind,
                    device.name,
                    f"{detail} · {area}" if area else detail,
                    group=group,
                    unit=unit,
                    device=device,
                    entity=entity,
                    area=area or "",
                )
            )
    return checked


def _batteries(
    devices: List[Device], settings: Settings, active: Set[str], out: List[Dict[str, Any]]
) -> int:
    """B1: one message per device whose battery is low. Returns the number of devices checked.

    An open warning (``active``) clears only above the threshold plus the hysteresis: weak
    batteries report values that jump.
    """
    checked = 0
    for device in devices:
        if device.id in settings.excluded_devices:
            continue
        candidates = [
            e
            for e in device.entities
            if e.device_class == "battery"
            and e.domain in ("sensor", "binary_sensor")
            and e.platform not in settings.battery_excluded_platforms
            and (e.domain == "binary_sensor" or e.unit == "%")
        ]
        if not candidates:
            continue
        checked += 1
        threshold = float(settings.battery_threshold)
        if f"battery:{device.id}" in active:
            threshold += BATTERY_HYSTERESIS
        low: Optional[Tuple[Entity, str]] = None
        for entity in candidates:
            if entity.domain == "sensor":
                value = entity.number()
                if value is not None and value < threshold:
                    low = (entity, f"Batterie {_fmt_number(value)} %")
                    break
            elif entity.state == "on":
                low = (entity, "Batterie schwach")
                break
        if low:
            entity, text = low
            out.append(
                _message(
                    f"battery:{device.id}",
                    BATTERIES,
                    WARNING,
                    "battery",
                    device.name,
                    text,
                    group="Batterie schwach",
                    unit="Geräte",
                    device=device,
                    entity=entity,
                )
            )
    return checked


# --- consumables ----------------------------------------------------------------------------


def _is_supply(entity: Entity) -> bool:
    if entity.domain != "sensor":
        return False
    key = entity.translation_key or ""
    if (entity.platform, key) in SUPPLY_PLATFORM_KEYS:
        return True
    # A sensor that is unavailable has no unit.
    return entity.unit in ("%", None) and bool(SUPPLY_KEY_RE.search(key))


def _supply_name(entity: Entity, device: Device) -> str:
    """ "HP OfficeJet black cartridge" on device "HP OfficeJet" → "Schwarz"."""
    words = [SUPPLY_WORDS.get(w.lower(), w) for w in _short(entity, device).split()]
    return " ".join(w for w in words if w) or "Patrone"


def _supplies(
    devices: List[Device], settings: Settings, active: Set[str], out: List[Dict[str, Any]]
) -> Tuple[int, Optional[Tuple[str, float]]]:
    """V1: one message per cartridge that runs low. Returns their number and the lowest one.

    Maintenance, not a warning: there is time to buy a new one. A printer that is switched
    off reports nothing; an open message (``active``) stays until it reports a level again.
    """
    checked = 0
    lowest: Optional[Tuple[str, float]] = None
    for device in devices:
        if device.id in settings.excluded_devices:
            continue
        for entity in device.entities:
            if not _is_supply(entity):
                continue
            checked += 1
            name = _supply_name(entity, device)
            key = f"supply:{entity.entity_id}"
            value = entity.number() if entity.available else None
            if value is not None and value < 0:
                value = None  # printers report an unknown level as a negative number
            if value is None:
                if key not in active:
                    continue
                detail = f"{name} knapp"
            else:
                if lowest is None or value < lowest[1]:
                    lowest = (name, value)
                threshold = float(settings.supply_threshold)
                if key in active:
                    threshold += SUPPLY_HYSTERESIS
                if value >= threshold:
                    continue
                detail = f"{name} {_fmt_number(value)} %"
            out.append(
                _message(
                    key,
                    SUPPLIES,
                    MAINTENANCE,
                    "supply",
                    device.name,
                    detail,
                    group="Verbrauchsmaterial knapp",
                    unit="Patronen",
                    device=device,
                    entity=entity,
                )
            )
    return checked, lowest


# --- reachability ---------------------------------------------------------------------------


def _offline_since(device: Device) -> Tuple[bool, Optional[datetime]]:
    """Connectivity sensors decide when the device has one; else all entities unavailable."""
    links = device.with_class("binary_sensor", "connectivity")
    if links:
        down = [e for e in links if e.state != "on"]
        if not down:
            return False, None
        return True, max((e.last_changed for e in down if e.last_changed), default=None)
    states = [e for e in device.entities]
    if not states or any(e.state != UNAVAILABLE for e in states):
        return False, None
    return True, max((e.last_changed for e in states if e.last_changed), default=None)


def _reachability(
    devices: List[Device],
    detector_ids: Set[str],
    home_battery_devices: Set[str],
    now: datetime,
    settings: Settings,
    out: List[Dict[str, Any]],
    always: Optional[Set[str]] = None,
    skip: Optional[Set[str]] = None,
    known_offline: Optional[Dict[str, datetime]] = None,
    silent: Optional[Dict[str, Optional[datetime]]] = None,
    delays: Optional[Dict[str, int]] = None,
) -> Tuple[int, int]:
    """E1. Returns (monitored, offline).

    ``always``: devices checked whatever their integration (a NAS); ``skip``: devices that
    go offline together with another one (its disks and volumes). ``known_offline``: since
    when devices already reported have been away; a restart of Home Assistant resets
    ``last_changed``, which would start the delay again. ``silent``: devices that are
    available but deliver no data (id → since); ``delays``: minutes for devices with a delay
    of their own.
    """
    silent = silent or {}
    delays = delays or {}
    known_offline = known_offline or {}
    always = always or set()
    skip = skip or set()
    monitored = offline = 0
    for device in devices:
        if device.id in settings.excluded_devices or not device.entities or device.id in skip:
            continue
        important = (
            device.id in detector_ids
            or device.id in always
            or any(e.domain in ALWAYS_MONITORED_DOMAINS for e in device.entities)
        )
        selected = any(e.platform in settings.monitored_platforms for e in device.entities)
        if not (important or selected or device.id in home_battery_devices):
            continue
        monitored += 1
        down, since = _offline_since(device)
        no_data = not down and device.id in silent
        if no_data:
            down, since = True, silent[device.id]
        limit = timedelta(minutes=delays.get(device.id, settings.offline_minutes))
        if device.id in known_offline:
            known = known_offline[device.id]
            since = min(since, known) if since else known
        if not down or (since is not None and now - since < limit):
            continue
        offline += 1
        is_camera = any(e.domain == "camera" for e in device.entities)
        what = "Kamera" if is_camera else ("Melder" if device.id in detector_ids else "Gerät")
        problem = "NAS liefert keine Daten" if no_data else f"{what} nicht erreichbar"
        out.append(
            _message(
                f"offline:{device.id}",
                CONNECTIVITY,
                WARNING,
                "offline",
                device.name,
                f"{problem} · {device.place()}" if device.area else problem,
                group="Nicht erreichbar",
                unit="Geräte",
                device=device,
                since=since,
            )
        )
    return monitored, offline


# --- summary --------------------------------------------------------------------------------


def _worst(messages: Iterable[Dict[str, Any]]) -> str:
    level = OK
    for message in messages:
        if _RANK[message["level"]] > _RANK[level]:
            level = message["level"]
    return level


def _places(messages: List[Dict[str, Any]]) -> str:
    places: List[str] = []
    for message in messages:
        if message["area"] and message["area"] not in places:
            places.append(message["area"])
    return ", ".join(places)


def _tile(
    category: str, label: str, icon: str, messages: List[Dict[str, Any]], value: str, detail: str
) -> Dict[str, Any]:
    own = [m for m in messages if m["category"] == category]
    worst = _worst(own)
    # Tiles turn orange or red only for alarms and warnings; maintenance tints the icon.
    state = worst if worst in (ALARM, WARNING) else ("info" if worst != OK else OK)
    return {
        "key": category,
        "label": label,
        "icon": icon,
        "state": state,
        "value": value,
        "detail": detail,
        "count": sum(1 for m in own if m["level"] != UPCOMING),
    }


def _physical_count(devices: List[Device], ids: Set[str]) -> int:
    """Detectors, counting a device that two integrations show (e.g. Shelly + Matter) once.

    Per room, the integration with the most detectors there gives the count.
    """
    per_place: Dict[str, Dict[str, int]] = {}
    for device in devices:
        if device.id not in ids:
            continue
        platform = next(
            (e.platform for e in device.entities if e.device_class in HAZARD_CLASSES), ""
        )
        counts = per_place.setdefault(device.place(), {})
        counts[platform] = counts.get(platform, 0) + 1
    return sum(max(counts.values()) for counts in per_place.values())


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def analyse(
    devices: List[Device],
    now: datetime,
    settings: Settings,
    rooms: Optional[List[Room]] = None,
    history: Optional[Dict[str, List[Tuple[datetime, float]]]] = None,
    active: Optional[Set[str]] = None,
    known_offline: Optional[Dict[str, datetime]] = None,
) -> Result:
    """``active``: keys of the messages open before this run (for hysteresis).

    ``known_offline``: devices already reported offline (id → since), kept over restarts.
    """
    messages: List[Dict[str, Any]] = []
    entities = {e.entity_id: e for d in devices for e in d.entities}
    rooms = rooms or []

    detectors = _hazards(devices, now, active or set(), messages)
    replacement = _detector_maintenance(devices, detectors[SMOKE], now, settings, messages)
    rooms_checked = _temperatures(rooms, history or {}, now, settings, messages)
    _humidity(rooms, settings, messages)
    fault_devices = _device_faults(devices, detectors, settings, messages)
    nas_count, nas_mains, nas_parts, nas_silent = _nas(devices, settings, active or set(), messages)
    # Counted among the devices with problem sensors already.
    nas_mains = nas_mains | _nas_mqtt(devices, settings, active or set(), messages)
    fault_devices += nas_count
    weather = _weather(devices, rooms, now, settings, messages)
    temps = _home_battery(entities, settings, messages)
    battery_devices = _batteries(devices, settings, active or set(), messages)
    supply_count, supply_lowest = _supplies(devices, settings, active or set(), messages)
    update_entities = _updates(devices, settings, messages)
    home_battery_devices = {
        d.id for d in devices for e in d.entities if e.entity_id in settings.home_battery_entities
    }
    monitored, offline = _reachability(
        devices,
        detectors[SMOKE] | detectors[WATER],
        home_battery_devices,
        now,
        settings,
        messages,
        always=nas_mains,
        skip=nas_parts,
        known_offline=known_offline,
        silent=nas_silent,
        delays={device_id: settings.nas_offline_minutes for device_id in nas_mains},
    )
    # Updates after the maintenance of the detectors; containers and firmware last.
    order = {"update": 1, "container_update": 2, "firmware_update": 3}
    messages.sort(
        key=lambda m: (
            -_RANK[m["level"]],
            order.get(m["kind"], 0),
            m["due"] or "",
            m["title"],
        )
    )

    def hazard_tile(category: str, label: str, icon: str) -> Dict[str, Any]:
        total = _physical_count(devices, detectors[category])
        alarms = [m for m in messages if m["category"] == category and m["level"] == ALARM]
        warnings = [m for m in messages if m["category"] == category and m["level"] == WARNING]
        if alarms:
            value, detail = _places(alarms), "Alarm"
        elif warnings:
            value, detail = (
                _plural(len(warnings), "Melder gestört", "Melder gestört"),
                _places(warnings),
            )
        else:
            value = f"{total} Melder ok" if total else "keine Melder"
            detail = "keine Meldung"
        if category == SMOKE and not alarms and replacement is not None:
            detail = f"Tausch ab {_month(replacement)}"
        return _tile(category, label, icon, messages, value, detail)

    categories = [
        hazard_tile(SMOKE, "Rauch", "mdi:smoke-detector"),
        hazard_tile(WATER, "Wasser", "mdi:water"),
    ]
    if rooms_checked:
        own = [m for m in messages if m["category"] == TEMPERATURE]
        acute = [m for m in own if m["level"] in (ALARM, WARNING)]
        categories.append(
            _tile(
                TEMPERATURE,
                "Temperatur",
                "mdi:thermometer",
                messages,
                _places(acute) if acute else "normal",
                acute[0]["detail"]
                if len(acute) == 1
                else (
                    _plural(len(acute), "Meldung", "Meldungen")
                    if acute
                    else f"{rooms_checked} Räume überwacht"
                ),
            )
        )
    if temps is not None:
        low, high = temps
        span = _fmt_number(high) if low == high else f"{_fmt_number(low)}–{_fmt_number(high)}"
        categories.append(
            _tile(
                HOME_BATTERY,
                "Hausakku",
                "mdi:home-battery",
                messages,
                f"{_fmt_number(high)} °C",
                f"Temperatur {span} °C",
            )
        )
    weak = sum(1 for m in messages if m["category"] == BATTERIES)
    categories.append(
        _tile(
            BATTERIES,
            "Batterien",
            "mdi:battery-heart-variant",
            messages,
            f"{weak} schwach" if weak else "alle ok",
            f"{battery_devices} überwacht",
        )
    )
    if supply_count:
        short = sum(1 for m in messages if m["category"] == SUPPLIES)
        categories.append(
            _tile(
                SUPPLIES,
                "Drucker",
                "mdi:printer",
                messages,
                f"{short} knapp" if short else "alles ok",
                f"{supply_lowest[0]} {_fmt_number(supply_lowest[1])} %"
                if supply_lowest
                else f"{supply_count} überwacht",
            )
        )
    offline_msgs = [m for m in messages if m["category"] == CONNECTIVITY]
    categories.append(
        _tile(
            CONNECTIVITY,
            "Erreichbar",
            "mdi:lan-connect",
            messages,
            f"{offline} offline" if offline else "alle online",
            (_places(offline_msgs) or f"{monitored} Geräte") if offline else f"{monitored} Geräte",
        )
    )

    if fault_devices:
        faults = [m for m in messages if m["category"] == DEVICES]
        categories.append(
            _tile(
                DEVICES,
                "Geräte",
                "mdi:washing-machine",
                messages,
                _plural(len(faults), "Störung", "Störungen") if faults else "alle ok",
                faults[0]["title"] if len(faults) == 1 else f"{fault_devices} überwacht",
            )
        )
    if weather is not None:
        headlines, windows = weather
        open_text = _plural(len(windows), "Fenster offen", "Fenster offen")
        categories.append(
            _tile(
                WEATHER,
                "Wetter",
                "mdi:weather-lightning-rainy",
                messages,
                headlines[0] if headlines else "keine Warnung",
                (open_text if windows else "alle Fenster zu")
                if headlines
                else (open_text if windows else "Fenster zu"),
            )
        )

    if update_entities:
        pending = [m for m in messages if m["category"] == UPDATES]
        categories.append(
            _tile(
                UPDATES,
                "Updates",
                "mdi:package-up",
                messages,
                f"{len(pending)} verfügbar" if pending else "alles aktuell",
                pending[0]["title"] if len(pending) == 1 else f"{update_entities} überwacht",
            )
        )

    counts = {level: sum(1 for m in messages if m["level"] == level) for level in LEVELS}
    status = _worst(m for m in messages if m["level"] != UPCOMING)
    triggers = (
        sorted(
            e.entity_id
            for d in devices
            for e in d.entities
            if e.domain == "binary_sensor" and e.device_class in HAZARD_CLASSES
        )
        + list(settings.home_battery_entities)
        + sorted(r.sensor.entity_id for r in rooms if r.sensor is not None and not r.outdoor)
        + sorted(
            e.entity_id
            for d in devices
            for e in d.entities
            if e.domain == "binary_sensor"
            and (
                e.device_class in ("window", "problem")
                or (e.platform in WARNING_PLATFORMS and e.translation_key == TK_WARNING)
            )
        )
    )
    return Result(status, messages, categories, counts, triggers)
