import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from genesis import raspi_profile

ROOT = Path(__file__).resolve().parents[1]


class RaspberryProfileTests(unittest.TestCase):
    def test_version(self):
        result = subprocess.run([sys.executable, "-m", "genesis", "--version"], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertIn("Raspberry 1.0 | Population 1.10.1", result.stdout)

    def test_thread_defaults_and_existing_override(self):
        with patch.dict(os.environ, {"OMP_NUM_THREADS": "2"}, clear=True):
            raspi_profile.configure_cpu()
            self.assertEqual(os.environ["OMP_NUM_THREADS"], "2")
            self.assertEqual(os.environ["OPENBLAS_NUM_THREADS"], "1")
            self.assertEqual(os.environ["MKL_NUM_THREADS"], "1")
            self.assertEqual(os.environ["NUMEXPR_NUM_THREADS"], "1")

    def test_graphics_configuration(self):
        from panda3d.core import ConfigVariableInt, ConfigVariableString, ConfigVariableDouble, ClockObject
        raspi_profile.configure_graphics("Genesis Test")
        self.assertEqual(ConfigVariableString("win-size").getValue(), "1280 720")
        self.assertEqual(ConfigVariableInt("multisamples").getValue(), 0)
        clock = ClockObject.getGlobalClock()
        old_mode = clock.getMode()
        old_rate = ConfigVariableDouble("clock-frame-rate").getValue()
        try:
            raspi_profile.limit_graphics()
            self.assertEqual(clock.getMode(), ClockObject.MLimited)
            self.assertEqual(ConfigVariableDouble("clock-frame-rate").getValue(), 30.)
        finally:
            ConfigVariableDouble("clock-frame-rate").setValue(old_rate)
            if old_rate > 0:
                clock.setFrameRate(old_rate)
            clock.setMode(old_mode)

    def test_install_preserves_config_and_results(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "genesis"
            (dest / "config").mkdir(parents=True)
            (dest / "config/earth.json").write_text("custom profile")
            (dest / "output").mkdir()
            (dest / "output/keep").write_text("saved result")
            (dest / ".venv/bin").mkdir(parents=True)
            python = dest / ".venv/bin/python"
            python.write_text("#!/bin/bash\nexit 0\n")
            python.chmod(0o755)
            subprocess.run(["bash", str(ROOT / "install.sh"), str(dest)], cwd=ROOT, check=True, capture_output=True, text=True)
            self.assertEqual((dest / "config/earth.json").read_text(), "custom profile")
            self.assertEqual((dest / "output/keep").read_text(), "saved result")
            self.assertEqual(python.read_text(), "#!/bin/bash\nexit 0\n")
            self.assertTrue((dest / "genesis/assets/humans/world_eva.npz").is_file())
            self.assertTrue((dest / "config/continent.json").is_file())
            self.assertTrue(os.access(dest / "start.sh", os.X_OK))

    def test_environment(self):
        self.assertEqual(raspi_profile.check_environment(), 0)


if __name__ == "__main__":
    unittest.main()
