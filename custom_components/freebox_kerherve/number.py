"""Réglages numériques : luminosité de l'écran et du bandeau LED."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import KerherveEntity

FIELDS = (("lcd_brightness", "brightness", "mdi:brightness-6"), ("led_brightness", "led_strip_brightness", "mdi:led-strip"))


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    lcd = (data.slow.data or {}).get("lcd") or {}
    async_add_entities(LcdNumber(data.slow, entry, key, field, icon) for key, field, icon in FIELDS if field in lcd)


class LcdNumber(KerherveEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, entry: ConfigEntry, key: str, field: str, icon: str) -> None:
        super().__init__(coordinator, entry, key)
        self._field = field
        self._attr_icon = icon

    @property
    def native_value(self) -> float | None:
        return (self.data.get("lcd") or {}).get(self._field)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.api.fbx.lcd.set_configuration({self._field: int(value)})
        await self.coordinator.async_request_refresh()
