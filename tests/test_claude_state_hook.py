import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "plugin/dev-forge/hooks/claude-inject-pipeline-state.py"
STATE = """# Dev-Forge Pipeline State
- **Task:** {task}
- **Repo:** /src/app
- **Stage:** {stage}

| Worker | Role | Worktree | Status | Relaunches |
| :--- | :--- | :--- | :--- | :--- |
| blind-qa-x | blind-qa | /src/.worktrees/app/df-x-qa | running | 0 |
"""


class StateHookTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def add_run(self, slug, stage, mtime):
        f = self.home / ".dev-forge/runs" / slug / "pipeline_state.md"
        f.parent.mkdir(parents=True)
        f.write_text(STATE.format(task=slug, stage=stage))
        os.utime(f, (mtime, mtime))

    def run_hook(self, cwd):
        env = {**os.environ, "HOME": str(self.home)}
        env.pop("DEV_FORGE_STATE_DIR", None)
        res = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"cwd": cwd}), env=env,
                             capture_output=True, text=True, check=True)
        return res.stdout

    def test_finished_run_does_not_hide_the_active_one(self):
        self.add_run("active", "2_BUILD", 100)
        self.add_run("finished", "DONE", 200)
        self.assertIn("**Task:** active", self.run_hook("/src/app"))

    def test_only_finished_runs_inject_nothing(self):
        self.add_run("finished", "DONE", 200)
        self.assertEqual(self.run_hook("/src/app").strip(), "{}")

    def test_worker_worktree_gets_no_state(self):
        self.add_run("active", "2_BUILD", 100)
        self.assertEqual(self.run_hook("/src/.worktrees/app/df-x-qa").strip(), "{}")


if __name__ == "__main__":
    unittest.main()
