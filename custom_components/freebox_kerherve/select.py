"""Animation du bandeau LED (Freebox Ultra)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import KerherveEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    lcd = (data.slow.data or {}).get("lcd") or {}
    if lcd.get("available_led_strip_animations"):
        async_add_entities([LedAnimationSelect(data.slow, entry)])


class LedAnimationSelect(KerherveEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:animation-play"

    def __init__(self, coordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "led_animation")

    @property
    def options(self) -> list[str]:
        return list((self.data.get("lcd") or {}).get("available_led_strip_animations") or [])

    @property
    def current_option(self) -> str | None:
        return (self.data.get("lcd") or {}).get("led_strip_animation")

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.api.fbx.lcd.set_configuration({"led_strip_animation": option})
        await self.coordinator.async_request_refresh()
