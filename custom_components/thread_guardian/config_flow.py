"""Config flow for Thread Monitor."""

from __future__ import annotations
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback

from .const import (
    CONF_AUTO_HEAL, CONF_BATTERY_THRESHOLD, CONF_COOLDOWN, CONF_NOTIFY_SERVICE,
    CONF_OFFLINE_WAIT, CONF_OTBR_ENABLED, CONF_OTBR_SLUG, CONF_OTBR_WAIT,
    CONF_STAGE2_WAIT, CONF_ZOMBIE_HOURS, DEFAULT_AUTO_HEAL,
    DEFAULT_BATTERY_THRESHOLD, DEFAULT_COOLDOWN, DEFAULT_NOTIFY_SERVICE,
    DEFAULT_OFFLINE_WAIT, DEFAULT_OTBR_ENABLED, DEFAULT_OTBR_SLUG,
    DEFAULT_OTBR_WAIT, DEFAULT_STAGE2_WAIT, DEFAULT_ZOMBIE_HOURS, DOMAIN,
)


def _build_schema(defaults: dict) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(CONF_AUTO_HEAL, default=defaults.get(CONF_AUTO_HEAL, DEFAULT_AUTO_HEAL)): bool,
            vol.Optional(CONF_OFFLINE_WAIT, default=defaults.get(CONF_OFFLINE_WAIT, DEFAULT_OFFLINE_WAIT)): vol.All(int, vol.Range(min=1, max=180)),
            vol.Optional(CONF_STAGE2_WAIT, default=defaults.get(CONF_STAGE2_WAIT, DEFAULT_STAGE2_WAIT)): vol.All(int, vol.Range(min=1, max=120)),
            vol.Optional(CONF_OTBR_ENABLED, default=defaults.get(CONF_OTBR_ENABLED, DEFAULT_OTBR_ENABLED)): bool,
            vol.Optional(CONF_OTBR_SLUG, default=defaults.get(CONF_OTBR_SLUG, DEFAULT_OTBR_SLUG)): str,
            vol.Optional(CONF_OTBR_WAIT, default=defaults.get(CONF_OTBR_WAIT, DEFAULT_OTBR_WAIT)): vol.All(int, vol.Range(min=5, max=120)),
            vol.Optional(CONF_COOLDOWN, default=defaults.get(CONF_COOLDOWN, DEFAULT_COOLDOWN)): vol.All(int, vol.Range(min=10, max=360)),
            vol.Optional(CONF_BATTERY_THRESHOLD, default=defaults.get(CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD)): vol.All(int, vol.Range(min=5, max=50)),
            vol.Optional(CONF_ZOMBIE_HOURS, default=defaults.get(CONF_ZOMBIE_HOURS, DEFAULT_ZOMBIE_HOURS)): vol.All(int, vol.Range(min=2, max=72)),
            vol.Optional(CONF_NOTIFY_SERVICE, default=defaults.get(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE)): str,
        }
    )


class ThreadGuardianConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle initial setup."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="Thread Monitor", data={}, options=user_input)
        return self.async_show_form(step_id="user", data_schema=_build_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ThreadGuardianOptionsFlow()


class ThreadGuardianOptionsFlow(config_entries.OptionsFlow):
    """Handle options changes in UI."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_build_schema(current))
