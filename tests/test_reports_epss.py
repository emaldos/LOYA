import json,unittest
from unittest import mock
from _isolate import IsolatedData
import _fake_cve as F
from Cores import common_db
from Cores.Services import cve_service as cve
from Cores.Services import reports_service as reports
from Cores.Bridge.reports_api import ReportsAPI
class EpssTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.fake=F.FakeCve().start()
        self.undo=F.patch_service(self.fake,cve)
        self.saved_sleep=cve._sleep
        cve._sleep=lambda s:None
        cve._stamps.clear();cve._cooldown.clear();cve._REQ_LOG.clear()
        self.fake.json("/data/v1/epss",F.epss([("CVE-2021-44228","0.97500","0.99"),("CVE-2019-0708","0.12","0.9")]))
        self.api=ReportsAPI()
        self.report=reports.create_report({"title":"EPSS"})
        self.rid=self.report["id"]
        self.both=reports.add_finding(self.rid,{"title":"Two CVEs","severity":"low","cves":[{"id":"CVE-2019-0708","epss":0.2},{"id":"CVE-2021-44228","epss":0.4}]})
        self.none=reports.add_finding(self.rid,{"title":"No CVE","severity":"critical"})
        self.one=reports.add_finding(self.rid,{"title":"One CVE","severity":"high","cves":[{"id":"CVE-2019-0708"}]})
    def tearDown(self):
        cve._sleep=self.saved_sleep
        cve._stamps.clear();cve._cooldown.clear();cve._REQ_LOG.clear()
        self.undo();self.fake.stop()
        common_db.set_locked(False)
        self.iso.stop()
    def stored(self):return {f["id"]:f for f in reports.get_report(self.rid)["findings"]}
    def test_max_epss_across_cves(self):
        f=self.stored()
        self.assertEqual(0.4,f[self.both["id"]]["epss"])
        self.assertIsNone(f[self.none["id"]]["epss"])
        self.assertIsNone(f[self.one["id"]]["epss"])
        self.assertEqual(0.9,reports.finding_epss({"cves":[{"epss":0.9},{"epss":None},{"epss":"0.99"},{"epss":True},{"epss":7}]}))
        self.assertIsNone(reports.finding_epss({}))
    def test_sort_by_epss(self):
        ordered=self.api.findings_sort(self.rid,"epss")
        self.assertEqual([self.both["id"],self.none["id"],self.one["id"]],[f["id"] for f in ordered])
    def test_refresh_is_refused_when_online_lookups_are_off(self):
        before=self.stored()
        with self.assertRaises(cve.CveError) as ctx:self.api.findings_epss_refresh(self.rid)
        self.assertEqual("disabled",ctx.exception.code)
        self.assertEqual([],self.fake.hits)
        self.assertEqual(before,self.stored())
    def test_refresh_is_refused_in_offline_only_mode(self):
        cve.set_settings({"online":True,"offline_only":True},True)
        with self.assertRaises(cve.CveError) as ctx:self.api.findings_epss_refresh(self.rid)
        self.assertEqual("offline_only",ctx.exception.code)
        self.assertIn("Offline only",str(ctx.exception))
        self.assertEqual([],self.fake.hits)
    def test_refresh_is_refused_when_locked(self):
        cve.set_settings({"online":True},True)
        common_db.set_locked(True)
        with self.assertRaises(cve.CveError) as ctx:cve.epss_for(["CVE-2021-44228"])
        self.assertEqual("locked",ctx.exception.code)
        self.assertEqual([],self.fake.hits)
    def test_refresh_is_refused_when_the_epss_source_is_off(self):
        cve.set_settings({"online":True,"sources":{"epss":False}},True)
        with self.assertRaises(cve.CveError) as ctx:self.api.findings_epss_refresh(self.rid)
        self.assertEqual("disabled",ctx.exception.code)
        self.assertEqual([],self.fake.hits)
    def test_refresh_respects_the_throttle(self):
        cve.set_settings({"online":True},True)
        cve._cooldown["epss"]=cve._mono()+30
        with self.assertRaises(cve.CveError) as ctx:self.api.findings_epss_refresh(self.rid)
        self.assertEqual("rate_limited",ctx.exception.code)
        self.assertEqual([],self.fake.hits)
        cve._cooldown.clear()
        with mock.patch.object(cve,"_throttle",wraps=cve._throttle) as throttle:
            self.api.findings_epss_refresh(self.rid)
        throttle.assert_called_with("epss",keyed=False)
    def test_refresh_goes_through_the_single_choke_point(self):
        cve.set_settings({"online":True},True)
        with mock.patch.object(cve,"_request",wraps=cve._request) as request:
            result=self.api.findings_epss_refresh(self.rid)
        self.assertEqual(["epss"],[c.args[0] for c in request.call_args_list])
        self.assertEqual(["/data/v1/epss"],self.fake.paths())
        self.assertEqual({"cve":"CVE-2019-0708,CVE-2021-44228","limit":"2"},self.fake.hits[0][1])
        self.assertEqual((2,2,2),(result["updated"],result["requested"],result["found"]))
        f={x["id"]:x for x in result["findings"]}
        self.assertEqual(0.975,f[self.both["id"]]["epss"])
        self.assertEqual(0.12,f[self.one["id"]]["epss"])
        self.assertEqual([0.12,0.975],[c["epss"] for c in self.stored()[self.both["id"]]["cves"]])
        self.assertIsNone(f[self.none["id"]]["epss"])
    def test_refresh_of_chosen_findings_and_without_cves(self):
        cve.set_settings({"online":True},True)
        result=self.api.findings_epss_refresh(self.rid,[self.one["id"]])
        self.assertEqual(1,result["updated"])
        self.assertEqual({"cve":"CVE-2019-0708","limit":"1"},self.fake.hits[0][1])
        self.assertEqual(0.4,self.stored()[self.both["id"]]["epss"])
        with self.assertRaises(ValueError):self.api.findings_epss_refresh(self.rid,[self.none["id"]])
if __name__=="__main__":unittest.main()
