"""Services for the Jumbo integration."""
from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .api import JumboApiError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SERVICE_ADD_TO_BASKET = "add_to_basket"
SERVICE_ADD_TO_LIST = "add_to_list"
SERVICE_SEARCH = "search"
SERVICE_HABIT = "habit"

ATTR_TERM = "term"
ATTR_SKU = "sku"
ATTR_QUANTITY = "quantity"

ADD_TO_BASKET_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_TERM): cv.string,
        vol.Optional(ATTR_SKU): cv.string,
        vol.Optional(ATTR_QUANTITY, default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=99)),
    }
)

ADD_TO_LIST_SCHEMA = vol.Schema({vol.Required(ATTR_TERM): cv.string})

SEARCH_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TERM): cv.string,
        vol.Optional("limit", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=25)),
    }
)

HABIT_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TERM): cv.string,
        vol.Optional("limit", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=25)),
    }
)


def _coordinator(hass: HomeAssistant):
    entries = list(hass.data.get(DOMAIN, {}).values())
    if not entries:
        raise HomeAssistantError("Jumbo integration is not configured")
    return entries[0]


async def async_setup_services(hass: HomeAssistant) -> None:
    """Register the Jumbo services (idempotent)."""
    if hass.services.has_service(DOMAIN, SERVICE_ADD_TO_BASKET):
        return

    async def handle_add_to_basket(call: ServiceCall) -> None:
        coordinator = _coordinator(hass)
        client = coordinator.client
        term = call.data.get(ATTR_TERM)
        sku = call.data.get(ATTR_SKU)
        quantity = int(call.data[ATTR_QUANTITY])
        if not term and not sku:
            raise HomeAssistantError("Provide a 'sku' or a 'term'")

        def _work() -> None:
            resolved = sku or client.resolve_term(term)
            client.add_to_basket(resolved, quantity)

        try:
            await hass.async_add_executor_job(_work)
        except JumboApiError as err:
            raise HomeAssistantError(f"Jumbo: {err}") from err
        await coordinator.async_request_refresh()

    async def handle_add_to_list(call: ServiceCall) -> None:
        coordinator = _coordinator(hass)
        client = coordinator.client

        try:
            await hass.async_add_executor_job(client.shopping_list_add_term, call.data[ATTR_TERM])
        except JumboApiError as err:
            raise HomeAssistantError(f"Jumbo: {err}") from err
        await coordinator.async_request_refresh()

    async def handle_search(call: ServiceCall) -> dict:
        coordinator = _coordinator(hass)
        client = coordinator.client
        try:
            products = await hass.async_add_executor_job(client.search, call.data[ATTR_TERM], call.data["limit"])
        except JumboApiError as err:
            raise HomeAssistantError(f"Jumbo: {err}") from err
        return {"products": products}

    async def handle_habit(call: ServiceCall) -> dict:
        coordinator = _coordinator(hass)
        client = coordinator.client
        try:
            matches = await hass.async_add_executor_job(client.habit, call.data[ATTR_TERM], call.data["limit"])
        except JumboApiError as err:
            raise HomeAssistantError(f"Jumbo: {err}") from err
        return {"matches": matches}

    hass.services.async_register(
        DOMAIN, SERVICE_ADD_TO_BASKET, handle_add_to_basket, schema=ADD_TO_BASKET_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_ADD_TO_LIST, handle_add_to_list, schema=ADD_TO_LIST_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_SEARCH, handle_search, schema=SEARCH_SCHEMA, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, SERVICE_HABIT, handle_habit, schema=HABIT_SCHEMA, supports_response=SupportsResponse.ONLY
    )
