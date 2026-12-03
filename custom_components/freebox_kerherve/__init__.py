"""Freebox Kerherve : accès Internet par appareil (contrôle parental Freebox)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .api import FreeboxKerherveApi
from .const import DOMAIN
from .coordinator import FreeboxKerherveCoordinator

PLATFORMS = [Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    api = FreeboxKerherveApi(hass, entry.data[CONF_HOST], entry.data[CONF_PORT])
    try:
        # Le jeton existe déjà : pas d'attente d'appui en façade ici.
        await api.async_open(link_timeout=30)
    except Exception as err:  # noqa: BLE001 - toute erreur réseau = réessayer
        raise ConfigEntryNotReady(f"Freebox injoignable : {err}") from err

    coordinator = FreeboxKerherveCoordinator(hass, api, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        coordinator: FreeboxKerherveCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.api.async_close()
    return ok
