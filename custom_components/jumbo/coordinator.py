"""Data update coordinator for the Jumbo integration."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import JumboApiError, JumboAuthError, JumboClient
from .const import DOMAIN, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


class JumboCoordinator(DataUpdateCoordinator[dict]):
    """Poll the Jumbo account (shopping list, basket, next delivery)."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, client: JumboClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client

    def _fetch(self) -> dict:
        self.client.check_auth()
        return {
            "shopping_list": self.client.shopping_list(),
            "basket": self.client.basket(),
            "next_delivery": self.client.next_delivery(),
        }

    async def _async_update_data(self) -> dict:
        try:
            return await self.hass.async_add_executor_job(self._fetch)
        except JumboAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except JumboApiError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:  # noqa: BLE001 - keep the coordinator alive
            raise UpdateFailed(f"unexpected error: {err}") from err
