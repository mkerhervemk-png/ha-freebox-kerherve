"""Freebox Kerherve : tout ce que la Freebox permet, en complément de l'intégration officielle."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .api import FreeboxKerherveApi
from .const import (
    DOMAIN,
    SERVICE_CHANNEL,
    SERVICE_DOWNLOAD,
    SERVICE_GUEST_WIFI,
    SERVICE_OPEN_URL,
)
from .coordinator import FreeboxKerherveCoordinator, FreeboxKerherveSlowCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BUTTON,
    Platform.DEVICE_TRACKER,
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


@dataclass
class FreeboxKerherveData:
    api: FreeboxKerherveApi
    fast: FreeboxKerherveCoordinator
    slow: FreeboxKerherveSlowCoordinator
    player: dict[str, Any] | None = None
    channels: dict[str, dict[str, Any]] = field(default_factory=dict)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    api = FreeboxKerherveApi(hass, entry.data[CONF_HOST], entry.data[CONF_PORT])
    try:
        # Le jeton existe déjà : pas d'attente d'appui en façade ici.
        await api.async_open(link_timeout=30)
    except Exception as err:  # noqa: BLE001 - toute erreur réseau = réessayer
        raise ConfigEntryNotReady(f"Freebox injoignable : {err}") from err

    fast = FreeboxKerherveCoordinator(hass, api, entry)
    slow = FreeboxKerherveSlowCoordinator(hass, api, entry)

    # Freebox Player pilotable (API disponible), et ses chaînes.
    players = await api.safe(api.fbx.player.get_players(), "liste des Player") or []
    player = next((p for p in players if p.get("api_available") and p.get("reachable", True)), None)
    player = player or next((p for p in players if p.get("api_available")), None)
    channels: dict[str, dict[str, Any]] = {}
    if player:
        fast.player_id = int(player["id"])
        channels = await api.async_get_tv_channels()

    await fast.async_config_entry_first_refresh()
    await slow.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = FreeboxKerherveData(
        api=api, fast=fast, slow=slow, player=player, channels=channels
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_register_services(hass)
    try:
        from .ultimate_panel import async_setup_ultimate

        await async_setup_ultimate(hass)
    except Exception:  # Keep the existing entities/services available without the optional panel.
        _LOGGER.exception("Freebox Ultimate panel unavailable")
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        data: FreeboxKerherveData = hass.data[DOMAIN].pop(entry.entry_id)
        try:
            from .ultimate_panel import async_unload_ultimate

            async_unload_ultimate(hass, entry.entry_id)
        except Exception:
            _LOGGER.exception("Freebox Ultimate panel cleanup failed")
        await data.api.async_close()
        if not hass.data[DOMAIN]:
            for service in (SERVICE_GUEST_WIFI, SERVICE_DOWNLOAD, SERVICE_OPEN_URL, SERVICE_CHANNEL):
                hass.services.async_remove(DOMAIN, service)
    return ok


def _first(hass: HomeAssistant) -> FreeboxKerherveData:
    entries = list((hass.data.get(DOMAIN) or {}).values())
    if not entries:
        raise HomeAssistantError("Freebox Kerherve n'est pas chargée")
    return entries[0]


def find_channel(channels: dict[str, dict[str, Any]], wanted: str) -> int | None:
    """Numéro de chaîne depuis un nom (« Gulli », « tf1 ») ou un numéro (« 1 »)."""
    text = str(wanted).strip()
    if text.isdigit():
        return int(text)
    low = text.lower().replace(" ", "")
    for name, ch in channels.items():
        if name.lower().replace(" ", "") == low:
            return int(ch["number"])
    for name, ch in channels.items():
        if low in name.lower().replace(" ", ""):
            return int(ch["number"])
    return None


async def async_open_channel(data: FreeboxKerherveData, wanted: str) -> int:
    if data.fast.player_id is None:
        raise HomeAssistantError("Aucun Freebox Player pilotable")
    number = find_channel(data.channels, wanted)
    if number is None:
        raise HomeAssistantError(f"Chaîne introuvable : {wanted}")
    await data.api.fbx.player.open_media_url(f"tv:?channel={number}", data.fast.player_id)
    return number


def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_CHANNEL):
        return

    async def guest_wifi(call: ServiceCall) -> ServiceResponse:
        data = _first(hass)
        result = await data.api.async_create_guest_key(
            call.data["description"],
            int(call.data["duree_heures"] * 3600),
            call.data["acces"],
            call.data["utilisations_max"],
        )
        await data.slow.async_request_refresh()
        return {"cle": result["cle"], "duree_heures": call.data["duree_heures"], "acces": result["acces"]}

    async def download(call: ServiceCall) -> ServiceResponse:
        data = _first(hass)
        res = await data.api.fbx.download.add_download_task_from_url(call.data["url"])
        await data.fast.async_request_refresh()
        return {"resultat": res}

    async def open_url(call: ServiceCall) -> None:
        data = _first(hass)
        if data.fast.player_id is None:
            raise HomeAssistantError("Aucun Freebox Player pilotable")
        await data.api.fbx.player.open_media_url(call.data["url"], data.fast.player_id)

    async def channel(call: ServiceCall) -> ServiceResponse:
        number = await async_open_channel(_first(hass), call.data["chaine"])
        return {"numero": number}

    hass.services.async_register(
        DOMAIN,
        SERVICE_GUEST_WIFI,
        guest_wifi,
        schema=vol.Schema(
            {
                vol.Optional("duree_heures", default=4): vol.All(vol.Coerce(float), vol.Range(min=0.5, max=720)),
                vol.Optional("description", default="Invités"): cv.string,
                vol.Optional("acces", default="net_only"): vol.In(["net_only", "full"]),
                vol.Optional("utilisations_max", default=0): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
            }
        ),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DOWNLOAD,
        download,
        schema=vol.Schema({vol.Required("url"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_OPEN_URL, open_url, schema=vol.Schema({vol.Required("url"): cv.string})
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CHANNEL,
        channel,
        schema=vol.Schema({vol.Required("chaine"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
