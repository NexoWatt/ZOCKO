"""Exercise the release gate and one complete version change offline."""
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import publish

plan = runpy.run_path(str(Path(__file__).with_name("ci-plan.py")))
choose, stage = plan["choose"], plan["stage"]


class PlanTest(unittest.TestCase):
    def test_only_intended_release_paths(self):
        current = ("0.11.1", "13")
        good = dict(version="0.11.1", androidCode=13, channel="Beta")
        self.assertEqual(choose("push", "", good, current), "Beta")
        for name in plan["MODES"]:
            self.assertEqual(choose("workflow_dispatch", name, None, current), name)
        for event, manual, doc in [
            ("pull_request", "Beta", good), ("push", "", None), ("push", "", dict(good, androidCode=12)),
            ("push", "", dict(good, version="0.11.0")), ("push", "", dict(good, channel="Stabil\nx")),
            ("push", "Beta", good), ("workflow_dispatch", "Unbekannt", None),
        ]:
            with self.assertRaises(ValueError):
                choose(event, manual, doc, current)

    def test_must_advance_both(self):
        xml = '<manifest xmlns:android="http://schemas.android.com/apk/res/android" ' \
              'android:versionName="0.11.0" android:versionCode="12"/>'
        for ver, code, refs, works in [
            ("0.11.1", "13", [], True), ("0.11.0", "13", [], False), ("0.11.1", "12", [], False),
            ("0.11.1", "13", [{"ref":"refs/tags/v0.11.1"}], False),
        ]:
            with patch.object(publish, "run", side_effect=["v0.9.9\nv0.11.0", xml]), \
                 patch.object(publish, "api", return_value=refs):
                if works:
                    plan["preflight"](ver, code)
                else:
                    with self.assertRaises(ValueError):
                        plan["preflight"](ver, code)

    def test_next_release(self):
        old, code = publish.version()
        parts = old.split(".")
        parts[-1] = str(int(parts[-1])+1)
        new = ".".join(parts)
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for name in plan["SOURCES"] + ["README.md", "LIESMICH.txt", "linux/README.md",
                                           "packaging-tools/publish.py", "packaging-tools/ci-build-inputs.py"]:
                (root/name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(publish.ROOT/name, root/name)
            for bad in (old, "../file", "0.01.01", "v2.0.0"):
                with self.assertRaises(ValueError):
                    stage(root, bad, "Beta", (old, code))
            self.assertFalse((root/plan["PLAN"]).exists())
            stage(root, new, "Stabil", (old, code))
            self.assertIn(f"/tree/v{new}", (root/"os/README.md").read_text())
            self.assertIn(f"const version='{new}';", (root/"os/menu/system.js").read_text())
            self.assertIn("download/v0.11.0/", (root/"packaging-tools/ci-build-inputs.py").read_text())
            check = 'import publish; print(*publish.version())'
            self.assertEqual(subprocess.check_output([sys.executable, "-B", "-c", check],
                             cwd=root/"packaging-tools", text=True).strip(), f"{new} {int(code)+1}")


if __name__ == "__main__":
    unittest.main()
