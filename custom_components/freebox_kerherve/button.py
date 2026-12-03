"""Boutons : allumer à distance (Wake-on-LAN), appels lus, WPS."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import normalize_mac
from .const import CONF_MACS, DOMAIN
from .entity import KerherveEntity, host_device


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    entities: list[ButtonEntity] = [
        WakeOnLanButton(data.fast, entry, normalize_mac(m)) for m in entry.options.get(CONF_MACS, [])
    ]
    entities += [MarkCallsReadButton(data.fast, entry), WpsButton(data.fast, entry)]
    async_add_entities(entities)


class WakeOnLanButton(KerherveEntity, ButtonEntity):
    _attr_icon = "mdi:power"

    def __init__(self, coordinator, entry: ConfigEntry, mac: str) -> None:
        super().__init__(coordinator, entry, f"wake:{mac}")
        self._mac = mac
        self._attr_device_info = host_device(mac, self.data.get("hosts", {}).get(mac))
        # Désactivé par défaut : utile seulement pour un PC compatible Wake-on-LAN.
        self._attr_entity_registry_enabled_default = False

    async def async_press(self) -> None:
        await self.coordinator.api.async_wake(self._mac)


class MarkCallsReadButton(KerherveEntity, ButtonEntity):
    _attr_icon = "mdi:phone-check"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "calls_read")

    async def async_press(self) -> None:
        await self.coordinator.api.fbx.call.mark_calls_log_as_read()


class WpsButton(KerherveEntity, ButtonEntity):
    """Lance une association WPS sur le premier réseau Wi-Fi (2 minutes)."""

    _attr_icon = "mdi:wifi-plus"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "wps")

    async def async_press(self) -> None:
        fbx = self.coordinator.api.fbx
        bss = await fbx.wifi.get_bss() or []
        target = next((b for b in bss if (b.get("status") or {}).get("state") == "active"), None) or (bss[0] if bss else None)
        if target:
            await fbx.wifi.start_wps_session({"bssid": target.get("id") or target.get("bssid")})
