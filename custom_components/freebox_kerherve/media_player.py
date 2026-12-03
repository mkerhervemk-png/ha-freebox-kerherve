"""Freebox Player : chaînes par nom (« Gulli »), volume, lecture."""

from __future__ import annotations

from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import async_open_channel
from .const import DOMAIN
from .entity import KerherveEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    if data.fast.player_id is not None:
        async_add_entities([FreeboxPlayer(data, entry)])


class FreeboxPlayer(KerherveEntity, MediaPlayerEntity):
    _attr_supported_features = (
        MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.PLAY_MEDIA
    )

    def __init__(self, data, entry: ConfigEntry) -> None:
        super().__init__(data.fast, entry, "player")
        self._data = data
        self._attr_translation_key = None
        self._attr_name = None
        p = data.player or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"player_{p.get('id')}")},
            name=p.get("device_name") or "Freebox Player",
            manufacturer="Free",
            model=p.get("device_model") or "Freebox Player",
            via_device=(DOMAIN, entry.entry_id),
        )

    @property
    def _status(self) -> dict[str, Any]:
        return self.data.get("player_status") or {}

    @property
    def _channel(self) -> dict[str, Any]:
        ctx = ((self._status.get("foreground_app") or {}).get("context") or {})
        return ctx.get("channel") or {}

    @property
    def state(self) -> MediaPlayerState | None:
        power = self._status.get("power_state")
        if power == "standby":
            return MediaPlayerState.OFF
        if power == "running":
            return MediaPlayerState.PLAYING if self._channel else MediaPlayerState.ON
        return None

    @property
    def source_list(self) -> list[str]:
        return list(self._data.channels)

    @property
    def source(self) -> str | None:
        return self._channel.get("channelName")

    @property
    def media_title(self) -> str | None:
        ch = self._channel
        if ch:
            return f"{ch.get('channelNumber', '')} {ch.get('channelName', '')}".strip()
        return (self._status.get("foreground_app") or {}).get("package")

    @property
    def volume_level(self) -> float | None:
        v = (self.data.get("player_volume") or {}).get("volume")
        return v / 100 if isinstance(v, (int, float)) else None

    @property
    def is_volume_muted(self) -> bool | None:
        return (self.data.get("player_volume") or {}).get("mute")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"chaines": len(self._data.channels), "application": (self._status.get("foreground_app") or {}).get("package")}

    @property
    def _player(self):
        return self._data.api.fbx.player

    async def _refresh(self) -> None:
        await self.coordinator.async_request_refresh()

    async def async_select_source(self, source: str) -> None:
        await async_open_channel(self._data, source)
        await self._refresh()

    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        if media_type in ("channel", "tv") or str(media_id).isdigit():
            await async_open_channel(self._data, media_id)
        else:
            await self._player.open_media_url(media_id, self.coordinator.player_id)
        await self._refresh()

    async def async_set_volume_level(self, volume: float) -> None:
        await self._player.set_player_volume({"volume": int(volume * 100)}, self.coordinator.player_id)
        await self._refresh()

    async def async_mute_volume(self, mute: bool) -> None:
        await self._player.set_player_volume({"mute": mute}, self.coordinator.player_id)
        await self._refresh()

    async def _cmd(self, name: str) -> None:
        await self._player.execute_media_control_command(name, self.coordinator.player_id)
        await self._refresh()

    async def async_media_play(self) -> None:
        await self._cmd("play")

    async def async_media_pause(self) -> None:
        await self._cmd("pause")

    async def async_media_stop(self) -> None:
        await self._cmd("stop")

    async def async_media_next_track(self) -> None:
        await self._cmd("next")

    async def async_media_previous_track(self) -> None:
        await self._cmd("prev")
