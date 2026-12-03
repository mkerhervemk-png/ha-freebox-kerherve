"""Présence Wi-Fi / filaire des appareils suivis (actifs dès l'installation)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import ScannerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import host_ipv4, host_label, normalize_mac
from .const import CONF_MACS, DOMAIN
from .entity import KerherveEntity, host_device


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        FreeboxPresence(data.fast, entry, normalize_mac(m)) for m in entry.options.get(CONF_MACS, [])
    )


class FreeboxPresence(KerherveEntity, ScannerEntity):
    _attr_translation_key = "presence"

    def __init__(self, coordinator, entry: ConfigEntry, mac: str) -> None:
        super().__init__(coordinator, entry, f"presence:{mac}")
        self._mac = mac
        self._attr_device_info = host_device(mac, self._host)

    @property
    def _host(self) -> dict[str, Any]:
        return self.data.get("hosts", {}).get(self._mac, {})

    @property
    def entity_registry_enabled_default(self) -> bool:
        # Contrairement à la Freebox officielle : choisi = suivi tout de suite.
        return True

    @property
    def is_connected(self) -> bool:
        return bool(self._host.get("active"))

    @property
    def mac_address(self) -> str:
        return self._mac

    @property
    def ip_address(self) -> str | None:
        return host_ipv4(self._host)

    @property
    def hostname(self) -> str | None:
        return host_label(self._host) if self._host else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        h = self._host
        ap = h.get("access_point") or {}
        wifi = ap.get("wifi_information") or {}
        return {
            "type_connexion": ap.get("connectivity_type"),
            "bande_wifi": wifi.get("band"),
            "signal_wifi": wifi.get("signal"),
            "derniere_activite": h.get("last_activity"),
            "fabricant": h.get("vendor_name"),
        }
