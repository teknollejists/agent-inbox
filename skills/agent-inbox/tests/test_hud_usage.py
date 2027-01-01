"""No display or third-party modules required."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "herdr-app/mods/inbox-hud/usage.py"
spec = importlib.util.spec_from_file_location("hud_usage", SCRIPT)
usage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usage)


class TestUsage(unittest.TestCase):
    def test_native_sample(self):
        sample = subprocess.check_output([sys.executable, "-I", "-B", "-S", str(SCRIPT)], timeout=10)
        self.assertIsInstance(json.loads(sample), dict)

    def test_linux(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(usage, "linux_gpus", return_value=[]):
            root = Path(tmp)
            (root / "stat").write_text("cpu  10 20 30 80 5 1 2 3 20 20\ncpu0 1 2 3")
            (root / "meminfo").write_text("MemTotal: 2048 kB\nMemAvailable: 512 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB")
            for i in (0, 1):
                chip = root / ("hwmon%d" % i)
                chip.mkdir()
                (chip / "name").write_text("coretemp")
                (chip / "temp1_input").write_text(str(50000 + 8000*i))
            sample = usage.linux_sample(root, root)
            self.assertEqual(sample["ticks"], [151, 85])
            self.assertEqual(sample["ram"], dict(used=1.5, total=2))
            self.assertEqual(sample["swap"], dict(used=0, total=0))
            self.assertEqual(sample["temps"], [50, 58])
            self.assertIsNone(sample["ramTemp"])

    def test_smi(self):
        with patch.object(usage, "output", return_value="Warning\n0, 100, 70, 128, 256\n2, N/A, 55, [N/A], N/A"):
            cards = usage.nvidia_smi()
        self.assertEqual(cards[0]["load"], 100)
        self.assertEqual(cards[1]["index"], 2)
        self.assertIsNone(cards[1]["load"])
        self.assertIsNone(cards[1]["used"])

    def test_apple(self):
        with patch.object(usage, "output", return_value="0"):
            self.assertTrue(usage.mac_sample()["unsupported"])

        def ticks(host, kind, counters, count):
            counters[:] = [20, 30, 50, 0]
            return 0

        with patch.object(usage.ct, "CDLL") as library, patch.object(usage, "output", side_effect=[
            "1", "1073741824", "page size of 16384 bytes\nPages free: 8192.\nPages inactive: 4096.\nPages speculative: 4096.",
            "total = 1.00G  used = 9.50M  free = 1014.50M", '"Device Utilization %"=65'
        ]):
            library.return_value.host_statistics.side_effect = ticks
            host = usage.mac_sample()
        self.assertEqual(host["ticks"], [100, 50])
        self.assertEqual(host["ram"], dict(used=768, total=1024))
        self.assertEqual(host["swap"], dict(used=9.5, total=1024))
        self.assertEqual(host["gpus"], [dict(index=0, load=65, source="unified")])

    def test_windows(self):
        adapter = "luid_0x00000000_0x0000abcd_phys_0"
        data = dict(cpu=42, swap=dict(used=5, total=10), engineAvailable=True,
                    adapters=[dict(Name=adapter, DedicatedUsage=1048576)],
                    engines=[dict(Name=f"pid_{pid}_{adapter}_eng_{engine}_engtype_3D", UtilizationPercentage=p)
                             for pid, engine, p in [(1, 0, 40), (2, 0, 30), (1, 1, 62)]])
        with patch.object(usage, "output", side_effect=["", json.dumps(data)]):
            sample = usage.windows_sample()
        self.assertEqual(sample["gpus"], [dict(index=0, load=70, used=1, source="WDDM")])
        self.assertEqual(sample["cpu"], 42)
