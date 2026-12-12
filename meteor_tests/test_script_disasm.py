import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DISASSEMBLER = ROOT / "meteor_tools" / "script_disasm.py"


class ScriptDisassemblerTests(unittest.TestCase):
    def test_default_entries_are_real_scripts(self):
        result = subprocess.run(
            [sys.executable, str(DISASSEMBLER)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("without unknown opcodes", result.stdout)
        self.assertNotIn("ERRORS:", result.stdout)


if __name__ == "__main__":
    unittest.main()
