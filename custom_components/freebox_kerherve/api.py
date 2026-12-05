"""Accès à la Freebox : connexion et appels de l'API Freebox OS."""

from __future__ import annotations

import asyncio
import logging
import secrets
import string
from pathlib import Path
from typing import Any, Awaitable

from freebox_api import Freepybox
from freebox_api.exceptions import HttpRequestError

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
    PROFILE_ICON,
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


def host_ipv4(host: dict[str, Any]) -> str | None:
    for l3 in host.get("l3connectivities") or []:
        if l3.get("af") == "ipv4" and l3.get("active"):
            return l3.get("addr")
    for l3 in host.get("l3connectivities") or []:
        if l3.get("af") == "ipv4":
            return l3.get("addr")
    return None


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

    @staticmethod
    async def safe(call: Awaitable[Any], what: str) -> Any:
        """Appel tolérant : une fonction absente ou non autorisée ne bloque rien."""
        try:
            return await call
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Freebox Kerherve : %s indisponible (%s)", what, err)
            return None

    # --- Réseau local -------------------------------------------------------

    async def async_get_hosts(self) -> dict[str, dict[str, Any]]:
        """Appareils connus du réseau local, indexés par adresse MAC."""
        hosts = await self.fbx.lan.get_hosts_list("pub") or []
        out: dict[str, dict[str, Any]] = {}
        for host in hosts:
            mac = host_mac(host)
            if mac:
                out[mac] = host
        return out

    async def async_wake(self, mac: str) -> None:
        await self.fbx.lan.wake_lan_host({"mac": mac.lower(), "password": ""})

    # --- Contrôle d'accès par profils (API v8+, remplace le contrôle parental) ---

    async def async_get_network_controls(self) -> list[dict[str, Any]]:
        """Profils Freebox avec leur contrôle réseau (macs, override, current_mode)."""
        access = self.fbx._access  # noqa: SLF001 - pas de module « profile » dans freebox-api
        profiles = await access.get("profile/") or []
        controls = await access.get("network_control/") or []
        names = {p.get("id"): p.get("name") for p in profiles}
        out = []
        for nc in controls:
            item = dict(nc)
            item["name"] = names.get(nc.get("profile_id")) or f"Profil {nc.get('profile_id')}"
            out.append(item)
        known = {nc.get("profile_id") for nc in controls}
        for pid, name in names.items():  # profil sans contrôle réseau encore créé
            if pid not in known:
                out.append({"profile_id": pid, "name": name, "macs": [], "current_mode": MODE_ALLOWED,
                            "rule_mode": MODE_ALLOWED, "override": False})
        return out

    @staticmethod
    def control_for_mac(controls: list[dict[str, Any]], mac: str) -> dict[str, Any] | None:
        mac = normalize_mac(mac)
        for nc in controls or []:
            if mac in {normalize_mac(m) for m in nc.get("macs") or []}:
                return nc
        return None

    async def async_set_profile_internet(self, profile_id: int, allowed: bool, rule_mode: str | None = None) -> None:
        """Coupe (forçage « refusé ») ou rend (retour aux règles, ou forçage « autorisé »)."""
        access = self.fbx._access  # noqa: SLF001
        if not allowed:
            data = {"override": True, "override_mode": MODE_DENIED, "override_until": 0}
        elif rule_mode in (None, MODE_ALLOWED):
            data = {"override": False, "override_mode": MODE_ALLOWED}
        else:  # le planning dirait « refusé » : on force l'autorisation
            data = {"override": True, "override_mode": MODE_ALLOWED, "override_until": 0}
        await access.put(f"network_control/{int(profile_id)}", data)

    async def _async_create_profile(self, name: str) -> int:
        """Crée un profil Freebox et renvoie son id.

        0.3.0 envoyait un champ « url » que Freebox OS refuse (« Impossible d'ajouter
        un profil : paramètre(s) invalide(s) ») : le couvre-feu ne coupait plus rien.
        L'icône d'un profil est le champ « icon » ; si la box le refuse aussi, on
        crée le profil avec son seul nom.
        """
        access = self.fbx._access  # noqa: SLF001
        name = name[:32]
        last_err: HttpRequestError | None = None
        for payload in ({"name": name, "icon": PROFILE_ICON}, {"name": name}):
            try:
                prof = await access.post("profile/", payload)
            except HttpRequestError as err:
                _LOGGER.debug("Freebox Kerherve : profil refusé avec %s (%s)", list(payload), err)
                last_err = err
                continue
            return int(prof["id"])
        assert last_err is not None
        raise last_err

    async def async_set_internet(self, mac: str, label: str, allowed: bool) -> None:
        """Coupe ou rend l'accès Internet d'un appareil.

        Appareil déjà rangé dans un profil Freebox (ex. « Iwan ») : c'est ce profil
        qui est coupé ou rendu. Sinon, couper crée un profil « HA Kerherve — … »
        pour cet appareil seul ; le rendre supprime ce profil.
        """
        access = self.fbx._access  # noqa: SLF001
        controls = await self.async_get_network_controls()
        nc = self.control_for_mac(controls, mac)
        ours = nc is not None and str(nc.get("name") or "").startswith(FILTER_DESC_PREFIX)
        if allowed:
            if nc is None:
                return
            if ours and len(nc.get("macs") or []) <= 1:
                await access.delete(f"profile/{int(nc['profile_id'])}")
            else:
                await self.async_set_profile_internet(nc["profile_id"], True, nc.get("rule_mode"))
            return
        if nc is None:
            pid = await self._async_create_profile(f"{FILTER_DESC_PREFIX} - {label}")
            data = {"macs": [mac.upper()], "override": True, "override_mode": MODE_DENIED, "override_until": 0}
            try:
                await access.put(f"network_control/{pid}", data)
            except HttpRequestError:
                # Pas de profil vide laissé derrière nous si la Freebox refuse la coupure.
                await self.safe(access.delete(f"profile/{pid}"), "suppression du profil inutilisé")
                raise
            return
        await self.async_set_profile_internet(nc["profile_id"], False)

    # --- Wi-Fi ----------------------------------------------------------------

    async def async_get_stations(self) -> dict[str, int] | None:
        """Nombre d'appareils Wi-Fi associés, par bande (2d4g, 5g, 6g…)."""
        aps = await self.safe(self.fbx.wifi.get_ap_list(), "points d'accès Wi-Fi")
        if aps is None:
            return None
        out: dict[str, int] = {}
        for ap in aps:
            band = ((ap.get("config") or {}).get("band")) or str(ap.get("id"))
            stations = await self.safe(self.fbx.wifi.get_station_list(ap["id"]), "stations Wi-Fi") or []
            out[band] = out.get(band, 0) + sum(1 for s in stations if s.get("state") == "associated")
        return out

    async def async_create_guest_key(
        self, description: str, duration_s: int, access: str, max_use: int
    ) -> dict[str, Any]:
        """Wi-Fi invité : crée une clé temporaire (l'accès invité doit être actif)."""
        alphabet = string.ascii_letters + string.digits
        key = "".join(secrets.choice(alphabet) for _ in range(12))
        params = {
            "description": description[:40],
            "key": key,
            "duration": int(duration_s),
            "access_type": access,
            "max_use_count": int(max_use),
        }
        result = await self.fbx.wifi.create_wifi_custom_key({"params": params})
        return {"cle": key, "duree_s": int(duration_s), "acces": access, "resultat": result}

    # --- Player ---------------------------------------------------------------

    async def async_get_tv_channels(self) -> dict[str, dict[str, Any]]:
        """Chaînes du bouquet par défaut : nom -> {number, uuid}."""
        bouquet = await self.safe(self.fbx.tv.get_tv_default_bouquet_channels(), "bouquet TV") or []
        names = await self.safe(self.fbx.tv.get_tv_channels(), "chaînes TV") or {}
        out: dict[str, dict[str, Any]] = {}
        for ch in bouquet:
            if not ch.get("available", True):
                continue
            info = names.get(ch.get("uuid")) or {}
            name = info.get("name") or info.get("short_name")
            number = ch.get("number")
            if name and number is not None and name not in out:
                out[name] = {"number": number, "uuid": ch.get("uuid")}
        return dict(sorted(out.items(), key=lambda kv: kv[1]["number"]))
