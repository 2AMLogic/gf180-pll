"""Save and read a checkout's handoff. Startup hooks use only --status."""

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
from itertools import islice
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import sys
import time


def saved_path(root, checkout):
    # The common Git directory survives 'worktree remove', including removal
    # of the checkout's private .git/worktrees/<id> administrative directory.
    if not (root / ".git").exists():
        raise FileNotFoundError(f"Run the handoff helper from a checkout root: {root}")
    common = subprocess.check_output(
        ["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"],
        # A caller's Git context (e.g. from a hook) can name another checkout.
        env={k: v for k, v in os.environ.items()
             if k not in {"GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE"}},
        stderr=subprocess.PIPE,
    )
    key = hashlib.sha256(os.fsencode(checkout)).hexdigest()
    return Path(os.fsdecode(common.removesuffix(b"\n"))) / "repo-handoffs" / f"{key}.md"


@contextmanager
def note_directory(path, *, create=False):
    # Pin the checkout or common Git directory, then its direct child. Both
    # legacy reads and publication use the directory they actually opened.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        parent = os.open(path.parent.parent, flags)
        stack.callback(os.close, parent)
        if create:
            try:
                os.mkdir(path.parent.name, mode=0o700, dir_fd=parent)
            except FileExistsError:
                pass
        directory = os.open(path.parent.name, flags, dir_fd=parent)
        stack.callback(os.close, directory)
        yield directory


def save_note(path):
    # Publish only a complete note. A second writer cannot replace an unread
    # handoff, and the temporary file lives outside the removable worktree too.
    with note_directory(path, create=True) as directory:
        temp = ".saving-" + secrets.token_hex(16)
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as note:
                shutil.copyfileobj(sys.stdin.buffer, note)
                note.flush()
                os.fsync(note.fileno())
            try:
                os.link(temp, path.name, src_dir_fd=directory, dst_dir_fd=directory)
            except FileExistsError:
                raise ValueError(f"An unread handoff already exists at {path}") from None
            os.fsync(directory)
        finally:
            os.unlink(temp, dir_fd=directory)


def open_note(path):
    with note_directory(path) as directory:
        fd = os.open(path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("handoff must be a regular file")
    return os.fdopen(fd, "rb")


def open_pending(root):
    try:
        path = saved_path(root, root)
        return path, open_note(path)
    except FileNotFoundError:
        legacy = root / ".claude/handoff.md"
        return legacy, open_note(legacy)


def age_hours(note):
    return max(0, int((time.time() - os.fstat(note.fileno()).st_mtime) // 3600))


def sibling_notes():
    root = os.environ.get("REPO_HANDOFF_SIBLING_ROOT")
    if not root:
        return
    here = Path.cwd()
    dirs = (p for p in sorted(Path(root).resolve().iterdir())
            if not p.name.startswith(".") and not p.is_symlink() and p.is_dir())
    for path in islice(dirs, 64):
        try:
            if not path.samefile(here):
                location, note = open_pending(path)
                with note:
                    yield {"checkout": str(path), "path": str(location), "age_hours": age_hours(note)}
        except (OSError, ValueError, subprocess.CalledProcessError):
            continue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--status", action="store_true", help="report availability only")
    action.add_argument("--save", action="store_true", help="save stdin and print the recovery path")
    action.add_argument("--path", action="store_true", help="print the destination for new saves")
    action.add_argument("--recover", type=Path, metavar="CHECKOUT",
                        help="read a saved note by its former absolute checkout path")
    args = parser.parse_args()
    here = Path.cwd()
    if args.save or args.path:
        path = saved_path(here, here)
        if args.save:
            save_note(path)
        print(path)
        return

    if args.recover is not None:
        if not args.recover.is_absolute():
            parser.error("--recover needs the original absolute checkout path")
        path = saved_path(here, args.recover)
        note = open_note(path)
    else:
        try:
            path, note = open_pending(here)
        except FileNotFoundError:
            siblings = sibling_notes()
            if args.status:
                if next(siblings, None):
                    print("sibling")
            else:
                for item in siblings:
                    print(json.dumps(item))
            return

    with note:
        stale = age_hours(note) >= 168
        if args.status:
            print("stale" if stale else "local")
        else:
            print(f"Handoff file: {path}", file=sys.stderr)
            if stale:
                print("This handoff is at least seven days old.", file=sys.stderr)
            shutil.copyfileobj(note, sys.stdout.buffer)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
