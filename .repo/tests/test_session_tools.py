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
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOOM_"))}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.env.pop("REPO_HANDOFF_SIBLING_ROOT", None)
        self.run_command(["git", "init", "-q", "-b", "main"])

    def run_command(self, args, *, cwd=None, check=True, **kwargs):
        return subprocess.run(args, cwd=cwd or self.repo, env=self.env, capture_output=True,
                              text=True, timeout=15, check=check, **kwargs)


RUNTIME_DOCS = {
    "claude": ".claude/commands/repo/{}.md",
    "codex": ".agents/skills/repo-{}/SKILL.md",
}


def command_block(runtime, command, needle):
    doc = TOOLS.parent / RUNTIME_DOCS[runtime].format(command)
    blocks = re.findall(r"^```bash\n(.*?)^```$", doc.read_text(), re.MULTILINE | re.DOTALL)
    block, = (block for block in blocks if needle in block)
    return block


class WorktreePruningTests(ScratchRepo):
    def setUp(self):
        super().setUp()
        shutil.copy(TOOLS.parent / ".gitignore", self.repo)
        (self.repo / ".repo").mkdir()
        shutil.copy(TOOLS / "read-handoff.py", self.repo / ".repo")
        self.run_command(["git", "add", ".gitignore", ".repo/read-handoff.py"])
        self.run_command(["git", "commit", "-qm", "Install the handoff helper and ignore rules"])

    def add_worktree(self, path, branch):
        self.run_command(["git", "worktree", "add", "-qb", branch, str(path)])
        return path

    def test_prune_keeps_pending_handoff_then_removes_clean_worktree(self):
        # Older worktrees can still ignore the legacy file.
        with (self.repo / ".gitignore").open("a") as rules:
            rules.write(".claude/handoff.md\n")
        self.run_command(["git", "commit", "-qam", "Use the old handoff ignore rule"])
        for runtime in RUNTIME_DOCS:
            with self.subTest(runtime=runtime):
                prune = command_block(runtime, "branches", "git worktree remove ")
                worktree = self.add_worktree(self.root / f"{runtime} worktree", runtime)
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

    def test_upgrade_keeps_a_privately_ignored_legacy_note_unstaged_and_unpruned(self):
        (self.repo / ".git/info").mkdir(exist_ok=True)
        (self.repo / ".git/info/exclude").write_text(".claude/handoff.md\n")
        for runtime in RUNTIME_DOCS:
            with self.subTest(runtime=runtime):
                worktree = self.add_worktree(self.root / f"{runtime} private", f"private-{runtime}")
                note = worktree / ".claude/handoff.md"
                note.parent.mkdir()
                note.write_text("private legacy note\n")
                # This checkout's rules are the upgraded ones, copied in setUp.
                self.run_command(["git", "add", "-A"], cwd=worktree)
                staged = self.run_command(["git", "diff", "--cached", "--name-only"], cwd=worktree)
                self.assertEqual(staged.stdout, "")

                self.env["wt"] = str(worktree)
                prune = command_block(runtime, "branches", "git worktree remove ")
                kept = self.run_command(["bash", "-c", prune])
                self.assertIn("pending handoff at .claude/handoff.md", kept.stdout)
                self.assertEqual(note.read_text(), "private legacy note\n")

    def test_save_after_prune_check_survives_removal(self):
        expected_notes = {}
        for runtime in RUNTIME_DOCS:
            with self.subTest(runtime=runtime):
                # Two same-named checkouts in different directories share a Git store.
                parent = self.root / runtime
                parent.mkdir()
                worktree = self.add_worktree(parent / "linked checkout", runtime)
                self.env["wt"] = str(worktree)
                contents = f"{runtime} handoff with literal $HOME and quotes ' \""
                save = command_block(runtime, "handoff", "read-handoff.py --save")
                self.env["save"] = save.replace("<complete handoff note>", contents)
                # Start a real writer after the command has decided to remove
                # the tree and just before Git performs the removal.
                interleave = """git() {
                    if [[ $1 == worktree && $2 == remove ]]; then
                        (cd -- "$wt" && bash -ec "$save") || return 1
                    fi
                    command git "$@"
                }
"""
                prune = command_block(runtime, "branches", "git worktree remove ")
                result = self.run_command(["bash", "-c", interleave + prune])
                self.assertFalse(worktree.exists())
                saved = Path(result.stdout.rstrip("\n"))
                self.assertEqual(saved.read_bytes(), (contents + "\n").encode())
                self.assertEqual(self.run_command(READER + ["--status"]).stdout, "")
                expected_notes[worktree] = contents + "\n"
                self.run_command(["git", "show-ref", "--verify", f"refs/heads/{runtime}"])

        for removed, contents in expected_notes.items():
            recovered = self.run_command(READER + ["--recover", str(removed)])
            self.assertEqual(recovered.stdout, contents)

    @unittest.skipUnless(shutil.which("loom-daemon") or shutil.which("loom-tools"),
                         "Loom worktree remover is not installed")
    def test_loom_remove_preserves_legacy_and_saved_handoffs(self):
        scripts = self.repo / ".loom/scripts"
        scripts.mkdir(parents=True)
        shutil.copy(TOOLS.parent / ".loom/scripts/worktree.sh", scripts)
        shutil.copytree(TOOLS.parent / ".loom/scripts/lib", scripts / "lib")
        worktree = self.add_worktree(self.repo / ".loom/worktrees/issue-17", "feature/issue-17")
        (worktree / ".loom-managed").touch()
        legacy = worktree / ".claude/handoff.md"
        legacy.parent.mkdir()
        legacy.write_text("old handoff\n")
        remove = [scripts / "worktree.sh", "remove", "17", "--keep-branch", "--json"]

        refused = self.run_command(remove, check=False)
        self.assertEqual(refused.returncode, 1, refused.stderr)
        self.assertFalse(json.loads(refused.stdout)["removed"])
        self.assertEqual(self.run_command(READER, cwd=worktree).stdout, "old handoff\n")
        legacy.unlink()

        self.run_command(READER + ["--save"], input="new handoff\n", cwd=worktree)
        result = self.run_command(remove)
        self.assertTrue(json.loads(result.stdout)["removed"])
        self.assertFalse(worktree.exists())
        recovered = self.run_command(READER + ["--recover", str(worktree)])
        self.assertEqual(recovered.stdout, "new handoff\n")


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

    def test_legacy_handoff_is_visible_to_git_cleanup(self):
        shutil.copy(TOOLS.parent / ".gitignore", self.repo)
        self.note.write_text("legacy note\n")
        status = self.run_command(["git", "status", "--porcelain", "--", ".claude/handoff.md"])
        self.assertEqual(status.stdout, "?? .claude/handoff.md\n")

    def test_saved_note_is_private_announced_and_never_overwritten(self):
        contents = "pending work\n"
        saved = Path(self.run_command(READER + ["--save"], input=contents).stdout.rstrip("\n"))
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.run_command(READER + ["--path"]).stdout, f"{saved}\n")
        self.assertFalse(self.note.exists())
        self.assertIn("injectSteps", self.hook(bridge=True))
        for notice in (self.hook(), self.hook(bridge=True)):
            self.assertNotIn(contents.strip(), json.dumps(notice))
        self.assertEqual(self.run_command(READER).stdout, contents)
        second = self.run_command(READER + ["--save"], input="later work\n", check=False)
        self.assertNotEqual(second.returncode, 0)
        self.assertEqual(saved.read_text(), contents)
        self.assertEqual(list(saved.parent.iterdir()), [saved])

    def test_delayed_cleanup_cannot_delete_the_next_handoff(self):
        def read():
            result = self.run_command(READER)
            path = result.stderr.splitlines()[0].removeprefix("Handoff file: ")
            return result.stdout, Path(path)

        self.run_command(READER + ["--save"], input="note A\n")
        first, delayed = read(), read()
        self.assertEqual(first, delayed)
        first[1].unlink()
        self.run_command(READER + ["--save"], input="note B\n")
        delayed[1].unlink(missing_ok=True)
        self.assertEqual(read()[0], "note B\n")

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
                         {"checkout": str(sibling.parent.parent), "path": str(sibling), "age_hours": 0})
        # After an upgrade, a sibling's note lives outside its checkout.
        checkout = sibling.parent.parent
        self.run_command(["git", "init", "-q", "-b", "main", str(checkout)])
        helper = [sys.executable, "-I", TOOLS / "read-handoff.py"]
        saved = self.run_command(helper + ["--save"], cwd=checkout, input="new sibling note\n")
        self.assertEqual(json.loads(self.run_command(READER).stdout),
                         {"checkout": str(checkout), "path": saved.stdout.strip(), "age_hours": 0})
        self.env["GIT_DIR"] = str(checkout / ".git")
        cross_repo = self.run_command(READER + ["--recover", str(checkout)], check=False)
        self.assertNotEqual(cross_repo.returncode, 0)
        self.assertEqual(cross_repo.stdout, "")


if __name__ == "__main__":
    unittest.main()
