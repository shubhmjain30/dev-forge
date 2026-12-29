import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "plugin/dev-forge/hooks"
STATE = """# Dev-Forge Pipeline State
- **Task:** {task}
- **Repo:** {repo}
- **Stage:** {stage}
- **Status:** {status}
- **Feature Branch:** feat/x
- **Base SHA:** abc123
- **Spec:** /state/spec.md
- **Plan:** /state/plan.md
- **Round:** 1
- **Settled Findings:** 0
- **Herdr Space:** s1
- **Herdr Tabs:** build=t9

| Worker | Role | Worktree | Status | Relaunches |
| :--- | :--- | :--- | :--- | :--- |
| blind-qa-x | blind-qa | /src/.worktrees/app/df-x-qa | running | 0 |

Note: AWAITING_USER_SIGNOFF comes later.
"""


class StateHooksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.log = self.home / "notified"
        fake = self.home / "bin/osascript"
        fake.parent.mkdir()
        fake.write_text(f"#!/bin/sh\necho x >> '{self.log}'\n")
        fake.chmod(0o755)

    def add_run(self, slug, stage="2_BUILD", status="IN_PROGRESS", repo="/src/app", mtime=100):
        f = self.home / ".dev-forge/runs" / slug / "pipeline_state.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(STATE.format(task=slug, stage=stage, status=status, repo=repo))
        os.utime(f, (mtime, mtime))
        return str(f.parent)

    def run_hook(self, name, payload, **extra):
        env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.home}/bin{os.pathsep}{os.environ['PATH']}"}
        env.pop("DEV_FORGE_STATE_DIR", None)
        env.update(extra)
        return subprocess.run([sys.executable, str(HOOKS / name)], input=json.dumps(payload), env=env,
                              capture_output=True, text=True, check=True).stdout.strip()

    def inject(self, cwd, **env):
        return self.run_hook("claude-inject-pipeline-state.py", {"cwd": cwd}, **env)

    def notified(self, name, payload, **env):
        self.log.unlink(missing_ok=True)
        self.run_hook(name, payload, **env)
        return self.log.exists()

    def assert_full_summary(self, out):
        for part in ("**Task:** active", "**Spec:** /state/spec.md", "**Plan:** /state/plan.md", "build=t9"):
            self.assertIn(part, out)

    def test_claude_inject_picks_the_unfinished_run(self):
        self.add_run("active")
        self.add_run("finished", stage="DONE", mtime=200)
        self.assert_full_summary(self.inject("/src/app"))

    def test_claude_inject_matches_only_the_repo(self):
        self.add_run("active", repo="`/src/app`")
        self.assertIn("active", self.inject("/src/app/sub"))
        for cwd in ("/src", "/src/ap", "/src/app-v2", "/src/.worktrees/app/df-x-qa", "/src/app/.claude/worktrees/w/a"):
            self.assertEqual(self.inject(cwd), "{}", cwd)

    def test_claude_inject_state_dir_variable(self):
        done = self.add_run("finished", stage="DONE")
        active = self.add_run("active")
        self.assertEqual(self.inject("/src/app", DEV_FORGE_STATE_DIR=done), "{}")
        self.assertIn("active", self.inject("/elsewhere", DEV_FORGE_STATE_DIR=active))

    def test_claude_stop_notifies_only_for_a_pending_signoff(self):
        hook = "claude-stop-notify.py"
        self.add_run("r")  # the note in the body mentions sign-off, but Status does not
        self.assertFalse(self.notified(hook, {"cwd": "/src/app"}))
        state_dir = self.add_run("r", status="AWAITING_USER_SIGNOFF")
        self.assertTrue(self.notified(hook, {"cwd": "/src/app"}))
        self.assertFalse(self.notified(hook, {"cwd": "/src/app-v2"}))
        self.assertFalse(self.notified(hook, {"cwd": "/src/.worktrees/app/df-x-qa"}))
        self.assertTrue(self.notified(hook, {"cwd": "/elsewhere"}, DEV_FORGE_STATE_DIR=state_dir))
        self.add_run("r", stage="DONE", status="AWAITING_USER_SIGNOFF")
        self.assertFalse(self.notified(hook, {"cwd": "/src/app"}))

    def test_antigravity_inject(self):
        payload = {"invocationNum": 1, "artifactDirectoryPath": self.add_run("active")}
        self.assert_full_summary(self.run_hook("inject-pipeline-state.py", payload))
        self.assertEqual(self.run_hook("inject-pipeline-state.py", {**payload, "invocationNum": 2}), "{}")
        self.add_run("active", stage="DONE")
        self.assertEqual(self.run_hook("inject-pipeline-state.py", payload), "{}")

    def test_antigravity_stop_notifies_only_for_a_pending_signoff(self):
        payload = {"terminationReason": "NO_TOOL_CALL", "artifactDirectoryPath": self.add_run("r")}
        self.assertFalse(self.notified("stage-exit-guard.py", payload))
        self.add_run("r", status="AWAITING_USER_SIGNOFF")
        self.assertTrue(self.notified("stage-exit-guard.py", payload))
        self.add_run("r", stage="DONE", status="AWAITING_USER_SIGNOFF")
        self.assertFalse(self.notified("stage-exit-guard.py", payload))

    def test_bad_input_is_harmless(self):
        for hook in ("claude-inject-pipeline-state.py", "claude-stop-notify.py", "inject-pipeline-state.py"):
            self.assertEqual(self.run_hook(hook, []), "{}")


if __name__ == "__main__":
    unittest.main()
