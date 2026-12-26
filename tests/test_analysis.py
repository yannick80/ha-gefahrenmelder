"""Rules of the pure analysis, without Home Assistant."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from custom_components.gefahrenmelder.analysis import (
    ALARM,
    MAINTENANCE,
    OK,
    UPCOMING,
    WARNING,
    Device,
    Entity,
    Settings,
    analyse,
)

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
HOUR_AGO = NOW - timedelta(hours=1)


def ent(entity_id, state, platform="hcu", dc=None, tk=None, unit=None, changed=HOUR_AGO, area=None):
    return Entity(entity_id, platform, str(state), dc, tk, unit, changed, area)


def detector(dev_id="d1", area="Küche", smoke="off", **keys):
    entities = [ent(f"binary_sensor.{dev_id}_smoke", smoke, dc="smoke")]
    for key, value in keys.items():
        domain = "binary_sensor" if value in ("on", "off") else "sensor"
        entities.append(ent(f"{domain}.{dev_id}_{key}", value, tk=key))
    return Device(dev_id, f"Rauchmelder {area}", area, entities)


def settings(**kw):
    return Settings(**kw)


def kinds(result, level=None):
    return [m["kind"] for m in result.messages if level is None or m["level"] == level]


def tile(result, key):
    return next(t for t in result.categories if t["key"] == key)


# --- hazards ---------------------------------------------------------------------------------


def test_quiet_house_is_ok():
    result = analyse([detector()], NOW, settings())
    assert result.status == OK
    assert result.messages == []
    assert tile(result, "rauch")["value"] == "1 Melder ok"
    assert tile(result, "rauch")["state"] == OK


def test_smoke_is_an_alarm_with_the_room():
    result = analyse([detector(smoke="on")], NOW, settings())
    assert result.status == ALARM
    (message,) = result.messages
    assert message["title"] == "Rauch: Küche"
    assert message["since"] == HOUR_AGO.isoformat()
    assert tile(result, "rauch")["state"] == ALARM
    assert tile(result, "rauch")["value"] == "Küche"


def test_leak_seen_by_two_integrations_is_one_message_and_one_detector():
    shelly = Device("s", "Flood", "Bad", [ent("binary_sensor.s", "on", "shelly", "moisture")])
    matter = Device(
        "m", "Flood (Matter)", "Bad", [ent("binary_sensor.m", "on", "matter", "moisture")]
    )
    other = Device(
        "o", "Flood Keller", "Keller", [ent("binary_sensor.o", "off", "shelly", "moisture")]
    )
    result = analyse([shelly, matter, other], NOW, settings())
    assert kinds(result) == ["moisture"]
    assert tile(result, "wasser")["value"] == "Bad"
    quiet = analyse(
        [
            Device("m", "x", "Bad", [ent("binary_sensor.m", "off", "matter", "moisture")]),
            Device("s", "y", "Bad", [ent("binary_sensor.s", "off", "shelly", "moisture")]),
            other,
        ],
        NOW,
        settings(),
    )
    assert tile(quiet, "wasser")["value"] == "2 Melder ok"


def test_detectors_are_triggers():
    result = analyse([detector()], NOW, settings(home_battery_entities=["sensor.cell"]))
    assert result.trigger_entities == ["binary_sensor.d1_smoke", "sensor.cell"]


# --- detector maintenance ---------------------------------------------------------------------


def test_replacement_shows_up_within_the_lead_time():
    # 10 years = 3652.5 days; 3500 days old → due in ~152 days, inside the 182-day lead
    result = analyse([detector(operation_days="3500")], NOW, settings())
    (message,) = result.messages
    assert (message["kind"], message["level"]) == ("replace", UPCOMING)
    assert message["due_format"] == "month"
    assert message["due"] == "2027-05-18"
    assert result.status == OK  # upcoming work does not change the status
    assert tile(result, "rauch")["detail"] == "Tausch ab 05/2027"
    assert tile(result, "rauch")["state"] == "info"


def test_replacement_lead_is_configurable():
    result = analyse([detector(operation_days="3500")], NOW, settings(replacement_lead_days=90))
    assert result.messages == []


def test_replacement_overdue_is_maintenance():
    result = analyse([detector(operation_days="3700")], NOW, settings())
    assert kinds(result, MAINTENANCE) == ["replace"]
    assert result.status == MAINTENANCE


def test_age_falls_back_to_the_inclusion_date():
    result = analyse([detector(inclusion_timestamp="2016-11-01T00:00:00+00:00")], NOW, settings())
    assert kinds(result, MAINTENANCE) == ["replace"]


def test_smoke_test_never_recorded_is_due():
    result = analyse([detector(last_smoke_test_timestamp="unknown")], NOW, settings())
    (message,) = result.messages
    assert message["kind"] == "smoke_test"
    assert message["level"] == MAINTENANCE
    assert message["detail"] == "noch kein Test erfasst"
    assert message["group"] == "Funktionstest fällig"


def test_smoke_test_overdue_upcoming_and_fine():
    overdue = analyse(
        [detector(last_smoke_test_timestamp="2025-11-29T14:06:53+00:00")], NOW, settings()
    )
    assert overdue.messages[0]["level"] == MAINTENANCE
    assert overdue.messages[0]["detail"] == "letzter Test 29.11.2025"
    soon = analyse(
        [detector(last_smoke_test_timestamp="2026-01-01T10:00:00+00:00")], NOW, settings()
    )
    assert soon.messages[0]["level"] == UPCOMING
    fine = analyse(
        [detector(last_smoke_test_timestamp="2026-06-01T13:16:14+00:00")], NOW, settings()
    )
    assert fine.messages == []


def test_missing_test_entity_means_no_message():
    assert analyse([detector()], NOW, settings()).messages == []


def test_communication_test_is_its_own_kind():
    result = analyse(
        [detector(last_communication_test_timestamp="2025-06-01T00:00:00+00:00")], NOW, settings()
    )
    assert kinds(result) == ["comm_test"]


def test_faults_overheating_and_dirt():
    result = analyse(
        [
            detector(
                chamber_degraded="on", co_pro_faulty="on", device_overheated="on", dirt_level="62.5"
            )
        ],
        NOW,
        settings(),
    )
    by_kind = {m["kind"]: m for m in result.messages}
    assert by_kind["fault"]["level"] == WARNING
    assert by_kind["fault"]["detail"] == "Messkammer verschlissen, Prozessor defekt"
    assert by_kind["overheated"]["level"] == WARNING
    assert by_kind["dirt"]["detail"] == "Verschmutzung 62,5 %"
    assert tile(result, "rauch")["value"] == "2 Melder gestört"


# --- home battery -----------------------------------------------------------------------------


def test_home_battery_levels_and_tile():
    def run(value):
        dev = Device(
            "hb",
            "Akku",
            "Keller",
            [ent("sensor.cell", value, "alphaess", "temperature", unit="°C")],
        )
        return analyse([dev], NOW, settings(home_battery_entities=["sensor.cell"]))

    assert run("18").messages == []
    assert tile(run("18"), "hausakku")["value"] == "18 °C"
    assert run("47").messages[0]["level"] == WARNING
    assert run("56").messages[0]["level"] == ALARM


def test_no_home_battery_no_tile():
    assert [t["key"] for t in analyse([], NOW, settings()).categories] == [
        "rauch",
        "wasser",
        "batterien",
        "erreichbarkeit",
    ]


# --- batteries --------------------------------------------------------------------------------


def test_low_battery_percent_and_flag():
    dimmer = Device(
        "h", "Dimmer Kinderzimmer", "Kind", [ent("sensor.h_bat", "4", "hue", "battery", unit="%")]
    )
    hmip = Device("t", "Thermostat", "Bad", [ent("binary_sensor.t_low", "on", "hcu", "battery")])
    fine = Device("f", "Fenster", "Bad", [ent("sensor.f_bat", "80", "zha", "battery", unit="%")])
    result = analyse([dimmer, hmip, fine], NOW, settings(battery_threshold=20))
    assert sorted(m["detail"] for m in result.messages) == ["Batterie 4 %", "Batterie schwach"]
    assert tile(result, "batterien")["value"] == "2 schwach"
    assert tile(result, "batterien")["detail"] == "3 überwacht"


def test_battery_exclusions():
    phone = Device(
        "p", "Handy", None, [ent("sensor.p_bat", "5", "mobile_app", "battery", unit="%")]
    )
    excluded = Device(
        "x", "Fernbedienung", None, [ent("sensor.x_bat", "5", "zha", "battery", unit="%")]
    )
    volts = Device("v", "Sensor", None, [ent("sensor.v_bat", "2.9", "zha", "battery", unit="V")])
    result = analyse(
        [phone, excluded, volts],
        NOW,
        settings(battery_excluded_platforms={"mobile_app"}, excluded_devices={"x"}),
    )
    assert result.messages == []
    assert tile(result, "batterien")["detail"] == "0 überwacht"


# --- consumables ------------------------------------------------------------------------------


def printer(black="60", yellow="30", dev_id="p"):
    name = "HP OfficeJet"
    entities = [
        Entity(
            f"sensor.{dev_id}_black",
            "ipp",
            black,
            None,
            "marker",
            "%",
            name=f"{name} black cartridge",
        ),
        Entity(
            f"sensor.{dev_id}_yellow",
            "ipp",
            yellow,
            None,
            "marker",
            "%",
            name=f"{name} yellow cartridge",
        ),
        Entity(f"sensor.{dev_id}_state", "ipp", "idle", "enum", "printer", name=name),
    ]
    return Device(dev_id, name, "Büro", entities)


def test_low_cartridge_is_maintenance_with_its_colour():
    fine = analyse([printer()], NOW, settings())
    assert fine.messages == []
    assert tile(fine, "verbrauchsmaterial")["value"] == "alles ok"
    assert tile(fine, "verbrauchsmaterial")["label"] == "Drucker"
    assert tile(fine, "verbrauchsmaterial")["detail"] == "Gelb 30 %"

    low = analyse([printer(yellow="10")], NOW, settings())
    (message,) = low.messages
    assert (message["level"], message["kind"]) == ("wartung", "supply")
    assert (message["title"], message["detail"]) == ("HP OfficeJet", "Gelb 10 %")
    assert message["key"] == "supply:sensor.p_yellow"
    assert tile(low, "verbrauchsmaterial")["value"] == "1 knapp"
    assert tile(low, "verbrauchsmaterial")["state"] == "info"
    assert low.status == "wartung"


def test_cartridge_threshold_hysteresis_and_exclusion():
    assert analyse([printer(yellow="20")], NOW, settings(supply_threshold=25)).messages != []
    key = {"supply:sensor.p_yellow"}
    assert analyse([printer(yellow="15")], NOW, settings(), active=key).messages != []
    assert analyse([printer(yellow="20")], NOW, settings(), active=key).messages == []
    excluded = analyse([printer(yellow="5")], NOW, settings(excluded_devices={"p"}))
    assert excluded.messages == []
    assert "verbrauchsmaterial" not in [t["key"] for t in excluded.categories]


def test_printer_switched_off_keeps_an_open_message_and_opens_none():
    off = printer(black="unavailable", yellow="unavailable")
    assert analyse([off], NOW, settings()).messages == []
    held = analyse([off], NOW, settings(), active={"supply:sensor.p_yellow"})
    assert [m["detail"] for m in held.messages] == ["Gelb knapp"]
    assert tile(held, "verbrauchsmaterial")["detail"] == "2 überwacht"
    unknown = analyse([printer(yellow="-2")], NOW, settings())
    assert unknown.messages == []


def test_toner_of_other_integrations_is_found_by_its_key():
    laser = Device(
        "b",
        "Laser",
        None,
        [
            ent("sensor.b_toner", "8", "brother", tk="black_toner_remaining", unit="%"),
            ent("sensor.b_pages", "8", "brother", tk="page_counter"),
            ent("sensor.b_link", "8", "zha", tk="linkquality", unit="%"),
        ],
    )
    result = analyse([laser], NOW, settings())
    assert [m["entity_id"] for m in result.messages] == ["sensor.b_toner"]
    assert tile(result, "verbrauchsmaterial")["value"] == "1 knapp"


# --- reachability -----------------------------------------------------------------------------


def test_offline_by_connectivity_sensor_after_the_delay():
    def cam(changed):
        return Device(
            "c",
            "Kamera Hof",
            "Aussen",
            [
                ent("camera.hof", "idle", "arlo"),
                ent("binary_sensor.hof_conn", "off", "arlo", "connectivity", changed=changed),
            ],
        )

    late = analyse([cam(NOW - timedelta(minutes=20))], NOW, settings(offline_minutes=15))
    assert kinds(late) == ["offline"]
    assert late.messages[0]["detail"] == "Kamera nicht erreichbar · Aussen"
    early = analyse([cam(NOW - timedelta(minutes=5))], NOW, settings(offline_minutes=15))
    assert early.messages == []
    assert tile(early, "erreichbarkeit")["value"] == "alle online"


def test_offline_when_all_entities_unavailable_only_for_monitored_integrations():
    def thermo(platform):
        return Device(
            "z",
            "Thermometer",
            "Keller",
            [
                ent("sensor.z_t", "unavailable", platform, "temperature"),
                ent("sensor.z_b", "unavailable", platform, "battery", unit="%"),
            ],
        )

    assert kinds(analyse([thermo("zha")], NOW, settings(monitored_platforms={"zha"}))) == [
        "offline"
    ]
    tv = analyse([thermo("androidtv")], NOW, settings(monitored_platforms={"zha"}))
    assert tv.messages == []
    assert tile(tv, "erreichbarkeit")["detail"] == "0 Geräte"


def test_known_outage_is_reported_at_once_after_a_restart():
    def thermo(state, changed):
        return Device(
            "z", "Thermometer", "Keller", [ent("sensor.z_t", state, "zha", changed=changed)]
        )

    opts = settings(monitored_platforms={"zha"}, offline_minutes=15)
    restarted = NOW - timedelta(minutes=2)
    since = NOW - timedelta(hours=9)
    assert analyse([thermo("unavailable", restarted)], NOW, opts).messages == []
    (message,) = analyse(
        [thermo("unavailable", restarted)], NOW, opts, known_offline={"z": since}
    ).messages
    assert message["kind"] == "offline"
    assert message["since"] == since.isoformat()
    back = analyse([thermo("21", restarted)], NOW, opts, known_offline={"z": since})
    assert back.messages == []


def test_detectors_are_always_monitored():
    dev = detector(smoke="unavailable")
    dev.entities.append(ent("binary_sensor.d1_conn", "off", dc="connectivity", tk="unreach"))
    result = analyse([dev], NOW, settings())
    assert kinds(result) == ["offline"]
    assert result.messages[0]["detail"] == "Melder nicht erreichbar · Küche"


def test_partly_available_device_is_online():
    dev = Device(
        "z",
        "Thermometer",
        "Keller",
        [
            ent("sensor.z_t", "21", "zha", "temperature"),
            ent("sensor.z_b", "unavailable", "zha", "battery", unit="%"),
        ],
    )
    assert analyse([dev], NOW, settings(monitored_platforms={"zha"})).messages == []


# --- updates ---------------------------------------------------------------------------------


def upd(dev_id, name, state="on", area=None, dc=None, old="1.0", new="1.1"):
    entity = ent(f"update.{dev_id}", state, "shelly", dc)
    entity.installed_version, entity.latest_version = old, new
    return Device(dev_id, name, area, [entity])


def test_updates_are_listed_after_the_maintenance():
    devices = [
        upd("t1", "Thermostat Bad", area="Bad", dc="firmware"),
        upd("core", "Home Assistant Core"),
        upd("hacs", "Karte", state="off"),
        upd("gone", "Display", state="unavailable", dc="firmware"),
        detector(last_smoke_test_timestamp="unknown"),
    ]
    result = analyse(devices, NOW, settings())
    assert kinds(result) == ["smoke_test", "update", "firmware_update"]
    assert result.status == MAINTENANCE
    core, thermostat = result.messages[1:]
    assert (core["title"], core["detail"], core["area"]) == ("Home Assistant Core", "1.0 → 1.1", "")
    assert thermostat["detail"] == "1.0 → 1.1 · Bad"
    assert tile(result, "updates")["value"] == "2 verfügbar"
    assert tile(result, "updates")["detail"] == "4 überwacht"
    assert tile(result, "updates")["state"] == "info"


def test_container_updates_show_the_image_instead_of_digests():
    def container(name, image):
        device = upd(name, name, area="Büro", old="sha256:93e3e123c925", new="sha256:31744e294887")
        if image:
            device.entities.append(ent(f"sensor.{name}_image", image, "portainer", tk="image"))
        return device

    devices = [
        upd("t1", "Thermostat", dc="firmware"),
        container("dashcast", "ghcr.io/someone/dashcast:latest"),
        container("influxdb", "influxdb:2"),
        container("plain", None),
        upd("core", "Home Assistant Core"),
    ]
    result = analyse(devices, NOW, settings())
    assert kinds(result) == ["update"] + ["container_update"] * 3 + ["firmware_update"]
    assert [m["detail"] for m in result.messages[1:4]] == [
        "Neues Image für dashcast:latest · Büro",
        "Neues Image für influxdb:2 · Büro",
        "Neues Image verfügbar · Büro",
    ]
    assert result.messages[1]["group"] == "Container-Updates"


def test_updates_tile_without_pending_updates_and_exclusion():
    quiet = analyse([upd("core", "Core", state="off")], NOW, settings())
    assert quiet.status == OK
    assert tile(quiet, "updates")["value"] == "alles aktuell"
    excluded = analyse([upd("core", "Core")], NOW, settings(excluded_devices={"core"}))
    assert excluded.messages == []
    assert "updates" not in [t["key"] for t in excluded.categories]
    unknown = analyse([upd("core", "Core", old=None, new=None)], NOW, settings())
    assert unknown.messages[0]["detail"] == "Update verfügbar"


# --- order and counts -------------------------------------------------------------------------


def test_messages_sorted_by_level_and_counted():
    devices = [
        detector("a", "Flur", smoke="on", last_smoke_test_timestamp="unknown"),
        Device("h", "Dimmer", "Kind", [ent("sensor.h_bat", "4", "hue", "battery", unit="%")]),
        detector("b", "Keller", operation_days="3500"),
    ]
    result = analyse(devices, NOW, settings())
    assert [m["level"] for m in result.messages] == [ALARM, WARNING, MAINTENANCE, UPCOMING]
    assert result.counts == {"alarm": 1, "warnung": 1, "wartung": 1, "demnaechst": 1}


# --- room temperatures ------------------------------------------------------------------------

from custom_components.gefahrenmelder.analysis import Room  # noqa: E402


def room(name="Küche", value="21", heated=True, outdoor=False, hot=False, changed=HOUR_AGO):
    sensor = ent(f"sensor.{name.lower()}_t", value, dc="temperature", unit="°C", changed=changed)
    return Room(name, sensor, heated, outdoor, hot)


def rising(entity_id, *points):
    """History: (minutes ago, value)."""
    return {entity_id: [(NOW - timedelta(minutes=m), v) for m, v in points]}


def test_normal_room_is_quiet_and_counted():
    result = analyse([], NOW, settings(), [room(), room("Bad", "23")])
    assert [m for m in result.messages] == []
    assert tile(result, "temperatur")["value"] == "normal"
    assert tile(result, "temperatur")["detail"] == "2 Räume überwacht"
    assert "sensor.küche_t" in result.trigger_entities


def test_fast_rise_above_the_floor_is_a_warning():
    history = rising("sensor.küche_t", (8, 26.0), (4, 28.5), (0, 30.0))
    result = analyse([], NOW, settings(), [room(value="30")], history)
    (message,) = result.messages
    assert (message["kind"], message["level"]) == ("temp_rise", WARNING)
    assert message["detail"] == "+4 K in 8 min · 30 °C"
    assert tile(result, "temperatur")["value"] == "Küche"


def test_rise_below_the_floor_or_too_slow_is_ignored():
    cold = rising("sensor.küche_t", (8, 18.0), (0, 22.0))  # morning heating
    assert analyse([], NOW, settings(), [room(value="22")], cold).messages == []
    slow = rising("sensor.küche_t", (25, 26.0), (0, 30.0))  # outside the 10-minute window
    assert analyse([], NOW, settings(), [room(value="30")], slow).messages == []


def test_rise_with_smoke_in_the_same_room_is_a_fire_alarm():
    history = rising("sensor.küche_t", (6, 25.0), (0, 31.0))
    result = analyse(
        [detector(area="Küche", smoke="on")], NOW, settings(), [room(value="31")], history
    )
    assert {(m["kind"], m["level"]) for m in result.messages} == {("smoke", ALARM), ("fire", ALARM)}


def test_rise_with_an_overheated_detector_is_a_fire_alarm():
    history = rising("sensor.küche_t", (6, 25.0), (0, 31.0))
    result = analyse(
        [detector(area="Küche", device_overheated="on")],
        NOW,
        settings(),
        [room(value="31")],
        history,
    )
    assert ("fire", ALARM) in {(m["kind"], m["level"]) for m in result.messages}


def test_fire_temperature_is_always_an_alarm():
    result = analyse([], NOW, settings(), [room("Dachboden", "52", hot=True)])
    (message,) = result.messages
    assert (message["kind"], message["level"]) == ("fire", ALARM)
    assert result.status == ALARM


def test_too_hot_except_in_hot_rooms():
    assert analyse([], NOW, settings(), [room(value="38")]).messages == []  # a summer day
    assert kinds(analyse([], NOW, settings(), [room(value="40")])) == ["heat"]
    assert analyse([], NOW, settings(), [room("Dachboden", "38", hot=True)]).messages == []


def test_frost_depends_on_heating():
    assert kinds(analyse([], NOW, settings(), [room("Flur", "9.5")])) == ["frost"]
    assert analyse([], NOW, settings(), [room("Garage", "4.7", heated=False)]).messages == []
    result = analyse([], NOW, settings(), [room("Garage", "2", heated=False)])
    assert result.messages[0]["detail"] == "2 °C · unter 3 °C"


def test_outdoor_and_unavailable_rooms_are_skipped():
    rooms = [room("Terrasse", "-5", outdoor=True), room("Bad", "unavailable")]
    history = rising("sensor.terrasse_t", (5, 10.0), (0, 30.0))
    result = analyse([], NOW, settings(), rooms, history)
    assert result.messages == []
    assert [t["key"] for t in result.categories] == [
        "rauch",
        "wasser",
        "batterien",
        "erreichbarkeit",
    ]
    assert "sensor.terrasse_t" not in result.trigger_entities


# --- device faults (R8) -----------------------------------------------------------------------


def faulty(dev_id, name, area, *problems, platform="x"):
    entities = [
        Entity(
            f"binary_sensor.{dev_id}_{i}",
            platform,
            state,
            "problem",
            None,
            None,
            HOUR_AGO,
            None,
            f"{name} {label}",
        )
        for i, (label, state) in enumerate(problems)
    ]
    return Device(dev_id, name, area, entities)


def test_device_faults_get_their_own_tile():
    pump = faulty("hp", "Wärmepumpe", "Keller", ("Störung", "on"), ("Auffälliges Takten", "off"))
    oven = faulty("ov", "Backofen", "Küche", ("Fehler", "off"))
    result = analyse([pump, oven], NOW, settings())
    (message,) = result.messages
    assert (message["kind"], message["category"], message["level"]) == (
        "device_fault",
        "geraete",
        WARNING,
    )
    assert (message["title"], message["detail"]) == ("Wärmepumpe", "Störung")
    assert tile(result, "geraete")["value"] == "1 Störung"
    quiet = analyse([oven], NOW, settings())
    assert tile(quiet, "geraete")["value"] == "alle ok"
    assert tile(quiet, "geraete")["detail"] == "1 überwacht"


def test_excluded_devices_and_smoke_detectors_are_not_device_faults():
    jura = faulty("j", "Kaffeemaschine", "Küche", ("Kaffeesatz leeren", "on"))
    smoke = detector(chamber_degraded="on")
    smoke.entities.append(
        Entity("binary_sensor.d1_range", "hcu", "on", "problem", None, None, HOUR_AGO)
    )
    result = analyse([jura, smoke], NOW, settings(excluded_devices={"j"}))
    assert kinds(result) == ["fault"]  # only the smoke detector's own fault rule


def test_a_water_detector_fault_counts_for_water():
    flood = faulty("f", "Shelly Flood", "Bad", ("Kabel ausgesteckt", "on"), platform="shelly")
    flood.entities.append(Entity("binary_sensor.f_leak", "shelly", "off", "moisture"))
    result = analyse([flood], NOW, settings())
    (message,) = result.messages
    assert (message["kind"], message["category"]) == ("water_fault", "wasser")
    assert message["title"] == "Wassermelder gestört: Bad"
    assert "geraete" not in [t["key"] for t in result.categories]


# --- humidity (R9) ----------------------------------------------------------------------------


def damp(name="Keller", value="74", hours=13.0, heated=True, outdoor=False):
    humidity = Entity(f"sensor.{name.lower()}_h", "zha", value, "humidity", None, "%", HOUR_AGO)
    return Room(name, None, heated, outdoor, False, humidity, hours)


def test_heated_room_damp_for_hours_is_a_water_warning():
    result = analyse([], NOW, settings(), [damp()])
    (message,) = result.messages
    assert (message["kind"], message["category"]) == ("humid", "wasser")
    assert message["detail"] == "74 % · seit 13 h über 70 %"


def test_humidity_needs_heat_duration_and_current_value():
    assert analyse([], NOW, settings(), [damp(heated=False)]).messages == []
    assert analyse([], NOW, settings(), [damp(outdoor=True)]).messages == []
    assert analyse([], NOW, settings(), [damp(hours=5)]).messages == []  # a shower
    assert analyse([], NOW, settings(), [damp(value="62")]).messages == []  # already drying


# --- official warnings and windows (R10) ------------------------------------------------------


def nina(on=True, severity="severe", headline="Sturmböen"):
    slot = Entity(
        "binary_sensor.nina_1",
        "nina",
        "on" if on else "off",
        "safety",
        "warning",
        unique_id="0644-1",
    )
    sev = Entity(
        "sensor.nina_sev_1", "nina", severity, "enum", "severity", unique_id="0644-1-severity"
    )
    head = Entity(
        "sensor.nina_head_1", "nina", headline, None, "headline", unique_id="0644-1-headline"
    )
    return Device("nina", "Butzbach", None, [slot, sev, head])


def window(dev_id, area, state="on", changed=HOUR_AGO):
    return Device(
        dev_id,
        f"Fenster {area}",
        area,
        [Entity(f"binary_sensor.{dev_id}", "hcu", state, "window", None, None, changed)],
    )


def test_storm_warning_with_open_windows():
    devices = [nina(), window("w1", "Bad"), window("w2", "Küche"), window("w3", "Flur", "off")]
    result = analyse(devices, NOW, settings())
    (message,) = result.messages
    assert (message["kind"], message["category"], message["level"]) == ("storm", "wetter", WARNING)
    assert message["title"] == "Sturmböen: 2 Fenster offen"
    assert message["detail"] == "Bad, Küche"
    assert tile(result, "wetter")["value"] == "Sturmböen"
    assert tile(result, "wetter")["detail"] == "2 Fenster offen"
    assert "binary_sensor.nina_1" in result.trigger_entities
    assert "binary_sensor.w1" in result.trigger_entities


def test_no_message_without_open_windows_minor_warnings_or_outdoor_windows():
    closed = analyse([nina(), window("w1", "Bad", "off")], NOW, settings())
    assert closed.messages == []
    assert tile(closed, "wetter")["detail"] == "alle Fenster zu"
    minor = analyse([nina(severity="minor"), window("w1", "Bad")], NOW, settings())
    assert minor.messages == []
    assert tile(minor, "wetter")["value"] == "keine Warnung"
    garden = analyse(
        [nina(), window("w1", "Gartenhaus")],
        NOW,
        settings(),
        [Room("Gartenhaus", None, False, True)],
    )
    assert garden.messages == []


def nina_since(began):
    device = nina()
    device.entities[0].last_changed = began
    return device


def test_window_opened_during_a_warning_is_reported_after_the_delay():
    began = NOW - timedelta(hours=3)
    fresh = [nina_since(began), window("w1", "Bad", changed=NOW - timedelta(minutes=5))]
    result = analyse(fresh, NOW, settings())
    assert result.messages == []
    assert tile(result, "wetter")["detail"] == "1 Fenster offen"
    later = analyse(fresh, NOW + timedelta(minutes=10), settings())
    assert [m["title"] for m in later.messages] == ["Sturmböen: 1 Fenster offen"]
    assert analyse(fresh, NOW, settings(window_delay_minutes=0)).messages != []
    assert analyse(fresh, NOW, settings(window_delay_minutes=3)).messages != []


def test_window_open_when_the_warning_begins_is_reported_at_once():
    opened = NOW - timedelta(minutes=5)
    before = [nina_since(NOW - timedelta(minutes=1)), window("w1", "Bad", changed=opened)]
    assert len(analyse(before, NOW, settings()).messages) == 1
    # After a restart both states come back within seconds, in any order.
    restart = [nina_since(opened - timedelta(seconds=20)), window("w1", "Bad", changed=opened)]
    assert len(analyse(restart, NOW, settings()).messages) == 1


def test_only_windows_past_the_delay_are_named():
    devices = [
        nina_since(NOW - timedelta(hours=3)),
        window("w1", "Bad", changed=NOW - timedelta(minutes=40)),
        window("w2", "Küche", changed=NOW - timedelta(minutes=2)),
    ]
    result = analyse(devices, NOW, settings())
    (message,) = result.messages
    assert message["title"] == "Sturmböen: 1 Fenster offen"
    assert message["detail"] == "Bad"
    assert tile(result, "wetter")["detail"] == "2 Fenster offen"


def test_no_warning_service_no_weather_tile():
    result = analyse([window("w1", "Bad")], NOW, settings())
    assert "wetter" not in [t["key"] for t in result.categories]


# --- NAS ---------------------------------------------------------------------------------


def _nas_ent(entity_id, key, state, dc=None, unit=None, changed=HOUR_AGO):
    e = ent(entity_id, state, "ugreen", dc, None, unit, changed)
    e.unique_id = f"01ENTRY_{key}"
    return e


def nas(
    cpu=50,
    hdd=31,
    ssd=36,
    disk_status="Normal",
    pool_status="Normal",
    fan="Normal",
    temp_code="0",
    offline=False,
    silent=None,
):
    """``silent``: since when the NAS cannot be read; it then shows placeholders."""

    def s(x):
        return "unavailable" if offline else x

    def nas_ent(entity_id, key, state, dc=None, unit=None):
        if silent is None:
            return _nas_ent(entity_id, key, state, dc, unit)
        if key.endswith("_temperature"):
            state = 0
        elif key.endswith(("_status", "_health")) and key not in (
            "temperature_status",
            "cpu_status",
        ):
            state = "Invalid value: None"
        elif key == "fan_status_overall":
            state = "Invalid value: None"
        else:
            state = "unknown"
        return _nas_ent(entity_id, key, state, dc, unit, silent)

    main = Device(
        "nas",
        "UGREEN DXP4800 Pro",
        "Büro",
        [
            nas_ent("sensor.nas_cpu_temperature", "cpu_temperature", s(cpu), "temperature", "°C"),
            nas_ent("sensor.nas_gpu_temperature", "gpu_temperature", s(0), "temperature", "°C"),
            nas_ent("sensor.nas_temperature_status_code", "temperature_status", s(temp_code)),
            nas_ent(
                "sensor.nas_temperature_message", "temperature_message", s("Temperatur zu hoch")
            ),
            nas_ent("sensor.nas_status", "status", s("0")),
            nas_ent("sensor.nas_cpu_status", "cpu_status", s("0")),
            nas_ent("sensor.nas_fan", "fan_status_overall", s(fan)),
        ],
    )
    hdd_dev = Device(
        "hdd",
        "UGREEN DXP4800 Pro (Pool 1 | Disk 1)",
        "Büro",
        [
            nas_ent("sensor.d1_temp", "disk1_pool1_temperature", s(hdd), "temperature", "°C"),
            nas_ent("sensor.d1_type", "disk1_pool1_type", s("HDD")),
            nas_ent("sensor.d1_label", "disk1_pool1_label", s("Festplatte 3")),
            nas_ent("sensor.d1_status", "disk1_pool1_status", s(disk_status)),
        ],
    )
    ssd_dev = Device(
        "ssd",
        "UGREEN DXP4800 Pro (Pool 2 | Disk 1)",
        "Büro",
        [
            nas_ent("sensor.d2_temp", "disk1_pool2_temperature", s(ssd), "temperature", "°C"),
            nas_ent("sensor.d2_type", "disk1_pool2_type", s("M.2")),
            nas_ent("sensor.d2_label", "disk1_pool2_label", s("M.2-Festplatte 2")),
        ],
    )
    pool = Device(
        "pool",
        "UGREEN DXP4800 Pro (Pool 1)",
        "Büro",
        [
            nas_ent("sensor.p1_status", "pool1_status", s(pool_status)),
            nas_ent("sensor.p1_label", "pool1_label", s("Speicherpool 1")),
        ],
    )
    return [main, hdd_dev, ssd_dev, pool]


def test_quiet_nas_counts_as_one_monitored_device():
    result = analyse(nas(), NOW, settings())
    assert result.messages == []
    assert tile(result, "geraete")["value"] == "alle ok"
    assert tile(result, "geraete")["detail"] == "1 überwacht"
    assert tile(result, "erreichbarkeit")["detail"] == "1 Geräte"


def test_hot_disks_and_cpu_use_their_own_thresholds():
    result = analyse(nas(cpu=91, hdd=56, ssd=65), NOW, settings())
    titles = sorted(m["title"] for m in result.messages)
    assert titles == ["Festplatte 3 zu heiß", "NAS-CPU zu heiß"]
    hdd = next(m for m in result.messages if m["title"] == "Festplatte 3 zu heiß")
    assert hdd["level"] == WARNING
    assert hdd["category"] == "geraete"
    assert hdd["detail"] == "56 °C, Warnung ab 55 °C · UGREEN DXP4800 Pro"
    assert hdd["area"] == "Büro"
    ssd = analyse(nas(ssd=71), NOW, settings())
    assert [m["title"] for m in ssd.messages] == ["M.2-Festplatte 2 zu heiß"]
    assert tile(ssd, "geraete")["state"] == WARNING


def test_a_disk_warning_clears_only_3_kelvin_below():
    key = "nas_temp:sensor.d1_temp"
    assert analyse(nas(hdd=54), NOW, settings(), active={key}).messages
    assert not analyse(nas(hdd=54), NOW, settings()).messages
    assert not analyse(nas(hdd=51), NOW, settings(), active={key}).messages


def test_nas_health_states_are_warnings():
    result = analyse(
        nas(disk_status="Warnung", pool_status="Beschädigt", fan="Abnormal", temp_code="2"),
        NOW,
        settings(),
    )
    titles = sorted(m["title"] for m in result.messages)
    assert titles == [
        "Festplatte 3: Warnung",
        "NAS meldet Temperatur",
        "NAS-Lüfter: Abnormal",
        "Speicherpool 1: Beschädigt",
    ]
    code = next(m for m in result.messages if m["title"] == "NAS meldet Temperatur")
    assert code["detail"] == "Temperatur zu hoch"
    assert all(m["level"] == WARNING for m in result.messages)


def test_offline_nas_is_one_device_not_every_disk():
    result = analyse(nas(offline=True), NOW, settings())
    offline = [m for m in result.messages if m["kind"] == "offline"]
    assert [m["device"] for m in offline] == ["UGREEN DXP4800 Pro"]
    assert not [m for m in result.messages if m["kind"].startswith("nas")]


def test_excluded_nas_is_not_checked():
    result = analyse(nas(cpu=99), NOW, settings(excluded_devices={"nas", "hdd", "ssd", "pool"}))
    assert result.messages == []


def test_nas_without_data_is_one_message_after_five_minutes():
    """Cable unplugged: the entities stay available and show placeholders."""
    short = analyse(nas(silent=NOW - timedelta(minutes=4)), NOW, settings())
    assert short.messages == []
    result = analyse(nas(silent=NOW - timedelta(minutes=6)), NOW, settings())
    (message,) = result.messages
    assert message["kind"] == "offline"
    assert message["device"] == "UGREEN DXP4800 Pro"
    assert message["detail"] == "NAS liefert keine Daten · Büro"
    assert message["since"] == (NOW - timedelta(minutes=6)).isoformat()
    assert tile(result, "geraete")["state"] == OK


def test_unavailable_nas_uses_the_short_delay_other_devices_do_not():
    devices = nas(offline=True)
    for device in devices:
        for entity in device.entities:
            entity.last_changed = NOW - timedelta(minutes=6)
    lamp = Device(
        "l",
        "Lampe",
        "Flur",
        [ent("light.l", "unavailable", "hue", changed=NOW - timedelta(minutes=6))],
    )
    result = analyse([*devices, lamp], NOW, settings(monitored_platforms={"hue"}))
    assert [m["device"] for m in result.messages] == ["UGREEN DXP4800 Pro"]


def test_a_single_placeholder_is_no_fault_and_no_outage():
    result = analyse(nas(disk_status="Invalid value: None", fan="N/A"), NOW, settings())
    assert result.messages == []


def test_battery_warning_clears_only_ten_percent_above():
    def dimmer(value):
        return [Device("h", "Dimmer", "Kind", [ent("sensor.h", value, "hue", "battery", unit="%")])]

    key = "battery:h"
    assert not analyse(dimmer(25), NOW, settings()).messages
    assert analyse(dimmer(25), NOW, settings(), active={key}).messages
    assert not analyse(dimmer(30), NOW, settings(), active={key}).messages


def test_alarm_is_held_three_minutes_after_the_detector_went_quiet():
    def flood(state, minutes, area="Bad"):
        changed = NOW - timedelta(minutes=minutes)
        return [
            Device(
                "s",
                "Flood",
                area,
                [ent("binary_sensor.s", state, "shelly", "moisture", changed=changed)],
            )
        ]

    key = "moisture:Bad"
    held = analyse(flood("off", 2), NOW, settings(), active={key})
    (message,) = held.messages
    assert message["key"] == key
    assert message["level"] == ALARM
    assert message["detail"] == "Flood · meldet gerade nicht mehr"
    # Not without an alarm before, and not for longer than the hold.
    assert not analyse(flood("off", 2), NOW, settings()).messages
    assert not analyse(flood("off", 4), NOW, settings(), active={key}).messages
    # A detector that drops out for a moment keeps the alarm as well.
    assert analyse(flood("unavailable", 1), NOW, settings(), active={key}).messages


def test_held_alarm_gives_way_to_a_detector_that_still_reports():
    quiet = Device(
        "m",
        "Matter",
        "Bad",
        [ent("binary_sensor.m", "off", "matter", "moisture", changed=NOW - timedelta(minutes=1))],
    )
    wet = Device("s", "Shelly", "Bad", [ent("binary_sensor.s", "on", "shelly", "moisture")])
    (message,) = analyse([quiet, wet], NOW, settings(), active={"moisture:Bad"}).messages
    assert message["detail"] == "Shelly"


# --- NAS over MQTT (ugreen2mqtt) ---------------------------------------------------------------


def nas_mqtt(cpu=47, hdd=36, m2=37, disk_problem="off", pool_problem="off", state=None):
    """A NAS as ugreen2mqtt announces it: one MQTT device, keys at the end of the unique ids."""

    def e(domain, key, value, name, dc=None, unit=None):
        entity = ent(
            f"{domain}.nas_{key}", value if state is None else state, "mqtt", dc, None, unit
        )
        entity.unique_id = f"ugreen2mqtt_0a1b2c3d4e_{key}"
        entity.name = f"UGREEN DXP4800 Pro {name}"
        return entity

    return Device(
        "nasmqtt",
        "UGREEN DXP4800 Pro",
        "Büro",
        [
            e("sensor", "cpu_temperature", cpu, "CPU Temperatur", "temperature", "°C"),
            e(
                "sensor",
                "disk_sda_temperature",
                hdd,
                "Festplatte 3 Temperatur",
                "temperature",
                "°C",
            ),
            e("sensor", "disk_sda_type", "HDD", "Festplatte 3 Typ"),
            e("binary_sensor", "disk_sda_problem", disk_problem, "Festplatte 3", "problem"),
            e(
                "sensor",
                "disk_nvme0n1_temperature",
                m2,
                "M.2-Festplatte 2 Temperatur",
                "temperature",
                "°C",
            ),
            e("sensor", "disk_nvme0n1_type", "M.2", "M.2-Festplatte 2 Typ"),
            e("binary_sensor", "pool_pool1_problem", pool_problem, "Speicherpool 1", "problem"),
        ],
    )


def test_nas_over_mqtt_quiet_and_always_monitored():
    result = analyse([nas_mqtt()], NOW, settings())
    assert result.messages == []
    assert tile(result, "erreichbarkeit")["detail"] == "1 Geräte"  # without opting in "mqtt"
    assert tile(result, "geraete")["detail"] == "1 überwacht"


def test_nas_over_mqtt_temperatures_use_the_disk_type():
    hot = analyse([nas_mqtt(cpu=91, hdd=56, m2=60)], NOW, settings())
    assert sorted(m["title"] for m in hot.messages) == ["Festplatte 3 zu heiß", "NAS-CPU zu heiß"]
    disk = next(m for m in hot.messages if m["title"].startswith("Festplatte"))
    assert disk["kind"] == "nas_temperature" and disk["level"] == WARNING
    assert disk["detail"] == "56 °C, Warnung ab 55 °C · UGREEN DXP4800 Pro"
    ssd = analyse([nas_mqtt(m2=71)], NOW, settings())
    assert [m["title"] for m in ssd.messages] == ["M.2-Festplatte 2 zu heiß"]
    # A warning clears only 3 K below the threshold.
    key = "nas_temp:sensor.nas_disk_sda_temperature"
    assert analyse([nas_mqtt(hdd=53)], NOW, settings(), active={key}).messages != []
    assert analyse([nas_mqtt(hdd=51)], NOW, settings(), active={key}).messages == []


def test_nas_over_mqtt_faults_are_device_faults():
    result = analyse([nas_mqtt(disk_problem="on", pool_problem="on")], NOW, settings())
    (message,) = result.messages
    assert message["kind"] == "device_fault"
    assert message["title"] == "UGREEN DXP4800 Pro"
    assert message["detail"] == "Festplatte 3, Speicherpool 1"


def test_nas_over_mqtt_that_stops_sending_is_unreachable():
    gone = nas_mqtt(state="unavailable")
    for entity in gone.entities:
        entity.last_changed = NOW - timedelta(minutes=10)
    result = analyse([gone], NOW, settings())
    assert [m["kind"] for m in result.messages] == ["offline"]
    early = nas_mqtt(state="unavailable")
    for entity in early.entities:
        entity.last_changed = NOW - timedelta(minutes=2)
    assert analyse([early], NOW, settings()).messages == []
