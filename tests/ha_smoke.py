"""Real HA imports, websocket schemas and permission decorators (no router access)."""
from types import SimpleNamespace
from unittest.mock import Mock

from homeassistant.exceptions import Unauthorized
from custom_components.freebox_kerherve import ultimate_panel as panel
from custom_components.freebox_kerherve import config_flow  # noqa: F401

commands=(panel.ws_catalog,panel.ws_inspect,panel.ws_prepare,panel.ws_execute)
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
print("HA imports, schemas and admin decorators OK")
