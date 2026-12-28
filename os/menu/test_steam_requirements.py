"""The production Steam parser and protocol with synthetic, deliberately mixed HTML."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import steam_requirements as req


class SteamTests(unittest.TestCase):
    def setUp(self):
        cache = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cache"
        self.enterContext(patch.object(req, "CACHE", cache))
        self.enterContext(patch.object(req, "_next", 0.0))
        self.fetch = self.enterContext(patch.object(req, "fetch"))
        self.query = dict(action="requirements-refresh", id="123", confirm="yes")
        self.raw = {"type":"game", "steam_appid":123, "name":"Test", "platforms":{"linux":True},
                    "linux_requirements":{"minimum":"<strong>Minimum:</strong><br><ul><li><strong>Memory:</strong> 2.5 GB RAM</li>"
                                        "<li>Graphics: V3D &amp; Vulkan</li><li>Processor: 64-bit</li>"
                                        "<li>Storage: 500 MB available space</li></ul>"},
                    "pc_requirements":{"minimum":"Memory: 4 GB RAM<br>Hard Drive: 10 GB"}}
        self.payload = {"123":{"success":True,"data":self.raw}}
        self.report = {"success":1, "results":{"resolved_category":2}}

    def test_require_consent_fixed_destination_and_bounded_id(self):
        for data in ({}, dict(action="requirements-refresh",id="123"), dict(self.query,confirm=True),
                     dict(self.query,url="https://invalid"), dict(self.query,id=123),dict(self.query,id="4294967295"),
                     dict(self.query,id="../123"),dict(self.query,id="000"),dict(self.query,id="1\n")):
            self.assertFalse(req.request(data)["ok"])
        self.assertIsNone(req.request(dict(action="requirements-status", id="123"))["item"])
        self.fetch.assert_not_called()

    def test_linux_report_cached_and_available_offline(self):
        self.fetch.side_effect = [self.payload, self.report]
        result = req.request(self.query)
        self.assertTrue(result["ok"])
        item = result["item"]
        self.assertEqual((item["ramMiB"],item["storageMB"],item["source"],item["deck"]), (2560,500,"Linux",2))
        self.assertEqual(item["graphics"],"V3D & Vulkan")
        self.assertEqual(item["processor"],"64-bit")
        self.assertEqual(req.inventory({"123","456"}),{"123":item})
        self.assertEqual(req.request(dict(action="requirements-status",id="123"))["item"],item)
        self.assertFalse(req.request(self.query)["ok"])
        self.assertEqual(self.fetch.call_count,2)
        req._next=0
        self.fetch.side_effect=TimeoutError()
        self.assertEqual(req.request(self.query)["item"],item)

    def test_free_requires_explicit_boolean(self):
        for value in (None,False,1,"true",True):
            self.raw.update(is_free=value)
            self.fetch.side_effect=[self.payload,self.report]
            self.assertIs(req.lookup("123")["free"],value is True)

    def test_windows_partial_and_missing_report(self):
        self.raw.update(platforms={"linux":False})
        self.fetch.side_effect=[self.payload, KeyError()]
        item=req.request(self.query)["item"]
        self.assertEqual((item["ramMiB"],item["storageMB"],item["source"],item["deck"]),(4096,10000,"Windows",None))
        self.assertFalse(item["linux"])
        self.assertEqual(req.Requirements().minimum("<li>Graphics: 4 GB</li><li>RAM: unknown</li>"), {"graphics":"4 GB"})

    def test_unrelated_response_or_link_ignored(self):
        self.raw.update(steam_appid=999)
        self.fetch.return_value=self.payload
        self.assertFalse(req.request(self.query)["ok"])
        req.CACHE.mkdir()
        (req.CACHE/"123.json").symlink_to(__file__)
        self.assertIsNone(req.read("123"))


if __name__=="__main__":
    unittest.main()
