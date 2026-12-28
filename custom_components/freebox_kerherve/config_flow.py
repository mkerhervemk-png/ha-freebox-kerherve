"""Configuration : liaison à la Freebox puis choix des appareils."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv

from .api import FreeboxKerherveApi, host_label
from .const import CONF_MACS, DEFAULT_HOST, DEFAULT_PORT, DOMAIN
from .ultimate import CONF_ULTIMATE_ADVANCED, CONF_ULTIMATE_DISRUPTIVE, CONF_ULTIMATE_WRITES

_LOGGER = logging.getLogger(__name__)


def _device_choices(hosts: dict[str, dict[str, Any]]) -> dict[str, str]:
    items = sorted(hosts.items(), key=lambda kv: host_label(kv[1]).lower())
    return {
        mac: f"{host_label(h)} ({mac}){'' if h.get('active') else ' — hors ligne'}"
        for mac, h in items
    }


class FreeboxKerherveConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._host = DEFAULT_HOST
        self._port = DEFAULT_PORT
        self._hosts: dict[str, dict[str, Any]] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._host = user_input[CONF_HOST]
            self._port = user_input[CONF_PORT]
            await self.async_set_unique_id(self._host)
            self._abort_if_unique_id_configured()
            return await self.async_step_link()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
                    vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
                }
            ),
        )

    async def async_step_link(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Appuie sur ✓ en façade de la Freebox après avoir cliqué sur Valider."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api = FreeboxKerherveApi(self.hass, self._host, self._port)
            try:
                await api.async_open()
                self._hosts = await api.async_get_hosts()
            except asyncio.TimeoutError:
                errors["base"] = "link_timeout"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Liaison Freebox impossible")
                errors["base"] = "cannot_connect"
            finally:
                await api.async_close()
            if not errors:
                return await self.async_step_devices()
        return self.async_show_form(step_id="link", errors=errors)

    async def async_step_devices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title=f"Freebox Kerherve ({self._host})",
                data={CONF_HOST: self._host, CONF_PORT: self._port},
                options={CONF_MACS: user_input.get(CONF_MACS, [])},
            )
        return self.async_show_form(
            step_id="devices",
            data_schema=vol.Schema(
                {vol.Optional(CONF_MACS, default=[]): cv.multi_select(_device_choices(self._hosts))}
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FreeboxKerherveOptionsFlow()


class FreeboxKerherveOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={
                **self.config_entry.options,
                CONF_MACS: user_input.get(CONF_MACS, []),
                CONF_ULTIMATE_WRITES: user_input.get(CONF_ULTIMATE_WRITES, False),
                CONF_ULTIMATE_ADVANCED: user_input.get(CONF_ULTIMATE_ADVANCED, False),
                CONF_ULTIMATE_DISRUPTIVE: user_input.get(CONF_ULTIMATE_DISRUPTIVE, False),
            })
        runtime = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        hosts = (runtime.fast.data or {}).get("hosts", {}) if runtime else {}
        current = list(self.config_entry.options.get(CONF_MACS, []))
        choices = _device_choices(hosts)
        for mac in current:  # garder les appareils choisis même hors liste
            choices.setdefault(mac, f"{mac} — absent de la Freebox")
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_MACS, default=current): cv.multi_select(choices),
                    vol.Optional(CONF_ULTIMATE_WRITES, default=self.config_entry.options.get(
                        CONF_ULTIMATE_WRITES, False)): bool,
                    vol.Optional(CONF_ULTIMATE_ADVANCED, default=self.config_entry.options.get(
                        CONF_ULTIMATE_ADVANCED, False)): bool,
                    vol.Optional(CONF_ULTIMATE_DISRUPTIVE, default=self.config_entry.options.get(
                        CONF_ULTIMATE_DISRUPTIVE, False)): bool,
                }
            ),
        )
