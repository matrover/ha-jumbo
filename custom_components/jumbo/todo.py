"""Todo platform for the Jumbo shopping list ("lijstje")."""
from __future__ import annotations

import logging

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import JumboApiError
from .const import DOMAIN, MANUFACTURER
from . import JumboConfigEntry

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: JumboConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([JumboShoppingListEntity(entry)])


class JumboShoppingListEntity(TodoListEntity):
    """The Jumbo 'lijstje' (shopping list) as a todo list."""

    _attr_has_entity_name = True
    _attr_name = "Boodschappenlijst"
    _attr_icon = "mdi:format-list-checks"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
    )

    def __init__(self, entry: JumboConfigEntry) -> None:
        self._entry = entry
        self._coordinator = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_shopping_list"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Jumbo",
            manufacturer=MANUFACTURER,
            model="Jumbo account",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._coordinator.async_add_listener(self.async_write_ha_state))

    def _raw_items(self) -> list[dict]:
        data = self._coordinator.data or {}
        return list((data.get("shopping_list") or {}).get("items") or [])

    @property
    def todo_items(self) -> list[TodoItem]:
        return [
            TodoItem(
                uid=str(it.get("id")),
                summary=str(it.get("term") or it.get("sku") or ""),
                status=TodoItemStatus.COMPLETED if it.get("completed") else TodoItemStatus.NEEDS_ACTION,
            )
            for it in self._raw_items()
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        summary = (item.summary or "").strip()
        if not summary:
            raise HomeAssistantError("Item has no description")
        try:
            await self.hass.async_add_executor_job(self._coordinator.client.shopping_list_add_term, summary)
        except JumboApiError as err:
            raise HomeAssistantError(f"Jumbo: {err}") from err
        await self._coordinator.async_request_refresh()

    async def async_update_todo_item(self, item: TodoItem) -> None:
        existing = next((i for i in self._raw_items() if str(i.get("id")) == str(item.uid)), None)
        if existing is None:
            raise HomeAssistantError("Item no longer exists on the Jumbo list")
        term = (item.summary or existing.get("term") or "").strip()
        completed = item.status == TodoItemStatus.COMPLETED
        try:
            await self.hass.async_add_executor_job(
                self._coordinator.client.shopping_list_update_item,
                str(item.uid),
                term,
                completed,
                existing.get("sku"),
            )
        except JumboApiError as err:
            raise HomeAssistantError(f"Jumbo: {err}") from err
        await self._coordinator.async_request_refresh()

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        try:
            await self.hass.async_add_executor_job(
                self._coordinator.client.shopping_list_remove_ids, [str(u) for u in uids]
            )
        except JumboApiError as err:
            raise HomeAssistantError(f"Jumbo: {err}") from err
        await self._coordinator.async_request_refresh()
