"""Inspect handoff data from a checkout root. Hooks use only --status."""

import argparse
from contextlib import ExitStack, contextmanager
from itertools import islice
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import time


@contextmanager
def open_note(root):
    # Pin each directory before opening its child. A rename after the probe
    # cannot redirect a later read, which opens and validates its own file.
    directory = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        root_fd = os.open(root, directory)
        stack.callback(os.close, root_fd)
        notes_fd = os.open(".claude", directory, dir_fd=root_fd)
        stack.callback(os.close, notes_fd)
        fd = os.open("handoff.md", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW,
                     dir_fd=notes_fd)
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("handoff must be a regular file")
        with os.fdopen(fd, "rb", closefd=False) as note:
            yield note, max(0, int((time.time() - info.st_mtime) // 3600))


def sibling_notes():
    root = os.environ.get("REPO_HANDOFF_SIBLING_ROOT")
    if not root:
        return
    here = Path.cwd()
    dirs = (p for p in sorted(Path(root).iterdir())
            if not p.name.startswith(".") and not p.is_symlink() and p.is_dir())
    for path in islice(dirs, 64):
        try:
            if not path.samefile(here):
                with open_note(path) as (_, hours):
                    yield {"path": str(path / ".claude/handoff.md"), "age_hours": hours}
        except (OSError, ValueError):
            continue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    try:
        with open_note(".") as (note, hours):
            if args.status:
                print("stale" if hours >= 168 else "local")
            else:
                if hours >= 168:
                    print("This handoff is at least seven days old.", file=sys.stderr)
                shutil.copyfileobj(note, sys.stdout.buffer)
            return 0
    except FileNotFoundError:
        siblings = sibling_notes()
        if args.status:
            if next(siblings, None):
                print("sibling")
        else:
            for item in siblings:
                print(json.dumps(item))
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
