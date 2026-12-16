"""Button: acknowledge the current alarms."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GefahrenmelderConfigEntry, GefahrenmelderCoordinator
from .entity import GefahrenmelderEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GefahrenmelderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([AcknowledgeButton(entry.runtime_data)])


class AcknowledgeButton(GefahrenmelderEntity, ButtonEntity):
    _attr_icon = "mdi:bell-check-outline"

    def __init__(self, coordinator: GefahrenmelderCoordinator) -> None:
        super().__init__(coordinator, "acknowledge")

    async def async_press(self) -> None:
        await self.coordinator.async_acknowledge()
