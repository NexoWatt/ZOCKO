import subprocess
import unittest
from unittest.mock import patch
import web_display


class TV(unittest.TestCase):
    @patch.object(subprocess, "run")
    def test_scales(self, run):
        for size, scale in (("800x480","1"), ("1280x720","1"), ("1366x768","1.05"),
                            ("1920x1080","1.5"), ("1920x1200","1.5"), ("2560x1440","2"),
                            ("3440x1440","2"), ("3840x2160","3"), ("7680x4320","4"),
                            ("3840x2160--other","1"), ("0x0","1")):
            run.return_value.stdout = f"screen #0:\n  dimensions:    {size} pixels (20x15 millimeters)".encode()
            self.assertEqual(web_display.flags(), ["--kiosk","--start-fullscreen",
                             "--force-device-scale-factor="+scale], size)
            self.assertEqual(run.call_args.args[0],["/usr/bin/xdpyinfo"])
            self.assertLessEqual(run.call_args.kwargs["timeout"],1)

    @patch.object(subprocess, "run")
    def test_unknown_display(self, run):
        for failure in (OSError(), subprocess.CalledProcessError(1,[]), subprocess.TimeoutExpired([],1)):
            run.side_effect = failure
            self.assertEqual(web_display.scale_arg(), "--force-device-scale-factor=1")


if __name__ == "__main__":
    unittest.main()
