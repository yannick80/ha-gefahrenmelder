"""Constants for Gefahrenmelder."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "gefahrenmelder"

CARD_FILE = "gefahrenmelder-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"

CONF_REPLACEMENT_LEAD_MONTHS = "replacement_lead_months"
CONF_LIFETIME_YEARS = "lifetime_years"
CONF_TEST_INTERVAL_MONTHS = "test_interval_months"
CONF_TEST_LEAD_DAYS = "test_lead_days"
CONF_BATTERY_THRESHOLD = "battery_threshold"
CONF_SUPPLY_THRESHOLD = "supply_threshold"
CONF_WINDOW_DELAY_MINUTES = "window_delay_minutes"
CONF_OFFLINE_MINUTES = "offline_minutes"
CONF_MONITORED_PLATFORMS = "monitored_platforms"
CONF_BATTERY_EXCLUDED_PLATFORMS = "battery_excluded_platforms"
CONF_EXCLUDED_DEVICES = "excluded_devices"
CONF_HOME_BATTERY_ENTITIES = "home_battery_entities"
CONF_HOME_BATTERY_WARNING = "home_battery_warning"
CONF_HOME_BATTERY_ALARM = "home_battery_alarm"
CONF_RISE_KELVIN = "rise_kelvin"
CONF_RISE_MINUTES = "rise_minutes"
CONF_RISE_MIN_TEMP = "rise_min_temp"
CONF_HEAT_WARNING = "heat_warning"
CONF_FIRE_TEMP = "fire_temp"
CONF_FROST_HEATED = "frost_heated"
CONF_FROST_UNHEATED = "frost_unheated"
CONF_OUTDOOR_AREAS = "outdoor_areas"
CONF_HOT_AREAS = "hot_areas"
CONF_HUMIDITY_THRESHOLD = "humidity_threshold"
CONF_HUMIDITY_HOURS = "humidity_hours"
CONF_NAS_CPU_WARNING = "nas_cpu_warning"
CONF_NAS_HDD_WARNING = "nas_hdd_warning"
CONF_NAS_SSD_WARNING = "nas_ssd_warning"

DEFAULTS = {
    CONF_REPLACEMENT_LEAD_MONTHS: 6,
    CONF_LIFETIME_YEARS: 10,
    CONF_TEST_INTERVAL_MONTHS: 12,
    CONF_TEST_LEAD_DAYS: 30,
    CONF_BATTERY_THRESHOLD: 20,
    CONF_SUPPLY_THRESHOLD: 15,
    CONF_WINDOW_DELAY_MINUTES: 15,
    CONF_OFFLINE_MINUTES: 15,
    # Integrations whose devices are radio sensors and actuators: an unreachable one matters.
    CONF_MONITORED_PLATFORMS: [
        "deconz",
        "esphome",
        "hcu_integration",
        "homematicip_cloud",
        "matter",
        "shelly",
        "zha",
        "zwave_js",
    ],
    # Phones, speakers and home battery charge are not batteries to replace.
    CONF_BATTERY_EXCLUDED_PLATFORMS: ["alphaess", "alphaess_modbus", "mobile_app", "sonos"],
    CONF_EXCLUDED_DEVICES: [],
    CONF_HOME_BATTERY_ENTITIES: [],
    CONF_HOME_BATTERY_WARNING: 45,
    CONF_HOME_BATTERY_ALARM: 55,
    # Indoor rooms of a real house rose at most 1.5 K in 10 minutes over 10 days.
    CONF_RISE_KELVIN: 3.0,
    CONF_RISE_MINUTES: 10,
    CONF_RISE_MIN_TEMP: 28,
    # Rooms of a real house reached 38 °C in summer.
    CONF_HEAT_WARNING: 40,
    CONF_FIRE_TEMP: 50,
    CONF_FROST_HEATED: 10,
    CONF_FROST_UNHEATED: 3,
    CONF_OUTDOOR_AREAS: [],
    CONF_HOT_AREAS: [],
    # Heated rooms of a real house stayed above 70 % for at most 5 hours (bathroom).
    CONF_HUMIDITY_THRESHOLD: 70,
    CONF_HUMIDITY_HOURS: 12,
    # NAS: hard disks are mostly rated up to 60 °C, SSDs up to 70–80 °C.
    CONF_NAS_CPU_WARNING: 90,
    CONF_NAS_HDD_WARNING: 55,
    CONF_NAS_SSD_WARNING: 70,
}

# Area names suggested in the setup (as a suggestion only; the user confirms them).
OUTDOOR_AREA_RE = r"au(ss|ß)en|terr?asse|balkon|garten|carport|hof|einfahrt|outdoor|garden|patio|terrace|balcony|yard"
HOT_AREA_RE = r"dachboden|speicher|spitzboden|attic|loft"

TEMP_HISTORY = timedelta(minutes=60)
HUMIDITY_REFRESH = timedelta(minutes=30)

UPDATE_INTERVAL = timedelta(minutes=1)
HISTORY_DAYS = 60
DAYS_PER_MONTH = 30.44

EVENT_MESSAGE = f"{DOMAIN}_meldung"
EVENT_RESOLVED = f"{DOMAIN}_erledigt"
EVENT_ACKNOWLEDGED = f"{DOMAIN}_quittiert"
