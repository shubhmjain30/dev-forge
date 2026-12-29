"""Run: python3 -m unittest discover tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugin/dev-forge/scripts/worktree.py"


class WorktreeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.repo, self.wt, self.bin = root / "repo", root / "wt", root / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        self.env = {
            **os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        self.env.pop("HC_TERMINAL_ID", None)
        self.env.pop("HC_TERMINAL_SOCKET", None)
        self.fake_hc([])
        self.git(self.repo, "init", "-q", "-b", "feat/x")
        (self.repo / "a.txt").write_text("base\n")
        (self.repo / "old.txt").write_text("old\n")
        (self.repo / ".gitignore").write_text("*.log\n")
        self.commit(self.repo, "base")
        self.git(self.repo, "worktree", "add", "-q", "--detach", str(self.wt))

    def fake_hc(self, terminals):
        self.fake_hc_script(f"cat <<'X'\n{json.dumps({'terminals': terminals})}\nX")

    def fake_hc_script(self, body):
        hc = self.bin / "hc"
        hc.write_text(f"#!/bin/sh\n{body}\n")
        hc.chmod(0o755)

    def git(self, cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), *args], check=True, env=self.env,
                              capture_output=True, text=True).stdout

    def commit(self, cwd, msg):
        self.git(cwd, "add", "-A")
        self.git(cwd, "commit", "-q", "-m", msg)

    def run_script(self, action="remove", worktree=None):
        res = subprocess.run(
            [sys.executable, str(SCRIPT), action, "--repo", str(self.repo), "--worktree", str(worktree or self.wt)],
            env=self.env, capture_output=True, text=True)
        return res.returncode, json.loads(res.stdout)

    def assert_refused(self, *paths):
        code, out = self.run_script()
        self.assertEqual((code, out.get("unlanded")), (1, list(paths)), out)
        self.assertTrue(self.wt.is_dir())

    def assert_removed(self):
        code, out = self.run_script()
        self.assertEqual((code, out["removed"]), (0, True), out)
        self.assertFalse(self.wt.exists())

    def test_untouched_worktree_is_removed(self):
        self.assert_removed()

    def test_refuses_unstaged_edit(self):
        (self.wt / "a.txt").write_text("new\n")
        self.assert_refused("a.txt")

    def test_refuses_untracked_file_with_odd_name(self):
        (self.wt / "né w\n:file.txt").write_text("new\n")
        self.assert_refused("né w\n:file.txt")

    def test_refuses_detached_commit(self):
        (self.wt / "a.txt").write_text("new\n")
        self.commit(self.wt, "work")
        self.assert_refused("a.txt")

    def test_refuses_staged_version_that_differs_from_disk(self):
        (self.wt / "a.txt").write_text("staged\n")
        self.git(self.wt, "add", "a.txt")
        (self.wt / "a.txt").write_text("base\n")
        self.assert_refused("a.txt")

    def test_refuses_deletion_and_mode_change_that_did_not_land(self):
        (self.wt / "old.txt").unlink()
        (self.wt / "a.txt").chmod(0o755)
        self.assert_refused("a.txt", "old.txt")

    def test_refuses_nested_repo(self):
        nested = self.wt / "nested"
        nested.mkdir()
        self.git(nested, "init", "-q")
        (nested / "f").write_text("x")
        self.commit(nested, "x")
        self.assert_refused("nested")

    def test_removes_when_changes_are_uncommitted_in_the_repo(self):
        for d in (self.wt, self.repo):
            (d / "a.txt").write_text("new\n")
            (d / "sub").mkdir()
            (d / "sub/b.txt").write_text("b\n")
            (d / "old.txt").unlink()
        self.assert_removed()
        self.assertEqual(self.git(self.repo, "diff", "--cached", "--name-only"), "")

    def test_removes_when_landed_version_was_edited_again_later(self):
        for d in (self.wt, self.repo):
            (d / "a.txt").write_text("new\n")
        self.commit(self.repo, "land worker")
        (self.repo / "a.txt").write_text("review fix\n")
        self.commit(self.repo, "review fix")
        self.assert_removed()

    def test_removes_after_real_merge(self):
        (self.wt / "a.txt").write_text("new\n")
        self.commit(self.wt, "work")
        sha = self.git(self.wt, "rev-parse", "HEAD").strip()
        (self.repo / "c.txt").write_text("c\n")
        self.commit(self.repo, "other")
        self.git(self.repo, "merge", "-q", "--no-edit", sha)
        self.assert_removed()

    def test_refuses_while_a_worker_terminal_is_open(self):
        self.fake_hc([{"name": "impl-x", "state": "live", "cwd": str(self.wt)},
                      {"name": "other", "state": "live", "cwd": str(self.wt) + "-2"}])
        code, out = self.run_script()
        self.assertEqual((code, out["terminals"]), (1, ["impl-x"]))
        self.assertTrue(self.wt.is_dir())

    def test_waits_for_a_closing_worker_to_end(self):
        live = json.dumps({"terminals": [{"name": "impl-x", "state": "live", "cwd": str(self.wt)}]})
        seen = self.bin / "seen"
        self.fake_hc_script(f"if [ -e '{seen}' ]; then echo '{{\"terminals\": []}}'; else touch '{seen}'; echo '{live}'; fi")
        self.assert_removed()

    def test_hc_failure_blocks_removal_only_inside_herdr(self):
        self.fake_hc_script("exit 1")
        for var in ("HC_TERMINAL_ID", "HC_TERMINAL_SOCKET"):
            self.env[var] = "x"
            code, out = self.run_script()
            self.assertEqual((code, out["removed"]), (2, False), out)
            self.assertTrue(self.wt.is_dir())
            del self.env[var]
        self.assert_removed()

    def test_unreadable_hc_output_blocks_removal(self):
        for body in ("[]", '{"terminals": null}', '{"terminals": [1]}', "{}", "oops"):
            self.fake_hc_script(f"echo '{body}'")
            code, out = self.run_script()
            self.assertEqual((code, out["removed"]), (2, False), body)
            self.assertTrue(self.wt.is_dir())

    def test_refuses_locked_main_or_unknown_worktree(self):
        self.git(self.repo, "worktree", "lock", str(self.wt))
        for path in (self.wt, self.repo, self.bin):
            code, out = self.run_script(worktree=path)
            self.assertEqual((code, out["removed"]), (2, False), out)
            self.assertTrue(path.is_dir())

    def test_check_removes_nothing_and_lists_ignored_files(self):
        (self.wt / "run.log").write_text("x")
        code, out = self.run_script("check")
        self.assertEqual((code, out["safe"], out["ignored"]), (0, True, ["run.log"]))
        self.assertTrue(self.wt.is_dir())


if __name__ == "__main__":
    unittest.main()
