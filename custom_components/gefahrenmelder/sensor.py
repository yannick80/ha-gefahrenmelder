"""Sensors: the overall status (with all messages for the card) and one per category."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .analysis import ALARM, CATEGORIES, MAINTENANCE, OK, WARNING
from .coordinator import GefahrenmelderConfigEntry, GefahrenmelderCoordinator
from .entity import GefahrenmelderEntity

STATUS_OPTIONS = [OK, MAINTENANCE, WARNING, ALARM]
TILE_OPTIONS = [OK, "info", WARNING, ALARM]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GefahrenmelderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [StatusSensor(coordinator)] + [CategorySensor(coordinator, key) for key in CATEGORIES]
    )


class StatusSensor(GefahrenmelderEntity, SensorEntity):
    """State: ok / wartung / warnung / alarm. Attributes feed the dashboard card."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUS_OPTIONS
    # The message list changes often and can be long: keep it out of the database.
    _unrecorded_attributes = frozenset({"messages", "categories", "history", "acknowledged"})

    def __init__(self, coordinator: GefahrenmelderCoordinator) -> None:
        super().__init__(coordinator, "status")

    @property
    def native_value(self) -> str:
        return self.coordinator.data.result.status

    @property
    def icon(self) -> str:
        return {
            ALARM: "mdi:shield-alert",
            WARNING: "mdi:shield-alert-outline",
            MAINTENANCE: "mdi:shield-sync-outline",
        }.get(self.native_value, "mdi:shield-check")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        result = data.result
        acknowledged = set(data.acknowledged)
        return {
            **result.counts,
            "categories": result.categories,
            "messages": [{**m, "acknowledged": m["key"] in acknowledged} for m in result.messages],
            "acknowledged": data.acknowledged,
            "history": data.history[:20],
            "updated": data.updated.isoformat() if data.updated else None,
        }


class CategorySensor(GefahrenmelderEntity, SensorEntity):
    """State of one tile: ok / info / warnung / alarm."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = TILE_OPTIONS

    def __init__(self, coordinator: GefahrenmelderCoordinator, category: str) -> None:
        super().__init__(coordinator, category)
        self._category = category

    def _tile(self) -> dict[str, Any] | None:
        for tile in self.coordinator.data.result.categories:
            if tile["key"] == self._category:
                return tile
        return None

    @property
    def available(self) -> bool:
        return super().available and self._tile() is not None

    @property
    def native_value(self) -> str | None:
        tile = self._tile()
        return tile["state"] if tile else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tile = self._tile() or {}
        return {
            "value": tile.get("value"),
            "detail": tile.get("detail"),
            "count": tile.get("count"),
        }
