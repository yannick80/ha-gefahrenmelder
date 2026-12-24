"""Config flow: one entry, created with defaults; everything else in the options."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_EXCLUDED_PLATFORMS,
    CONF_BATTERY_THRESHOLD,
    CONF_EXCLUDED_DEVICES,
    CONF_FIRE_TEMP,
    CONF_FROST_HEATED,
    CONF_FROST_UNHEATED,
    CONF_HEAT_WARNING,
    CONF_HOT_AREAS,
    CONF_HUMIDITY_HOURS,
    CONF_HUMIDITY_THRESHOLD,
    CONF_NAS_CPU_WARNING,
    CONF_NAS_HDD_WARNING,
    CONF_NAS_SSD_WARNING,
    CONF_OUTDOOR_AREAS,
    CONF_RISE_KELVIN,
    CONF_RISE_MIN_TEMP,
    CONF_RISE_MINUTES,
    CONF_HOME_BATTERY_ALARM,
    CONF_HOME_BATTERY_ENTITIES,
    CONF_HOME_BATTERY_WARNING,
    CONF_LIFETIME_YEARS,
    CONF_MONITORED_PLATFORMS,
    CONF_OFFLINE_MINUTES,
    CONF_REPLACEMENT_LEAD_MONTHS,
    CONF_TEST_INTERVAL_MONTHS,
    CONF_SUPPLY_THRESHOLD,
    CONF_TEST_LEAD_DAYS,
    CONF_WINDOW_DELAY_MINUTES,
    DEFAULTS,
    DOMAIN,
    HOT_AREA_RE,
    OUTDOOR_AREA_RE,
)

TITLE = "Gefahrenmelder"


def _number(low: float, high: float, unit: str, step: float = 1) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low,
            max=high,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def suggest_home_battery(hass: HomeAssistant) -> list[str]:
    """Temperature sensors of battery cells, e.g. ``..._battery_max_cell_temp``."""
    ent_reg = er.async_get(hass)
    found = []
    for entry in ent_reg.entities.values():
        if entry.disabled_by or entry.domain != "sensor":
            continue
        state = hass.states.get(entry.entity_id)
        if state is None or state.attributes.get("device_class") != "temperature":
            continue
        if "cell" in entry.entity_id and "batter" in entry.entity_id:
            found.append(entry.entity_id)
    return sorted(found)


def suggest_areas(hass: HomeAssistant, pattern: str) -> list[str]:
    """Area IDs whose name matches, e.g. terraces and balconies for the outdoor areas."""
    regex = re.compile(pattern, re.IGNORECASE)
    return sorted(a.id for a in ar.async_get(hass).async_list_areas() if regex.search(a.name))


def suggestions(hass: HomeAssistant) -> dict[str, Any]:
    return {
        CONF_HOME_BATTERY_ENTITIES: suggest_home_battery(hass),
        CONF_OUTDOOR_AREAS: suggest_areas(hass, OUTDOOR_AREA_RE),
        CONF_HOT_AREAS: suggest_areas(hass, HOT_AREA_RE),
    }


def _platforms(hass: HomeAssistant, chosen: list[str]) -> list[str]:
    domains = {entry.domain for entry in hass.config_entries.async_entries()} - {DOMAIN}
    return sorted(domains | set(chosen))


def options_schema(hass: HomeAssistant, current: dict[str, Any]) -> vol.Schema:
    opt = {**DEFAULTS, **current}

    def platforms(key: str) -> selector.SelectSelector:
        return selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=_platforms(hass, opt[key]),
                multiple=True,
                custom_value=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
                sort=True,
            )
        )

    return vol.Schema(
        {
            vol.Required(
                CONF_REPLACEMENT_LEAD_MONTHS, default=opt[CONF_REPLACEMENT_LEAD_MONTHS]
            ): _number(0, 36, "Monate"),
            vol.Required(CONF_LIFETIME_YEARS, default=opt[CONF_LIFETIME_YEARS]): _number(
                1, 20, "Jahre"
            ),
            vol.Required(
                CONF_TEST_INTERVAL_MONTHS, default=opt[CONF_TEST_INTERVAL_MONTHS]
            ): _number(1, 36, "Monate"),
            vol.Required(CONF_TEST_LEAD_DAYS, default=opt[CONF_TEST_LEAD_DAYS]): _number(
                0, 180, "Tage"
            ),
            vol.Required(CONF_BATTERY_THRESHOLD, default=opt[CONF_BATTERY_THRESHOLD]): _number(
                1, 99, "%"
            ),
            vol.Required(CONF_SUPPLY_THRESHOLD, default=opt[CONF_SUPPLY_THRESHOLD]): _number(
                1, 99, "%"
            ),
            vol.Required(CONF_OFFLINE_MINUTES, default=opt[CONF_OFFLINE_MINUTES]): _number(
                1, 1440, "min"
            ),
            vol.Required(
                CONF_WINDOW_DELAY_MINUTES, default=opt[CONF_WINDOW_DELAY_MINUTES]
            ): _number(0, 240, "min"),
            vol.Optional(
                CONF_MONITORED_PLATFORMS, default=opt[CONF_MONITORED_PLATFORMS]
            ): platforms(CONF_MONITORED_PLATFORMS),
            vol.Optional(
                CONF_BATTERY_EXCLUDED_PLATFORMS, default=opt[CONF_BATTERY_EXCLUDED_PLATFORMS]
            ): platforms(CONF_BATTERY_EXCLUDED_PLATFORMS),
            vol.Optional(
                CONF_EXCLUDED_DEVICES, default=opt[CONF_EXCLUDED_DEVICES]
            ): selector.DeviceSelector(selector.DeviceSelectorConfig(multiple=True)),
            vol.Optional(
                CONF_HOME_BATTERY_ENTITIES, default=opt[CONF_HOME_BATTERY_ENTITIES]
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(
                    domain="sensor", device_class="temperature", multiple=True
                )
            ),
            vol.Required(
                CONF_HOME_BATTERY_WARNING, default=opt[CONF_HOME_BATTERY_WARNING]
            ): _number(20, 100, "°C"),
            vol.Required(CONF_HOME_BATTERY_ALARM, default=opt[CONF_HOME_BATTERY_ALARM]): _number(
                20, 100, "°C"
            ),
            vol.Required(CONF_RISE_KELVIN, default=opt[CONF_RISE_KELVIN]): _number(
                0.5, 20, "K", 0.5
            ),
            vol.Required(CONF_RISE_MINUTES, default=opt[CONF_RISE_MINUTES]): _number(2, 60, "min"),
            vol.Required(CONF_RISE_MIN_TEMP, default=opt[CONF_RISE_MIN_TEMP]): _number(0, 60, "°C"),
            vol.Required(CONF_HEAT_WARNING, default=opt[CONF_HEAT_WARNING]): _number(20, 80, "°C"),
            vol.Required(CONF_FIRE_TEMP, default=opt[CONF_FIRE_TEMP]): _number(30, 100, "°C"),
            vol.Required(CONF_FROST_HEATED, default=opt[CONF_FROST_HEATED]): _number(-10, 25, "°C"),
            vol.Required(CONF_FROST_UNHEATED, default=opt[CONF_FROST_UNHEATED]): _number(
                -20, 15, "°C"
            ),
            vol.Required(CONF_HUMIDITY_THRESHOLD, default=opt[CONF_HUMIDITY_THRESHOLD]): _number(
                40, 100, "%"
            ),
            vol.Required(CONF_HUMIDITY_HOURS, default=opt[CONF_HUMIDITY_HOURS]): _number(
                1, 72, "h"
            ),
            vol.Required(CONF_NAS_HDD_WARNING, default=opt[CONF_NAS_HDD_WARNING]): _number(
                30, 90, "°C"
            ),
            vol.Required(CONF_NAS_SSD_WARNING, default=opt[CONF_NAS_SSD_WARNING]): _number(
                30, 100, "°C"
            ),
            vol.Required(CONF_NAS_CPU_WARNING, default=opt[CONF_NAS_CPU_WARNING]): _number(
                50, 110, "°C"
            ),
            vol.Optional(
                CONF_OUTDOOR_AREAS, default=opt[CONF_OUTDOOR_AREAS]
            ): selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),
            vol.Optional(CONF_HOT_AREAS, default=opt[CONF_HOT_AREAS]): selector.AreaSelector(
                selector.AreaSelectorConfig(multiple=True)
            ),
        }
    )


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    out = dict(user_input)
    for key in (
        CONF_REPLACEMENT_LEAD_MONTHS,
        CONF_LIFETIME_YEARS,
        CONF_TEST_INTERVAL_MONTHS,
        CONF_TEST_LEAD_DAYS,
        CONF_BATTERY_THRESHOLD,
        CONF_SUPPLY_THRESHOLD,
        CONF_OFFLINE_MINUTES,
        CONF_WINDOW_DELAY_MINUTES,
        CONF_RISE_MINUTES,
        CONF_HUMIDITY_HOURS,
    ):
        if key in out:
            out[key] = int(out[key])
    return out


class GefahrenmelderConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up once; the options can be changed later."""

    VERSION = 1
    MINOR_VERSION = 3

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=TITLE, data={}, options=_clean(user_input))
        current = suggestions(self.hass)
        return self.async_show_form(step_id="user", data_schema=options_schema(self.hass, current))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GefahrenmelderOptionsFlow()


class GefahrenmelderOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_HOME_BATTERY_ALARM] < user_input[CONF_HOME_BATTERY_WARNING]:
                errors[CONF_HOME_BATTERY_ALARM] = "alarm_below_warning"
            else:
                return self.async_create_entry(data=_clean(user_input))
        current = user_input or dict(self.config_entry.options)
        return self.async_show_form(
            step_id="init", data_schema=options_schema(self.hass, current), errors=errors
        )
