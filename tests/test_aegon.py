import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
import aegon

class ToolkitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "Demo.uproject").write_text(json.dumps({"EngineAssociation": "5.5", "Plugins": [{"Name": "Test", "Enabled": True}]}))
        (self.root / "Config").mkdir()
        (self.root / "Config/DefaultEngine.ini").write_text("[/Script/Engine.RendererSettings]\nr.RayTracing=True\n+D3D12TargetedShaderFormats=PCD3D_SM6\n")
        (self.root / "Content").mkdir()
        (self.root / "Content/Test.uasset").write_bytes(b"fake fixture")
        (self.root / "Saved/Logs").mkdir(parents=True)
        (self.root / "Saved/Logs/Demo.log").write_text("Shader Model 6 is not supported\nerror C4458\n")
    def tearDown(self):
        self.temp.cleanup()
    def test_audit(self):
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        report = aegon.audit(self.root)
        self.assertEqual(report["engine_association"], "5.5")
        self.assertEqual(report["enabled_plugins"], ["Test"])
        self.assertEqual(report["asset_inventory"]["count"], 1)
        self.assertEqual(len(report["render_settings"]), 2)
        self.assertEqual(report["logs"]["matches"]["shader"], 1)
        self.assertEqual(report["logs"]["matches"]["build"], 1)
        self.assertEqual(before, {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
    def test_specific_descriptor(self):
        self.assertEqual(aegon.root_for(self.root / "Demo.uproject")[0], self.root)
    def test_multiple_descriptors(self):
        (self.root / "Other.uproject").touch()
        with self.assertRaises(ValueError):
            aegon.root_for(self.root)
    def test_frame_times(self):
        p = self.root / "frames.csv"
        p.write_text("frame_ms\n10\n20\nnan\n0\n-5\nabc\n")
        r = aegon.analyze_csv(p)
        self.assertEqual(r["samples"], 2)
        self.assertEqual(r["skipped"], 4)
        self.assertAlmostEqual(r["average_fps"], 66.67)
        self.assertEqual(r["p95_ms"], 19.5)
    def test_wrong_csv(self):
        p = self.root / "bad.csv"
        p.write_text("fps\n60\n")
        with self.assertRaises(ValueError):
            aegon.analyze_csv(p)
    def test_report_no_overwrite(self):
        p = self.root / "report.json"
        p.write_text("keep")
        with contextlib.redirect_stderr(io.StringIO()):
            result = aegon.main(["audit", str(self.root), "--output", str(p)])
        self.assertEqual(result, 1)
        self.assertEqual(p.read_text(), "keep")
    def test_no_project(self):
        with self.assertRaises(ValueError):
            aegon.root_for(self.root / "missing")
if __name__ == "__main__":
    unittest.main()
