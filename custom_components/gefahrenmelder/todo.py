"""To-do list "Wartung": due and upcoming maintenance, ticked off on its own once done."""

from __future__ import annotations

from datetime import date, datetime

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GefahrenmelderConfigEntry, GefahrenmelderCoordinator, is_task
from .entity import GefahrenmelderEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GefahrenmelderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([MaintenanceList(entry.runtime_data)])


def _due(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


class MaintenanceList(GefahrenmelderEntity, TodoListEntity):
    """Read-only: the integration adds and completes the items itself."""

    _attr_icon = "mdi:clipboard-check-outline"

    def __init__(self, coordinator: GefahrenmelderCoordinator) -> None:
        super().__init__(coordinator, "maintenance")

    @property
    def todo_items(self) -> list[TodoItem]:
        data = self.coordinator.data
        items = [
            TodoItem(
                uid=m["key"],
                summary=m["title"],
                description=m["detail"],
                due=_due(m["due"]),
                status=TodoItemStatus.NEEDS_ACTION,
            )
            for m in data.result.messages
            if is_task(m)
        ]
        open_keys = {item.uid for item in items}
        for done in data.history:
            if done["key"] in open_keys:
                continue
            items.append(
                TodoItem(
                    uid=f"{done['key']}@{done['done']}",
                    summary=done["title"],
                    description=f"erledigt am {datetime.fromisoformat(done['done']).strftime('%d.%m.%Y')}",
                    status=TodoItemStatus.COMPLETED,
                )
            )
        return items
