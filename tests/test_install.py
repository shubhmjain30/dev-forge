"""Checks on what install.sh generates, using its dry run (which writes nothing)."""
import json
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallTest(unittest.TestCase):
    def test_claude_worker_commands(self):
        with tempfile.TemporaryDirectory(prefix="home with space ") as home:
            out = subprocess.run(
                ["bash", str(ROOT / "install.sh"), "--non-interactive", "--dry-run", "--harness", "both",
                 "--worker-cli", "claude"],
                env={"HOME": home, "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, check=True).stdout
        cmds = {line.split(" cmd:")[0].strip(): shlex.split(line.split(" cmd:")[1])
                for line in out.splitlines() if " cmd:" in line}
        self.assertEqual(len(cmds), 5, out)
        for role, words in cmds.items():
            # --add-dir makes interactive workers stop at a trust prompt.
            self.assertNotIn("--add-dir", words, role)
            self.assertIn("Read(~/.dev-forge/runs/**)", words, role)
            self.assertEqual("Edit(~/.dev-forge/runs/**)" in words, role == "Documenter", role)

    def test_manifest_versions_match(self):
        versions = {json.loads((ROOT / "plugin/dev-forge" / f).read_text())["version"]
                    for f in ("plugin.json", ".claude-plugin/plugin.json")}
        self.assertEqual(len(versions), 1, versions)


if __name__ == "__main__":
    unittest.main()
