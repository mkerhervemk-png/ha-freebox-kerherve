"""Accès à la Freebox : connexion, appareils du réseau, contrôle parental."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from freebox_api import Freepybox

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import STORAGE_DIR

from .const import (
    API_VERSION,
    APP_DESC,
    DOMAIN,
    FILTER_DESC_PREFIX,
    LINK_TIMEOUT_SECONDS,
    MODE_ALLOWED,
    MODE_DENIED,
)

_LOGGER = logging.getLogger(__name__)


def token_path(hass: HomeAssistant, host: str) -> Path:
    """Fichier du jeton d'application (un par box)."""
    return Path(hass.config.path(STORAGE_DIR, DOMAIN)) / f"{host}.conf"


def normalize_mac(mac: str) -> str:
    return (mac or "").strip().upper()


def host_mac(host: dict[str, Any]) -> str | None:
    l2 = host.get("l2ident") or {}
    if l2.get("type") == "mac_address" and l2.get("id"):
        return normalize_mac(l2["id"])
    return None


def host_label(host: dict[str, Any]) -> str:
    name = host.get("primary_name") or ""
    if not name:
        for n in host.get("names") or []:
            if n.get("name"):
                name = n["name"]
                break
    return name or host_mac(host) or "Appareil inconnu"


class FreeboxKerherveApi:
    """Petite couche au-dessus de freebox-api."""

    def __init__(self, hass: HomeAssistant, host: str, port: int) -> None:
        self._hass = hass
        self.host = host
        self.port = port
        self._fbx: Freepybox | None = None

    async def async_open(self, link_timeout: int = LINK_TIMEOUT_SECONDS) -> None:
        """Ouvre la session. Au premier lien, attend l'appui sur ✓ en façade."""
        path = token_path(self._hass, self.host)
        await self._hass.async_add_executor_job(
            lambda: path.parent.mkdir(parents=True, exist_ok=True)
        )
        fbx = Freepybox(APP_DESC, path, API_VERSION)
        try:
            await asyncio.wait_for(fbx.open(self.host, self.port), link_timeout)
        except BaseException:
            await fbx.close()
            raise
        self._fbx = fbx

    async def async_close(self) -> None:
        if self._fbx is not None:
            await self._fbx.close()
            self._fbx = None

    @property
    def fbx(self) -> Freepybox:
        if self._fbx is None:
            raise RuntimeError("Session Freebox non ouverte")
        return self._fbx

    async def async_get_hosts(self) -> dict[str, dict[str, Any]]:
        """Appareils connus du réseau local, indexés par adresse MAC."""
        hosts = await self.fbx.lan.get_hosts_list("pub") or []
        out: dict[str, dict[str, Any]] = {}
        for host in hosts:
            mac = host_mac(host)
            if mac:
                out[mac] = host
        return out

    async def async_get_filters(self) -> list[dict[str, Any]]:
        return await self.fbx.parental.get_parental_filters() or []

    @staticmethod
    def filter_for_mac(filters: list[dict[str, Any]], mac: str) -> dict[str, Any] | None:
        mac = normalize_mac(mac)
        for flt in filters:
            if mac in {normalize_mac(m) for m in flt.get("macs") or []}:
                return flt
        return None

    async def async_set_internet(self, mac: str, label: str, allowed: bool) -> None:
        """Coupe ou rend l'accès Internet d'un appareil.

        Couper : règle forcée « refusé » (créée si besoin, marquée HA Kerherve).
        Rendre : la règle créée par HA est supprimée ; une règle faite dans
        Freebox OS repasse simplement sur son planning (forçage retiré).
        """
        filters = await self.async_get_filters()
        flt = self.filter_for_mac(filters, mac)
        ours = flt is not None and str(flt.get("desc") or "").startswith(FILTER_DESC_PREFIX)
        if allowed:
            if flt is None:
                return
            if ours and len(flt.get("macs") or []) == 1:
                await self.fbx.parental.delete_parental_filter(flt["id"])
            else:
                await self.fbx.parental.edit_parental_filter(
                    flt["id"], {"forced": False, "forced_mode": MODE_ALLOWED}
                )
            return
        if flt is None:
            flt = await self.fbx.parental.create_parental_filter(
                {
                    "macs": [mac.lower()],
                    "desc": f"{FILTER_DESC_PREFIX} — {label}"[:64],
                }
            )
        await self.fbx.parental.edit_parental_filter(
            flt["id"], {"forced": True, "forced_mode": MODE_DENIED}
        )
