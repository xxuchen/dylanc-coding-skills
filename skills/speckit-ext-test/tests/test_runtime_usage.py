"""Structural target adapter tests; actual native JVM/Chromium controls are CI fixtures."""
import json
from pathlib import Path
import tempfile
import sys
import unittest
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import runtime_usage as u
import reconcile as r


class BrowserTargetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run=Path(self.tmp.name).resolve()
        self.base="http://127.0.0.1:8000/"
        self.api="http://127.0.0.1:8001/quote"
        self.item={"id":"current","job":"ui","case":"Demo::works","trace":"case.zip",
                   "page_url":self.base,"api_requests":[{"method":"GET","url":self.api,"status":200}]}
        self.job={"id":"ui","argv":["native-runner"],"junit":"ui.xml","artifacts":["case.zip"]}
        self.plan={"requirements":{"R":[{"job":"ui","case":"Demo::works"}]},
                   "scenarios":{},"regressions":{},"browser":{"required":True,"cases":[self.item]}}
        self.components={"front":{"kind":"frontend","url":self.base+"identity"},
                         "api":{"kind":"backend","url":"http://127.0.0.1:8001/identity"}}
        self.row={"adapter":"playwright-trace","job_sha256":u.canonical(self.job),
                  "http":["front","api"],"sqlite":{}}
        self.policy=u.browser_contract(self.plan,self.job,self.row,self.components)
        (self.run/"ui.xml").write_text('<testsuite><testcase classname="Demo" name="works"/></testsuite>',encoding="utf-8")

    def trace(self,modify=None):
        records=[{"type":"context-options","browserName":"chromium"}]
        for i,method in enumerate(("goto","click","expect")):
            records.extend([{"type":"before","callId":str(i),"method":method,"params":{"url":self.base}},
                            {"type":"after","callId":str(i)}])
        network=[{"type":"resource-snapshot","snapshot":{"request":{"method":"GET","url":url},
                   "response":{"status":200},"serverIPAddress":"127.0.0.1","_serverPort":port}}
                 for url,port in ((self.base,8000),(self.api,8001))]
        if modify:
            modify(network)
        with zipfile.ZipFile(self.run/"case.zip","w") as z:
            z.writestr("case.trace","\n".join(json.dumps(x) for x in records))
            z.writestr("case.network","\n".join(json.dumps(x) for x in network))

    def test_peer_projection_recalculated(self):
        self.trace()
        u.capture(self.policy,self.run,"ui")
        self.assertTrue(u.validate(self.policy,self.run/u.filename("ui")))
        self.trace(lambda rows:rows[1]["snapshot"].update(_serverPort=8002))
        with self.assertRaises(ValueError):
            u.validate(self.policy,self.run/u.filename("ui"))

    def test_url_without_peer_does_not_pass(self):
        self.trace(lambda rows:rows[1]["snapshot"].pop("serverIPAddress"))
        with self.assertRaisesRegex(ValueError,"actual peer"):
            u.browser_counts(self.policy,self.run)

    def test_fulfilled_response_rejected(self):
        self.trace(lambda rows:rows[1]["snapshot"].update(_wasFulfilled=True))
        with self.assertRaisesRegex(ValueError,"simulated"):
            u.browser_counts(self.policy,self.run)

    def test_extra_unreviewed_origin_rejected(self):
        self.trace(lambda rows:rows.append({"type":"resource-snapshot","snapshot":{
                  "request":{"method":"GET","url":"http://127.0.0.1:8003/"},"response":{"status":200}}}))
        with self.assertRaisesRegex(ValueError,"unreviewed"):
            u.browser_counts(self.policy,self.run)

    def test_unmapped_native_case_rejected(self):
        self.trace()
        (self.run/"ui.xml").write_text('<testsuite><testcase classname="Demo" name="works"/><testcase classname="Demo" name="extra"/></testsuite>',encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"unobserved"):
            u.browser_counts(self.policy,self.run)

    def test_browser_adapter_cannot_claim_direct_database(self):
        self.row["sqlite"]={"db":"other.db"}
        with self.assertRaisesRegex(ValueError,"direct DB"):
            u.browser_contract(self.plan,self.job,self.row,self.components)


if __name__=="__main__":
    unittest.main()
