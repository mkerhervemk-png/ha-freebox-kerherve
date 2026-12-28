"""Protect historical integrations, entity platforms and key helpers."""
import ast
import json
from pathlib import Path
import unittest

COMP = Path(__file__).resolve().parents[1] / "custom_components/freebox_kerherve"


def tree(file):
    return ast.parse((COMP / file).read_text())


def legacy_func(file, name):
    func = next(n for n in ast.walk(tree(file)) if isinstance(n, ast.FunctionDef) and n.name == name)
    # Strip type annotations so the pure historical functions can run sans HA.
    func.returns = None
    func.decorator_list = []
    for arg in func.args.args:
        arg.annotation = None
    scope = {}
    exec(compile(ast.Module(body=[func], type_ignores=[]), file, "exec"), scope)
    return scope[name]


class LegacyContract(unittest.TestCase):
    def test_platforms(self):
        module=tree("__init__.py")
        platforms=next(n.value for n in module.body if isinstance(n, ast.Assign) and
                       isinstance(n.targets[0],ast.Name) and n.targets[0].id=="PLATFORMS")
        self.assertEqual({e.attr for e in platforms.elts}, {"BUTTON","DEVICE_TRACKER","MEDIA_PLAYER","NUMBER","SELECT","SENSOR","SWITCH"})
        for name in ("button","device_tracker","media_player","number","select","sensor","switch"):
            self.assertTrue(any(isinstance(n,ast.AsyncFunctionDef) and n.name=="async_setup_entry" for n in tree(name+".py").body))

    def test_services_and_session_identity(self):
        constants={}
        for node in tree("const.py").body:
            if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name):
                try:constants[node.targets[0].id]=ast.literal_eval(node.value)
                except (ValueError,TypeError):pass
        self.assertEqual(constants["DOMAIN"],"freebox_kerherve")
        self.assertEqual(constants["API_VERSION"],"v8")
        self.assertEqual(constants["CONF_MACS"],"macs")
        self.assertEqual({constants[x] for x in ("SERVICE_CHANNEL","SERVICE_DOWNLOAD","SERVICE_GUEST_WIFI","SERVICE_OPEN_URL")},
                         {"chaine","telecharger","wifi_invite","ouvrir_url"})
        app=next(n.value for n in tree("const.py").body if isinstance(n,ast.Assign) and n.targets[0].id=="APP_DESC")
        fields={k.value:v.value for k,v in zip(app.keys,app.values) if isinstance(v,ast.Constant)}
        self.assertEqual(fields["app_id"],"fr.kerherve.ha")
        self.assertEqual(fields["app_version"],"1")

    def test_channel_matching(self):
        find=legacy_func("__init__.py","find_channel")
        channels={"TF 1":{"number":1},"Gulli":{"number":18}}
        self.assertEqual(find(channels,"tf1"),1)
        self.assertEqual(find(channels,"gull"),18)
        self.assertEqual(find(channels,"42"),42)
        self.assertIsNone(find(channels,"missing"))

    def test_mac_and_control(self):
        normalize=legacy_func("api.py","normalize_mac")
        self.assertEqual(normalize(" aa:bb:CC "), "AA:BB:CC")
        control=legacy_func("api.py","control_for_mac")
        control.__globals__["normalize_mac"]=normalize
        entry={"macs":["aa:bb:cc"],"current_mode":"denied"}
        self.assertEqual(control([entry],"AA:BB:CC"),entry)
        self.assertIsNone(control([entry],"DD:EE:FF"))

    def test_localization_existing_services(self):
        for file in ("strings.json","translations/en.json","translations/fr.json"):
            d=json.loads((COMP/file).read_text())
            self.assertEqual(set(d["services"]),{"chaine","telecharger","wifi_invite","ouvrir_url"})
            self.assertIn("macs",d["options"]["step"]["init"]["data"])
            self.assertIn("ultimate_manual_writes",d["options"]["step"]["init"]["data"])


if __name__=="__main__":unittest.main()
