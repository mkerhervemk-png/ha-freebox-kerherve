"""Optional, administrator-only Home Assistant panel for Ultimate."""
from __future__ import annotations

import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .advanced import AdvancedController, OPERATIONS, RRD_FIELDS, describe_operations, diagnostics, history
from .ultimate import (
    CONF_ULTIMATE_ADVANCED, CONF_ULTIMATE_DISRUPTIVE, CONF_ULTIMATE_WRITES, EMERGENCY_ENTITY, READS, PlanError,
    UltimateController, catalog, writes_allowed,
)

_LOGGER = logging.getLogger(__name__)
_PANEL = "freebox-kerherve-ultimate"
_MODULE = "/freebox_kerherve_ultimate.js"
_RUNTIME = f"{DOMAIN}_ultimate"
_PREFIX = f"{DOMAIN}/ultimate"
_ENTRY = vol.All(str, vol.Length(min=1, max=128))


def _state(hass):
    if _RUNTIME not in hass.data:
        controller = UltimateController()
        hass.data[_RUNTIME] = {"controller": controller, "advanced": AdvancedController(controller._lock),
                               "ws": False, "static": False, "panel": False}
    return hass.data[_RUNTIME]


def _entry(hass, entry_id):
    entry = hass.config_entries.async_get_entry(entry_id)
    runtime = hass.data.get(DOMAIN, {}).get(entry_id)
    if entry is None or runtime is None or entry.domain != DOMAIN:
        raise PlanError("entry_unavailable")
    return entry, runtime


def _allowed(hass, connection, entry, runtime):
    current = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    emergency = hass.states.get(EMERGENCY_ENTITY)
    return current is runtime and writes_allowed(
        enabled=entry.options.get(CONF_ULTIMATE_WRITES, False),
        is_admin=connection.user.is_admin and not connection.user.system_generated,
        emergency_state=emergency.state if emergency else None,
    )


def _advanced_allowed(hass, connection, entry, runtime, disruptive=False):
    # Re-read config options, so revoking consent while a plan is open locks it.
    current_entry = hass.config_entries.async_get_entry(entry.entry_id)
    if current_entry is None or not _allowed(hass, connection, current_entry, runtime):
        return False
    brain = hass.states.get("input_boolean.adria_core_brain")
    if brain is not None and brain.state != "on":
        return False
    return (current_entry.options.get(CONF_ULTIMATE_ADVANCED, False) is True
            and (not disruptive or current_entry.options.get(CONF_ULTIMATE_DISRUPTIVE, False) is True))


def _seen(hass, runtime):
    return lambda token: token in _state(hass)["controller"]._dirs.get(runtime.api.fbx._access, set())


def _error(connection, msg, code):
    connection.send_error(msg["id"], code, code)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{_PREFIX}/catalog"})
@websocket_api.async_response
async def ws_catalog(hass, connection, msg):
    entries = []
    for entry_id, runtime in hass.data.get(DOMAIN, {}).items():
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.domain == DOMAIN:
            entries.append({"id": entry_id, "title": entry.title,
                            "writes_allowed": _allowed(hass, connection, entry, runtime),
                            "advanced_allowed": _advanced_allowed(hass, connection, entry, runtime),
                            "disruptive_allowed": _advanced_allowed(hass, connection, entry, runtime, True)})
    connection.send_result(msg["id"], {"entries": entries, "groups": catalog(), "operations": describe_operations()})


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/inspect",
    vol.Required("entry_id"): _ENTRY,
    vol.Required("section"): vol.In(tuple(READS)),
    vol.Optional("offset", default=0): vol.All(int, vol.Range(min=0, max=100000)),
    vol.Optional("path"): vol.All(str, vol.Length(min=1, max=8192)),
    vol.Optional("resource_id"): vol.All(int, vol.Range(min=0, max=2147483647)),
})
@websocket_api.async_response
async def ws_inspect(hass, connection, msg):
    try:
        _, runtime = _entry(hass, msg["entry_id"])
        result = await _state(hass)["controller"].read(
            runtime.api.fbx._access, msg["section"], msg["offset"], msg.get("path"),
            msg.get("resource_id"), sdk=runtime.api.fbx,
        )
        _entry(hass, msg["entry_id"])
        if hass.data[DOMAIN][msg["entry_id"]] is not runtime:
            raise PlanError("entry_unavailable")
    except (PlanError, ValueError, RuntimeError) as err:
        code = str(err) if isinstance(err, (PlanError, ValueError)) else "entry_unavailable"
        _error(connection, msg, code)
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/prepare",
    vol.Required("entry_id"): _ENTRY,
    vol.Required("task_id"): vol.All(int, vol.Range(min=0, max=2147483647)),
    vol.Required("operation"): vol.In(("pause", "resume", "priority_low", "priority_normal", "priority_high")),
})
@websocket_api.async_response
async def ws_prepare(hass, connection, msg):
    try:
        entry, runtime = _entry(hass, msg["entry_id"])
        result = await _state(hass)["controller"].prepare(
            runtime.api.fbx._access, user_id=connection.user.id, entry_id=entry.entry_id,
            task_id=msg["task_id"], operation=msg["operation"],
            allowed=lambda: _allowed(hass, connection, entry, runtime),
        )
    except PlanError as err:
        _error(connection, msg, str(err))
        return
    except RuntimeError:
        _error(connection, msg, "entry_unavailable")
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/execute",
    vol.Required("entry_id"): _ENTRY,
    vol.Required("token"): vol.All(str, vol.Length(min=43, max=43)),
    vol.Required("confirm"): bool,
})
@websocket_api.async_response
async def ws_execute(hass, connection, msg):
    if msg["confirm"] is not True:
        _error(connection, msg, "confirmation_required")
        return
    try:
        entry, runtime = _entry(hass, msg["entry_id"])
        result = await _state(hass)["controller"].execute(
            runtime.api.fbx._access, token=msg["token"], user_id=connection.user.id,
            entry_id=entry.entry_id, allowed=lambda: _allowed(hass, connection, entry, runtime),
        )
    except PlanError as err:
        _error(connection, msg, str(err))
        return
    except RuntimeError:
        _error(connection, msg, "entry_unavailable")
        return
    _LOGGER.info("Ultimate manual download action: task %s, result %s", result["task_id"], result["status"])
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/advanced_prepare",
    vol.Required("entry_id"): _ENTRY,
    vol.Required("operation"): vol.In(tuple(OPERATIONS)),
    vol.Required("arguments"): dict,
})
@websocket_api.async_response
async def ws_advanced_prepare(hass, connection, msg):
    try:
        entry, runtime = _entry(hass, msg["entry_id"])
        result = await _state(hass)["advanced"].prepare(
            runtime.api.fbx._access, user_id=connection.user.id, entry_id=entry.entry_id,
            operation=msg["operation"], arguments=msg["arguments"],
            allowed=lambda danger: _advanced_allowed(hass, connection, entry, runtime, danger),
            seen=_seen(hass, runtime),
        )
    except PlanError as err:
        _error(connection, msg, str(err))
        return
    except (ValueError, TypeError, OverflowError, RuntimeError):
        _error(connection, msg, "invalid_argument")
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/advanced_execute",
    vol.Required("entry_id"): _ENTRY,
    vol.Required("token"): vol.All(str, vol.Length(min=43, max=43)),
    vol.Required("confirm"): bool,
})
@websocket_api.async_response
async def ws_advanced_execute(hass, connection, msg):
    if msg["confirm"] is not True:
        _error(connection, msg, "confirmation_required")
        return
    try:
        entry, runtime = _entry(hass, msg["entry_id"])
        result = await _state(hass)["advanced"].execute(
            runtime.api.fbx._access, token=msg["token"], user_id=connection.user.id,
            entry_id=entry.entry_id, allowed=lambda danger: _advanced_allowed(hass, connection, entry, runtime, danger),
            seen=_seen(hass, runtime),
        )
    except PlanError as err:
        _error(connection, msg, str(err))
        return
    except (ValueError, TypeError, OverflowError, RuntimeError):
        _error(connection, msg, "invalid_argument")
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/history",
    vol.Required("entry_id"): _ENTRY,
    vol.Required("database"): vol.In(tuple(RRD_FIELDS)),
    vol.Required("hours"): vol.In((1, 6, 24)),
})
@websocket_api.async_response
async def ws_history(hass, connection, msg):
    try:
        _, runtime = _entry(hass, msg["entry_id"])
        async with _state(hass)["controller"]._lock:
            result = await history(runtime.api.fbx._access, msg["database"], msg["hours"])
        if hass.data.get(DOMAIN, {}).get(msg["entry_id"]) is not runtime:
            raise PlanError("entry_unavailable")
    except PlanError as err:
        _error(connection, msg, str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): f"{_PREFIX}/diagnostics",
    vol.Required("entry_id"): _ENTRY,
    vol.Optional("include_api_checks", default=False): bool,
})
@websocket_api.async_response
async def ws_diagnostics(hass, connection, msg):
    try:
        entry, runtime = _entry(hass, msg["entry_id"])
        state = _state(hass)
        checks = None
        if msg["include_api_checks"]:
            def ensure_current():
                if hass.data.get(DOMAIN, {}).get(entry.entry_id) is not runtime:
                    raise PlanError("entry_unavailable")

            api = runtime.api.fbx
            checks = await state["controller"].api_checks(api._access, sdk=api,
                                                         ensure_current=ensure_current)
            ensure_current()
        result = diagnostics(runtime.fast.data, runtime.slow.data)
        if not runtime.fast.last_update_success or not runtime.slow.last_update_success:
            result["status"] = "attention"
            result["issues"].append("donnees_non_actualisees")
        result["manual_actions"] = _advanced_allowed(hass, connection, entry, runtime)
        result["audit"] = state["advanced"].recent(entry.entry_id)
        if checks is not None:
            result["api_checks"] = checks
    except PlanError as err:
        _error(connection, msg, str(err))
        return
    connection.send_result(msg["id"], result)


async def async_setup_ultimate(hass: HomeAssistant):
    """Do not demand a frontend for a headless installation."""
    if not {"frontend", "websocket_api", "http"}.issubset(hass.config.components):
        return
    state = _state(hass)
    if not state["ws"]:
        for command in (ws_catalog, ws_inspect, ws_prepare, ws_execute, ws_advanced_prepare,
                        ws_advanced_execute, ws_history, ws_diagnostics):
            websocket_api.async_register_command(hass, command)
        state["ws"] = True
    if not state["static"]:
        await hass.http.async_register_static_paths([
            StaticPathConfig(_MODULE, str(Path(__file__).parent / "www" / "ultimate.js"), False),
        ])
        state["static"] = True
    if not state["panel"]:
        await panel_custom.async_register_panel(
            hass, webcomponent_name="freebox-kerherve-ultimate",
            frontend_url_path=_PANEL, module_url=_MODULE,
            sidebar_title="Freebox Ultimate", sidebar_icon="mdi:router-network",
            require_admin=True,
        )
        state["panel"] = True


def async_unload_ultimate(hass: HomeAssistant, entry_id: str):
    state = hass.data.get(_RUNTIME)
    if state:
        state["controller"].cancel_entry(entry_id)
        state["advanced"].cancel_entry(entry_id)
        if not hass.data.get(DOMAIN) and state["panel"]:
            frontend.async_remove_panel(hass, _PANEL)
            state["panel"] = False
