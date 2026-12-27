"""Regression tests for the local Repo Skills handoff and pruning changes."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

TOOLS = Path(__file__).resolve().parents[1]
HOOKS = TOOLS.parent / ".claude/skills/repo/hooks"
READER = [sys.executable, "-I", TOOLS / "read-handoff.py"]
PRUNE = ["bash", TOOLS / "prune-reviewed-branch.sh"]


class ScratchRepo(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "checkout"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.env.pop("LOOM_ROLE", None)
        self.env.pop("REPO_HANDOFF_SIBLING_ROOT", None)
        self.run_command(["git", "init", "-q", "-b", "main"])

    def run_command(self, args, *, check=True, **kwargs):
        return subprocess.run(args, cwd=self.repo, env=self.env, capture_output=True,
                              text=True, timeout=15, check=check, **kwargs)


class HandoffTests(ScratchRepo):
    def setUp(self):
        super().setUp()
        self.claude = self.repo / ".claude"
        self.claude.mkdir()
        self.note = self.claude / "handoff.md"

    def hook(self, bridge=False, source="startup"):
        subdir = self.repo / "subdirectory"
        subdir.mkdir(exist_ok=True)
        payload = {"cwd": str(subdir), "source": source, "hookEventName": "SessionStart"}
        script = "guard-agy-bridge.sh" if bridge else "session-start-handoff.sh"
        result = self.run_command([HOOKS / script], input=json.dumps(payload))
        return json.loads(result.stdout or "{}")

    def test_hook_announces_note_and_reader_returns_exact_contents(self):
        self.note.write_text("local handoff fixture\n")
        original = [self.hook(), self.hook(bridge=True)]
        self.assertIn("read-handoff.py", original[0]["hookSpecificOutput"]["additionalContext"])
        self.assertIn("read-handoff.py", original[1]["injectSteps"][0]["systemMessage"]["systemMessage"])
        self.assertNotIn("local handoff fixture", json.dumps(original))
        self.note.write_text("# Large note\n" + "different body\n" * 2048)
        self.assertEqual(original, [self.hook(source="resume"), self.hook(bridge=True)])
        self.assertEqual(self.run_command(READER).stdout, self.note.read_text())
        self.assertEqual(self.hook(source="clear"), {})
        self.env["LOOM_ROLE"] = "judge"
        self.assertEqual([self.hook(), self.hook(bridge=True)], [{}, {}])

    def test_reader_rechecks_after_notification_and_rejects_external_links(self):
        self.note.write_text("local\n")
        self.assertIn("injectSteps", self.hook(bridge=True))
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "handoff.md").write_text("external fixture\n")
        self.note.unlink()
        self.note.symlink_to(outside / "handoff.md")
        for component in ("note", "directory"):
            with self.subTest(component=component):
                if component == "directory":
                    self.note.unlink()
                    self.claude.rmdir()
                    self.claude.symlink_to(outside, target_is_directory=True)
                self.assertEqual(self.hook(bridge=True), {})
                self.assertEqual(self.hook(), {})
                read = self.run_command(READER, check=False)
                self.assertNotEqual(read.returncode, 0)
                self.assertEqual(read.stdout, "")

    def test_fifo_and_absent_note_are_silent(self):
        self.assertEqual(self.hook(bridge=True), {})
        os.mkfifo(self.note)
        self.assertEqual(self.hook(bridge=True), {})
        self.assertNotEqual(self.run_command(READER, check=False).returncode, 0)

    def test_sibling_metadata_only_on_demand(self):
        self.env["REPO_HANDOFF_SIBLING_ROOT"] = str(self.root)
        sibling = self.root / "another checkout" / ".claude/handoff.md"
        sibling.parent.mkdir(parents=True)
        sibling.write_text("sibling note body\n")
        notice = json.dumps(self.hook(bridge=True)["injectSteps"])
        self.assertNotIn("another checkout", notice)
        self.assertNotIn("sibling note body", notice)
        self.assertEqual(json.loads(self.run_command(READER).stdout),
                         {"path": str(sibling), "age_hours": 0})


class PruneTests(ScratchRepo):
    def setUp(self):
        super().setUp()
        self.git("commit", "-q", "--allow-empty", "-m", "reviewed")
        self.reviewed = self.git("rev-parse", "HEAD")
        self.git("branch", "candidate")

    def git(self, *args):
        return self.run_command(["git", *args]).stdout.strip()

    def supports_transaction_hook(self):
        probe = self.run_command(["git", "-c", "hook.probe.event=reference-transaction",
                                  "-c", "hook.probe.command=true", "hook", "list",
                                  "--show-scope", "reference-transaction"], check=False)
        return probe.returncode == 0 and "command\tprobe" in probe.stdout.splitlines()

    def prune(self, flag):
        return self.run_command(PRUNE + ["candidate", self.reviewed, flag], check=False)

    def test_moved_tip_survives(self):
        self.git("commit", "-q", "--allow-empty", "-m", "new tip")
        newer = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/heads/candidate", newer, self.reviewed)
        self.assertNotEqual(self.prune("-D").returncode, 0)
        self.assertEqual(self.git("rev-parse", "candidate"), newer)

    def test_merge_and_worktree_checks(self):
        self.git("worktree", "add", "-q", str(self.root / "linked"), "candidate")
        self.assertNotEqual(self.prune("-D").returncode, 0)
        self.assertEqual(self.git("rev-parse", "candidate"), self.reviewed)
        self.git("worktree", "remove", str(self.root / "linked"))
        self.git("switch", "-q", "candidate")
        self.git("commit", "-q", "--allow-empty", "-m", "unmerged")
        self.reviewed = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.assertNotEqual(self.prune("-d").returncode, 0)
        self.assertEqual(self.git("rev-parse", "candidate"), self.reviewed)

    def test_delete_supported_or_keep(self):
        if not self.supports_transaction_hook():
            self.assertIn("KEEP", self.prune("-d").stderr)
            self.assertEqual(self.git("rev-parse", "candidate"), self.reviewed)
            return
        for flag in ("-d", "-D"):
            with self.subTest(flag=flag):
                self.git("branch", "-f", "candidate", self.reviewed)
                self.git("pack-refs", "--all")
                self.git("config", "branch.candidate.description", "fixture")
                result = self.prune(flag)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.git("branch", "--list", "candidate"), "")
                result = self.run_command(["git", "config", "--get", "branch.candidate.description"],
                                          check=False)
                self.assertEqual(result.returncode, 1)

    def test_existing_hook_can_still_veto_deletion(self):
        if not self.supports_transaction_hook():
            self.skipTest("Git lacks command-scoped reference-transaction hooks")
        self.git("config", "hook.ref-policy.event", "reference-transaction")
        self.git("config", "hook.ref-policy.command", 'test "$1" != prepared')
        self.assertNotEqual(self.prune("-D").returncode, 0)
        self.assertEqual(self.git("rev-parse", "candidate"), self.reviewed)

    def test_update_during_deletion_survives(self):
        if not self.supports_transaction_hook():
            self.skipTest("Git lacks command-scoped reference-transaction hooks")
        self.git("commit", "-q", "--allow-empty", "-m", "new tip")
        newer = self.git("rev-parse", "HEAD")
        # Pause the porcelain after its branch checks and before Git locks
        # the ref. A separate Git process can still advance the candidate.
        self.git("config", "hook.pause.event", "reference-transaction")
        self.git("config", "hook.pause.command",
                 """if test "$1" = preparing && test -n "$REPO_PRUNE_REF"; then
                        touch ready
                        while test ! -f resume; do sleep .05; done
                    fi
                    :""")
        with subprocess.Popen(PRUNE + ["candidate", self.reviewed, "-D"], cwd=self.repo,
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True) as deleting:
            try:
                deadline = time.monotonic() + 5
                while not (self.repo / "ready").exists():
                    self.assertIsNone(deleting.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                self.git("update-ref", "refs/heads/candidate", newer, self.reviewed)
            finally:
                (self.repo / "resume").touch()
            _, err = deleting.communicate(timeout=10)
        self.assertNotEqual(deleting.returncode, 0, err)
        self.assertIn("locked ref differs", err)
        self.assertEqual(self.git("rev-parse", "candidate"), newer)


if __name__ == "__main__":
    unittest.main()
