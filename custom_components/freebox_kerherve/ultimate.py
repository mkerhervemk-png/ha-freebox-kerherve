"""Ultimate: allowlisted Freebox OS capabilities, with no background polling.

This module deliberately has no Home Assistant dependencies; its API boundary
can be exercised with a fake authenticated transport. No arbitrary URL, method,
credential, or raw response is accepted from a client.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
from dataclasses import dataclass
import math
import re
import secrets
import time
from typing import Any
from urllib.parse import quote

PAGE_SIZE = 80
REQUEST_TIMEOUT = 12
PLAN_TTL = 60
MAX_PLANS = 32
ROOT = "Lw=="
EMERGENCY_ENTITY = "input_boolean.adria_core_arret_urgence"
CONF_ULTIMATE_WRITES = "ultimate_manual_writes"
CONF_ULTIMATE_ADVANCED = "ultimate_advanced_controls"
CONF_ULTIMATE_DISRUPTIVE = "ultimate_disruptive_controls"


@dataclass(frozen=True)
class ReadSpec:
    key: str
    group: str
    title: str
    path: str
    fields: tuple[str, ...]
    experimental: bool = False
    count_only: bool = False
    resource: str | None = None


def spec(key, group, title, path, fields="", *, experimental=False, count_only=False, resource=None):
    return ReadSpec(key, group, title, path, tuple(fields.split()), experimental, count_only, resource)


# Paths from the public Freebox OS SDK, relative to the existing negotiated
# freebox-api session. Experimental means probe on demand; never assume support.
READ_SPECS = (
    spec("system", "overview", "Système", "system/", "board_name box_flavor firmware_version uptime uptime_val temp_cpub temp_cpum temp_sw fan_rpm disk_status box_authenticated"),
    spec("connection", "overview", "Connexion Internet", "connection/", "state media rate_down rate_up bandwidth_down bandwidth_up bytes_down bytes_up ipv4 ipv6"),
    spec("connection_config", "overview", "Configuration Internet", "connection/config/", "ping_mode remote_access waf_enabled rfc2684_mode"),
    spec("ipv6", "overview", "Configuration IPv6", "connection/ipv6/config/", "enabled ipv6_enabled"),
    spec("xdsl", "overview", "Ligne xDSL", "connection/xdsl/", "status protocol modulation uptime up down", experimental=True),
    spec("ftth", "overview", "Fibre optique", "connection/ftth/", "sfp_present sfp_has_power sfp_has_signal link state power_rx power_tx", experimental=True),
    spec("lan", "network", "Réseau local", "lan/config/", "name name_dns name_mdns name_netbios ip mode type"),
    spec("hosts", "network", "Appareils connus", "lan/browser/pub/", "id primary_name primary_name_manual vendor_name active reachable last_activity last_time_reachable host_type persistent l3connectivities"),
    spec("interfaces", "network", "Interfaces LAN", "lan/browser/interfaces/", "name host_count"),
    spec("dhcp", "network", "Configuration DHCP", "dhcp/config/", "enabled gateway netmask ip_range_start ip_range_end sticky_assign always_broadcast"),
    spec("dhcp_static", "network", "Baux réservés", "dhcp/static_lease/", "id mac ip hostname comment"),
    spec("dhcp_dynamic", "network", "Baux dynamiques", "dhcp/dynamic_lease/", "mac ip hostname lease_remaining remaining"),
    spec("ethernet", "network", "Ports Ethernet", "switch/status/", "id port link speed duplex mode state mac_count"),
    spec("ethernet_stats", "network", "Statistiques Ethernet", "switch/port/{id}/stats", "rx_bytes rx_good_bytes rx_bad_bytes tx_bytes rx_bytes_rate tx_bytes_rate rx_packets rx_good_packets tx_packets rx_packets_rate tx_packets_rate rx_fcs_errors rx_fcs_packets tx_fcs rx_err_packets tx_collisions", resource="ethernet"),
    spec("freeplugs", "network", "Freeplugs CPL", "freeplug/", "id members"),
    spec("wifi", "wifi", "Wi-Fi général", "wifi/config/", "enabled mac_filter_state"),
    spec("wifi_ap", "wifi", "Points d’accès", "wifi/ap/", "id name enabled status state config"),
    spec("wifi_bss", "wifi", "Réseaux Wi-Fi", "wifi/bss/", "id status enabled config ssid"),
    spec("wifi_stations", "wifi", "Stations Wi-Fi", "wifi/ap/{id}/stations/", "id hostname state signal tx_rate rx_rate inactive airtime", resource="wifi_ap"),
    spec("wifi_neighbors", "wifi", "Réseaux voisins (nombre)", "wifi/ap/{id}/neighbors/", count_only=True, resource="wifi_ap"),
    spec("wifi_usage", "wifi", "Occupation des canaux Wi-Fi", "wifi/ap/{id}/channel_usage/", "band channel noise_level rx_busy_percent", resource="wifi_ap"),
    spec("wifi_planning", "wifi", "Planification Wi-Fi", "wifi/planning/", "use_planning enabled"),
    spec("wifi_schedule", "wifi", "Calendrier Wi-Fi hebdomadaire", "wifi/planning/", "use_planning resolution mapping"),
    spec("wifi_filters", "wifi", "Filtres MAC (nombre)", "wifi/mac_filter/", count_only=True),
    spec("profiles", "family", "Profils", "profile/", "id name", experimental=True),
    spec("network_control", "family", "Contrôles par profil", "network_control/", "profile_id profile_name current_mode rule_mode override override_mode override_until next_change resolution macs", experimental=True),
    spec("redirections", "security", "Redirections de ports", "fw/redir/", "id enabled ip_proto wan_port_start wan_port_end lan_port lan_ip comment hostname src_ip"),
    spec("dmz", "security", "DMZ", "fw/dmz/", "enabled ip"),
    spec("incoming", "security", "Ports entrants", "fw/incoming/", "id name enabled port proto protocol"),
    spec("upnp", "security", "UPnP IGD", "upnpigd/config/", "enabled"),
    spec("upnp_redir", "security", "Redirections UPnP", "upnpigd/redir/", "id enabled ext_src_ip ext_port int_ip int_port proto desc remaining"),
    spec("vpn_servers", "security", "Serveurs VPN", "vpn/", "name type state connection_count auth_connection_count", experimental=True),
    spec("vpn_client", "security", "Client VPN", "vpn_client/status", "enabled type state active_vpn_description last_up stats", experimental=True),
    spec("vpn_users", "security", "Comptes VPN (nombre)", "vpn/user/", count_only=True, experimental=True),
    spec("vpn_connections", "security", "Connexions VPN (nombre)", "vpn/connection/", count_only=True, experimental=True),
    spec("vpn_client_configs", "security", "Profils client VPN (nombre)", "vpn_client/config/", count_only=True, experimental=True),
    spec("disks", "storage", "Disques", "storage/disk/", "id type model state temp total_bytes spinning", experimental=True),
    spec("storage_config", "storage", "Gestion de l’énergie des disques", "storage/config/", "external_pm_enabled external_pm_idle_before_spindown", experimental=True),
    spec("partitions", "storage", "Partitions", "storage/partition/", "id disk_id label fstype state total_bytes free_bytes used_bytes fsck_result", experimental=True),
    spec("samba", "storage", "Partage Samba", "netshare/samba/", "file_share_enabled print_share_enabled enabled workgroup logon_enabled"),
    spec("afp", "storage", "Partage AFP", "netshare/afp/", "enabled"),
    spec("ftp", "storage", "Serveur FTP", "ftp/config/", "enabled allow_anonymous allow_anonymous_write allow_remote_access port_ctrl port_data weak_password"),
    spec("file_tasks", "storage", "Opérations fichiers", "fs/tasks/", "id type state status error progress total_bytes total_bytes_done current_bytes curr_bytes curr_bytes_done rate eta nfiles nfiles_done created_ts started_ts done_ts"),
    spec("files", "storage", "Explorateur de fichiers", "fs/ls/", "name path type size modification mimetype"),
    spec("share_links", "storage", "Liens de partage (sans jetons)", "share_link/", "name expire"),
    spec("uploads", "storage", "Transferts entrants", "upload/", "id upload_name size uploaded status start_date"),
    spec("downloads", "downloads", "File de téléchargements", "downloads/", "id name type status size rx_pct rx_rate tx_rate eta io_priority created_ts"),
    spec("download_stats", "downloads", "Statistiques", "downloads/stats", "nb_tasks nb_tasks_active nb_tasks_done nb_tasks_stopped nb_tasks_downloading nb_tasks_queued nb_tasks_seeding nb_tasks_error nb_rss nb_rss_items_unread rx_rate tx_rate throttling_mode throttling_is_scheduled"),
    spec("download_feeds", "downloads", "Flux RSS (sans URL)", "downloads/feeds/", "id title status nb_read nb_unread auto_download fetch_ts pub_ts error"),
    spec("feed_items", "downloads", "Articles RSS (nombre)", "downloads/feeds/{id}/items/", count_only=True, resource="download_feeds"),
    spec("download_config", "downloads", "Configuration (sans identifiants)", "downloads/config/", "max_downloading_tasks use_watch_dir feed news bt throttling"),
    spec("download_files", "downloads", "Fichiers de la tâche", "downloads/{id}/files", "id name size rx status priority error", resource="downloads"),
    spec("download_trackers", "downloads", "Trackers (sans URL)", "downloads/{id}/trackers", "status is_backup interval reannounce_in nseeders nleechers is_enabled", experimental=True, resource="downloads"),
    spec("download_peers", "downloads", "Pairs (nombre)", "downloads/{id}/peers", count_only=True, experimental=True, resource="downloads"),
    spec("download_pieces", "downloads", "Segments (nombre)", "downloads/{id}/pieces", count_only=True, experimental=True, resource="downloads"),
    spec("download_blacklist", "downloads", "Pairs bloqués (nombre)", "downloads/{id}/blacklist", count_only=True, experimental=True, resource="downloads"),
    spec("pvr_config", "media", "Configuration enregistrements", "pvr/config/", "margin_before margin_after", experimental=True),
    spec("pvr_programmed", "media", "Enregistrements programmés", "pvr/programmed/", "id name subname channel_name channel_uuid media start end start_ts end_ts state status enabled conflict error margin_before margin_after has_record_gen", experimental=True),
    spec("pvr_finished", "media", "Enregistrements terminés", "pvr/finished/", "id name subname channel_name start end start_ts end_ts size byte_size status state error", experimental=True),
    spec("pvr_media", "media", "Supports TV", "pvr/media/", "id name label total_bytes free_bytes used_bytes", experimental=True),
    spec("pvr_quota", "media", "Quota TV", "pvr/quota/", "quota_exceeded needed_tresh cur_tresh", experimental=True),
    spec("airmedia", "media", "AirMedia", "airmedia/config/", "enabled"),
    spec("airmedia_receivers", "media", "Récepteurs AirMedia", "airmedia/receivers/", "name available password_protected"),
    spec("upnp_av", "media", "UPnP AV", "upnpav/config/", "enabled"),
    spec("calls", "phone", "Journal d’appels (nombre)", "call/log/", count_only=True),
    spec("contacts", "phone", "Contacts (nombre)", "contact/", count_only=True),
    spec("call_details", "phone", "Journal détaillé (administrateur)", "call/log/", "id type datetime number name duration new contact_id"),
    spec("contact_details", "phone", "Répertoire (administrateur)", "contact/", "id display_name first_name last_name company last_update numbers"),
    spec("lcd", "overview", "Écran et éclairage", "lcd/config/", "brightness orientation orientation_forced led_brightness led_enabled"),
)
READS = {item.key: item for item in READ_SPECS}
API_CHECKS = ("wifi_ap", "redirections", "contacts", "disks", "partitions", "files")
API_CHECK_TIMEOUT = 3
GROUPS = (
    ("overview", "Vue générale"), ("network", "Réseau & DHCP"),
    ("wifi", "Wi-Fi"), ("family", "Famille"), ("security", "Sécurité & VPN"),
    ("storage", "Stockage & fichiers"), ("downloads", "Téléchargements"),
    ("media", "TV & multimédia"), ("phone", "Téléphonie"),
)
_NESTED = {
    ("freeplugs", "members"): "id model tx_rate rx_rate eth_port_status eth_speed local has_network",
    ("wifi_ap", "config"): "band channel primary_channel secondary_channel channel_width channel_mode enabled dfs_enabled",
    ("wifi_ap", "status"): "state channel_width primary_channel secondary_channel dfs_cac_remaining_time",
    ("hosts", "l3connectivities"): "af addr active reachable last_activity last_time_reachable",
    ("contact_details", "numbers"): "id type number is_default",
    ("wifi_bss", "config"): "ssid enabled security",
    ("vpn_client", "stats"): "rate_up rate_down bytes_up bytes_down",
    ("download_config", "feed"): "max_items fetch_interval",
    ("download_config", "news"): "erase_tmp auto_repair auto_extract lazy_par2 ssl nthreads",
    ("download_config", "bt"): "max_peers stop_ratio crypto_support enable_dht enable_pex",
    ("download_config", "throttling"): "mode",
    ("xdsl", "up"): "rate maxrate snr attn fec crc",
    ("xdsl", "down"): "rate maxrate snr attn fec crc",
}


def catalog():
    """Only keys and display metadata, not internal routes."""
    return [
        {"key": group, "title": title, "sections": [
            {"key": item.key, "title": item.title, "experimental": item.experimental, "resource": item.resource}
            for item in READ_SPECS if item.group == group
        ]}
        for group, title in GROUPS
    ]


def _primitive(value):
    if type(value) is str:
        # Keep names readable; never execute or render HTML.
        return value[:512]
    if type(value) in (int, bool):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    return None


def _record(key, item, fields):
    if not isinstance(item, dict):
        return {}
    result = {}
    for field in fields:
        if field not in item:
            continue
        value = item[field]
        if key == "files" and field == "path":
            try:
                result[field] = file_token(value)
            except ValueError:
                continue
        elif key == "network_control" and field == "macs":
            if isinstance(value,list):
                result[field] = [v for v in value[:256] if isinstance(v,str) and re.fullmatch(r"[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}",v)]
        elif key == "wifi_schedule" and field == "mapping":
            resolution = item.get("resolution")
            if (type(resolution) is int and 1 <= resolution <= 288 and
                    1440 % resolution == 0 and isinstance(value, list) and
                    len(value) == 7 * resolution and all(v in ("on", "off") for v in value)):
                result[field] = value[:]
        elif nested := _NESTED.get((key, field)):
            if isinstance(value, list):
                result[field] = [_record("", row, nested.split()) for row in value[:PAGE_SIZE]]
            elif isinstance(value, dict):
                result[field] = _record("", value, nested.split())
        elif (safe := _primitive(value)) is not None:
            result[field] = safe
    return result


def file_token(token: str) -> str:
    """Validate an opaque SDK path without changing Unicode normalization."""
    if not isinstance(token, str) or not 1 <= len(token) <= 8192:
        raise ValueError("invalid_path")
    try:
        raw = base64.b64decode(token, validate=True)
    except (ValueError, binascii.Error) as err:
        raise ValueError("invalid_path") from err
    if not raw.startswith(b"/") or b"\\" in raw or any(x < 32 or x == 127 for x in raw):
        raise ValueError("invalid_path")
    if any(part.startswith(b".") for part in raw.split(b"/") if part):
        raise ValueError("invalid_path")
    if base64.b64encode(raw).decode() != token:
        raise ValueError("invalid_path")
    return token


def _rows(raw):
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return [raw] if raw else []
    raise ValueError("unexpected_format")


def project(key, raw, offset=0):
    """Output projection is explicit, bounded and never includes credentials."""
    if type(offset) is not int or offset < 0 or offset > 100_000:
        raise ValueError("invalid_offset")
    read = READS[key]
    if key == "download_pieces":
        if not isinstance(raw, str):
            raise ValueError("unexpected_format")
        return {"total": len(raw), "rows": [], "count_only": True, "next_offset": None}
    rows = _rows(raw)
    if read.count_only:
        if not isinstance(raw, list):
            raise ValueError("unexpected_format")
        return {"total": len(rows), "rows": [], "count_only": True, "next_offset": None}
    filtered = 0
    if key == "files":
        eligible = []
        for row in rows:
            if not isinstance(row, dict) or row.get("hidden") or row.get("link"):
                continue
            try:
                file_token(row.get("path"))
            except ValueError:
                continue
            eligible.append(row)
        filtered = len(rows) - len(eligible)
        rows = eligible
    page = [_record(key, row, read.fields) for row in rows[offset:offset + PAGE_SIZE]]
    if page and not any(page):
        raise ValueError("unexpected_format")
    result = {"total": len(rows), "rows": page, "count_only": False,
              "next_offset": offset + PAGE_SIZE if offset + PAGE_SIZE < len(rows) else None}
    if key == "files" and filtered:
        result["filtered"] = filtered
    return result


def classify_error(err):
    """Never return transport error strings (they can contain credentials)."""
    if isinstance(err, TimeoutError):
        return "timeout"
    if type(err).__name__ == "InsufficientPermissionsError":
        return "forbidden"
    if isinstance(err, ValueError):
        return "unexpected_format"
    # The SDK embeds APIResponse metadata in HttpRequestError. Extract only a
    # known error code; avoid storing or returning the original exception.
    if type(err).__name__ == "HttpRequestError":
        code = getattr(err, "error_code", None)
        if not isinstance(code, str):
            m = re.search(r'"error_code"\s*:\s*"([a-z_]{1,48})"', str(err)[:16384])
            code = m.group(1) if m else None
        if code in {"insufficient_rights", "access_denied", "permission_denied", "auth_required"}:
            return "forbidden"
        if code in {"noent", "nodev", "invalid_id", "not_supported", "deprecated", "invalid_request"}:
            return "unsupported"
        if code in {"disk_unavailable", "path_not_found", "netdown"}:
            return "resource_unavailable"
        return "api_error"
    return "api_error"


# Prefer the SDK's tested helpers for routes already used by the legacy integration.
# No fallback after an authorization failure, and no new login/session.
async def sdk_read(access, route, sdk=None):
    if sdk is not None:
        known = {
            "wifi/ap/": ("wifi", "get_ap_list", ()),
            "fw/redir/": ("fw", "get_all_port_forwarding_configuration", ()),
            "wifi/planning/": ("wifi", "get_wifi_planning", ()),
            "downloads/stats": ("download", "get_download_stats", ()),
            "call/log/": ("call", "get_calls_log", ()),
        }
        if route in known:
            group, method, args = known[route]
            fn = getattr(getattr(sdk, group, None), method, None)
            if callable(fn):
                return await fn(*args)
        match = re.fullmatch(r"wifi/ap/(\d+)/stations/", route)
        if match:
            fn = getattr(getattr(sdk, "wifi", None), "get_station_list", None)
            if callable(fn):
                return await fn(int(match.group(1)))
    return await access.get(route)


async def _inspect_route(access, key, route, offset, sdk, timeout):
    try:
        raw = await asyncio.wait_for(sdk_read(access, route, sdk), timeout)
        if raw is None:
            status = "no_result" if key in API_CHECKS or key == "contact_details" else "unavailable"
            return {"status": status}
        return {"status": "ok", **project(key, raw, offset)}
    except Exception as err:
        return {"status": classify_error(err)}


async def inspect(access, key: str, offset: int = 0, path: str | None = None,
                  resource_id: int | None = None, sdk=None, *, timeout=None):
    """One bounded GET, selected by an allowlist; failures remain local."""
    if key not in READS:
        raise ValueError("unknown_section")
    if type(offset) is not int or offset < 0 or offset > 100_000:
        raise ValueError("invalid_offset")
    if path is not None and key != "files":
        raise ValueError("unexpected_path")
    read = READS[key]
    route = read.path
    if read.resource:
        if type(resource_id) is not int or not 0 <= resource_id <= 2**31 - 1:
            raise ValueError("invalid_resource")
        route = route.format(id=resource_id)
    elif resource_id is not None:
        raise ValueError("unexpected_resource")
    if key == "files":
        route += quote(file_token(path if path is not None else ROOT), safe="")
    return await _inspect_route(access, key, route, offset, sdk,
                                REQUEST_TIMEOUT if timeout is None else timeout)


def _api_check_result(title, result):
    status = result["status"]
    if status != "ok":
        return {"title": title, "status": status}
    total = result["total"]
    filtered = result.get("filtered", 0)
    if not total:
        status = "filtered" if filtered else "empty"
    return {"title": title, "status": status, "total": total, "filtered": filtered}


def writes_allowed(*, enabled: bool, is_admin: bool, emergency_state: str | None):
    """Local supplemental gate, not an ADRIA Guardian decision."""
    return enabled is True and is_admin is True and emergency_state == "off"


class PlanError(Exception):
    """Public, stable error codes only."""


@dataclass(frozen=True)
class Plan:
    user_id: str
    entry_id: str
    task_id: int
    operation: str
    current: str
    desired: str
    created_ts: int | None
    expires_at: float


_ALLOWED_OPS = {
    "pause": ("status", "stopped"),
    "resume": ("status", "downloading"),
    "priority_low": ("io_priority", "low"),
    "priority_normal": ("io_priority", "normal"),
    "priority_high": ("io_priority", "high"),
}
_PAUSABLE = {"queued", "starting", "downloading"}


class UltimateController:
    """Serializes new requests, bounds plans and prevents replay/stale writes."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._plans: dict[str, Plan] = {}
        self._lock = asyncio.Lock()
        self._dirs: dict[Any, set[str]] = {}

    def cancel_entry(self, entry_id):
        self._plans = {k: v for k, v in self._plans.items() if v.entry_id != entry_id}
        self._dirs.clear()

    def _prune(self):
        now = self._clock()
        self._plans = {k: v for k, v in self._plans.items() if v.expires_at > now}

    async def read(self, access, key, offset=0, path=None, resource_id=None, sdk=None):
        # No unbounded requests on the low-powered host or box.
        async with self._lock:
            if key == "files":
                token = file_token(path if path is not None else ROOT)
                dirs = self._dirs.setdefault(access, {ROOT})
                if token not in dirs:
                    raise ValueError("directory_not_listed")
                result = await inspect(access, key, offset, token, resource_id, sdk)
                if result["status"] == "ok":
                    for row in result["rows"]:
                        if row.get("type") == "dir" and row.get("path") and len(dirs) < 2048:
                            dirs.add(row["path"])
                return result
            return await inspect(access, key, offset, path, resource_id, sdk)

    async def api_checks(self, access, sdk=None, *, ensure_current=None):
        """Return statuses and counts without exposing records or recording file paths."""
        checks = []
        for key in API_CHECKS:
            async with self._lock:
                if ensure_current:
                    ensure_current()
                result = await inspect(access, key, sdk=sdk, timeout=API_CHECK_TIMEOUT)
            checks.append(_api_check_result(READS[key].title, result))
            if key == "contacts" and result["status"] == "no_result":
                # Probe the documented pagination, without using this sample as a full list.
                async with self._lock:
                    if ensure_current:
                        ensure_current()
                    sample = await _inspect_route(access, key, "contact/?start=0&limit=1",
                                                  0, sdk, API_CHECK_TIMEOUT)
                checks.append(_api_check_result("Contacts (page de test)", sample))
        return checks

    @staticmethod
    def _guard(allowed):
        if not allowed():
            raise PlanError("writes_locked")

    @staticmethod
    async def _task(access, task_id):
        if type(task_id) is not int or not 0 <= task_id <= 2**31 - 1:
            raise PlanError("invalid_task")
        try:
            result = await asyncio.wait_for(access.get(f"downloads/{task_id}"), REQUEST_TIMEOUT)
        except Exception as err:
            raise PlanError("task_unavailable") from err
        if not isinstance(result, dict) or type(result.get("id")) is not int or result["id"] != task_id:
            raise PlanError("task_unavailable")
        return result

    async def prepare(self, access, *, user_id, entry_id, task_id, operation, allowed):
        if operation not in _ALLOWED_OPS:
            raise PlanError("unknown_operation")
        async with self._lock:
            self._guard(allowed)
            self._prune()
            if len(self._plans) >= MAX_PLANS:
                raise PlanError("too_many_plans")
            task = await self._task(access, task_id)
            field, desired = _ALLOWED_OPS[operation]
            current = task.get(field)
            if operation == "pause" and current not in _PAUSABLE:
                raise PlanError("invalid_transition")
            if operation == "resume" and current != "stopped":
                raise PlanError("invalid_transition")
            if field == "io_priority" and current not in {"low", "normal", "high"}:
                raise PlanError("invalid_transition")
            if current == desired:
                raise PlanError("no_change")
            self._guard(allowed)
            token = secrets.token_urlsafe(32)
            created_ts = task.get("created_ts")
            # Refuse when task identity cannot be distinguished from a reused ID.
            if type(created_ts) is not int:
                raise PlanError("task_identity_unknown")
            self._plans[token] = Plan(user_id, entry_id, task_id, operation, current,
                                      desired, created_ts, self._clock() + PLAN_TTL)
            return {"token": token, "expires_in": PLAN_TTL, "task_id": task_id,
                    "operation": operation, "before": current, "after": desired}

    async def execute(self, access, *, token, user_id, entry_id, allowed):
        async with self._lock:
            self._prune()
            plan = self._plans.get(token)
            if not plan or plan.user_id != user_id or plan.entry_id != entry_id:
                raise PlanError("invalid_or_expired_plan")
            # Consume before any network call, even on failure. Never retry a write.
            del self._plans[token]
            self._guard(allowed)
            task = await self._task(access, plan.task_id)
            field, desired = _ALLOWED_OPS[plan.operation]
            if task.get(field) != plan.current or task.get("created_ts") != plan.created_ts:
                raise PlanError("stale_plan")
            if self._clock() >= plan.expires_at:
                raise PlanError("invalid_or_expired_plan")
            self._guard(allowed)
            try:
                await asyncio.wait_for(access.put(f"downloads/{plan.task_id}", {field: desired}),
                                       REQUEST_TIMEOUT)
            except Exception:
                # A timeout can mean the box received the write; do not retry.
                return {"status": "unknown", "task_id": plan.task_id}
            try:
                after = await self._task(access, plan.task_id)
            except PlanError:
                return {"status": "unknown", "task_id": plan.task_id}
            verified = after.get(field) == desired and after.get("created_ts") == plan.created_ts
            return {"status": "verified" if verified else "pending_verification",
                    "task_id": plan.task_id}
