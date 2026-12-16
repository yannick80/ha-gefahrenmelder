"""Gefahrenmelder: one overview of smoke and water detectors, batteries and reachability.

Finds detectors, batteries and devices on its own (device classes and translation
keys, never entity ID patterns), derives the maintenance of smoke detectors and
shows everything on a built-in dashboard card.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    CARD_FILE,
    CARD_URL,
    CONF_HEAT_WARNING,
    CONF_HOT_AREAS,
    CONF_OUTDOOR_AREAS,
    DEFAULTS,
    DOMAIN,
)

from .coordinator import GefahrenmelderConfigEntry, GefahrenmelderCoordinator

OLD_HEAT_WARNING = 35  # default until 0.2.0; rooms reach 38 °C in summer
PLATFORMS = [Platform.BUTTON, Platform.SENSOR, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_HERE = Path(__file__).parent
_LOGGER = logging.getLogger(__name__)


def _version() -> str:
    return json.loads((_HERE / "manifest.json").read_text(encoding="utf-8"))["version"]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card and load it on every dashboard (no resource needed)."""
    if hass.http is None or "frontend" not in hass.config.components:
        _LOGGER.debug("Frontend not loaded, the card is not registered")
        return True
    version = await hass.async_add_executor_job(_version)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(_HERE / "frontend" / CARD_FILE), cache_headers=False)]
    )
    # The version in the query makes browsers load a new card after an update.
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: GefahrenmelderConfigEntry) -> bool:
    """1.1 → 1.2: suggest outdoor and hot areas once. 1.2 → 1.3: too hot from 40 °C."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        from .config_flow import suggestions  # noqa: PLC0415 – avoids a cycle at import

        suggested = suggestions(hass)
        options = {**entry.options}
        for key in (CONF_OUTDOOR_AREAS, CONF_HOT_AREAS):
            options.setdefault(key, suggested[key])
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    if entry.minor_version < 3:
        options = {**entry.options}
        # Only the untouched old default moves; a value the user chose stays.
        if options.get(CONF_HEAT_WARNING) == OLD_HEAT_WARNING:
            options[CONF_HEAT_WARNING] = DEFAULTS[CONF_HEAT_WARNING]
        hass.config_entries.async_update_entry(entry, options=options, minor_version=3)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GefahrenmelderConfigEntry) -> bool:
    coordinator = GefahrenmelderCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(coordinator.async_shutdown_listeners)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GefahrenmelderConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(hass: HomeAssistant, entry: GefahrenmelderConfigEntry) -> None:
    """Options changed: evaluate again right away."""
    entry.runtime_data.reset_known()
    await entry.runtime_data.async_refresh()
