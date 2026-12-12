import os
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MGBA = Path(os.environ.get("MGBA_HEADLESS", "/tmp/mgba-build/mgba-headless"))
STORY_SCRIPT = ROOT / "meteor_tests" / "mgba_regression.lua"
BAG_SCRIPT = ROOT / "meteor_tests" / "mgba_bag_regression.lua"
ROM = ROOT / "PokemonEmerald_MeteorAfterstory_CN500.gba"


def _mgba_env():
    """Make sure the headless binary can find its sibling libmgba.so."""
    env = os.environ.copy()
    lib_dir = str(MGBA.resolve().parent)
    existing = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = lib_dir + (os.pathsep + existing if existing else "")
    return env


@unittest.skipUnless(MGBA.is_file(), "Lua-enabled mGBA headless binary is unavailable")
class MgbaLiveTests(unittest.TestCase):
    def _run(self, script, pass_marker, timeout=240):
        result = subprocess.run(
            [str(MGBA), "-l", "6", "--script", str(script), str(ROM)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=_mgba_env(),
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn(pass_marker, output, output)

    def test_new_game_recorder_ui_and_real_story_functions(self):
        self._run(STORY_SCRIPT, "METEOR_MGBA_REGRESSION_PASS")

    def test_infinite_bag_and_keyitem_toss(self):
        # Boots a real new game and calls the real Thumb functions:
        #  * CheckBagHasSpace returns TRUE for arbitrary inputs (patch 1),
        #  * a normal add still lands (no regression),
        #  * every pocket reports "has space" even when stuffed,
        #  * the key-items context table contains ACTION_TOSS (patch 2).
        self._run(BAG_SCRIPT, "BAG_MGBA_REGRESSION_PASS")


if __name__ == "__main__":
    unittest.main()
