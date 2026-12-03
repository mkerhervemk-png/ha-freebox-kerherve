"""Interrupteurs « Accès Internet » : ON = autorisé, OFF = coupé par la Freebox."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import FreeboxKerherveApi, host_label, normalize_mac
from .const import CONF_MACS, DOMAIN, MODE_DENIED
from .coordinator import FreeboxKerherveCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: FreeboxKerherveCoordinator = hass.data[DOMAIN][entry.entry_id]
    macs = [normalize_mac(m) for m in entry.options.get(CONF_MACS, [])]
    async_add_entities(InternetAccessSwitch(coordinator, entry, mac) for mac in macs)


class InternetAccessSwitch(CoordinatorEntity[FreeboxKerherveCoordinator], SwitchEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "internet_access"
    _attr_icon = "mdi:web"

    def __init__(self, coordinator: FreeboxKerherveCoordinator, entry: ConfigEntry, mac: str) -> None:
        super().__init__(coordinator)
        self._mac = mac
        self._attr_unique_id = f"{entry.entry_id}_{mac}_internet"
        host = (coordinator.data or {}).get("hosts", {}).get(mac, {})
        # Rattaché à l'appareil déjà créé par la Freebox officielle (même MAC).
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_NETWORK_MAC, mac.lower())},
            name=host_label(host) if host else mac,
        )

    @property
    def _host(self) -> dict[str, Any]:
        return (self.coordinator.data or {}).get("hosts", {}).get(self._mac, {})

    @property
    def _filter(self) -> dict[str, Any] | None:
        filters = (self.coordinator.data or {}).get("filters", [])
        return FreeboxKerherveApi.filter_for_mac(filters, self._mac)

    @property
    def is_on(self) -> bool:
        flt = self._filter
        return flt is None or flt.get("filter_state") != MODE_DENIED

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        flt = self._filter or {}
        return {
            "mac": self._mac,
            "appareil": host_label(self._host) if self._host else None,
            "connecte": bool(self._host.get("active")),
            "regle": flt.get("desc"),
            "etat_regle": flt.get("filter_state"),
            "mode_regle": flt.get("scheduling_mode"),
        }

    async def _set(self, allowed: bool) -> None:
        label = host_label(self._host) if self._host else self._mac
        await self.coordinator.api.async_set_internet(self._mac, label, allowed)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
