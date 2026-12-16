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
CONF_OFFLINE_MINUTES = "offline_minutes"
CONF_MONITORED_PLATFORMS = "monitored_platforms"
CONF_BATTERY_EXCLUDED_PLATFORMS = "battery_excluded_platforms"
CONF_EXCLUDED_DEVICES = "excluded_devices"
CONF_HOME_BATTERY_ENTITIES = "home_battery_entities"
CONF_HOME_BATTERY_WARNING = "home_battery_warning"
CONF_HOME_BATTERY_ALARM = "home_battery_alarm"

DEFAULTS = {
    CONF_REPLACEMENT_LEAD_MONTHS: 6,
    CONF_LIFETIME_YEARS: 10,
    CONF_TEST_INTERVAL_MONTHS: 12,
    CONF_TEST_LEAD_DAYS: 30,
    CONF_BATTERY_THRESHOLD: 20,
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
}

UPDATE_INTERVAL = timedelta(minutes=1)
HISTORY_DAYS = 60
DAYS_PER_MONTH = 30.44

EVENT_MESSAGE = f"{DOMAIN}_meldung"
EVENT_RESOLVED = f"{DOMAIN}_erledigt"
EVENT_ACKNOWLEDGED = f"{DOMAIN}_quittiert"
