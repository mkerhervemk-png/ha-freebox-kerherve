"""Rafraîchissement : rapide (30 s) pour le réseau, lent (5 min) pour les réglages."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from freebox_api.exceptions import HttpRequestError, InsufficientPermissionsError

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FreeboxKerherveApi, host_label
from .const import DOMAIN, EVENT_NEW_DEVICE, SCAN_INTERVAL_SECONDS, SLOW_SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class FreeboxKerherveCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Appareils, règles parentales, stations Wi-Fi, Player."""

    def __init__(self, hass: HomeAssistant, api: FreeboxKerherveApi, entry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_rapide",
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.api = api
        self.player_id: int | None = None
        self._known_macs: set[str] | None = None
        self._perm_warned = False

    async def _async_update_data(self) -> dict[str, Any]:
        api = self.api
        try:
            hosts = await api.async_get_hosts()
        except HttpRequestError as err:
            raise UpdateFailed(f"Freebox injoignable : {err}") from err
        try:
            controls = await api.async_get_network_controls()
            self._perm_warned = False
        except InsufficientPermissionsError:
            if not self._perm_warned:
                _LOGGER.warning(
                    "Droit « contrôle parental / profils » manquant : Freebox OS → Paramètres → "
                    "Gestion des accès → Applications → Home Assistant Kerherve"
                )
                self._perm_warned = True
            controls = None
        except HttpRequestError as err:
            if not self._perm_warned:
                _LOGGER.warning("Profils Freebox illisibles : %s", err)
                self._perm_warned = True
            controls = None

        self._detect_new_devices(hosts)

        player_status = player_volume = None
        if self.player_id is not None:
            player_status = await api.safe(api.fbx.player.get_player_status(self.player_id), "état du Player")
            player_volume = await api.safe(api.fbx.player.get_player_volume(self.player_id), "volume du Player")

        return {
            "hosts": hosts,
            "controls": controls,
            "stations": await api.async_get_stations(),
            "downloads": await api.safe(api.fbx.download.get_download_stats(), "téléchargements"),
            "player_status": player_status,
            "player_volume": player_volume,
        }

    def _detect_new_devices(self, hosts: dict[str, dict[str, Any]]) -> None:
        macs = set(hosts)
        if self._known_macs is not None:
            for mac in sorted(macs - self._known_macs):
                h = hosts[mac]
                self.hass.bus.async_fire(
                    EVENT_NEW_DEVICE,
                    {
                        "mac": mac,
                        "nom": host_label(h),
                        "fabricant": h.get("vendor_name"),
                        "connecte": bool(h.get("active")),
                    },
                )
        self._known_macs = macs


class FreeboxKerherveSlowCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Réglages de la box : écran/LED, partages, redirections, Wi-Fi, connexion."""

    def __init__(self, hass: HomeAssistant, api: FreeboxKerherveApi, entry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_lent",
            update_interval=timedelta(seconds=SLOW_SCAN_INTERVAL_SECONDS),
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        api, fbx = self.api, self.api.fbx
        data = {
            "lcd": await api.safe(fbx.lcd.get_configuration(), "écran / LED"),
            "samba": await api.safe(fbx.netshare.get_samba_configuration(), "partage Samba"),
            "ftp": await api.safe(fbx.ftp.get_ftp_configuration(), "FTP"),
            "upnpav": await api.safe(fbx.upnpav.get_configuration(), "UPnP AV"),
            "dmz": await api.safe(fbx.fw.get_dmz_configuration(), "DMZ"),
            "redirs": await api.safe(fbx.fw.get_all_port_forwarding_configuration(), "redirections de ports"),
            "wifi_planning": await api.safe(fbx.wifi.get_wifi_planning(), "planning Wi-Fi"),
            "guest_keys": await api.safe(fbx.wifi.get_wifi_custom_keys(), "clés Wi-Fi invité"),
            "connection": await api.safe(fbx.connection.get_status(), "connexion"),
        }
        if all(v is None for v in data.values()):
            raise UpdateFailed("Aucun réglage de la Freebox lisible (droits de l'application ?)")
        return data
