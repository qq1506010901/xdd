import os
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MGBA = Path(os.environ.get("MGBA_HEADLESS", "/tmp/mgba-build/mgba-headless"))
SCRIPT = ROOT / "meteor_tests" / "mgba_regression.lua"
ROM = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"


@unittest.skipUnless(MGBA.is_file(), "Lua-enabled mGBA headless binary is unavailable")
class MgbaLiveTests(unittest.TestCase):
    def test_new_game_recorder_ui_debug_menu_and_real_story_functions(self):
        result = subprocess.run(
            [str(MGBA), "-l", "6", "--script", str(SCRIPT), str(ROM)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=240,
            check=False,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("METEOR_MGBA_REGRESSION_PASS", output)
        self.assertIn("METEOR_MGBA_DEBUG_PASS", output)


if __name__ == "__main__":
    unittest.main()
