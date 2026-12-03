"""Bases communes des entités."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import host_label
from .const import DOMAIN


def box_device(entry: ConfigEntry) -> DeviceInfo:
    """Appareil « Freebox Kerherve » qui regroupe les réglages de la box."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="Freebox Kerherve",
        manufacturer="Free",
        model="Freebox (contrôle avancé)",
    )


def host_device(mac: str, host: dict[str, Any] | None) -> DeviceInfo:
    """Rattache l'entité à l'appareil existant de la Freebox officielle (même MAC)."""
    return DeviceInfo(
        connections={(CONNECTION_NETWORK_MAC, mac.lower())},
        name=host_label(host) if host else mac,
    )


class KerherveEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key.split(":")[0]
        self._attr_device_info = box_device(entry)

    @property
    def data(self) -> dict[str, Any]:
        return self.coordinator.data or {}
