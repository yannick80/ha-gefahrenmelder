"""Coordinator: reads the registries and states, runs the analysis, fires events."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .analysis import (
    ALARM,
    BATTERIES,
    MAINTENANCE,
    UPCOMING,
    Device,
    Entity,
    Result,
    Room,
    Settings,
    analyse,
)
from .const import (
    CONF_BATTERY_EXCLUDED_PLATFORMS,
    CONF_BATTERY_THRESHOLD,
    CONF_EXCLUDED_DEVICES,
    CONF_FIRE_TEMP,
    CONF_FROST_HEATED,
    CONF_FROST_UNHEATED,
    CONF_HEAT_WARNING,
    CONF_HOT_AREAS,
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
    CONF_TEST_LEAD_DAYS,
    DAYS_PER_MONTH,
    DEFAULTS,
    DOMAIN,
    EVENT_ACKNOWLEDGED,
    EVENT_MESSAGE,
    EVENT_RESOLVED,
    HISTORY_DAYS,
    TEMP_HISTORY,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type GefahrenmelderConfigEntry = ConfigEntry[GefahrenmelderCoordinator]


def is_task(message: dict[str, Any]) -> bool:
    """Messages that belong on the maintenance to-do list."""
    return message["level"] in (MAINTENANCE, UPCOMING) or message["category"] == BATTERIES


@dataclass
class GefahrenmelderData:
    result: Result
    acknowledged: list[str] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    updated: datetime | None = None


def settings_from(options: dict[str, Any]) -> Settings:
    opt = {**DEFAULTS, **options}
    return Settings(
        replacement_lead_days=round(opt[CONF_REPLACEMENT_LEAD_MONTHS] * DAYS_PER_MONTH),
        lifetime_years=int(opt[CONF_LIFETIME_YEARS]),
        test_interval_days=round(opt[CONF_TEST_INTERVAL_MONTHS] * DAYS_PER_MONTH),
        test_lead_days=int(opt[CONF_TEST_LEAD_DAYS]),
        battery_threshold=int(opt[CONF_BATTERY_THRESHOLD]),
        offline_minutes=int(opt[CONF_OFFLINE_MINUTES]),
        monitored_platforms=set(opt[CONF_MONITORED_PLATFORMS]),
        battery_excluded_platforms=set(opt[CONF_BATTERY_EXCLUDED_PLATFORMS]),
        excluded_devices=set(opt[CONF_EXCLUDED_DEVICES]),
        home_battery_entities=list(opt[CONF_HOME_BATTERY_ENTITIES]),
        home_battery_warning=float(opt[CONF_HOME_BATTERY_WARNING]),
        home_battery_alarm=float(opt[CONF_HOME_BATTERY_ALARM]),
        rise_kelvin=float(opt[CONF_RISE_KELVIN]),
        rise_minutes=int(opt[CONF_RISE_MINUTES]),
        rise_min_temp=float(opt[CONF_RISE_MIN_TEMP]),
        heat_warning=float(opt[CONF_HEAT_WARNING]),
        fire_temp=float(opt[CONF_FIRE_TEMP]),
        frost_heated=float(opt[CONF_FROST_HEATED]),
        frost_unheated=float(opt[CONF_FROST_UNHEATED]),
    )


def _entity(hass: HomeAssistant, entity_id: str | None) -> Entity | None:
    state = hass.states.get(entity_id) if entity_id else None
    if state is None:
        return None
    entry = er.async_get(hass).async_get(state.entity_id)
    return Entity(
        entity_id=state.entity_id,
        platform=entry.platform if entry else "",
        state=state.state,
        device_class=state.attributes.get("device_class"),
        unit=state.attributes.get("unit_of_measurement"),
        last_changed=state.last_changed,
    )


def build_rooms(hass: HomeAssistant, options: dict[str, Any]) -> list[Room]:
    """Areas with the temperature sensor chosen in their settings.

    An area counts as heated when it has a climate entity (thermostat).
    """
    opt = {**DEFAULTS, **options}
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    heated: set[str] = set()
    for entry in ent_reg.entities.values():
        if entry.domain != CLIMATE_DOMAIN or entry.disabled_by:
            continue
        area_id = entry.area_id
        if area_id is None and entry.device_id:
            device = dev_reg.async_get(entry.device_id)
            area_id = device.area_id if device else None
        if area_id:
            heated.add(area_id)
    rooms = []
    for area in ar.async_get(hass).async_list_areas():
        sensor_id = getattr(area, "temperature_entity_id", None)
        if not sensor_id:
            continue
        rooms.append(
            Room(
                name=area.name,
                sensor=_entity(hass, sensor_id),
                heated=area.id in heated,
                outdoor=area.id in opt[CONF_OUTDOOR_AREAS],
                hot=area.id in opt[CONF_HOT_AREAS],
            )
        )
    return rooms


def build_devices(hass: HomeAssistant, extra_entities: list[str]) -> list[Device]:
    """Snapshot of all enabled devices with their enabled entities and current states.

    Entities without a device become a device of their own when they are hazard
    detectors or listed in ``extra_entities`` (home battery temperatures).
    """
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)

    def area(area_id: str | None) -> str | None:
        entry = area_reg.async_get_area(area_id) if area_id else None
        return entry.name if entry else None

    devices: dict[str, Device] = {}
    for entry in ent_reg.entities.values():
        if entry.disabled_by or entry.platform == DOMAIN:
            continue
        state = hass.states.get(entry.entity_id)
        if state is None:
            continue
        entity = Entity(
            entity_id=entry.entity_id,
            platform=entry.platform,
            state=state.state,
            device_class=state.attributes.get("device_class")
            or entry.device_class
            or entry.original_device_class,
            translation_key=entry.translation_key,
            unit=state.attributes.get("unit_of_measurement"),
            last_changed=state.last_changed,
            area=area(entry.area_id),
        )
        if entry.device_id:
            device = devices.get(entry.device_id)
            if device is None:
                dev = dev_reg.async_get(entry.device_id)
                if dev is None or dev.disabled_by:
                    continue
                device = devices[dev.id] = Device(
                    dev.id, dev.name_by_user or dev.name or dev.id, area(dev.area_id)
                )
            device.entities.append(entity)
        elif entity.entity_id in extra_entities or (
            entity.domain == "binary_sensor"
            and entity.device_class in ("smoke", "gas", "carbon_monoxide", "moisture")
        ):
            name = state.attributes.get("friendly_name") or entity.entity_id
            devices[f"entity:{entity.entity_id}"] = Device(
                f"entity:{entity.entity_id}", name, entity.area, [entity]
            )
    return list(devices.values())


class GefahrenmelderCoordinator(DataUpdateCoordinator[GefahrenmelderData]):
    """Evaluates once a minute and right away when a detector changes."""

    config_entry: GefahrenmelderConfigEntry

    def __init__(self, hass: HomeAssistant, entry: GefahrenmelderConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._acknowledged: set[str] = set()
        self._history: list[dict[str, Any]] = []
        self._known: dict[str, dict[str, Any]] | None = None
        self._tracked: tuple[str, ...] = ()
        self._unsub_states: CALLBACK_TYPE | None = None
        self._temp_history: dict[str, list[tuple[datetime, float]]] = {}
        self._temp_entities: set[str] = set()

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self._acknowledged = set(stored.get("acknowledged", []))
        self._history = list(stored.get("history", []))

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {"acknowledged": sorted(self._acknowledged), "history": self._history}, 5
        )

    def reset_known(self) -> None:
        """Options changed: do not report vanished messages as resolved."""
        self._known = None

    @callback
    def async_shutdown_listeners(self) -> None:
        if self._unsub_states:
            self._unsub_states()
            self._unsub_states = None

    @callback
    def _track(self, entity_ids: list[str]) -> None:
        wanted = tuple(sorted(set(entity_ids)))
        if wanted == self._tracked:
            return
        self.async_shutdown_listeners()
        self._tracked = wanted
        if wanted:
            self._unsub_states = async_track_state_change_event(
                self.hass, list(wanted), self._state_changed
            )

    @callback
    def _record(self, entity_id: str, value: str, when: datetime) -> None:
        """Keep the last hour of a room temperature for the rise rule."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return
        points = self._temp_history.setdefault(entity_id, [])
        if points and points[-1] == (when, number):
            return
        points.append((when, number))
        cutoff = when - TEMP_HISTORY
        while points and points[0][0] < cutoff:
            points.pop(0)

    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        new = event.data["new_state"]
        if new is not None and event.data["entity_id"] in self._temp_entities:
            self._record(event.data["entity_id"], new.state, new.last_changed)
        self.hass.async_create_task(self.async_request_refresh())

    async def _async_update_data(self) -> GefahrenmelderData:
        now = dt_util.utcnow()
        options = dict(self.config_entry.options)
        settings = settings_from(options)
        rooms = build_rooms(self.hass, options)
        self._temp_entities = {r.sensor.entity_id for r in rooms if r.sensor and not r.outdoor}
        for room in rooms:
            # Seeds the buffer after a start; later points come from state events.
            if room.sensor and room.sensor.entity_id not in self._temp_history:
                self._record(room.sensor.entity_id, room.sensor.state, now)
        result = analyse(
            build_devices(self.hass, settings.home_battery_entities),
            now,
            settings,
            rooms,
            self._temp_history,
        )
        self._track(result.trigger_entities)
        self._update_known(result, now)
        return GefahrenmelderData(
            result=result,
            acknowledged=sorted(self._acknowledged),
            history=list(self._history),
            updated=now,
        )

    def _update_known(self, result: Result, now: datetime) -> None:
        current = {m["key"]: m for m in result.messages}
        alarms = {k for k, m in current.items() if m["level"] == ALARM}
        changed = False
        if self._acknowledged - alarms:
            self._acknowledged &= alarms
            changed = True
        if self._known is not None:
            for key, message in current.items():
                old = self._known.get(key)
                # Report new messages and messages that got worse (e.g. upcoming → due).
                if message["level"] != UPCOMING and (
                    old is None or old["level"] != message["level"]
                ):
                    self.hass.bus.async_fire(EVENT_MESSAGE, message)
            for key, message in self._known.items():
                if key in current:
                    continue
                self.hass.bus.async_fire(EVENT_RESOLVED, message)
                if is_task(message):
                    self._history.insert(0, {**message, "done": now.isoformat()})
                    changed = True
        cutoff = (now - timedelta(days=HISTORY_DAYS)).isoformat()
        kept = [h for h in self._history if h["done"] >= cutoff]
        if len(kept) != len(self._history):
            self._history = kept
            changed = True
        self._known = current
        if changed:
            self._save()

    async def async_acknowledge(self) -> None:
        if self.data is None:
            return
        alarms = [m for m in self.data.result.messages if m["level"] == ALARM]
        new = {m["key"] for m in alarms} - self._acknowledged
        if not new:
            return
        self._acknowledged |= new
        self._save()
        self.hass.bus.async_fire(EVENT_ACKNOWLEDGED, {"keys": sorted(new)})
        await self.async_refresh()
