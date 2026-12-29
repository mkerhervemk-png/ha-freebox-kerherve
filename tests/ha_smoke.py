"""Real HA imports, websocket schemas and permission decorators (no router access)."""
from types import SimpleNamespace
from unittest.mock import Mock

from homeassistant.exceptions import Unauthorized
from custom_components.freebox_kerherve import ultimate_panel as panel
from custom_components.freebox_kerherve import config_flow  # noqa: F401

commands=(panel.ws_catalog,panel.ws_inspect,panel.ws_prepare,panel.ws_execute,
          panel.ws_advanced_prepare,panel.ws_advanced_execute,panel.ws_history,panel.ws_diagnostics)
for c in commands:
    assert c._ws_command.startswith("freebox_kerherve/ultimate/")
    try:
        c(Mock(),SimpleNamespace(user=SimpleNamespace(is_admin=False)),{"id":1})
    except Unauthorized:
        pass
    else:
        raise AssertionError("Non-admin accepted")
schema=panel.ws_inspect._ws_schema
assert schema({"id":1,"type":panel.ws_inspect._ws_command,"entry_id":"entry","section":"system"})["offset"]==0
try:
    schema({"id":1,"type":panel.ws_inspect._ws_command,"entry_id":"entry","section":"login"})
except Exception:
    pass
else:
    raise AssertionError("Disallowed section accepted")
diagnostic_args = {"id": 1, "type": panel.ws_diagnostics._ws_command, "entry_id": "entry"}
assert panel.ws_diagnostics._ws_schema(diagnostic_args)["include_api_checks"] is False
assert panel.ws_diagnostics._ws_schema(diagnostic_args | {"include_api_checks": True})["include_api_checks"] is True
# Separate opt-ins and ADRIA gates; no real calls.
from custom_components.freebox_kerherve.ultimate import (
    CONF_ULTIMATE_WRITES, CONF_ULTIMATE_ADVANCED, CONF_ULTIMATE_DISRUPTIVE,
    EMERGENCY_ENTITY,
)
runtime = object()
entry = SimpleNamespace(entry_id="entry", options={})
states = {EMERGENCY_ENTITY:SimpleNamespace(state="off"),"input_boolean.adria_core_brain":SimpleNamespace(state="on")}
hass = SimpleNamespace(data={panel.DOMAIN:{"entry":runtime}}, states=states,
                       config_entries=SimpleNamespace(async_get_entry=lambda _: entry))
connection = SimpleNamespace(user=SimpleNamespace(id="user",is_admin=True,system_generated=False))
assert not panel._advanced_allowed(hass,connection,entry,runtime)
entry.options.update({CONF_ULTIMATE_WRITES:True,CONF_ULTIMATE_ADVANCED:True})
assert panel._advanced_allowed(hass,connection,entry,runtime)
assert not panel._advanced_allowed(hass,connection,entry,runtime,True)
entry.options[CONF_ULTIMATE_DISRUPTIVE] = True
assert panel._advanced_allowed(hass,connection,entry,runtime,True)
states[EMERGENCY_ENTITY].state="on"
assert not panel._advanced_allowed(hass,connection,entry,runtime,True)
states[EMERGENCY_ENTITY].state="off"
states["input_boolean.adria_core_brain"].state="off"
assert not panel._advanced_allowed(hass,connection,entry,runtime)
states["input_boolean.adria_core_brain"].state="on"
connection.user.system_generated=True
assert not panel._advanced_allowed(hass,connection,entry,runtime)
print("HA imports, schemas, admin decorators and opt-in/ADRIA gates OK")
