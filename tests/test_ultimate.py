"""Network-free tests of the new API boundary and historical compatibility."""
import asyncio
import base64
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "custom_components/freebox_kerherve/ultimate.py"
spec = importlib.util.spec_from_file_location("ultimate_under_test", MODULE)
u = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = u
spec.loader.exec_module(u)


class Access:
    def __init__(self):
        self.data = {}
        self.gets = []
        self.puts = []
        self.task = {"id": 7, "created_ts": 100, "status": "downloading",
                     "io_priority": "normal", "archive_password": "secret"}
        self.write_fails = False
        self.write_applies = True

    async def get(self, route):
        self.gets.append(route)
        if route == "downloads/7":
            return dict(self.task)
        return self.data.get(route)

    async def put(self, route, payload):
        self.puts.append((route, payload))
        if self.write_applies:
            self.task.update(payload)
        if self.write_fails:
            raise TimeoutError("do not leak")


class ProjectionTests(unittest.TestCase):
    def test_catalog_distinct_and_local(self):
        sections = [x for g in u.catalog() for x in g["sections"]]
        self.assertEqual(len(sections), len(u.READS))
        self.assertGreaterEqual(len(sections), 50)
        self.assertEqual(len(u.GROUPS), 9)
        self.assertTrue(all("path" not in x for x in sections))
        self.assertTrue(all(not s.path.startswith("/") for s in u.READ_SPECS))

    def test_nested_filter(self):
        data = [{"id": 1, "password": "no", "config": {"ssid":"House","key":"SECRET","security":"wpa2"}}]
        self.assertEqual(u.project("wifi_bss", data)["rows"], [{"id":1,"config":{"ssid":"House","security":"wpa2"}}])

    def test_secrets_and_urls(self):
        for key in ("downloads", "download_trackers", "vpn_servers", "vpn_client", "share_links", "download_files"):
            raw = [{"id": 1, "name":"Name","status":"ok","state":"ok","expire":123,"password":"SECRET",
                    "archive_password":"SECRET","token":"SECRET","announce":"SECRET","preview_url":"SECRET",
                    "url":"SECRET","config":{"private_key":"SECRET"}}]
            self.assertNotIn("SECRET",json.dumps(u.project(key, raw)))

    def test_wifi_planning_legacy_field_and_no_raw_mapping(self):
        data = {"use_planning": False, "mapping": ["private schedule"], "password":"SECRET"}
        self.assertEqual(u.project("wifi_planning", data)["rows"], [{"use_planning": False}])
        self.assertEqual(u.project("wifi_planning", {"enabled": True})["rows"], [{"enabled": True}])

    def test_ethernet_stats_sdk_fields(self):
        data = {"rx_good_bytes": 1234, "rx_good_packets": 20, "rx_packets_rate": 2,
                "tx_fcs": 0, "rx_fcs_packets": 1, "secret":"SECRET"}
        self.assertEqual(u.project("ethernet_stats", data)["rows"],
                         [{k:v for k,v in data.items() if k != "secret"}])

    def test_count_only(self):
        result=u.project("contacts", [{"phone":"SECRET"}]*5)
        self.assertEqual(result["total"],5)
        self.assertEqual(result["rows"],[])
        self.assertTrue(result["count_only"])

    def test_page(self):
        data=[{"id":i} for i in range(165)]
        self.assertEqual(u.project("downloads",data)["next_offset"],80)
        self.assertEqual(len(u.project("downloads",data,80)["rows"]),80)
        self.assertEqual(u.project("downloads",data,160)["rows"],[{"id":i} for i in range(160,165)])
        self.assertIsNone(u.project("downloads",data,160)["next_offset"])

    def test_bad_offset(self):
        for x in (True,-1,100001,1.5):
            with self.assertRaises(ValueError): u.project("downloads",[],x)

    def test_format_not_empty(self):
        self.assertEqual(u.project("downloads",[])["total"],0)
        with self.assertRaises(ValueError): u.project("downloads",{"unknown":"shape"})

    def test_folder_tokens(self):
        for x in (None,"bad","L2EuLi8uLi8=","c3RyaW5n",base64.b64encode(b"/.hidden").decode(),base64.b64encode(b"/a/../b").decode()):
            with self.assertRaises(ValueError):u.file_token(x)
        token=base64.b64encode(("/"+"a"*600).encode()).decode()
        raw=[{"name":"long","path":token,"type":"dir"},{"name":"symlink","path":token,"link":True},{"name":"hidden","path":token,"hidden":True}]
        self.assertEqual(u.project("files",raw)["rows"],[{"name":"long","path":token,"type":"dir"}])

    def test_guard_truth_table(self):
        for enabled in (False,True,None):
            for admin in (True,False,None):
                for emergency in (None,"on","off","unknown","unavailable"):
                    self.assertEqual(u.writes_allowed(enabled=enabled,is_admin=admin,emergency_state=emergency),
                                     enabled is True and admin is True and emergency=="off")


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.access=Access()
        self.now=0
        self.allowed=True
        self.controller=u.UltimateController(lambda:self.now)
        self.params={"user_id":"user","entry_id":"freebox","task_id":7,"operation":"pause",
                     "allowed":lambda:self.allowed}

    async def prepare(self, **kw):
        return await self.controller.prepare(self.access,**(self.params|kw))

    async def execute(self, token, **kw):
        return await self.controller.execute(self.access,**({"token":token,"entry_id":"freebox","user_id":"user",
                                                             "allowed":lambda:self.allowed}|kw))

    async def test_only_allowlist(self):
        with self.assertRaises(ValueError): await u.inspect(self.access,"../../login")
        with self.assertRaises(ValueError): await u.inspect(self.access,"system",path=u.ROOT)
        with self.assertRaises(ValueError): await u.inspect(self.access,"ethernet_stats",resource_id="../")
        with self.assertRaises(ValueError): await u.inspect(self.access,"system",resource_id=7)
        self.assertEqual(self.access.gets,[])

    async def test_read_scoped(self):
        self.access.data["downloads/7/files"]=[{"name":"abc","preview_url":"SECRET","size":12}]
        data=await self.controller.read(self.access,"download_files",resource_id=7)
        self.assertEqual(data["rows"],[{"name":"abc","size":12}])
        self.assertEqual(self.access.puts,[])

    async def test_explorer_only_seen_folders(self):
        token=base64.b64encode(b"/Dossier").decode()
        with self.assertRaisesRegex(ValueError,"directory_not_listed"):
            await self.controller.read(self.access,"files",path=token)
        self.access.data["fs/ls/Lw%3D%3D"]=[{"path":token,"name":"Dossier","type":"dir"}]
        self.assertEqual((await self.controller.read(self.access,"files"))["total"],1)
        self.access.data["fs/ls/"+u.quote(token,safe="")]=[]
        self.assertEqual((await self.controller.read(self.access,"files",path=token))["total"],0)
        self.controller.cancel_entry("freebox")
        with self.assertRaises(ValueError):await self.controller.read(self.access,"files",path=token)

    async def test_unavailable_timeout_and_permission(self):
        self.assertEqual(await u.inspect(self.access,"system"),{"status":"unavailable"})
        async def slow(route):await asyncio.sleep(1)
        with patch.object(u,"REQUEST_TIMEOUT",.001),patch.object(self.access,"get",slow):
            self.assertEqual(await u.inspect(self.access,"system"),{"status":"timeout"})
        class InsufficientPermissionsError(Exception):pass
        async def denied(route):raise InsufficientPermissionsError("SECRET")
        with patch.object(self.access,"get",denied):
            self.assertEqual(await u.inspect(self.access,"system"),{"status":"forbidden"})

    async def test_api_checks_report_counts_without_records_or_directory_access(self):
        private_dir = base64.b64encode(b"/Private").decode()
        self.access.data.update({
            "fw/redir/": [],
            "contact/?start=0&limit=1": [{"id": 4, "display_name": "SECRET"}],
            "storage/disk/": "invalid",
            "storage/partition/": [{"id": 5, "label": "SECRET"}],
            "fs/ls/Lw%3D%3D": [
                {"path": private_dir, "type": "dir", "name": "SECRET"},
                {"path": private_dir, "type": "dir", "link": True},
            ],
        })
        checks = await self.controller.api_checks(self.access)
        self.assertEqual([row["status"] for row in checks],
                         ["no_result", "empty", "no_result", "ok", "unexpected_format", "ok", "ok"])
        self.assertEqual((checks[3]["total"], checks[-1]["total"], checks[-1]["filtered"]), (1, 1, 1))
        self.assertEqual(self.access.gets, [
            "wifi/ap/", "fw/redir/", "contact/", "contact/?start=0&limit=1",
            "storage/disk/", "storage/partition/", "fs/ls/Lw%3D%3D",
        ])
        self.assertNotIn("SECRET", json.dumps(checks))
        self.assertNotIn(private_dir, json.dumps(checks))
        self.assertEqual(self.access.puts, [])
        with self.assertRaisesRegex(ValueError, "directory_not_listed"):
            await self.controller.read(self.access, "files", path=private_dir)

    async def test_api_checks_do_not_probe_after_denied_contacts(self):
        class InsufficientPermissionsError(Exception):
            pass

        get = self.access.get

        async def limited_get(route):
            if route == "contact/":
                raise InsufficientPermissionsError("SECRET")
            return await get(route)

        with patch.object(self.access, "get", limited_get):
            checks = await self.controller.api_checks(self.access)
        self.assertEqual(checks[2]["status"], "forbidden")
        self.assertNotIn("contact/?start=0&limit=1", self.access.gets)
        self.assertNotIn("SECRET", json.dumps(checks))

    async def test_explorer_distinguishes_filtered_root_from_empty_root(self):
        self.access.data["fs/ls/Lw%3D%3D"] = [{"path": "invalid", "type": "dir"}]
        checks = await self.controller.api_checks(self.access)
        self.assertEqual(checks[-1], {"title": "Explorateur de fichiers", "status": "filtered",
                                      "total": 0, "filtered": 1})

    async def test_api_checks_continue_after_one_timeout(self):
        get = self.access.get
        self.access.data["fw/redir/"] = []

        async def slow_wifi(route):
            if route == "wifi/ap/":
                await asyncio.sleep(10)
            return await get(route)

        with patch.object(u, "API_CHECK_TIMEOUT", 0.1), patch.object(self.access, "get", slow_wifi):
            checks = await self.controller.api_checks(self.access)
        self.assertEqual([row["status"] for row in checks[:2]], ["timeout", "empty"])

    async def test_preview_no_write_and_verified_once(self):
        plan=await self.prepare()
        self.assertEqual(self.access.puts,[])
        self.assertEqual((plan["before"],plan["after"]),("downloading","stopped"))
        result=await self.execute(plan["token"])
        self.assertEqual(result["status"],"verified")
        self.assertEqual(self.access.puts,[("downloads/7",{"status":"stopped"})])
        with self.assertRaisesRegex(u.PlanError,"invalid_or_expired_plan"):await self.execute(plan["token"])

    async def test_binding(self):
        plan=await self.prepare()
        for kw in ({"user_id":"stranger"},{"entry_id":"other"}):
            with self.assertRaisesRegex(u.PlanError,"invalid_or_expired_plan"):await self.execute(plan["token"],**kw)
        self.assertEqual(self.access.puts,[])
        self.assertEqual((await self.execute(plan["token"]))["status"],"verified")

    async def test_expired(self):
        plan=await self.prepare()
        self.now=61
        with self.assertRaisesRegex(u.PlanError,"invalid_or_expired_plan"):await self.execute(plan["token"])
        self.assertEqual(self.access.puts,[])

    async def test_cancel_entry(self):
        plan=await self.prepare()
        self.controller.cancel_entry("freebox")
        with self.assertRaises(u.PlanError):await self.execute(plan["token"])
        self.assertEqual(self.access.puts,[])

    async def test_stale_identity_and_state(self):
        for key,value in (("status","seeding"),("created_ts",999)):
            self.access.task.update(status="downloading",created_ts=100)
            plan=await self.prepare()
            self.access.task[key]=value
            with self.assertRaisesRegex(u.PlanError,"stale_plan"):await self.execute(plan["token"])
        self.assertEqual(self.access.puts,[])

    async def test_guard_changes(self):
        self.allowed=False
        with self.assertRaisesRegex(u.PlanError,"writes_locked"):await self.prepare()
        self.allowed=True
        plan=await self.prepare()
        self.allowed=False
        with self.assertRaisesRegex(u.PlanError,"writes_locked"):await self.execute(plan["token"])
        self.assertEqual(self.access.puts,[])

    async def test_guard_rechecked_after_fresh_read(self):
        plan=await self.prepare()
        original=self.access.get
        async def get(route):
            self.allowed=False
            return await original(route)
        with patch.object(self.access,"get",get):
            with self.assertRaisesRegex(u.PlanError,"writes_locked"):await self.execute(plan["token"])
        self.assertEqual(self.access.puts,[])

    async def test_unknown_action_and_no_identity(self):
        with self.assertRaisesRegex(u.PlanError,"unknown_operation"):await self.prepare(operation="delete")
        with self.assertRaisesRegex(u.PlanError,"invalid_transition"):await self.prepare(operation="resume")
        self.access.task.pop("created_ts")
        with self.assertRaisesRegex(u.PlanError,"task_identity_unknown"):await self.prepare()
        self.assertEqual(self.access.puts,[])

    async def test_priority_and_resume(self):
        plan=await self.prepare(operation="priority_high")
        self.assertEqual((await self.execute(plan["token"]))["status"],"verified")
        self.access.task["status"]="stopped"
        plan=await self.prepare(operation="resume")
        self.assertEqual((await self.execute(plan["token"]))["status"],"verified")
        self.assertEqual(self.access.puts,[("downloads/7",{"io_priority":"high"}),("downloads/7",{"status":"downloading"})])

    async def test_unknown_write_not_retried(self):
        self.access.write_fails=True
        plan=await self.prepare()
        self.assertEqual((await self.execute(plan["token"]))["status"],"unknown")
        with self.assertRaises(u.PlanError):await self.execute(plan["token"])
        self.assertEqual(len(self.access.puts),1)

    async def test_pending_verification(self):
        self.access.write_applies=False
        plan=await self.prepare()
        self.assertEqual((await self.execute(plan["token"]))["status"],"pending_verification")
        self.assertEqual(len(self.access.puts),1)


if __name__=="__main__":unittest.main()
