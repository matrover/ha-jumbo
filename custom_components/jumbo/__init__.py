"""The Jumbo integration."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.core import HomeAssistant

from .api import JumboClient
from .const import CONF_COOKIES, DOMAIN, MANUFACTURER, PLATFORMS
from .coordinator import JumboCoordinator
from .services import async_setup_services

type JumboConfigEntry = ConfigEntry[JumboCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: JumboConfigEntry) -> bool:
    """Set up Jumbo from a config entry."""
    client = JumboClient(entry.data[CONF_COOKIES])
    coordinator = JumboCoordinator(hass, client)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_setup_services(hass)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: JumboConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: JumboConfigEntry, device: DeviceEntry
) -> bool:
    """Allow deleting the device (entities are recreated from the entry)."""
    return True


async def _async_update_listener(hass: HomeAssistant, entry: JumboConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
