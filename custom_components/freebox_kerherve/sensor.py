"""Capteurs : appareils connectés, Wi-Fi, téléchargements, connexion, clés invité."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import host_label
from .advanced import diagnostics
from .const import DOMAIN
from .entity import KerherveEntity


def _connected(d: dict[str, Any]) -> int:
    return sum(1 for h in (d.get("hosts") or {}).values() if h.get("active"))


def _connected_attrs(d: dict[str, Any]) -> dict[str, Any]:
    names = sorted(host_label(h) for h in (d.get("hosts") or {}).values() if h.get("active"))
    return {"appareils": names[:60]}


def _stations(d: dict[str, Any]) -> int | None:
    st = d.get("stations")
    return sum(st.values()) if isinstance(st, dict) else None


def _dl(field: str) -> Callable[[dict[str, Any]], Any]:
    return lambda d: (d.get("downloads") or {}).get(field)


def _conn(field: str) -> Callable[[dict[str, Any]], Any]:
    return lambda d: (d.get("connection") or {}).get(field)


def _mbps(field: str) -> Callable[[dict[str, Any]], Any]:
    def f(d: dict[str, Any]) -> Any:
        v = (d.get("connection") or {}).get(field)
        return round(v / 1_000_000) if isinstance(v, (int, float)) else None
    return f


def _guest_keys(d: dict[str, Any]) -> int | None:
    keys = d.get("guest_keys")
    return len(keys) if isinstance(keys, list) else None


@dataclass(frozen=True)
class Desc:
    key: str
    slow: bool
    value: Callable[[dict[str, Any]], Any]
    icon: str
    unit: str | None = None
    measurement: bool = False
    diagnostic: bool = False
    attrs: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    needs: str | None = None  # clé de données requise pour créer le capteur


SENSORS = (
    Desc("connected_devices", False, _connected, "mdi:lan-connect", "appareils", True, attrs=_connected_attrs, needs="hosts"),
    Desc("wifi_stations", False, _stations, "mdi:wifi", "appareils", True,
         attrs=lambda d: {"par_bande": d.get("stations") or {}}, needs="stations"),
    Desc("downloads_active", False, _dl("nb_tasks_active"), "mdi:download", "téléchargements", True, needs="downloads"),
    Desc("download_rate", False, lambda d: round(((d.get("downloads") or {}).get("rx_rate") or 0) / 1000), "mdi:download-network",
         "ko/s", True, needs="downloads"),
    Desc("connection_state", True, _conn("state"), "mdi:web-check", diagnostic=True, needs="connection"),
    Desc("public_ipv4", True, _conn("ipv4"), "mdi:ip-network", diagnostic=True, needs="connection"),
    Desc("connection_media", True, _conn("media"), "mdi:fiber-optic", diagnostic=True, needs="connection"),
    Desc("bandwidth_down", True, _mbps("bandwidth_down"), "mdi:speedometer", "Mb/s", True, diagnostic=True, needs="connection"),
    Desc("bandwidth_up", True, _mbps("bandwidth_up"), "mdi:speedometer-slow", "Mb/s", True, diagnostic=True, needs="connection"),
    Desc("guest_keys", True, _guest_keys, "mdi:key-wireless", "clés", needs="guest_keys",
         attrs=lambda d: {"cles": [((k.get("params") or {}).get("description"), k.get("remaining")) for k in d.get("guest_keys") or []]}),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for desc in SENSORS:
        coord = data.slow if desc.slow else data.fast
        if (coord.data or {}).get(desc.needs) is not None:
            entities.append(FreeboxKerherveSensor(coord, entry, desc))
    # Optional local health sensor; reuses historical updates, no new API calls.
    entities.append(UltimateDiagnosticSensor(data.fast, data.slow, entry))
    async_add_entities(entities)


class FreeboxKerherveSensor(KerherveEntity, SensorEntity):
    def __init__(self, coordinator, entry: ConfigEntry, desc: Desc) -> None:
        super().__init__(coordinator, entry, desc.key)
        self._desc = desc
        self._attr_icon = desc.icon
        self._attr_native_unit_of_measurement = desc.unit
        if desc.measurement:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        if desc.diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> Any:
        return self._desc.value(self.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self._desc.attrs(self.data) if self._desc.attrs else None


class UltimateDiagnosticSensor(KerherveEntity, SensorEntity):
    """Opt-in, non-sensitive health summary for ADRIA and HA automations."""

    _attr_icon = "mdi:shield-check-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, fast, slow, entry):
        super().__init__(fast, entry, "ultimate_health")
        self._slow = slow

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self._slow.async_add_listener(self._handle_coordinator_update))

    def _summary(self):
        result = diagnostics(self.coordinator.data, self._slow.data)
        if not self.coordinator.last_update_success or not self._slow.last_update_success:
            result["status"] = "attention"
            result["issues"].append("donnees_non_actualisees")
        return result

    @property
    def native_value(self):
        return self._summary()["status"]

    @property
    def extra_state_attributes(self):
        result = self._summary()
        return {k: v for k, v in result.items() if k != "status"}
