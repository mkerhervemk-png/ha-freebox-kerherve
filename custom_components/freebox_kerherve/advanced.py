"""Ultimate manual actions. Closed operation catalogue; no transport supplied by UI.

All requests are validated before the preview and rebuilt from fresh API state
before the write. No automatic retries or blind inverse writes. Disruptive
operations have a separate opt-in, and require the same emergency gate.
"""
from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
import ipaddress
import math
import re
import secrets
import time
from typing import Any
from urllib.parse import quote

from .ultimate import (MAX_PLANS, PLAN_TTL, REQUEST_TIMEOUT, ROOT, PlanError,
                       file_token, classify_error)


@dataclass(frozen=True)
class Operation:
    title: str
    section: str
    args: tuple[str, ...]
    danger: bool = False
    note: str = "Modification manuelle ; les paramètres actuels sont revérifiés."


OPERATIONS = {
    "host_rename": Operation("Renommer l’appareil", "hosts", ("id", "value")),
    "host_type": Operation("Type d’appareil", "hosts", ("id", "value")),
    "dhcp_comment": Operation("Modifier le commentaire du bail", "dhcp_static", ("id", "value")),
    "dhcp_reserve": Operation("Réserver une adresse IP", "dhcp_static", ("mac", "ip"), True,
                               "Le bail peut modifier l’adresse lors du prochain renouvellement."),
    "dhcp_ip": Operation("Changer l’adresse réservée", "dhcp_static", ("id", "value"), True,
                          "Le périphérique peut changer d’adresse IP au renouvellement."),
    "wifi_planning": Operation("Activer/désactiver le planning", "wifi_schedule", ("value",), True,
                               "Le Wi-Fi peut être interrompu par les créneaux existants."),
    "wifi_slot": Operation("Modifier un créneau Wi-Fi", "wifi_schedule", ("day", "start", "end", "value"), True,
                           "Les appareils Wi-Fi peuvent être déconnectés pendant ce créneau."),
    "wifi_auto": Operation("Canal automatique", "wifi_ap", ("id",), True,
                           "Le changement de canal peut déconnecter les clients Wi-Fi."),
    "profile_create": Operation("Créer un profil", "profiles", ("value",)),
    "profile_temporary": Operation("Autoriser/bloquer temporairement", "network_control", ("id", "value", "minutes"), True,
                                     "Affecte tous les appareils du profil pendant la durée choisie."),
    "profile_assign": Operation("Ajouter un appareil au profil", "network_control", ("id", "mac"), True,
                                  "Seuls les appareils connus et libres de tout autre profil sont acceptés."),
    "profile_override": Operation("Accès Internet du profil", "network_control", ("id", "value"), True,
                                   "Affecte tous les appareils du profil ; aucun changement automatique."),
    "mkdir": Operation("Nouveau dossier", "files", ("parent", "name")),
    "file_rename": Operation("Renommer", "files", ("path", "name"), True, "Ne pas renommer pendant un autre transfert ; conflit vérifié avant l’appel."),
    "file_copy": Operation("Copier sans écraser", "files", ("path", "destination")),
    "file_move": Operation("Déplacer sans écraser", "files", ("path", "destination"), True,
                           "Le fichier source sera déplacé ; les liens existants peuvent être rompus."),
    "call_read": Operation("Marquer cet appel lu", "call_details", ("id",)),
    "contact_name": Operation("Modifier le nom affiché", "contact_details", ("id", "value")),
    "contact_create": Operation("Créer un contact", "contact_details", ("value",)),
    "dmz_disable": Operation("Désactiver la DMZ", "dmz", (), True,
                             "Les services exposés via la DMZ peuvent ne plus être accessibles."),
    "redir_disable": Operation("Désactiver cette redirection", "redirections", ("id",), True,
                               "Le service correspondant peut ne plus être accessible de l’extérieur."),
    "upnp_disable": Operation("Désactiver UPnP IGD", "upnp", (), True,
                              "Certains appareils ne pourront plus ouvrir automatiquement des ports."),
    "ftp_anonymous_disable": Operation("Désactiver FTP anonyme", "ftp", (), True,
                                       "Les clients FTP anonymes perdront leur accès."),
    "reboot": Operation("Redémarrer le serveur Freebox", "system", (), True,
                         "Coupure temporaire d’Internet/téléphonie ; confirmation locale recommandée."),
}
HOST_TYPES = frozenset("workstation laptop smartphone tablet printer vg_console television nas ip_camera ip_phone freebox_player freebox_hd networking_device multimedia_device other".split())
MAC = re.compile(r"[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\Z")
HOST_ID = re.compile(r"ether-[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\Z")


def describe_operations():
    return [{"key": key, "title": op.title, "section": op.section,
             "args": list(op.args), "disruptive": op.danger, "note": op.note}
            for key, op in OPERATIONS.items()]


def integer(value, low=0, high=2**31-1):
    if type(value) is not int or not low <= value <= high:
        raise PlanError("invalid_argument")
    return value


def boolean(value):
    if type(value) is not bool:
        raise PlanError("invalid_argument")
    return value


def string(value, maximum=80, *, empty=False):
    if not isinstance(value, str) or not (0 if empty else 1) <= len(value) <= maximum:
        raise PlanError("invalid_argument")
    if any(ord(c) < 32 or ord(c) == 127 for c in value) or (not empty and not value.strip()):
        raise PlanError("invalid_argument")
    return value


def filename(value):
    value = string(value, 120)
    if value.startswith(".") or "/" in value or "\\" in value or len(value.encode("utf-8")) > 240:
        raise PlanError("invalid_argument")
    return value


def mac(value):
    if not isinstance(value, str) or not MAC.fullmatch(value):
        raise PlanError("invalid_argument")
    return value.upper()


def host_id(value):
    if not isinstance(value, str) or not HOST_ID.fullmatch(value):
        raise PlanError("invalid_argument")
    return value


def path_token(value):
    try:
        return file_token(value)
    except ValueError as err:
        raise PlanError("invalid_path") from err


def parent_of(token):
    raw = base64.b64decode(path_token(token))
    if raw == b"/":
        raise PlanError("invalid_path")
    return base64.b64encode(raw.rsplit(b"/", 1)[0] or b"/").decode()


def basename(token):
    try:
        return base64.b64decode(path_token(token)).rsplit(b"/", 1)[-1].decode("utf-8")
    except UnicodeError as err:
        raise PlanError("invalid_path") from err


def path_label(token):
    return base64.b64decode(path_token(token)).decode("utf-8", errors="replace")[:1024]


async def get(access, route):
    try:
        value = await asyncio.wait_for(access.get(route), REQUEST_TIMEOUT)
    except Exception as err:
        raise PlanError(classify_error(err)) from None
    if value is None:
        raise PlanError("unavailable")
    return value


def object_value(value):
    if not isinstance(value, dict):
        raise PlanError("unexpected_format")
    return value


def rows(value):
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise PlanError("unexpected_format")
    return value


def field(row, key):
    if key not in row:
        raise PlanError("unexpected_format")
    return row[key]


def ip_address(value):
    try:
        return ipaddress.IPv4Address(string(value, 15))
    except (ValueError, ipaddress.AddressValueError) as err:
        raise PlanError("invalid_argument") from err


@dataclass(frozen=True)
class Mutation:
    route: str
    method: str
    payload: dict[str, Any]
    snapshot: Any
    before: Any
    after: Any
    verify: str
    hint: Any = None


async def put_field(access, route, key, value, *, identity=None, identity_fields=()):
    current = object_value(await get(access, route))
    if identity is not None and current.get(identity[0]) != identity[1]:
        raise PlanError("identity_changed")
    prior = field(current, key)
    if type(prior) is not type(value):
        raise PlanError("unexpected_format")
    if prior == value:
        raise PlanError("no_change")
    signature = {k: current.get(k) for k in identity_fields}
    if identity:
        signature[identity[0]] = identity[1]
    return Mutation(route, "put", {key: value}, {"current": prior, "identity": signature},
                    prior, value, "field", (key, signature))


async def lease_context(access, address, address_mac, *, old_id=None):
    cfg = object_value(await get(access, "dhcp/config/"))
    if cfg.get("enabled") is not True:
        raise PlanError("resource_unavailable")
    try:
        gateway = ip_address(field(cfg, "gateway"))
        network = ipaddress.IPv4Network((str(gateway), str(field(cfg, "netmask"))), strict=False)
        start, end = ip_address(field(cfg, "ip_range_start")), ip_address(field(cfg, "ip_range_end"))
    except (ValueError, TypeError) as err:
        raise PlanError("unexpected_format") from err
    if not start <= address <= end or address not in network or address in {gateway, network.network_address, network.broadcast_address}:
        raise PlanError("invalid_lease_ip")
    leases = rows(await get(access, "dhcp/static_lease/"))
    dyn = rows(await get(access, "dhcp/dynamic_lease/"))
    for row in leases:
        if old_id is not None and str(row.get("id", "")).upper() == old_id.upper():
            continue
        if str(row.get("mac", "")).upper() == address_mac or row.get("ip") == str(address):
            raise PlanError("address_conflict")
    for row in dyn:
        if row.get("ip") == str(address) and str(row.get("mac", "")).upper() != address_mac:
            raise PlanError("address_conflict")
    return {"gateway": str(gateway), "network": str(network), "range": [str(start), str(end)]}


async def listing(access, token, seen):
    token = path_token(token)
    if token == ROOT or not seen(token):
        # Never create or move content at the virtual disk root.
        raise PlanError("directory_not_listed")
    return rows(await get(access, "fs/ls/" + quote(token, safe="")))


def find_file(items, token):
    for item in items:
        if item.get("path") == token and not item.get("hidden") and not item.get("link") and item.get("type") in {"file", "dir"}:
            return item
    raise PlanError("resource_unavailable")


def avoid_collision(items, name):
    if any(str(i.get("name", "")).casefold() == name.casefold() for i in items):
        raise PlanError("destination_conflict")


async def build(access, operation, supplied, seen):
    """Produce explicit wire request + before/after; only called under lock."""
    op = OPERATIONS.get(operation)
    if not op or not isinstance(supplied, dict) or set(supplied) != set(op.args):
        raise PlanError("invalid_argument")
    a = supplied
    if operation in {"host_rename", "host_type"}:
        id_ = host_id(a["id"])
        route = f"lan/browser/pub/{quote(id_, safe=':')}/"
        value = string(a["value"], 64)
        if operation == "host_type" and value not in HOST_TYPES:
            raise PlanError("invalid_argument")
        return await put_field(access, route, "primary_name" if operation == "host_rename" else "host_type", value, identity=("id", id_))
    if operation in {"dhcp_comment", "dhcp_ip"}:
        id_ = mac(a["id"])
        route = f"dhcp/static_lease/{quote(id_, safe=':')}"
        if operation == "dhcp_comment":
            current = object_value(await get(access, route))
            if mac(field(current, "mac")) != id_: raise PlanError("identity_changed")
            return await put_field(access, route, "comment", string(a["value"], 100, empty=True), identity_fields=("id", "mac", "ip"))
        current = object_value(await get(access, route))
        if mac(field(current, "mac")) != id_:
            raise PlanError("identity_changed")
        desired = ip_address(a["value"])
        ctx = await lease_context(access, desired, id_, old_id=id_)
        result = await put_field(access, route, "ip", str(desired), identity_fields=("id", "mac"))
        return Mutation(result.route, result.method, result.payload, [result.snapshot, ctx], result.before, result.after, result.verify, result.hint)
    if operation == "dhcp_reserve":
        addr, m = ip_address(a["ip"]), mac(a["mac"])
        ctx = await lease_context(access, addr, m)
        return Mutation("dhcp/static_lease/", "post", {"ip": str(addr), "mac": m}, ctx, "Aucun bail", str(addr), "lease", m)
    if operation == "wifi_planning":
        return await put_field(access, "wifi/planning/", "use_planning", boolean(a["value"]))
    if operation == "wifi_slot":
        current = object_value(await get(access, "wifi/planning/"))
        resolution = integer(field(current, "resolution"), 1, 288)
        mapping = field(current, "mapping")
        if 1440 % resolution or not isinstance(mapping, list) or len(mapping) != 7 * resolution or any(x not in ("on", "off") for x in mapping):
            raise PlanError("unexpected_format")
        day = integer(a["day"], 0, 6)
        start, end = integer(a["start"], 0, resolution-1), integer(a["end"], 1, resolution)
        if start >= end or a["value"] not in ("on", "off"):
            raise PlanError("invalid_argument")
        lo, hi = day * resolution + start, day * resolution + end
        desired = list(mapping); desired[lo:hi] = [a["value"]] * (hi-lo)
        if desired == mapping:
            raise PlanError("no_change")
        return Mutation("wifi/planning/", "put", {"mapping": desired}, [resolution, mapping, current.get("use_planning")],
                        {"jour": day, "slots": mapping[lo:hi]}, {"jour": day, "slots": desired[lo:hi]}, "field", ("mapping", {"resolution": resolution}))
    if operation == "wifi_auto":
        id_ = integer(a["id"]); route = f"wifi/ap/{id_}"
        current = object_value(await get(access, route))
        if current.get("id") != id_:
            raise PlanError("identity_changed")
        config = object_value(field(current, "config"))
        primary = integer(field(config, "primary_channel"), 0, 999)
        secondary = integer(field(config, "secondary_channel"), 0, 999)
        if primary == 0 and secondary == 0:
            raise PlanError("no_change")
        return Mutation(
            route, "put", {"config": {"primary_channel": 0, "secondary_channel": 0}},
            [id_, config.get("band"), primary, secondary],
            {"Principal": primary, "Secondaire": secondary},
            {"Principal": 0, "Secondaire": 0}, "wifi_auto", id_,
        )
    if operation == "profile_create":
        name = string(a["value"], 32)
        profiles = rows(await get(access,"profile/"))
        if any(p.get("name")==name for p in profiles):raise PlanError("destination_conflict")
        return Mutation("profile/","post",{"name":name},"absent","Profil absent",name,"profile_created")
    if operation == "profile_assign":
        id_=integer(a["id"]); m=mac(a["mac"])
        profiles=rows(await get(access,"profile/")); profile=next((x for x in profiles if x.get("id")==id_),None)
        if profile is None:raise PlanError("identity_changed")
        hosts=rows(await get(access,"lan/browser/pub/"))
        if not any(isinstance(h.get("l2ident"),dict) and str(h["l2ident"].get("id","")).upper()==m for h in hosts):raise PlanError("resource_unavailable")
        controls=rows(await get(access,"network_control/")); current=next((c for c in controls if c.get("profile_id")==id_),None)
        if current is None or not isinstance(current.get("macs"),list):raise PlanError("resource_unavailable")
        if any(not isinstance(c.get("macs"),list) for c in controls):raise PlanError("unexpected_format")
        if any(m in {mac(x) for x in c["macs"]} for c in controls):raise PlanError("address_conflict")
        old=[mac(x) for x in current["macs"]]; new=old+[m]
        if len(new)>1000:raise PlanError("invalid_argument")
        return Mutation(f"network_control/{id_}","put",{"macs":new},[profile.get("name"),old],len(old),len(new),"profile",id_)
    if operation in {"profile_override", "profile_temporary"}:
        id_ = integer(a["id"]); route = f"network_control/{id_}"
        profiles = rows(await get(access, "profile/")); profile = next((p for p in profiles if p.get("id") == id_), None)
        if profile is None:
            raise PlanError("identity_changed")
        controls = rows(await get(access, "network_control/")); current = next((p for p in controls if p.get("profile_id") == id_), None)
        if not current or type(current.get("override")) is not bool:
            raise PlanError("resource_unavailable")
        mode = a["value"]
        if not isinstance(mode,str) or mode not in {"allowed", "denied", "schedule"}:
            raise PlanError("invalid_argument")
        prior = {"override": current["override"], "override_mode": current.get("override_mode"), "override_until": current.get("override_until")}
        payload = {"override": mode != "schedule", "override_mode": "allowed" if mode == "schedule" else mode}
        if operation=="profile_temporary":
            if mode=="schedule":raise PlanError("invalid_argument")
            # Duration is relative to execution. Keep the requested duration in
            # the plan; convert to a deadline immediately before the single PUT.
            payload["override_until"] = integer(a["minutes"], 5, 1440)*60
        elif mode != "schedule": payload["override_until"] = 0
        if all(prior.get(k) == v for k,v in payload.items()): raise PlanError("no_change")
        return Mutation(route, "put", payload, [profile.get("name"), current.get("macs"), prior], prior, payload,
                        "profile_temporary" if operation=="profile_temporary" else "profile", id_)
    if operation in {"mkdir", "file_rename", "file_copy", "file_move"}:
        if operation == "mkdir":
            parent = path_token(a["parent"]); name = filename(a["name"])
            items = await listing(access, parent, seen); avoid_collision(items, name)
            return Mutation("fs/mkdir/", "post", {"parent": parent, "dirname": name}, [parent, name],
                            "Dossier absent", path_label(parent)+"/"+name, "directory", (parent, name))
        source = path_token(a["path"]); parent = parent_of(source)
        current = find_file(await listing(access, parent, seen), source)
        signature = {k: current.get(k) for k in ("path", "name", "size", "modification", "type")}
        if operation == "file_rename":
            name = filename(a["name"]); avoid_collision(await listing(access, parent, seen), name)
            return Mutation("fs/rename/", "post", {"src": source, "dst": name}, signature,
                            path_label(source), path_label(parent)+"/"+name, "rename", (parent, name, source))
        dest = path_token(a["destination"])
        raw_src, raw_dst = base64.b64decode(source), base64.b64decode(dest)
        if current.get("type") != "file" or dest == parent or raw_dst.startswith(raw_src+b"/"):
            raise PlanError("invalid_argument")
        name = basename(source); avoid_collision(await listing(access, dest, seen), name)
        return Mutation("fs/cp/" if operation == "file_copy" else "fs/mv/", "post", {"files":[source], "dst":dest, "mode":"skip"},
                        [signature, dest], path_label(source), path_label(dest)+"/"+name, "task")
    if operation == "call_read":
        id_ = integer(a["id"])
        return await put_field(access, f"call/log/{id_}", "new", False, identity=("id", id_), identity_fields=("datetime",))
    if operation == "contact_name":
        id_ = integer(a["id"])
        return await put_field(access, f"contact/{id_}", "display_name", string(a["value"], 80), identity=("id", id_), identity_fields=("last_update",))
    if operation == "contact_create":
        name = string(a["value"], 80); contacts = rows(await get(access, "contact/"))
        if any(c.get("display_name") == name for c in contacts): raise PlanError("destination_conflict")
        return Mutation("contact/", "post", {"display_name": name}, "absent", "Contact absent", name, "contact")
    if operation == "dmz_disable": return await put_field(access, "fw/dmz/", "enabled", False, identity_fields=("ip",))
    if operation == "redir_disable":
        id_ = integer(a["id"])
        return await put_field(access, f"fw/redir/{id_}", "enabled", False, identity=("id", id_), identity_fields=("lan_ip", "lan_port", "wan_port_start", "wan_port_end", "ip_proto"))
    if operation == "upnp_disable": return await put_field(access, "upnpigd/config/", "enabled", False)
    if operation == "ftp_anonymous_disable": return await put_field(access, "ftp/config/", "allow_anonymous", False)
    if operation == "reboot":
        current = object_value(await get(access, "system/"))
        if not current.get("board_name") or not current.get("firmware_version"):
            raise PlanError("unexpected_format")
        return Mutation("system/reboot/", "post", {}, [current["board_name"], current["firmware_version"]], "En ligne", "Redémarrage demandé", "reboot")
    raise PlanError("invalid_argument")


async def verify(access, m, result):
    if m.verify == "reboot": return "issued_unverified"
    if m.verify == "task":
        # Async copy/move is NOT completed just because a task was created.
        return "queued" if isinstance(result, dict) and type(result.get("id")) is int else "pending_verification"
    if m.verify == "field":
        key, identity = m.hint; row = object_value(await get(access, m.route))
        # last_update changes as intended for contacts; stable identity still checked.
        if any(row.get(k) != v for k,v in identity.items() if k != "last_update"): return "pending_verification"
        return "verified" if row.get(key) == m.payload[key] else "pending_verification"
    if m.verify == "profile_created":
        return "verified" if any(x.get("name")==m.after for x in rows(await get(access,"profile/"))) else "pending_verification"
    if m.verify in {"profile","profile_temporary"}:
        row = next((r for r in rows(await get(access,"network_control/")) if r.get("profile_id")==m.hint), {})
        return "verified" if all(row.get(k)==v for k,v in m.payload.items()) else "pending_verification"
    if m.verify == "wifi_auto":
        row = object_value(await get(access,m.route)); cfg = object_value(row.get("config"))
        return "verified" if row.get("id")==m.hint and cfg.get("primary_channel")==0 and cfg.get("secondary_channel")==0 else "pending_verification"
    if m.verify == "lease":
        return "verified" if any(str(x.get("mac","")).upper()==m.hint and x.get("ip")==m.payload["ip"] for x in rows(await get(access,m.route))) else "pending_verification"
    if m.verify == "contact":
        return "verified" if any(c.get("display_name")==m.after for c in rows(await get(access,m.route))) else "pending_verification"
    if m.verify in {"directory","rename"}:
        parent,name,*source=m.hint; items=rows(await get(access,"fs/ls/"+quote(parent,safe="")))
        present=any(i.get("name")==name and not i.get("hidden") and not i.get("link") for i in items)
        if m.verify=="directory": present=present and any(i.get("name")==name and i.get("type")=="dir" for i in items)
        if source: present=present and not any(i.get("path")==source[0] for i in items)
        return "verified" if present else "pending_verification"
    return "pending_verification"


@dataclass(frozen=True)
class ActionPlan:
    user_id: str
    entry_id: str
    operation: str
    arguments: dict
    mutation: Mutation
    expires: float


class AdvancedController:
    def __init__(self, lock=None, clock=time.monotonic):
        self.lock=lock if lock is not None else asyncio.Lock(); self.clock=clock; self.plans={}
        self.audit=[]

    def cancel_entry(self, entry_id):
        self.plans={k:v for k,v in self.plans.items() if v.entry_id!=entry_id}

    def prune(self):
        self.plans={k:v for k,v in self.plans.items() if v.expires>self.clock()}

    @staticmethod
    def guard(allowed, operation):
        if operation not in OPERATIONS or not allowed(OPERATIONS[operation].danger): raise PlanError("writes_locked")

    def recent(self, entry_id):
        return [v for k,v in self.audit if k==entry_id][-30:]

    def record(self, entry_id, operation, status):
        # No names, addresses, tokens, payloads, user identifiers or file paths.
        self.audit.append((entry_id,{"time":int(time.time()),"operation":operation,"status":status}))
        del self.audit[:-100]

    async def prepare(self, access, *, user_id, entry_id, operation, arguments, allowed, seen):
        async with self.lock:
            self.guard(allowed,operation); self.prune()
            if len(self.plans)>=MAX_PLANS:raise PlanError("too_many_plans")
            mutation=await build(access,operation,arguments,seen)
            self.guard(allowed,operation)
            token=secrets.token_urlsafe(32); self.plans[token]=ActionPlan(user_id,entry_id,operation,dict(arguments),mutation,self.clock()+PLAN_TTL)
            return {"token":token,"expires_in":PLAN_TTL,"operation":operation,"before":mutation.before,"after":mutation.after,
                    "note":OPERATIONS[operation].note,"disruptive":OPERATIONS[operation].danger}

    async def execute(self, access, *, token, user_id, entry_id, allowed, seen):
        async with self.lock:
            self.prune(); plan=self.plans.get(token)
            if not plan or plan.user_id!=user_id or plan.entry_id!=entry_id:raise PlanError("invalid_or_expired_plan")
            del self.plans[token]
            self.guard(allowed,plan.operation)
            try: fresh=await build(access,plan.operation,plan.arguments,seen)
            except PlanError as err:
                self.record(plan.entry_id,plan.operation,"stale_or_unavailable"); raise PlanError("stale_plan") from err
            if fresh!=plan.mutation or plan.expires<=self.clock():
                self.record(plan.entry_id,plan.operation,"stale_plan"); raise PlanError("stale_plan")
            self.guard(allowed,plan.operation)
            try:
                method=access.put if fresh.method=="put" else access.post
                if fresh.verify=="profile_temporary":
                    # No plan timestamp drift: the duration was confirmed;
                    # the deadline is calculated once at execution.
                    from dataclasses import replace
                    fresh=replace(fresh,payload={**fresh.payload,"override_until":int(time.time())+fresh.payload["override_until"]})
                result=await asyncio.wait_for(method(fresh.route,fresh.payload),REQUEST_TIMEOUT)
            except Exception:
                self.record(plan.entry_id,plan.operation,"unknown"); return {"status":"unknown"}
            try: status=await verify(access,fresh,result)
            except Exception: status="pending_verification"
            self.record(plan.entry_id,plan.operation,status)
            return {"status":status}


RRD_FIELDS={"net":("rate_down","rate_up","bw_down","bw_up"),"temp":("cpum","cpub","sw","hdd","fan_speed"),
            "dsl":("rate_down","rate_up","snr_down","snr_up"),"switch":tuple(f"{direction}_{i}" for i in range(1,5) for direction in ("rx","tx"))}


async def history(access, database, hours, now=None):
    if database not in RRD_FIELDS or type(hours) is not int or hours not in {1,6,24}:raise PlanError("invalid_argument")
    end=int(time.time() if now is None else now); start=end-hours*3600; fields=RRD_FIELDS[database]
    try:
        raw=await asyncio.wait_for(access.post("rrd/",{"db":database,"fields":list(fields),"date_start":start,"date_end":end,"precision":1}),REQUEST_TIMEOUT)
        raw=object_value(raw); data=rows(field(raw,"data"))
    except PlanError:raise
    except Exception as err:raise PlanError(classify_error(err)) from None
    points=[]
    for row in data:
        ts=row.get("time")
        if type(ts) is not int or not start<=ts<=end:continue
        point={"time":ts}
        for f in fields:
            v=row.get(f)
            if type(v) in {int,float} and -10**18 <= v <= 10**18 and math.isfinite(v):point[f]=v
        if len(point)>1:points.append(point)
    points.sort(key=lambda x:x["time"])
    step=max(1,math.ceil(len(points)/288))
    return {"database":database,"fields":list(fields),"points":points[::step],"start":start,"end":end}


def diagnostics(fast,slow):
    """Read existing coordinators only; no extra polling, secrets or names."""
    fast=fast or {};slow=slow or {}; hosts=fast.get("hosts"); conn=slow.get("connection") or {}; issues=[]
    if conn.get("state") not in (None,"up"):issues.append("connexion_non_active")
    if not conn:issues.append("connexion_non_lisible")
    if not isinstance(hosts,dict) or not isinstance(fast.get("downloads"),dict) or not isinstance(slow.get("dmz"),dict) or not isinstance(slow.get("ftp"),dict):issues.append("donnees_partielles")
    if (slow.get("dmz") or {}).get("enabled") is True:issues.append("dmz_active")
    if (slow.get("ftp") or {}).get("allow_anonymous") is True:issues.append("ftp_anonyme")
    dl=fast.get("downloads") or {}
    if type(dl.get("nb_tasks_error")) is int and dl["nb_tasks_error"]>0:issues.append("telechargements_en_erreur")
    return {"connection":conn.get("state") if conn.get("state") in {"up","down","going_up","going_down"} else "unknown",
            "known_devices":len(hosts) if isinstance(hosts,dict) else None,
            "active_devices":sum(1 for h in hosts.values() if isinstance(h,dict) and h.get("active") is True) if isinstance(hosts,dict) else None,
            "wifi_stations":sum(x for x in fast["stations"].values() if type(x) is int and x>=0) if isinstance(fast.get("stations"),dict) else None,
            "issues":issues,"status":"attention" if issues else "ok"}
