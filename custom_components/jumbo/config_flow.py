"""Config flow for the Jumbo integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector

from .api import JumboApiError, JumboAuthError, JumboClient, parse_cookies
from .const import CONF_COOKIES, CONF_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME, default="Jumbo"): str,
        vol.Required(CONF_COOKIES): selector.TextSelector(
            selector.TextSelectorConfig(multiline=True)
        ),
    }
)


class JumboConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Jumbo."""

    VERSION = 1

    def __init__(self) -> None:
        self._reauth_entry: ConfigEntry | None = None

    async def _validate(self, cookie_text: str) -> tuple[dict[str, str] | None, str | None]:
        try:
            cookies = parse_cookies(cookie_text)
        except (ValueError, TypeError):
            return None, "invalid_format"
        client = JumboClient(cookies)
        try:
            await self.hass.async_add_executor_job(client.check_auth)
        except JumboAuthError:
            return None, "invalid_auth"
        except JumboApiError:
            return None, "cannot_connect"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error validating Jumbo cookies")
            return None, "unknown"
        return cookies, None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cookies, error = await self._validate(user_input[CONF_COOKIES])
            if error:
                errors[CONF_COOKIES] = error
            else:
                return self.async_create_entry(
                    title=user_input.get(CONF_NAME) or "Jumbo",
                    data={CONF_COOKIES: cookies},
                )
        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        self._reauth_entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        assert self._reauth_entry is not None
        if user_input is not None:
            cookies, error = await self._validate(user_input[CONF_COOKIES])
            if error:
                errors[CONF_COOKIES] = error
            else:
                return self.async_update_reload_and_abort(
                    self._reauth_entry, data={**self._reauth_entry.data, CONF_COOKIES: cookies}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_COOKIES): selector.TextSelector(
                        selector.TextSelectorConfig(multiline=True)
                    )
                }
            ),
            errors=errors,
            description_placeholders={"name": self._reauth_entry.title},
        )
