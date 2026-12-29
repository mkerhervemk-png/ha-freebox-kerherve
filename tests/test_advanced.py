"""Simulated mutations only: no real router or HA required."""
import asyncio
import base64
import copy
import importlib
from pathlib import Path
import sys
import types
import unittest
from urllib.parse import quote
from unittest.mock import patch

pkg = types.ModuleType("ultimate_advanced_test")
pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/freebox_kerherve")]
sys.modules[pkg.__name__] = pkg
a = importlib.import_module(pkg.__name__ + ".advanced")
u = importlib.import_module(pkg.__name__ + ".ultimate")
MAC = "00:11:22:33:44:55"
MAC2 = "00:11:22:33:44:66"
HOST = "ether-" + MAC
def token(path): return base64.b64encode(path.encode()).decode()
SRC = token("/Disk/A/test.txt")
PARENT = token("/Disk/A")
DEST = token("/Disk/B")
def listing(path): return "fs/ls/" + quote(path, safe="")


class Access:
    def __init__(self):
        self.data = {
            "lan/browser/pub/"+quote(HOST,safe=":")+"/":{"id":HOST,"primary_name":"old","host_type":"other"},
            "lan/browser/pub/":[{"id":HOST,"l2ident":{"id":MAC,"type":"mac_address"}}],
            "dhcp/config/":{"enabled":True,"gateway":"192.168.1.1","netmask":"255.255.255.0","ip_range_start":"192.168.1.10","ip_range_end":"192.168.1.99"},
            "dhcp/static_lease/":[{"id":MAC2,"mac":MAC2,"ip":"192.168.1.20","comment":"old"}],
            "dhcp/static_lease/"+MAC2:{"id":MAC2,"mac":MAC2,"ip":"192.168.1.20","comment":"old"},
            "dhcp/dynamic_lease/":[],
            "wifi/planning/":{"use_planning":False,"resolution":48,"mapping":["on"]*336},
            "wifi/ap/1":{"id":1,"config":{"primary_channel":6,"secondary_channel":0,"band":"2d4g"}},
            "profile/":[{"id":1,"name":"Example"}],
            "network_control/":[{"profile_id":1,"macs":[],"override":False,"override_mode":"allowed","override_until":0}],
            listing(PARENT):[{"name":"test.txt","path":SRC,"type":"file","size":20,"modification":123}],
            listing(DEST):[],
            "call/log/4":{"id":4,"new":True,"datetime":123},
            "contact/":[{"id":2,"display_name":"old","last_update":123}],
            "contact/2":{"id":2,"display_name":"old","last_update":123},
            "fw/dmz/":{"enabled":True,"ip":"192.168.1.12"},
            "fw/redir/2":{"id":2,"enabled":True,"lan_ip":"192.168.1.13","wan_port_start":123},
            "upnpigd/config/":{"enabled":True},
            "ftp/config/":{"allow_anonymous":True},
            "system/":{"board_name":"Pop","firmware_version":"4.x"},
        }
        self.writes=[];self.gets=[]; self.on_get=None;self.fail=False;self.apply=True
    async def get(self, route):
        self.gets.append(route)
        if self.on_get:self.on_get()
        return copy.deepcopy(self.data.get(route))
    async def put(self,route,payload):
        self.writes.append(("put",route,copy.deepcopy(payload)))
        if self.fail:raise TimeoutError("do not leak SECRET")
        if not self.apply:return None
        if route.startswith("network_control/"):
            row=next(x for x in self.data["network_control/"] if x["profile_id"]==int(route.split("/")[1]))
            row.update(payload)
        elif route.startswith("wifi/ap/"):
            self.data[route]["config"].update(payload["config"])
        else:self.data[route].update(payload)
        return {}
    async def post(self,route,payload):
        self.writes.append(("post",route,copy.deepcopy(payload)))
        if self.fail:raise TimeoutError("SECRET")
        if not self.apply:return None
        if route in {"profile/","contact/","dhcp/static_lease/"}:self.data[route].append({"id":8,**payload})
        elif route=="fs/mkdir/":self.data[listing(payload["parent"])].append({"name":payload["dirname"],"type":"dir"})
        elif route=="fs/rename/":self.data[listing(PARENT)]=[{"name":payload["dst"],"type":"file","path":token("/Disk/A/"+payload["dst"])}]
        elif route in {"fs/cp/","fs/mv/"}:return {"id":5}
        return {}


CASES = {
 "host_rename":({"id":HOST,"value":"new"},"put","lan/browser/pub/"+quote(HOST,safe=":")+"/"),
 "host_type":({"id":HOST,"value":"smartphone"},"put","lan/browser/pub/"+quote(HOST,safe=":")+"/"),
 "dhcp_comment":({"id":MAC2,"value":"fixed"},"put","dhcp/static_lease/"+MAC2),
 "dhcp_reserve":({"mac":MAC,"ip":"192.168.1.21"},"post","dhcp/static_lease/"),
 "dhcp_ip":({"id":MAC2,"value":"192.168.1.22"},"put","dhcp/static_lease/"+MAC2),
 "wifi_planning":({"value":True},"put","wifi/planning/"),
 "wifi_slot":({"day":2,"start":5,"end":7,"value":"off"},"put","wifi/planning/"),
 "wifi_auto":({"id":1},"put","wifi/ap/1"),
 "profile_create":({"value":"New Profile"},"post","profile/"),
 "profile_assign":({"id":1,"mac":MAC},"put","network_control/1"),
 "profile_override":({"id":1,"value":"denied"},"put","network_control/1"),
 "profile_temporary":({"id":1,"value":"denied","minutes":30},"put","network_control/1"),
 "mkdir":({"parent":PARENT,"name":"Test folder"},"post","fs/mkdir/"),
 "file_rename":({"path":SRC,"name":"new.txt"},"post","fs/rename/"),
 "file_copy":({"path":SRC,"destination":DEST},"post","fs/cp/"),
 "file_move":({"path":SRC,"destination":DEST},"post","fs/mv/"),
 "call_read":({"id":4},"put","call/log/4"),
 "contact_name":({"id":2,"value":"new"},"put","contact/2"),
 "contact_create":({"value":"test"},"post","contact/"),
 "dmz_disable":({},"put","fw/dmz/"),
 "redir_disable":({"id":2},"put","fw/redir/2"),
 "upnp_disable":({},"put","upnpigd/config/"),
 "ftp_anonymous_disable":({},"put","ftp/config/"),
 "reboot":({},"post","system/reboot/"),
}


class Mutations(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ctl=a.AdvancedController();self.access=Access();self.enabled=True;self.danger=True
    def allowed(self,danger):return self.enabled and (not danger or self.danger)
    def seen(self,path):return path in {PARENT,DEST}
    async def prepare(self,op,args=None):
        return await self.ctl.prepare(self.access,user_id="u",entry_id="e",operation=op,arguments=CASES[op][0] if args is None else args,allowed=self.allowed,seen=self.seen)
    async def execute(self,plan,user="u",entry="e"):
        return await self.ctl.execute(self.access,token=plan["token"],user_id=user,entry_id=entry,allowed=self.allowed,seen=self.seen)

    async def test_wifi_auto_checks_both_channels_before_requesting_confirmation(self):
        config = self.access.data["wifi/ap/1"]["config"]
        config.update(primary_channel=0, secondary_channel=13)
        plan = await self.prepare("wifi_auto")
        self.assertEqual(plan["before"], {"Principal": 0, "Secondaire": 13})
        self.assertEqual(plan["after"], {"Principal": 0, "Secondaire": 0})
        self.assertEqual(self.access.writes, [])
        result = await self.execute(plan)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(self.access.writes, [
            ("put", "wifi/ap/1", {"config": {"primary_channel": 0, "secondary_channel": 0}})
        ])
        with self.assertRaisesRegex(u.PlanError, "no_change"):
            await self.prepare("wifi_auto")
    async def test_complete_catalog(self):
        self.assertEqual(set(CASES),set(a.OPERATIONS))
        for op,(args,method,route) in CASES.items():
            with self.subTest(op=op):
                self.setUp()
                plan=await self.prepare(op)
                self.assertEqual(self.access.writes,[])
                self.assertEqual(len(plan["token"]),43)
                result=await self.execute(plan)
                self.assertEqual(result["status"],"queued" if op in {"file_copy","file_move"} else "issued_unverified" if op=="reboot" else "verified")
                self.assertEqual(len(self.access.writes),1)
                self.assertEqual(self.access.writes[0][:2],(method,route))
                with self.assertRaisesRegex(u.PlanError,"invalid_or_expired_plan"):await self.execute(plan)
                self.assertEqual(len(self.access.writes),1)
                self.assertEqual(self.ctl.recent("wrong"),[])
                self.assertEqual(set(self.ctl.recent("e")[0]),{"time","operation","status"})
                self.assertNotIn(MAC,str(self.ctl.recent("e")))
    async def test_all_locked(self):
        self.enabled=False
        for op in CASES:
            with self.assertRaisesRegex(u.PlanError,"writes_locked"): await self.prepare(op)
        self.assertEqual(self.access.gets,[])
        self.assertEqual(self.access.writes,[])
    async def test_disruptive_opt_in(self):
        self.danger=False
        for op,meta in a.OPERATIONS.items():
            if meta.danger:
                with self.assertRaisesRegex(u.PlanError,"writes_locked"):await self.prepare(op)
        self.assertEqual(self.access.gets,[])
    async def test_revocation_during_fresh_read(self):
        p=await self.prepare("host_rename")
        self.access.on_get=lambda:setattr(self,"enabled",False)
        with self.assertRaisesRegex(u.PlanError,"writes_locked"):await self.execute(p)
        self.assertEqual(self.access.writes,[])
    async def test_timeout_unknown_never_retry(self):
        p=await self.prepare("host_rename");self.access.fail=True
        self.assertEqual((await self.execute(p))["status"],"unknown")
        self.assertEqual(len(self.access.writes),1)
    async def test_result_not_applied(self):
        p=await self.prepare("host_rename");self.access.apply=False
        self.assertEqual((await self.execute(p))["status"],"pending_verification")
    async def test_binding_and_expiry(self):
        now=[0.0];self.ctl=a.AdvancedController(clock=lambda: now[0]);p=await self.prepare("host_rename")
        for user,entry in [("wrong","e"),("u","wrong")]:
            with self.assertRaisesRegex(u.PlanError,"invalid_or_expired_plan"):await self.execute(p,user,entry)
        now[0]=61
        with self.assertRaisesRegex(u.PlanError,"invalid_or_expired_plan"):await self.execute(p)
        self.assertEqual(self.access.writes,[])
    async def test_stale(self):
        p=await self.prepare("wifi_slot");self.access.data["wifi/planning/"]["mapping"][0]="off"
        with self.assertRaisesRegex(u.PlanError,"stale_plan"):await self.execute(p)
        self.assertEqual(self.access.writes,[])
    async def test_dhcp_conflicts(self):
        self.access.data["dhcp/dynamic_lease/"]=[{"mac":MAC2,"ip":"192.168.1.21"}]
        with self.assertRaisesRegex(u.PlanError,"address_conflict"):await self.prepare("dhcp_reserve")
        with self.assertRaisesRegex(u.PlanError,"invalid_lease_ip"):await self.prepare("dhcp_reserve",{"mac":MAC,"ip":"192.168.1.1"})
        self.assertEqual(self.access.writes,[])
    async def test_mutation_fields_and_traversal(self):
        for op,args in [("host_rename",{"id":HOST,"value":"old","route":"login/"}),("host_rename",{"id":"../login","value":"x"}),("mkdir",{"parent":u.ROOT,"name":"new"}),("mkdir",{"parent":PARENT,"name":"../new"}),("wifi_slot",{"day":7,"start":0,"end":1,"value":"off"}),("profile_temporary",{"id":1,"minutes":0,"value":"denied"})]:
            with self.subTest(op=op,args=args),self.assertRaises(u.PlanError):await self.prepare(op,args)
        self.assertEqual(self.access.writes,[])
    async def test_collision_at_execute(self):
        p=await self.prepare("file_copy")
        self.access.data[listing(DEST)].append({"name":"TEST.TXT"})
        with self.assertRaisesRegex(u.PlanError,"stale_plan"):await self.execute(p)
        self.assertEqual(self.access.writes,[])
    async def test_skip_conflict_mode(self):
        p=await self.prepare("file_copy");await self.execute(p)
        self.assertEqual(self.access.writes[0][2]["mode"],"skip")
    async def test_profile_temporary_timestamp(self):
        with patch.object(a.time,"time",return_value=1000):
            p=await self.prepare("profile_temporary");await self.execute(p)
        self.assertEqual(self.access.writes[0][2]["override_until"],2800)
    async def test_plan_cancellation(self):
        p=await self.prepare("file_copy");self.ctl.cancel_entry("e")
        with self.assertRaisesRegex(u.PlanError,"invalid_or_expired_plan"):await self.execute(p)
    async def test_stale_file_identity(self):
        p=await self.prepare("file_rename");self.access.data[listing(PARENT)][0]["size"]=999
        with self.assertRaisesRegex(u.PlanError,"stale_plan"):await self.execute(p)


class Reads(unittest.IsolatedAsyncioTestCase):
    async def test_history(self):
        access=Access()
        async def post(route,args):
            self.assertEqual(route,"rrd/");self.assertEqual(args["db"],"net");self.assertEqual(args["date_end"]-args["date_start"],3600)
            return {"data":[{"time":i,"rate_down":i,"rate_up":float("inf"),"secret":"not returned"} for i in range(1,3700)]}
        access.post=post
        r=await a.history(access,"net",1,now=3600)
        self.assertLessEqual(len(r["points"]),288)
        self.assertTrue(all(set(p)=={"time","rate_down"} for p in r["points"]))
        with self.assertRaises(u.PlanError):await a.history(access,"login",1)
    async def test_diagnostic_partial_and_flags(self):
        self.assertEqual(a.diagnostics(None,None)["status"],"attention")
        d=a.diagnostics({"hosts":{"name":{"active":True}},"stations":{"x":2},"downloads":{"nb_tasks_error":1}},{"connection":{"state":"up"},"dmz":{"enabled":True},"ftp":{"allow_anonymous":True}})
        self.assertEqual(d["active_devices"],1);self.assertEqual(d["wifi_stations"],2)
        self.assertEqual(set(d["issues"]),{"dmz_active","ftp_anonyme","telechargements_en_erreur"})
    async def test_sdk_wrapper(self):
        access=Access()
        async def get_planning():return {"use_planning":True,"resolution":48,"mapping":["on"]*336}
        sdk=types.SimpleNamespace(wifi=types.SimpleNamespace(get_wifi_planning=get_planning))
        result=await u.inspect(access,"wifi_schedule",sdk=sdk)
        self.assertEqual(result["status"],"ok");self.assertEqual(len(result["rows"][0]["mapping"]),336)
        self.assertEqual(access.gets,[])
    async def test_projection_private_fields(self):
        obj={"id":1,"display_name":"Someone","numbers":[{"number":"0101010101","type":"home","password":"SECRET"}],"token":"SECRET"}
        r=u.project("contact_details",[obj])
        self.assertNotIn("SECRET",str(r))
        self.assertEqual(r["rows"][0]["numbers"],[{"type":"home","number":"0101010101"}])
