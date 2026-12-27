"""Regression tests for the local Repo Skills handoff and pruning rules."""

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1]
HOOKS = Path(".claude/skills/repo/hooks")
READER = [sys.executable, "-I", ".repo/read-handoff.py"]


class PruningTests(unittest.TestCase):
    def test_prune_keeps_local_branches_in_both_runtimes(self):
        root = TOOLS.parent
        for command in ("branches", "reset", "all", "handoff", "help"):
            for path in (f".claude/commands/repo/{command}.md",
                         f".agents/skills/repo-{command}/SKILL.md"):
                with self.subTest(path=path):
                    lines = (root / path).read_text().lower().splitlines()
                    usage = next(line for line in lines if "--prune" in line)
                    self.assertIn("keep local branches", usage)
                    for line in lines:
                        self.assertNotIn("branches deleted", line)
                        self.assertNotIn("prune-reviewed-branch.sh", line)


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


class WorktreePruningTests(ScratchRepo):
    def test_prune_keeps_pending_handoff_then_removes_clean_worktree(self):
        shutil.copy(TOOLS.parent / ".gitignore", self.repo)
        self.run_command(["git", "add", ".gitignore"])
        self.run_command(["git", "commit", "-qm", "Use the repository ignore rules"])

        for runtime, doc in (
            ("claude", ".claude/commands/repo/branches.md"),
            ("codex", ".agents/skills/repo-branches/SKILL.md"),
        ):
            with self.subTest(runtime=runtime):
                blocks = re.findall(r"^```bash\n(.*?)^```$", (TOOLS.parent / doc).read_text(),
                                    re.MULTILINE | re.DOTALL)
                prune, = (block for block in blocks if "git worktree remove " in block)
                worktree = self.root / f"{runtime} worktree"
                self.run_command(["git", "worktree", "add", "-qb", runtime, str(worktree)])
                self.env["wt"] = str(worktree)
                note = worktree / ".claude/handoff.md"
                note.parent.mkdir()
                contents = b"Pending measurements\n"
                note.write_bytes(contents)
                status = self.run_command(["git", "-C", str(worktree), "status", "--porcelain"])
                self.assertEqual(status.stdout, "")

                kept = self.run_command(["bash", "-c", prune])
                self.assertIn("pending handoff at .claude/handoff.md", kept.stdout)
                self.assertEqual(note.read_bytes(), contents)

                note.unlink()
                self.run_command(["bash", "-c", prune])
                self.assertFalse(worktree.exists())
                self.assertNotIn(str(worktree), self.run_command(["git", "worktree", "list"]).stdout)
                self.run_command(["git", "show-ref", "--verify", f"refs/heads/{runtime}"])


class HandoffTests(ScratchRepo):
    def setUp(self):
        super().setUp()
        self.claude = self.repo / ".claude"
        # The hooks announce only the checkout that holds them.
        shutil.copytree(TOOLS.parent / HOOKS, self.repo / HOOKS)
        (self.repo / ".repo").mkdir()
        shutil.copy(TOOLS / "read-handoff.py", self.repo / ".repo")
        self.note = self.claude / "handoff.md"

    def hook(self, bridge=False, source="startup", cwd=None):
        subdir = cwd or self.repo / "subdirectory"
        subdir.mkdir(exist_ok=True)
        payload = {"cwd": str(subdir), "source": source, "hookEventName": "SessionStart"}
        script = "guard-agy-bridge.sh" if bridge else "session-start-handoff.sh"
        result = self.run_command([self.repo / HOOKS / script], input=json.dumps(payload))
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
                    shutil.rmtree(self.claude)
                    self.claude.symlink_to(outside, target_is_directory=True)
                # A linked .claude takes the installed hooks with it.
                if component == "note":
                    self.assertEqual(self.hook(bridge=True), {})
                    self.assertEqual(self.hook(), {})
                read = self.run_command(READER, check=False)
                self.assertNotEqual(read.returncode, 0)
                self.assertEqual(read.stdout, "")

    def test_advertised_command_reads_the_note(self):
        self.note.write_text("local handoff fixture\n")
        for notice in (self.hook()["hookSpecificOutput"]["additionalContext"],
                       self.hook(bridge=True)["injectSteps"][0]["systemMessage"]["systemMessage"]):
            command = notice.split(", run ", 1)[1].split(" from the repository root", 1)[0]
            self.assertEqual(self.run_command(shlex.split(command)).stdout, self.note.read_text())

    def test_another_checkout_is_not_announced(self):
        other = self.root / "other"
        (other / ".claude").mkdir(parents=True)
        (other / ".claude/handoff.md").write_text("other\n")
        self.run_command(["git", "init", "-q", str(other)])
        self.assertEqual([self.hook(cwd=other), self.hook(bridge=True, cwd=other)], [{}, {}])

    def test_repository_ignores_the_handoff_note(self):
        shutil.copy(TOOLS.parent / ".gitignore", self.repo)
        self.run_command(["git", "check-ignore", "-q", ".claude/handoff.md"])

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


if __name__ == "__main__":
    unittest.main()
