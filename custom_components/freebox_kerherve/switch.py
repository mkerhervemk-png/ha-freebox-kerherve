"""Interrupteurs : accès Internet par appareil, bandeau LED, partages, DMZ, redirections, planning Wi-Fi."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import FreeboxKerherveApi, host_label, normalize_mac
from .const import CONF_MACS, DOMAIN, FILTER_DESC_PREFIX, MODE_DENIED
from .entity import KerherveEntity, host_device


@dataclass(frozen=True)
class SettingSwitch:
    key: str
    section: str
    field: str
    icon: str
    setter: Callable[[Any, bool], Any]  # (fbx, valeur) -> coroutine


SETTING_SWITCHES = (
    SettingSwitch("led_strip", "lcd", "led_strip_enabled", "mdi:led-strip-variant",
                  lambda fbx, v: fbx.lcd.set_configuration({"led_strip_enabled": v})),
    SettingSwitch("samba", "samba", "file_share_enabled", "mdi:folder-network",
                  lambda fbx, v: fbx.netshare.set_samba_configuration({"file_share_enabled": v})),
    SettingSwitch("ftp", "ftp", "enabled", "mdi:folder-upload",
                  lambda fbx, v: fbx.ftp.set_ftp_configuration({"enabled": v})),
    SettingSwitch("upnpav", "upnpav", "enabled", "mdi:cast",
                  lambda fbx, v: fbx.upnpav.set_configuration({"enabled": v})),
    SettingSwitch("dmz", "dmz", "enabled", "mdi:shield-alert-outline",
                  lambda fbx, v: fbx.fw.set_dmz_configuration({"enabled": v})),
    SettingSwitch("wifi_planning", "wifi_planning", "use_planning", "mdi:wifi-cog",
                  lambda fbx, v: fbx.wifi.set_wifi_planning({"use_planning": v})),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    entities: list[SwitchEntity] = [
        InternetAccessSwitch(data.fast, entry, normalize_mac(m))
        for m in entry.options.get(CONF_MACS, [])
    ]
    for nc in (data.fast.data or {}).get("controls") or []:
        if not str(nc.get("name") or "").startswith(FILTER_DESC_PREFIX):
            entities.append(ProfileInternetSwitch(data.fast, entry, nc))
    slow = data.slow.data or {}
    for desc in SETTING_SWITCHES:
        section = slow.get(desc.section)
        if isinstance(section, dict) and desc.field in section:
            entities.append(SettingSwitchEntity(data.slow, entry, desc))
    for redir in slow.get("redirs") or []:
        if "id" in redir:
            entities.append(RedirectionSwitch(data.slow, entry, redir))
    async_add_entities(entities)


class InternetAccessSwitch(KerherveEntity, SwitchEntity):
    """ON = Internet autorisé, OFF = coupé par le contrôle parental."""

    _attr_icon = "mdi:web"

    def __init__(self, coordinator, entry: ConfigEntry, mac: str) -> None:
        super().__init__(coordinator, entry, f"internet_access:{mac}")
        self._attr_translation_key = "internet_access"
        self._mac = mac
        self._attr_device_info = host_device(mac, self.data.get("hosts", {}).get(mac))

    @property
    def _host(self) -> dict[str, Any]:
        return self.data.get("hosts", {}).get(self._mac, {})

    @property
    def _control(self) -> dict[str, Any] | None:
        return FreeboxKerherveApi.control_for_mac(self.data.get("controls") or [], self._mac)

    @property
    def available(self) -> bool:
        return super().available and self.data.get("controls") is not None

    @property
    def is_on(self) -> bool:
        nc = self._control
        return nc is None or nc.get("current_mode") != MODE_DENIED

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        nc = self._control or {}
        return {
            "mac": self._mac,
            "appareil": host_label(self._host) if self._host else None,
            "connecte": bool(self._host.get("active")),
            "profil": nc.get("name"),
            "mode": nc.get("current_mode"),
            "mode_planning": nc.get("rule_mode"),
            "force": nc.get("override"),
        }

    async def _set(self, allowed: bool) -> None:
        label = host_label(self._host) if self._host else self._mac
        await self.coordinator.api.async_set_internet(self._mac, label, allowed)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class SettingSwitchEntity(KerherveEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry: ConfigEntry, desc: SettingSwitch) -> None:
        super().__init__(coordinator, entry, desc.key)
        self._desc = desc
        self._attr_icon = desc.icon

    @property
    def is_on(self) -> bool | None:
        section = self.data.get(self._desc.section)
        return bool(section.get(self._desc.field)) if isinstance(section, dict) else None

    async def _set(self, value: bool) -> None:
        await self._desc.setter(self.coordinator.api.fbx, value)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class RedirectionSwitch(KerherveEntity, SwitchEntity):
    """Une redirection de port de Freebox OS, activable / désactivable."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:router-network"

    def __init__(self, coordinator, entry: ConfigEntry, redir: dict[str, Any]) -> None:
        super().__init__(coordinator, entry, f"redir:{redir['id']}")
        self._attr_translation_key = None
        self._id = redir["id"]
        label = redir.get("comment") or redir.get("hostname") or f"{redir.get('lan_ip')}:{redir.get('lan_port')}"
        self._attr_name = f"Redirection {label} ({redir.get('ip_proto', '')} {redir.get('wan_port_start')})"

    @property
    def _redir(self) -> dict[str, Any] | None:
        return next((r for r in self.data.get("redirs") or [] if r.get("id") == self._id), None)

    @property
    def available(self) -> bool:
        return super().available and self._redir is not None

    @property
    def is_on(self) -> bool | None:
        r = self._redir
        return bool(r.get("enabled")) if r else None

    async def _set(self, value: bool) -> None:
        await self.coordinator.api.fbx.fw.edit_port_forwarding_configuration(self._id, {"enabled": value})
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class ProfileInternetSwitch(KerherveEntity, SwitchEntity):
    """Accès Internet d'un profil Freebox (ex. « Iwan ») : ON autorisé, OFF coupé."""

    _attr_icon = "mdi:account-lock-open"

    def __init__(self, coordinator, entry: ConfigEntry, nc: dict[str, Any]) -> None:
        super().__init__(coordinator, entry, f"profile_internet:{nc['profile_id']}")
        self._attr_translation_key = None
        self._pid = int(nc["profile_id"])
        self._attr_name = f"Internet profil {nc.get('name')}"

    @property
    def _control(self) -> dict[str, Any] | None:
        return next((c for c in self.data.get("controls") or [] if int(c.get("profile_id", -1)) == self._pid), None)

    @property
    def available(self) -> bool:
        return super().available and self._control is not None

    @property
    def is_on(self) -> bool | None:
        nc = self._control
        return None if nc is None else nc.get("current_mode") != MODE_DENIED

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        nc = self._control or {}
        return {
            "profil_id": self._pid,
            "appareils": nc.get("hosts") or nc.get("macs"),
            "mode": nc.get("current_mode"),
            "mode_planning": nc.get("rule_mode"),
            "force": nc.get("override"),
            "prochain_changement": nc.get("next_change"),
        }

    async def _set(self, value: bool) -> None:
        nc = self._control or {}
        await self.coordinator.api.async_set_profile_internet(self._pid, value, nc.get("rule_mode"))
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
