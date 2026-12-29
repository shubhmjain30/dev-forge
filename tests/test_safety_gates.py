"""Both global safety gates must give the same answer for the same shell command."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GATES = Path(__file__).resolve().parents[1] / "global-hooks"
CLAUDE = GATES / "claude-write-permission-gate.py"
AGY = GATES / "write-permission-gate.sh"  # Python, despite the name


class SafetyGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        cls.main, cls.feat, cls.home = cls.root / "on main", cls.root / "feat", cls.root / "home"
        cls.home.mkdir()
        for repo, branch in ((cls.main, "main"), (cls.feat, "feat/x")):
            subprocess.run(["git", "init", "-q", "-b", branch, str(repo)], check=True)

    def call(self, gate, payload):
        res = subprocess.run([sys.executable, str(gate)], input=json.dumps(payload), capture_output=True,
                             text=True, check=True, env={**os.environ, "HOME": str(self.home)})
        return json.loads(res.stdout)

    def decide(self, cmd, cwd):
        claude = self.call(CLAUDE, {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd)})
        claude = claude.get("hookSpecificOutput", {}).get("permissionDecision", "allow")
        agy = self.call(AGY, {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}, "cwd": str(cwd)})
        self.assertEqual(claude, agy["decision"].replace("force_ask", "ask"), f"gates disagree: {cmd}")
        return claude

    def check(self, expected, cwd, *cmds):
        for cmd in cmds:
            with self.subTest(cmd=cmd, cwd=cwd.name):
                self.assertEqual(self.decide(cmd, cwd), expected)

    def test_denied_from_a_feature_branch(self):
        m, f = self.main, self.feat
        self.check(
            "deny", f,
            "git push origin main", f"git -C {f} push origin main", "git push origin HEAD:refs/heads/main",
            "git -c a.b=c --no-pager push origin +main", "sudo git push origin \\\n  main", "/usr/bin/git push origin main",
            f"git -C '{m}' commit -m x", f'git -C "{m.parent}" -C "{m.name}" commit -m x',
            f"git --git-dir='{m}/.git' commit -m x", f"cd '{m}' && git commit -m x", f"cd '{m}' && git push",
            f"(cd '{m}' && git commit -m x)", f"git -C '{m}' push", f"git -C '{m}' push -u origin HEAD",
            f"git -C {f} reset --hard", f"git -C {f} push --force", f"git -C {f} clean -fd",
            f"git -C {f} branch -D x", "rm -rf build", "(git reset --hard)",
            f"git -C {f} add .env", f'git -C {f} add ".env"', "git add 'CLAUDE.md'",
        )

    def test_denied_on_main(self):
        self.check(
            "deny", self.main,
            "git commit -m x", "git push", "git push origin", "git push -u origin", "git push origin HEAD",
            "git push -o ci.skip origin", 'git push origin "$(git branch --show-current)"',
            f"(cd {self.feat}); git commit -m x", "cd /no/such/dir; git commit -m x",
        )

    def test_prompts(self):
        self.check(
            "ask", self.feat,
            "git commit -m x", f"git -C {self.feat} commit -m x", "git push", "git push -u origin feat/x",
            f"git -C {self.feat} merge other", "rm -r build",
            'git commit -m "never git reset --hard; keep .env and CLAUDE.md out of main"',
        )
        self.check("ask", self.main, f"cd {self.feat} && git commit -m x", "git push origin v1:feat/y",
                   "git push origin --tags")

    def test_allowed(self):
        self.check(
            "allow", self.feat,
            "echo 'git -C /x reset --hard'", "grep 'git push origin main' README.md", "git -C . status",
            "git", "git --version", "git -C", "''", "", "git merge-base main HEAD",
            "git add src && echo .env", "git log main..HEAD",
        )

    def test_claude_gate_protects_antigravity_config(self):
        def write(path):
            out = self.call(CLAUDE, {"tool_name": "Write", "tool_input": {"file_path": str(self.home / path)}})
            return out["hookSpecificOutput"]["permissionDecision"]
        for path in (".gemini/config/hooks.json", ".gemini/config/hooks/write-permission-gate.sh",
                     ".gemini/antigravity-cli/settings.json", ".gemini/antigravity-cli/brain/../settings.json"):
            self.assertEqual(write(path), "ask", path)
        for path in (".gemini/antigravity-cli/brain/id/spec.md", ".dev-forge/runs/x/spec.md"):
            self.assertEqual(write(path), "allow", path)

    def test_shared_parsing_block_is_identical(self):
        def block(gate):
            text = gate.read_text()
            return text[text.index("# --- Shared command parsing"):text.index("# --- End of shared")]
        self.assertEqual(block(CLAUDE), block(AGY))


if __name__ == "__main__":
    unittest.main()
