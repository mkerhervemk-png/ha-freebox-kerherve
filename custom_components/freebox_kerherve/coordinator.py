"""Rafraîchissement : appareils du réseau + règles de contrôle parental."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from freebox_api.exceptions import HttpRequestError, InsufficientPermissionsError

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FreeboxKerherveApi
from .const import DOMAIN, SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class FreeboxKerherveCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant, api: FreeboxKerherveApi, entry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            hosts = await self.api.async_get_hosts()
            filters = await self.api.async_get_filters()
        except InsufficientPermissionsError as err:
            raise UpdateFailed(
                "Droit « contrôle parental » manquant : Freebox OS → Paramètres → "
                "Gestion des accès → Applications → Home Assistant Kerherve"
            ) from err
        except HttpRequestError as err:
            raise UpdateFailed(f"Freebox injoignable : {err}") from err
        return {"hosts": hosts, "filters": filters}
