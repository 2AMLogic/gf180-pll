"""Summaries, spec checks, and append-only evidence records.

The output format here is the one ratified in ``sim/README.md``: a run
produces a Markdown summary record at

    sim/<experiment-slug>/records/<record-id>.md

alongside a frozen netlist at ``netlist-snapshots/<record-id>.spice`` and the
raw per-corner ngspice logs at ``corners/<record-id>/<corner-id>.log``.

``<record-id>`` is ``<YYYYMMDD>-<HHMMSS>-<short-git-sha>``.

CLAUDE.md and ``sim/README.md``: "sim/ results are append-only evidence."
This module never overwrites an existing record -- on a collision it mints a
new (still conforming) record-id rather than clobbering, and corrections are
expected to reference the prior record via ``Supersedes``. Deleting evidence
is a human decision, not a script's.

Field set and order follow ``sim/README.md``'s "Summary record format"
verbatim: Record ID, Claim, Netlist provenance, **Environment provenance**,
Corner matrix run, **Methodology / criteria / limitations**, Statistical
convention, Result, Links, Timestamp / author, Supersedes. The two bolded
fields are this repo's own additions ("[PLL delta]" in sim/README.md) beyond
the ported bandgap schema.
"""

from __future__ import annotations

import datetime as _dt
import getpass
import hashlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from . import HARNESS_VERSION
from .corners import (
    DEFAULT_SUPPLY_TOLERANCE,
    DEFAULT_TEMPERATURES_C,
    REQUIRED_MOS_CORNERS,
    PvtPoint,
)
from .execution import HostTally
from .pdk import Pdk
from .runner import PointResult
from .testbench import Testbench

#: Subdirectories of ``sim/<experiment-slug>/`` defined by ``sim/README.md``.
TESTBENCH_DIR = "testbench"          # the default; a record cites the
                                     # directory its own manifest came from
SNAPSHOT_DIR = "netlist-snapshots"
CORNERS_DIR = "corners"
RECORDS_DIR = "records"
#: Generated decks and per-point run directories (git-ignored scratch).
WORK_DIR = "work"
#: Ownership file written into ``work/<record-id>/`` for an evidence
#: reservation, and removed once that record's summary is published.
RESERVATION_FILE = "reservation.json"


def _git(*args: str, cwd: Path) -> str:
    try:
        out = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
        )
        return out.stdout.strip()
    except OSError:  # pragma: no cover - git always present in this repo
        return ""


def git_provenance(repo_root: Path) -> dict:
    commit = _git("rev-parse", "HEAD", cwd=repo_root)
    dirty = bool(_git("status", "--porcelain", cwd=repo_root))
    return {
        "commit": commit or "unknown",
        "short": (commit[:7] if commit else "unknown"),
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD", cwd=repo_root) or "unknown",
        "dirty": dirty,
    }


def format_record_id(short_sha: str, when: _dt.datetime) -> str:
    """``<YYYYMMDD>-<HHMMSS>-<short-git-sha>`` -- see ``sim/README.md``.

    The git sha is the *only* provenance carried in the id; a dirty tree is
    reported inside the record body instead, so the id keeps the exact shape
    the ratified convention specifies.
    """
    return f"{when.strftime('%Y%m%d-%H%M%S')}-{short_sha}"


def record_id_occupied(experiment_dir: Path, record_id: str) -> str | None:
    """Why ``record_id`` is already taken in ``experiment_dir``, or ``None``.

    Any artefact a run leaves behind occupies its id, not just a published
    summary: a run that died after writing logs (``corners/<record-id>/``) or
    a snapshot but before its summary still owns that evidence, and handing
    its id to a later run would mix two runs' artefacts under one name. The
    scratch ``work/<record-id>/`` directory counts too, because a live run --
    recording or not -- generates its decks there.
    """
    candidates = (
        (experiment_dir / RECORDS_DIR / f"{record_id}.md", "summary record"),
        (experiment_dir / SNAPSHOT_DIR / f"{record_id}.spice", "netlist snapshot"),
        (experiment_dir / CORNERS_DIR / record_id, "raw evidence directory"),
        (experiment_dir / WORK_DIR / record_id, "work directory"),
    )
    for path, what in candidates:
        if os.path.lexists(path):
            return f"{what} {path} exists"
    return None


def allocate_record_id(
    repo_root: Path,
    records_dir: Path,
    when: _dt.datetime | None = None,
    git: dict | None = None,
) -> str:
    """Pick a currently-unused ``<record-id>`` *without* reserving it.

    Append-only: if any artefact already uses this id (same second, same
    commit) we advance the timestamp until the id is free rather than
    overwriting or inventing a non-conforming suffix. ``records_dir`` is
    ``sim/<experiment>/records``; its parent is checked for snapshots, raw
    evidence and work directories (see :func:`record_id_occupied`).

    This is only a snapshot of the tree: two callers can still be handed the
    same id. Anything that is about to write under the id must use
    :func:`reserve_record_id` instead, which acquires it atomically.
    """
    when = when or _dt.datetime.now(_dt.timezone.utc)
    short_sha = (git or git_provenance(repo_root))["short"]
    experiment_dir = records_dir.parent
    while True:
        record_id = format_record_id(short_sha, when)
        if (
            not (records_dir / f"{record_id}.md").exists()
            and record_id_occupied(experiment_dir, record_id) is None
        ):
            return record_id
        when += _dt.timedelta(seconds=1)


class RecordReservation:
    """An id this process owns, acquired by :func:`reserve_record_id`.

    ``workdir`` (``work/<record-id>/``) was created exclusively by this
    process. For an *evidence* reservation so was ``log_dir``
    (``corners/<record-id>/``), and ``workdir`` holds an ownership file
    (:data:`RESERVATION_FILE`) naming the host, pid, user and command that
    took it. A scratch reservation (``--no-write``, a batch plan) has
    ``log_dir is None`` and leaves no evidence directory behind.
    """

    def __init__(
        self,
        record_id: str,
        experiment_dir: Path,
        workdir: Path,
        log_dir: Path | None,
        skipped: list[str] | None = None,
    ):
        self.record_id = record_id
        self.experiment_dir = experiment_dir
        self.workdir = workdir
        self.log_dir = log_dir
        #: One line per id passed over on the way to this one, saying why.
        self.skipped = list(skipped or [])
        #: Set by :func:`adopt_interrupted_reservation`: the lock directory
        #: serializing concurrent ``--resume`` adoptions of this id. Released
        #: best-effort at process exit; absent for a fresh reservation.
        self.resume_lock: Path | None = None

    @property
    def evidence(self) -> bool:
        return self.log_dir is not None

    @property
    def ownership_path(self) -> Path | None:
        return self.workdir / RESERVATION_FILE if self.evidence else None

    def mark_published(self) -> None:
        """Drop the ownership file once the summary record exists.

        The published record (and its evidence directory) keep the id
        occupied from then on; the ownership file only exists to explain an
        id whose run never got that far.
        """
        path = self.ownership_path
        if path is not None:
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    def release_resume_lock(self) -> None:
        """Drop the ``--resume`` adoption lock, best-effort, at process exit.

        A run killed outright (SIGKILL) leaves the lock behind; the next
        adoption re-reads the ownership file, finds the dead pid, and steals
        the stale lock rather than refusing forever.
        """
        if self.resume_lock is None:
            return
        try:
            self.resume_lock.rmdir()
        except OSError:
            pass


def _ownership_info(record_id: str, experiment_dir: Path, git: dict) -> dict:
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001 - getuser raises a grab-bag of errors
        user = "unknown"
    return {
        "record_id": record_id,
        "experiment": experiment_dir.name,
        "host": socket.gethostname(),
        "pid": os.getpid(),
        "user": user,
        "reserved_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "commit": git.get("commit", "unknown"),
        "argv": list(sys.argv),
    }


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True  # exists but is not ours, or we cannot tell: assume alive
    return True


def read_reservation(workdir: Path) -> dict | None:
    """The ownership record in ``workdir``, with a ``state`` key, or ``None``.

    ``state`` is ``"published"`` when the summary record exists anyway,
    ``"running"`` when the owning pid is alive on this host,
    ``"interrupted"`` when it is not, and ``"unknown"`` when the owner was
    another host (its liveness cannot be checked from here).
    """
    path = workdir / RESERVATION_FILE
    try:
        info = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        return {"record_id": workdir.name, "state": "unreadable", "error": str(exc),
                "path": str(path)}
    if not isinstance(info, dict):
        return {"record_id": workdir.name, "state": "unreadable",
                "error": "not a JSON object", "path": str(path)}
    info = dict(info)
    info["path"] = str(path)
    record_id = str(info.get("record_id", workdir.name))
    experiment_dir = workdir.parent.parent
    if (experiment_dir / RECORDS_DIR / f"{record_id}.md").exists():
        info["state"] = "published"
    elif info.get("host") != socket.gethostname():
        info["state"] = "unknown"
    elif isinstance(info.get("pid"), int) and _pid_alive(info["pid"]):
        info["state"] = "running"
    else:
        info["state"] = "interrupted"
    return info


def describe_reservation(info: dict) -> str:
    """One human-readable line for a :func:`read_reservation` result."""
    if info.get("state") == "unreadable":
        return (f"record id {info.get('record_id')}: ownership file {info.get('path')} "
                f"is unreadable ({info.get('error')})")
    return (
        f"record id {info.get('record_id')} reserved by pid {info.get('pid')} "
        f"on {info.get('host')} (user {info.get('user')}) at {info.get('reserved_utc')}"
        f" -- {info.get('state')}"
    )


def interrupted_reservations(experiment_dir: Path) -> list[dict]:
    """Evidence reservations in ``experiment_dir`` whose run died unpublished.

    These ids are never reused or cleaned up automatically: whatever partial
    evidence the run left under ``corners/<record-id>/`` or
    ``netlist-snapshots/`` stays exactly as it was. Deleting it is a human
    decision; a fresh run simply mints a different id.
    """
    work = experiment_dir / WORK_DIR
    if not work.is_dir():
        return []
    found = []
    for path in sorted(work.glob(f"*/{RESERVATION_FILE}")):
        info = read_reservation(path.parent)
        if info and info["state"] in ("interrupted", "unreadable"):
            found.append(info)
    return found


def _exclusive_mkdir(path: Path) -> bool:
    """Create ``path`` (parents as needed); ``False`` if it already existed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.mkdir()
    except FileExistsError:
        return False
    return True


def reserve_record_id(
    repo_root: Path,
    experiment_dir: Path,
    when: _dt.datetime | None = None,
    git: dict | None = None,
    *,
    evidence: bool = True,
    grid_fingerprint: str | None = None,
) -> RecordReservation:
    """Atomically acquire a fresh ``<record-id>`` for one run.

    The acquisition is an exclusive directory creation, so two processes that
    compute the same id in the same second at the same commit cannot both
    win it: the loser advances the timestamp one second at a time, exactly as
    :func:`allocate_record_id` does for an id that is already on disk. The
    id shape stays the ratified ``<YYYYMMDD>-<HHMMSS>-<short-git-sha>``.

    ``evidence=True`` (a recording run) creates ``corners/<record-id>/`` and
    then ``work/<record-id>/`` exclusively, and writes an ownership file into
    the latter. ``evidence=False`` (``--no-write``, a batch plan) creates only
    the scratch ``work/<record-id>/``, so it never occupies an evidence id
    permanently, while still never sharing a work directory with a live run.

    ``grid_fingerprint`` (:func:`grid_fingerprint`) is recorded in the
    ownership file of an evidence reservation so that a later ``--resume``
    can prove the grid it is about to run is the one this reservation was
    taking. Omitted for a scratch reservation, which carries no evidence to
    resume.

    Nothing is ever held for longer than a ``mkdir``: unrelated experiments,
    and other runs of this one, proceed concurrently.

    An interrupted reservation is not reclaimed. Its directories keep the id
    occupied; see :func:`interrupted_reservations` and, for the one
    deliberate exception, :func:`adopt_interrupted_reservation`.
    """
    when = when or _dt.datetime.now(_dt.timezone.utc)
    git = git or git_provenance(repo_root)
    short_sha = git["short"]
    skipped: list[str] = []
    while True:
        record_id = format_record_id(short_sha, when)
        when += _dt.timedelta(seconds=1)

        reason = record_id_occupied(experiment_dir, record_id)
        if reason is not None:
            info = read_reservation(experiment_dir / WORK_DIR / record_id)
            if info and info["state"] != "published":
                reason += f"; {describe_reservation(info)}"
            skipped.append(f"{record_id}: {reason}")
            continue

        log_dir = experiment_dir / CORNERS_DIR / record_id if evidence else None
        if log_dir is not None and not _exclusive_mkdir(log_dir):
            skipped.append(f"{record_id}: raw evidence directory {log_dir} taken concurrently")
            continue
        workdir = experiment_dir / WORK_DIR / record_id
        if not _exclusive_mkdir(workdir):
            if log_dir is not None:
                # Ours, created a moment ago and still empty: give it back.
                try:
                    log_dir.rmdir()
                except OSError:
                    pass
            skipped.append(f"{record_id}: work directory {workdir} taken concurrently")
            continue

        reservation = RecordReservation(record_id, experiment_dir, workdir, log_dir, skipped)
        if reservation.ownership_path is not None:
            ownership = _ownership_info(record_id, experiment_dir, git)
            if grid_fingerprint:
                ownership["grid_sha256"] = grid_fingerprint
            reservation.ownership_path.write_text(
                json.dumps(ownership, indent=2) + "\n"
            )
        return reservation


def grid_fingerprint(tb: Testbench, points: list[PvtPoint]) -> str:
    """A sha256 over everything that decides what a grid *means*.

    Recorded in ``work/<record-id>/reservation.json`` at reserve time and
    compared by ``--resume`` before it re-adopts anything: a resumed
    invocation whose point set or manifest differs from the one the
    reservation was taken for would replay logs produced by a *different*
    grid under this record id. The payload is the sorted per-deck run-ids
    (corner set, temperatures, supplies, sweep-axis points, phases) plus the
    testbench provenance minus its top-level prose annotations (``claim``,
    ``description``) and report-only deck paths. The netlist, manifest and
    DUT hashes detect changed content even under unchanged file names.
    """
    semantic = tb.provenance()
    semantic.pop("claim", None)
    semantic.pop("description", None)
    # Keep existing reservations and per-point manifests reusable. The
    # manifest already pins each deck reference, including sibling paths.
    for deck in [semantic, *semantic.get("phases", ())]:
        deck.pop("netlist_path", None)
    payload = json.dumps(
        {
            "experiment": tb.experiment,
            "run_ids": sorted(
                phase.run_id(point.corner_id)
                for point in points
                for phase in tb.run_phases
            ),
            "testbench": semantic,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class ResumeRefused(RuntimeError):
    """``--resume`` refused to re-adopt a reservation, with the reason."""


#: The lock directory an adoption holds while it rewrites the ownership file
#: to name itself, so a second concurrent ``--resume`` reads state
#: ``"running"`` and refuses instead of sharing the work directory.
RESUME_LOCK_DIR = ".resuming"


def reservation_backend(info: dict) -> str:
    """The execution backend one recorded attempt's ``argv`` asked for.

    ``info`` is one entry of an ownership file's ``attempts`` list (or the
    top level of the file itself), so this answers per attempt. The
    harness's attribution rule spans the whole history: a replayed point
    keeps the executing host of the attempt that actually ran it, and a
    replayed log may come from any earlier attempt, so the replayed points
    carry the recording host only when **every** earlier attempt read back
    ``local`` here. A history in which any attempt dispatched off-host
    leaves them unattributed rather than claiming a host some of them
    never ran on. The argv is the only durable place the choice is written
    (a reservation's ownership file predates every backend report).
    """
    argv = info.get("argv") or []
    for i, token in enumerate(argv):
        if token == "--backend" and i + 1 < len(argv):
            return argv[i + 1]
        if token.startswith("--backend="):
            return token.partition("=")[2]
    return "local"


def adopt_interrupted_reservation(
    experiment_dir: Path,
    record_id: str,
    fingerprint: str,
    *,
    started: _dt.datetime,
) -> tuple[RecordReservation, dict]:
    """Re-adopt an ``interrupted`` reservation for ``--resume`` (#973).

    Every refusal names the observed state, per the harness's rule that a
    refusal a reader cannot act on is not a refusal. ``adopted`` -- the
    rewritten ownership record -- is returned alongside the reservation so
    the caller can disclose the attempt history in the minted record.

    The re-adoption itself is deliberately narrow: it rewrites the ownership
    file to name THIS process (so any concurrent ``--resume`` now reads
    state ``"running"`` and refuses) and appends this attempt to the
    ownership file's ``attempts`` list. Nothing under ``corners/`` is
    touched here; replaying the logs is the runner's job, and minting the
    record stays exactly as exclusive as it was.
    """
    if "/" in record_id or "\\" in record_id or record_id in (".", ".."):
        raise ResumeRefused(f"{record_id!r} is not a record id")
    workdir = experiment_dir / WORK_DIR / record_id
    log_dir = experiment_dir / CORNERS_DIR / record_id

    def refuse(reason: str) -> ResumeRefused:
        return ResumeRefused(f"record id {record_id} cannot be resumed: {reason}")

    info = read_reservation(workdir)
    if info is None:
        raise refuse(
            f"no reservation file at {workdir / RESERVATION_FILE} -- nothing "
            "is reserved under this id (a removed work directory also took "
            "the run's decks and scratch state with it)"
        )
    state = info.get("state")
    if state != "interrupted":
        raise refuse(
            f"its reservation reads state {state!r}, not 'interrupted' -- "
            + {
                "running": "another process owns it on this host right now",
                "published": "its summary record already exists, so there "
                "is nothing left to finish",
                "unknown": f"it was reserved on another host "
                "({host}), whose liveness cannot be checked from here -- "
                "only a human who knows that run is dead may resume it, "
                "from that host".format(host=info.get("host")),
                "unreadable": f"the ownership file could not be read "
                "({error})".format(error=info.get("error")),
            }.get(state, "only an interrupted reservation may be resumed")
        )
    stored = info.get("grid_sha256")
    if not stored:
        raise refuse(
            "its reservation predates --resume and carries no grid "
            "fingerprint, so there is no way to prove this invocation's "
            "grid is the one the interrupted run was taking"
        )
    if stored != fingerprint:
        raise refuse(
            "the grid this invocation resolved (corner set, temperatures, "
            "supplies, sweep axes, or the manifest itself) does not match "
            "the interrupted run's -- replaying its logs under this record "
            "id would mix two grids, so it is refused"
        )
    if not log_dir.is_dir():
        raise refuse(
            f"its raw evidence directory {log_dir} does not exist -- the "
            "per-point logs a resume replays are gone (sim/harness/README.md, "
            "'Resuming an interrupted run', documents which two paths must "
            "survive between attempts)"
        )

    # Serialize concurrent adoptions. Exactly one process may rewrite the
    # ownership file; it does so immediately after taking this lock, so a
    # second --resume's read sees state "running" and refuses.
    lock = workdir / RESUME_LOCK_DIR
    deadline = time.monotonic() + 15.0
    steals = 0
    while True:
        try:
            lock.mkdir()
            break
        except FileExistsError:
            current = read_reservation(workdir)
            if current and current.get("state") == "running":
                raise refuse(
                    "another process adopted it while this one was starting"
                ) from None
            if time.monotonic() >= deadline:
                if steals >= 1:
                    raise refuse(
                        f"the adoption lock {lock} is held and the holding "
                        "process never claimed the reservation -- if no "
                        "resume is actually running, remove the lock by hand"
                    ) from None
                # A dead adopter's stale lock: it was killed between taking
                # the lock and rewriting the ownership file (the ownership
                # pid is dead -- state reads "interrupted" above). One steal,
                # then race for the lock again.
                steals += 1
                try:
                    lock.rmdir()
                except OSError:
                    pass
            time.sleep(0.25)

    try:
        try:
            user = getpass.getuser()
        except Exception:  # noqa: BLE001 - same grab-bag as _ownership_info
            user = "unknown"
        attempts = list(info.get("attempts") or [
            # Attempt 1 predates the attempts list: the original ownership
            # file's own fields are the only facts it carries.
            {"started_utc": info.get("reserved_utc"), "argv": info.get("argv") or []}
        ])
        attempts.append(
            {
                "started_utc": started.isoformat(timespec="seconds"),
                "argv": list(sys.argv),
                "resumed": True,
            }
        )
        adopted = {
            **info,
            "host": socket.gethostname(),
            "pid": os.getpid(),
            "user": user,
            "argv": list(sys.argv),
            # Attempt 1's start, kept for the record's resume disclosure; the
            # current attempt's start lives in ``attempts[-1]``.
            "initial_reserved_utc": info.get("reserved_utc"),
            "attempts": attempts,
            "grid_sha256": fingerprint,
        }
        tmp = workdir / (RESERVATION_FILE + ".new")
        tmp.write_text(json.dumps(adopted, indent=2) + "\n")
        os.replace(tmp, workdir / RESERVATION_FILE)
    except OSError:
        try:
            lock.rmdir()
        except OSError:
            pass
        raise
    reservation = RecordReservation(record_id, experiment_dir, workdir, log_dir)
    reservation.resume_lock = lock
    return reservation, adopted


def _write_exclusive(path: Path, text: str) -> None:
    """Create ``path`` holding ``text``; :class:`RecordExists` if it exists.

    ``open(..., "x")`` makes the existence check and the creation one atomic
    step, so two writers racing for the same artefact cannot both pass a
    check and then truncate each other.
    """
    try:
        with path.open("x") as fh:
            fh.write(text)
    except FileExistsError:
        raise RecordExists(
            f"{path} already exists; append-only evidence is never rewritten "
            "-- mint a new record-id"
        ) from None


def summarize(
    results: list[PointResult],
    measure_names: list[str],
    optional_names: frozenset[str] | set[str] | tuple[str, ...] = (),
) -> dict:
    """Min / max / mean / spread of each measurement across the PVT grid.

    ``optional_names`` are the measurements whose absence is data rather than
    an error. They are summarised over whatever points *did* produce a value,
    and carry ``optional: True`` plus ``n_absent`` so the record can say "this
    never asserted, at all 45 points" instead of the ambiguous "no data".
    """
    summary: dict[str, dict] = {}
    ok = [r for r in results if r.status == "ok"]
    optional_names = set(optional_names)
    for name in measure_names:
        samples = [(r.measurements[name], r.point.corner_id) for r in ok if name in r.measurements]
        absent = len(ok) - len(samples)
        if not samples:
            summary[name] = {"n": 0}
            if name in optional_names:
                summary[name].update({"optional": True, "n_absent": absent})
            continue
        values = [v for v, _ in samples]
        lo_value, lo_at = min(samples, key=lambda s: s[0])
        hi_value, hi_at = max(samples, key=lambda s: s[0])
        mean = sum(values) / len(values)
        spread_pct = (hi_value - lo_value) / abs(mean) * 100.0 if mean else None
        summary[name] = {
            "n": len(values),
            "min": lo_value,
            "min_at": lo_at,
            "max": hi_value,
            "max_at": hi_at,
            "mean": mean,
            "spread_pct": spread_pct,
        }
        if name in optional_names:
            summary[name].update({"optional": True, "n_absent": absent})
    return summary


def evaluate_checks(
    checks: dict[str, dict],
    results: list[PointResult],
    summary: dict,
) -> list[dict]:
    """Return a list of check failures (empty list == everything passed)."""
    failures: list[dict] = []
    for name, spec in checks.items():
        low = spec.get("min")
        high = spec.get("max")
        if low is not None or high is not None:
            for result in results:
                if result.status != "ok" or name not in result.measurements:
                    continue
                value = result.measurements[name]
                if low is not None and value < low:
                    failures.append(
                        {
                            "measurement": name,
                            "kind": "min",
                            "limit": low,
                            "value": value,
                            "at": result.point.corner_id,
                        }
                    )
                if high is not None and value > high:
                    failures.append(
                        {
                            "measurement": name,
                            "kind": "max",
                            "limit": high,
                            "value": value,
                            "at": result.point.corner_id,
                        }
                    )
        # Coverage checks for measurements whose *absence* is the claim. A lock
        # detector's "must never assert" copy is exactly max_measured_points=0:
        # the pass condition is that the .measure failed at every point, which
        # no min/max limit on a value can express.
        stats = summary.get(name) or {}
        n_measured = stats.get("n", 0)
        for kind, limit in (
            ("max_measured_points", spec.get("max_measured_points")),
            ("min_measured_points", spec.get("min_measured_points")),
        ):
            if limit is None:
                continue
            # min_measured_points is a coverage claim about a grid large enough
            # to meet it. An executed grid with fewer points than the limit
            # cannot satisfy it even when every point measures (a
            # --corners typical --temps 27 --supply-tol 0 debugging run against
            # a 205-point claim), so it is not applicable there rather than a
            # failure -- the same reasoning as the singleton min_spread_pct
            # exemption below. A grid large enough to meet the limit still has
            # to, and max_measured_points is unaffected either way.
            if kind == "min_measured_points" and len(results) < limit:
                continue
            violated = (
                n_measured > limit
                if kind == "max_measured_points"
                else n_measured < limit
            )
            if violated:
                failures.append(
                    {
                        "measurement": name,
                        "kind": kind,
                        "limit": limit,
                        "value": n_measured,
                        "at": "grid",
                    }
                )

        # Grid-level spread checks. max_spread_pct is the usual "this must be
        # stable over PVT" assertion; min_spread_pct is its inverse and exists
        # to prove the harness is actually *moving* the corner -- a measurement
        # that is supposed to be strongly PVT-sensitive but comes back flat
        # means .temp / .lib never took effect.
        for kind, limit in (
            ("max_spread_pct", spec.get("max_spread_pct")),
            ("min_spread_pct", spec.get("min_spread_pct")),
        ):
            if limit is None:
                continue
            stats = summary.get(name) or {}
            # An optional measurement that never fired has nothing to spread.
            # Reporting that as a spread violation would turn the *expected*
            # outcome ("this must never assert") into a check failure -- use
            # max_measured_points/min_measured_points to assert on coverage.
            if stats.get("optional") and not stats.get("n"):
                continue
            # A single-point grid has zero spread by construction (there is
            # nothing to spread across), which is indistinguishable from "the
            # sweep is broken" by value alone. min_spread_pct exists to catch
            # the latter, so it does not apply to a singleton grid (e.g. a
            # --corners typical --temps 27 --supply-tol 0 debugging run) --
            # max_spread_pct is unaffected, since 0 spread trivially satisfies
            # "stays under the limit".
            if kind == "min_spread_pct" and stats.get("n", 0) <= 1:
                continue
            observed = stats.get("spread_pct")
            violated = (
                observed is None
                or (kind == "max_spread_pct" and observed > limit)
                or (kind == "min_spread_pct" and observed < limit)
            )
            if violated:
                failures.append(
                    {
                        "measurement": name,
                        "kind": kind,
                        "limit": limit,
                        "value": observed,
                        "at": "grid",
                    }
                )
    return failures


class EnvProvenanceError(RuntimeError):
    """``klt env-provenance emit`` is unavailable or failed.

    Raised rather than worked around: a record whose host/python/klt lines
    were hand-formatted instead would look the same as one klt rendered, which
    is exactly how a host-absolute path reached the evidence tree.
    """


def klt_env_provenance_lines() -> list[str]:
    """Host/python/klt provenance lines, rendered by ``klt env-provenance emit``.

    klt owns the rendering (``env_provenance.render_text_lines``), including
    keeping any path out of the output. It is called as a subprocess because
    klt is an isolated tool the harness interpreter cannot import.
    """
    cmd = ["klt", "env-provenance", "emit", "--format", "text"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise EnvProvenanceError(
            f"cannot run `{' '.join(cmd)}`: {exc}. Record generation needs "
            "klayout-tools (`klt`) on PATH; see sim/harness/README.md."
        ) from exc
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if proc.returncode != 0 or not lines:
        raise EnvProvenanceError(
            f"`{' '.join(cmd)}` failed (exit {proc.returncode}): "
            f"{proc.stderr.strip() or 'no output'}"
        )
    return lines


def environment(
    pdk: Pdk,
    ngspice: str,
    repo_root: Path,
    git: dict | None = None,
    execution: dict | None = None,
    env_provenance_lines: list[str] | None = None,
) -> dict:
    """Reproducibility provenance for the record.

    ``env_provenance_lines`` is klt's rendered host/python/klt block
    (:func:`klt_env_provenance_lines`); the caller supplies it so the klt call
    happens once, up front, before an expensive grid. Absent for a record
    minted before this field existed -- it then renders no such lines.

    ``git`` should be sampled *before* the run starts. The harness writes its
    own per-corner logs into the tracked evidence tree, so sampling afterwards
    would report every record as taken against a dirty tree.

    ``execution`` carries how the run was *scheduled* rather than what it was
    run against: the process-level fan-out (``jobs``) and the OpenMP thread
    budget each ngspice worker was given (``sim/harness/omp.py``). Both belong
    in provenance because ngspice is internally threaded on some builds, so
    the two together -- not either alone -- determine the true thread demand a
    reader would have to reproduce to get comparable per-point wall clock.

    Since #496 it also carries ``backend`` (which execution backend ran the
    points, ``sim/harness/execution.py``) and ``hosts`` (``{host: points}``,
    assembled from the per-point results). ``host`` above is the machine that
    *minted* the record; under an off-host backend that is not the machine
    that ran any of the points, and a record that reported only the former
    would misdescribe where its own evidence came from.
    """
    try:
        user = getpass.getuser()
    except Exception:  # pragma: no cover - unusual environments
        user = "unknown"
    return {
        "harness_version": HARNESS_VERSION,
        "ngspice": ngspice,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "host": socket.gethostname(),
        "user": user,
        "pdk": pdk.provenance(),
        "git": git if git is not None else git_provenance(repo_root),
        "execution": dict(execution or {}),
        "env_provenance_lines": list(env_provenance_lines or []),
    }


def matrix_conformance(tb: Testbench, points: list[PvtPoint]) -> dict:
    """Is this run the full PVT matrix CLAUDE.md/sim/README.md mandates?

    ``sim/README.md`` requires every record's *Corner matrix run* field to be
    the full matrix (-40/27/125 C, +/-10% supply, the five MOS process
    bundles) unless the record states why a subset was used. This returns
    what is missing so the CLI can insist on a written justification instead
    of quietly recording a thinner run.
    """
    temps = {round(p.temp_c, 6) for p in points}
    supplies = {round(p.vdd, 6) for p in points}
    process = {p.corner.name for p in points}

    required_temps = {round(t, 6) for t in DEFAULT_TEMPERATURES_C}
    nominal = tb.nominal_supply_v
    required_supplies = {
        round(nominal * (1.0 - DEFAULT_SUPPLY_TOLERANCE), 6),
        round(nominal, 6),
        round(nominal * (1.0 + DEFAULT_SUPPLY_TOLERANCE), 6),
    }

    missing: list[str] = []
    if not required_temps <= temps:
        missing.append(
            "temperature: missing "
            + ", ".join(f"{t:g} C" for t in sorted(required_temps - temps))
        )
    if not required_supplies <= supplies:
        missing.append(
            "supply: missing "
            + ", ".join(f"{v:.2f} V" for v in sorted(required_supplies - supplies))
        )
    if not REQUIRED_MOS_CORNERS <= process:
        missing.append(
            "process: missing MOS bundle(s) "
            + ", ".join(sorted(REQUIRED_MOS_CORNERS - process))
        )

    result = {"full": not missing, "missing": missing}
    result.update(_axis_conformance(tb, points))
    return result


def _axis_conformance(tb: Testbench, points: list[PvtPoint]) -> dict:
    """How the run covered any *extra* sweep axes, and whether it was thinned.

    The mandated-matrix verdict above is deliberately unaffected: a campaign
    that thins its extra axis (the divider chain drops most of its N = 64
    supply points) can still cover the full mandated P/V/T matrix in the union
    of its blocks, and does. What this adds is the record's other obligation
    from ``sim/README.md`` -- every swept variable named, with its points --
    plus an explicit flag when the extra-axis cross-product was **not** run in
    full, so a thinned grid states itself rather than reading as a rectangle
    with an unexplained hole.
    """
    if not tb.sweeps:
        return {}
    axes = []
    full_product = 1
    for axis in tb.sweeps:
        ran = []
        for point in points:
            pid = point.axes.get(axis.name)
            if pid is not None and pid not in ran:
                ran.append(pid)
        declared = list(axis.ids)
        full_product *= len(ran) if ran else 1
        axes.append(
            {
                "name": axis.name,
                "description": axis.description,
                "declared": declared,
                "ran": ran,
                "missing": [i for i in declared if i not in ran],
            }
        )
    pvt_points = len({(p.corner.name, p.temp_c, p.vdd) for p in points})
    rectangular = pvt_points * full_product
    blocks = [
        {"description": b.description, "points": sum(1 for p in points if p.block == b.description)}
        for b in tb.grid_blocks
    ]
    return {
        "axes": axes,
        "thinned": len(points) < rectangular,
        "rectangular_points": rectangular,
        "blocks": blocks,
        "empty_blocks": [b["description"] for b in blocks if not b["points"]],
    }


def build_record(
    tb: Testbench,
    pdk: Pdk,
    points: list[PvtPoint],
    results: list[PointResult],
    ngspice: str,
    repo_root: Path,
    record_id: str,
    started_utc: str,
    wall_seconds: float,
    claim: str = "",
    supersedes: str = "",
    supersedes_note: str = "",
    statistical_convention: str = "",
    subset_reason: str = "",
    git: dict | None = None,
    derived_tables: list | None = None,
    conformance: dict | None = None,
    execution: dict | None = None,
    abort_reason: str = "",
    env_provenance_lines: list[str] | None = None,
    resume: dict | None = None,
    adoption: dict | None = None,
) -> dict:
    measure_names = tb.measure_names
    optional_names = {n for n in measure_names if tb.is_optional(n)}
    summary = summarize(results, measure_names, optional_names)
    failures = evaluate_checks(tb.checks, results, summary)
    incomplete = False
    for table in derived_tables or ():
        if table.verdict in ("fail", "incomplete"):
            failures.append(dict(measurement=table.name, kind="verdict", limit="pass",
                                 value=table.verdict, at="grid"))
            incomplete = incomplete or table.verdict == "incomplete"
    n_ok = sum(1 for r in results if r.status == "ok")
    # Per-point execution attribution (#496). Assembled from the results
    # themselves rather than from the backend's own intent, so the record can
    # only ever claim hosts that actually reported a point. Folded in only
    # when the caller supplied an ``execution`` block at all, preserving the
    # "a record minted before this field existed stays byte-comparable"
    # guarantee `_execution_lines` documents.
    if execution:
        tally = HostTally()
        for result in results:
            tally.add(result.host)
        # The executing SIMULATOR, per point, on the same terms and for the same
        # reason (#509). `ngspice` above is the version resolved on the host that
        # minted the record, which under an off-host backend ran no deck at all
        # -- the batch image carries its own pinned binary, and a record that
        # names the submitter's version for a point the submitter did not run is
        # a false provenance claim, not an approximation. This is read out of
        # each deck's own output, so it can only report versions that actually
        # produced a measurement.
        sims = HostTally()
        inits = HostTally()
        solvers = HostTally()
        for result in results:
            sims.add(result.simulator)
            inits.add(result.init)
            solvers.add(result.solver)
        execution = {
            **execution,
            "hosts": tally.as_dict(),
            "simulators": sims.as_dict(),
            "inits": inits.as_dict(),
            "solvers": solvers.as_dict(),
        }
    # A run that raised out of run_grid() (#271) hands back fewer results than
    # points -- `results` only covers what completed before the fault. That
    # must never be mistaken for a clean run just because every point that DID
    # complete happened to be "ok": a naive `n_ok == len(results)` check alone
    # cannot see the points that never ran at all.
    partial = len(results) < len(points)

    if incomplete or partial or n_ok != len(results):
        status = "error"
    elif failures:
        status = "fail"
    else:
        status = "pass"

    corners = []
    seen = set()
    for point in points:
        if point.corner.name not in seen:
            seen.add(point.corner.name)
            corners.append(
                {
                    "name": point.corner.name,
                    "sections": list(point.corner.sections),
                    "description": point.corner.description,
                }
            )

    return {
        "record_id": record_id,
        "experiment": tb.experiment,
        "status": status,
        # #271: a record minted from an aborted grid must say so explicitly,
        # not merely be inferable from a status/points_ok mismatch a reader
        # would have to notice on their own.
        "partial": partial,
        "abort_reason": abort_reason,
        "started_utc": started_utc,
        "wall_seconds": round(wall_seconds, 2),
        "claim": claim or tb.claim,
        "methodology": list(tb.methodology),
        "supersedes": supersedes,
        "supersedes_note": supersedes_note,
        "statistical_convention": statistical_convention,
        "subset_reason": subset_reason,
        # Empty for an ordinary run. A resumed run carries every attempt's
        # start, the replayed/re-run split and the disclosure rendered by
        # _resume_lines -- a record whose wall clock describes only its final
        # process must say so (#973).
        "resume": dict(resume or {}),
        # Empty for an ordinary run. A run that adopted points from the
        # artifact store (#1048) carries the adopted/fresh split, the grid
        # fingerprint the adoption was keyed on and the prior attempt(s) the
        # points came from, rendered by _adoption_lines -- adopted evidence
        # must never pass for freshly simulated evidence.
        "artifact_adoption": dict(adoption or {}),
        # The CLI may have already computed this (and folded in gaps only it
        # knows about, e.g. an axis narrowed by --axis); reuse it so the
        # record and the pre-run subset gate cannot disagree.
        "matrix": conformance if conformance is not None else matrix_conformance(tb, points),
        "testbench": tb.provenance(),
        "environment": environment(
            pdk, ngspice, repo_root, git, execution=execution,
            env_provenance_lines=env_provenance_lines,
        ),
        "grid": {
            "corners": corners,
            "extra_lib_sections": list(tb.extra_lib_sections),
            "temperatures_c": sorted({p.temp_c for p in points}),
            "supplies_v": sorted({p.vdd for p in points}),
            "points": len(points),
            "points_ok": n_ok,
            # Only diverges from `points` on a partial run (#271); equal to it
            # on every ordinary complete grid, old records included.
            "points_run": len(results),
        },
        "measure": {name: _measure_definition(tb, name) for name in measure_names},
        "optional_measures": sorted(optional_names),
        # Empty unless the manifest declares 'derived'. Each entry is one
        # reduction over the per-point table above -- the quantity the campaign
        # actually claims -- written alongside the raw logs as
        # corners/<record-id>/<name>.csv.
        "derived_tables": [t.as_dict() for t in (derived_tables or [])],
        # Empty for a single-topology testbench, which keeps the one flat
        # result table below. A multi-topology manifest gets one entry per
        # sub-circuit (plus a trailing 'ungrouped' entry for anything it did
        # not assign) and one sub-table per entry.
        "topology_groups": [
            {
                "name": group.name,
                "description": group.description,
                "measures": list(group.measures),
            }
            for group in tb.measure_groups
        ],
        "checks": {
            "spec": tb.checks,
            "passed": not failures,
            "failures": failures,
        },
        "summary": summary,
        "points": [r.as_dict() for r in results],
    }


def _measure_definition(tb: Testbench, name: str) -> str:
    """How the record describes where a measurement came from."""
    suffix = " (optional: an absent result is data)" if name in tb.optional_measures else ""
    if name in tb.measure:
        return tb.measure[name] + suffix
    if name in tb.raw_measures:
        rm = tb.raw_measures[name]
        return f"raw: .measure {rm.analysis} {rm.expr}{suffix}"
    module = tb.derived.module_path.name if tb.derived else "?"
    return f"derived: {module}::derive_point() (absent where the reduction found nothing)"


def _fmt(value) -> str:
    """Human-readable scalar for the Markdown record."""
    if value is None:
        return "n/a"
    if isinstance(value, float):
        if value != 0 and (abs(value) < 1e-3 or abs(value) >= 1e5):
            return f"{value:.6e}"
        return f"{value:.6g}"
    return str(value)


class RecordExists(RuntimeError):
    """Refused to overwrite an existing append-only record."""


def write_netlist_snapshot(tb: Testbench, experiment_dir: Path, record_id: str) -> Path:
    """Freeze the DUT netlist for this record.

    ``sim/README.md``: ``netlist-snapshots/<record-id>.spice`` is "the frozen
    DUT netlist used for this record", so later edits to ``testbench/`` never
    change what an existing record refers to.

    When the manifest names ``dut`` exports and/or a ``dut_export`` top, the
    snapshot is the *composed* DUT + stimulus, each chunk carrying its own
    source path and sha256 -- the same kind of self-contained artefact the
    retired ``sim/lib/assemble_closed_loop.sh`` (deleted at #159; see
    ``sim/README.md``, "Closed-loop campaigns") used to produce by
    concatenation, but without the committed fragment having to contain a
    copy of the export. For a
    ``dut_export`` top this call is what actually resolves it (see
    ``Testbench.resolved_dut``), if nothing already did.

    A ``phases`` manifest takes the same composed path even with no DUT: the
    record was minted from every phase's fragment, so freezing only the first
    would leave half the record's evidence unfrozen.
    """
    out_dir = experiment_dir / SNAPSHOT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{record_id}.spice"
    # Fail before composing anything; the exclusive create below is what
    # actually guarantees an existing snapshot is never truncated.
    if path.exists():
        raise RecordExists(f"{path} already exists; append-only evidence is never rewritten")
    if tb.resolved_dut or tb.is_phased:
        header = "\n".join(
            [
                f"* Frozen netlist snapshot for record {record_id}",
                "* sources    : "
                + " + ".join(p.name for p in tb.netlist_sources)
                + " (composed at record time, in this order)",
                f"* sha256     : {tb.composed_sha256} (of this composed text)",
                "* This is a verbatim composition taken at record time. Do not edit.",
                "",
                "",
            ]
        )
        _write_exclusive(path, header + tb.compose_netlist())
        return path
    header = "\n".join(
        [
            f"* Frozen netlist snapshot for record {record_id}",
            f"* source     : {tb.netlist.relative_to(experiment_dir.parent.parent)}",
            f"* sha256     : {tb.netlist_sha256}",
            "* This is a verbatim copy taken at record time. Do not edit.",
            "",
        ]
    )
    _write_exclusive(path, header + tb.netlist.read_text())
    return path


def _execution_lines(
    execution: dict, recording_host: str = "", recording_simulator: str = ""
) -> list[str]:
    """The scheduling half of Environment provenance, or nothing.

    Emitted only when the caller supplied it, so every record minted before
    this field existed stays byte-comparable with one minted after -- the
    append-only convention means old records are never rewritten to match a
    newer format, and a reader diffing two records should see a *new* line,
    not a reshuffled one.

    A second line follows whenever the points did **not** all run on the
    machine that minted the record (#496): a multi-host run, an off-host
    backend, or a backend that could not attribute some point. A single-host
    local run emits exactly the one line it always did, because for it the
    klt ``host:`` line above already says everything true.
    """
    if not execution:
        return []
    jobs = execution.get("jobs")
    backend = execution.get("backend") or "local"
    omp = execution.get("omp") or {}
    if backend == "local":
        scheduling = f"{jobs} parallel ngspice job(s)"
    else:
        scheduling = (
            f"{jobs} concurrent off-host job(s) dispatched through the "
            f"`{backend}` execution backend (sim/harness/execution.py) -- the "
            "host that minted this record ran no ngspice of its own"
        )
    if omp:
        pin = ", ".join(f"`{k}={v}`" for k, v in sorted(omp.items()))
        threads = (
            f"ngspice internal-thread budget: {pin} (sim/harness/omp.py -- this "
            f"build links an OpenMP runtime, so each worker's own threads are "
            f"capped to keep total demand at or under the core count)"
        )
    elif backend != "local":
        threads = (
            "ngspice internal-thread budget: not set by this harness -- each "
            "point ran on its own execution host, where that host's own "
            "per-job core allocation applied instead (sim/harness/omp.py "
            "budgets the recording host, which ran nothing)"
        )
    else:
        threads = (
            "ngspice internal-thread budget: none applied (serial run, or no "
            "OpenMP runtime detected in the `ngspice` binary) -- the ambient "
            "environment's threading behavior was used unchanged"
        )
    lines = [f"  - Execution: {scheduling}; {threads}"]
    lines += _execution_host_lines(execution.get("hosts") or {}, recording_host)
    lines += _execution_simulator_lines(
        execution.get("simulators") or {}, recording_simulator
    )
    lines += _execution_init_lines(execution.get("inits") or {})
    lines += _execution_solver_lines(execution.get("solvers") or {})
    lines += _execution_ledger_lines(execution.get("adopted") or {})
    return lines


def _execution_ledger_lines(adopted: dict) -> list[str]:
    """Which jobs supplied the points an earlier invocation submitted.

    Nothing unless the run collected from a ledger (``--batch-ledger``). A
    record whose points were not launched by the process that minted it must
    say so, and naming each job is what lets a reader trace the point.
    """
    if not adopted:
        return []
    lines = [
        f"  - Collected from earlier submissions: {len(adopted)} deck(s) ran as jobs "
        "launched before this record was minted (`--batch-ledger`). Each was accepted "
        "only after its command, deck, DUT, fragment and init file compared "
        "byte-identical to this tree's and its instance reported PDK revision "
        + ", ".join(f"`{v}`" for v in sorted({a["pdk"] for a in adopted.values()}))
        + ". The wall clock above covers collection and reduction. Each job's own "
        "run time and instance type:",
    ]
    for run_id, job in sorted(adopted.items()):
        lines.append(
            f"    - `{run_id}`: job `{job['job_id']}`, {job['seconds']:g} s, "
            f"{job['instance_type'] or 'instance type not reported'}"
        )
    return lines


def _execution_solver_lines(solvers: dict) -> list[str]:
    """Which direct linear solver the points' own output says ran (#755).

    Stated for the same reason as the init file: it is a property of the run
    rather than of the deck, and it selects the DC homotopy path --
    ``sim/BATCH-IMAGE-DIAGNOSIS-2026-10-08.md`` (Addendum 7) measured 204 of
    414 initial-solution node values differing between SPARSE 1.3 and KLU on
    this repo's closed-loop deck. A point whose output did not name one is
    disclosed as ``unattributed`` rather than credited with the solver the
    recording host's build would have chosen; unlike the init file, a silent
    point does not make the whole run unattributed, because not naming a
    solver is missing evidence about that point, not evidence that a different
    solver ran.
    """
    if not solvers:
        return []
    named = {k: v for k, v in solvers.items() if k}
    parts = [f"`{name}` ({count})" for name, count in sorted(named.items())]
    if solvers.get(""):
        parts.append(f"unattributed ({solvers['']})")
    detail = ", ".join(parts)
    if len(named) > 1:
        detail += (
            " -- these points did not all run the same solver, so their DC "
            "solutions are not comparable point-for-point"
        )
    return [f"  - Active solver: {detail}"]


def _execution_init_lines(inits: dict) -> list[str]:
    """Which simulator init file the points' own output proves ran (DR-040).

    Always stated when the execution block carries attribution, because the
    init file changes the closed-loop DC state: a point with no proof of it is
    disclosed as ``unattributed`` rather than credited with the reference
    configuration, and a banner or an init file merely being staged is not
    proof (``siminit.init_of`` reads the simulator's own output).
    """
    if not inits:
        return []
    named = {k: v for k, v in inits.items() if k}
    parts = [f"`{name}` ({count})" for name, count in sorted(named.items())]
    if inits.get(""):
        parts.append(f"unattributed ({inits['']})")
    detail = ", ".join(parts)
    if inits.get(""):
        detail += (
            " -- these points did not show the init file running, so they may "
            "be in the no-init DC state and are not comparable with the "
            "reference configuration (DR-040)"
        )
    return [f"  - Simulator init: {detail}"]


def execution_console_lines(execution: dict | None) -> list[str]:
    """Who ran the points and on which ngspice, for the run's console summary.

    The record's Environment provenance already carries this, but a
    ``--no-write`` run mints no record -- and ``--no-write`` is exactly how a
    single-point transport pilot against an off-host backend is run (#503).
    Without this line such a pilot can report *that* a point came back and what
    it measured, but not which simulator version produced it, which is the one
    fact a pilot-versus-local comparison has to rule out first: two executors
    that disagree because they ran different ngspice releases (DR-028) are a
    job-image finding, not a design one.

    Always printed when the caller supplied execution attribution, local or
    not, so the line's absence never has to be interpreted. A point whose
    output named no version is shown as ``unattributed`` rather than credited
    to the submitting host's binary, on the same terms as the record.
    """
    if not execution or "hosts" not in execution:
        return []

    def _tally(counts: dict) -> str:
        parts = [f"{name} ({n})" for name, n in sorted(counts.items()) if name]
        if counts.get(""):
            parts.append(f"unattributed ({counts['']})")
        return ", ".join(parts) or "none"

    backend = execution.get("backend") or "local"
    return [
        f"executed  : backend {backend}; "
        f"host(s) {_tally(execution.get('hosts') or {})}; "
        f"simulator(s) {_tally(execution.get('simulators') or {})}; "
        f"init {_tally(execution.get('inits') or {})}; "
        f"solver(s) {_tally(execution.get('solvers') or {})}"
    ]


#: `ngspice-46` inside whatever longer banner the resolved binary printed, so
#: the recording host's version can be compared with the executing one without
#: depending on the rest of that banner's wording.
_NGSPICE_VERSION_RE = re.compile(r"ngspice-\d+", re.IGNORECASE)


def _execution_simulator_lines(simulators: dict, recording_simulator: str) -> list[str]:
    """Which ngspice actually ran the points, when that is not the one named above.

    Silent in the case that needs no line: every point reported the same
    version, and it is the version the `Simulator:` bullet already states --
    which is always true of a local run, and is what a reader assumes unless
    told otherwise.

    Emitted whenever that assumption fails, which an off-host backend makes
    routine (#509): the execution layer's job image carries its own pinned
    ngspice, and `sim/README.md` treats the ngspice version as part of a
    closed-loop record's identity (#259/#153), not as a detail. A point whose
    output named no version is disclosed as `unattributed` rather than credited
    to the recording host's binary.
    """
    if not simulators:
        return []
    named = {k: v for k, v in simulators.items() if k}
    unattributed = simulators.get("", 0)
    expected = ""
    match = _NGSPICE_VERSION_RE.search(recording_simulator or "")
    if match:
        expected = match.group(0).lower()
    if not unattributed and list(named) == [expected]:
        return []

    parts = [f"`{name}` ({count})" for name, count in sorted(named.items())]
    if unattributed:
        parts.append(f"unattributed ({unattributed})")
    detail = ", ".join(parts)
    if named and expected and expected not in named:
        detail += (
            f" -- **not** the `{expected}` the `Simulator:` bullet above names, "
            "which is the binary resolved on the host that MINTED this record "
            "and ran no deck. Numbers here are not interchangeable point-for-point "
            "with records taken on that version (sim/README.md, ngspice binary pin)"
        )
    elif named and not expected:
        detail += " -- the recording host's own version could not be parsed for comparison"
    return [f"  - Executing simulator: {detail}"]


def _execution_host_lines(hosts: dict, recording_host: str) -> list[str]:
    """Which machine ran which point, when that is not one obvious answer.

    ``sim/README.md``'s Environment provenance used to carry one ``Host:``
    bullet, sampled at record time -- which is correct precisely when the
    recording host is also the executing host. It silently stops being true
    the moment points are dispatched elsewhere, so this states the executing
    set explicitly whenever it differs from that single-host assumption.

    Returns nothing for the case that assumption *does* hold (every point
    attributed to the recording host), so a local record's provenance block
    is unchanged.
    """
    if not hosts:
        return []
    named = {host: n for host, n in hosts.items() if host}
    unattributed = hosts.get("", 0)
    if not unattributed and set(named) == {recording_host}:
        return []
    total = sum(hosts.values())
    parts = [f"`{host}` ({n})" for host, n in sorted(named.items())]
    if unattributed:
        parts.append(f"unattributed ({unattributed})")
    return [
        f"  - Execution hosts: {total} point(s) across "
        f"{len(named)} named execution host(s) -- " + ", ".join(parts)
    ]


def _resume_lines(record: dict) -> list[str]:
    """The multi-attempt disclosure for a resumed run (#973).

    A resumed record's ``Execution:`` line, ``wall_seconds`` and per-point
    ``seconds`` all describe the FINAL attempt only. This bullet names every
    attempt's start and counts the replayed points, so a reader cannot
    mistake one process's wall clock for a multi-attempt campaign's cost --
    that mistake is exactly what made the four attempts behind #973 look
    cheaper on paper than they ran.
    """
    resume = record.get("resume") or {}
    if not resume.get("resumed"):
        return []
    attempts = resume.get("attempts") or []
    replayed = resume.get("replayed_points", 0)
    rerun = resume.get("rerun_points", 0)
    lines = [
        "- **Resumed run**: this record completes a campaign begun under the "
        "same record id by earlier attempt(s) that ended unpublished. "
        f"{replayed} point(s) are replayed from the earlier attempt's raw "
        "logs (each verified to parse to the point's full declared "
        f"measurement set; no simulator call) and {rerun} were re-run by "
        "this attempt.",
    ]
    final = len(attempts) - 1
    for i, attempt in enumerate(attempts):
        started = attempt.get("started_utc", "?")
        if i == final:
            lines.append(
                f"  - Attempt {i + 1} (this record): started {started}; "
                f"wall {_fmt(record['wall_seconds'])} s."
            )
        else:
            lines.append(
                f"  - Attempt {i + 1}: started {started}; ended unpublished "
                "-- the next attempt's start is when its interruption was "
                "observed, so its wall clock is bounded by that gap but not "
                "known."
            )
    lines.append(
        "  - The `Execution:` line, the wall clock above and the per-point "
        "`seconds` fields describe the FINAL attempt only; the campaign's "
        "total cost is that plus the earlier attempt(s)' runtime. Replayed "
        "points carry `seconds` 0 and the executing host of the attempt "
        "that ran them (unattributed when that attempt dispatched "
        "off-host -- a raw log does not record which machine produced it)."
    )
    return lines


def _adoption_lines(record: dict) -> list[str]:
    """The artifact-store adoption disclosure (#1048).

    A record whose grid was partly (or wholly) adopted from the fleet
    artifact store must not pass for a single-process run: the point count
    alone cannot tell a reader which points this attempt actually simulated,
    and the wall clock describes only the fresh ones. The bullet names the
    split, the fingerprint the adoption was keyed on, and the earlier
    attempt(s) whose per-point manifests supplied the logs.
    """
    adoption = record.get("artifact_adoption") or {}
    adopted = adoption.get("adopted_points") or 0
    if not adopted:
        return []
    fresh = adoption.get("fresh_points")
    fingerprint = adoption.get("fingerprint") or ""
    sources = adoption.get("sources") or []
    source_text = (
        "earlier attempt record id(s) " + ", ".join(f"`{s}`" for s in sources)
        if sources
        else "an unnamed earlier attempt"
    )
    return [
        "- **Artifact-adopted points**: "
        f"{adopted} point(s) of this grid were not simulated by this "
        "attempt: their raw per-phase logs were fetched from the fleet "
        "artifact store (each verified by sha256 after fetch) under an "
        f"identical grid fingerprint (`{fingerprint[:12]}...`) and replayed "
        "through the same parser and qualification gate a resumed run uses. "
        f"{fresh} point(s) were simulated by this attempt. Sources: "
        f"{source_text}.",
        "  - Adopted points carry `\"replayed\": true`, `seconds` 0 and an "
        "unattributed executing host -- the store proves which bytes were "
        "stored, never which machine produced them -- so the `Execution:` "
        "line, the wall clock and the per-point host/seconds attributions "
        "describe only the fresh points.",
    ]


def _corner_matrix_lines(record: dict) -> list[str]:
    grid = record["grid"]
    axes = record["matrix"].get("axes") or []
    # "full-factorial" is only true of a run with no extra axes; with them the
    # shape is described by the block list below instead, and claiming a
    # factorial grid here would misdescribe a deliberately thinned campaign.
    shape = (
        "point grid (process x temperature x supply x "
        + " x ".join(a["name"] for a in axes)
        + ")"
        if axes
        else "point full-factorial grid (process x temperature x supply)"
    )
    lines = [
        "- **Corner matrix run**:",
        "  - Process (bundle -> `.lib` sections): "
        + "; ".join(
            f"`{c['name']}` -> {' '.join(c['sections'])}" for c in grid["corners"]
        ),
    ]
    # Corner-independent model sections no bundle carries (see
    # testbench._load_extra_lib_sections). Older records predate the key.
    if grid.get("extra_lib_sections"):
        lines.append(
            "  - Corner-independent `.lib` sections added at every point: "
            + ", ".join(f"`{s}`" for s in grid["extra_lib_sections"])
        )
    lines += [
        "  - Temperature: " + ", ".join(f"{t:g} °C" for t in grid["temperatures_c"]),
        "  - Supply: " + ", ".join(f"{v:.2f} V" for v in grid["supplies_v"]),
        f"  - {grid['points']} {shape}, {grid['points_ok']} completed",
    ]
    if record.get("partial"):
        # #271: an unexpected exception cut this grid short. Say so loudly and
        # near the top of the record, rather than leaving a reader to notice
        # `points_run` disagrees with `points` on their own -- this is the
        # whole point of not discarding a partial run's completed evidence.
        points_run = grid.get("points_run", grid["points_ok"])
        lines.append(
            f"  - **PARTIAL RUN — aborted after {points_run}/{grid['points']} "
            "point(s) were attempted**"
            + (f": {record['abort_reason']}" if record.get("abort_reason") else "")
            + ". This record does NOT cover the full intended grid -- points "
            "beyond the ones listed below were never attempted and are not "
            "evidence of anything, passing or otherwise."
        )
    if record["matrix"]["full"]:
        lines.append(
            "  - Full PVT matrix per CLAUDE.md / sim/README.md "
            "(-40/27/125 °C, ±10% supply, the five MOS process bundles)."
        )
    else:
        lines.append("  - **Subset of the mandated PVT matrix.** Gaps: "
                     + "; ".join(record["matrix"]["missing"]) + ".")
        lines.append("  - Justification: " + (record["subset_reason"] or "(none given)"))
    lines += _extra_axis_lines(record)
    return lines


def _extra_axis_lines(record: dict) -> list[str]:
    """Name every extra swept variable and its points, per ``sim/README.md``.

    "Every swept variable **must** be named, with its points, in the record's
    corner-matrix field, on the same terms as the PVT axes." When the run is
    not the full cross-product, the grid blocks that define what *was* run --
    and their manifest-authored justifications -- are listed too.
    """
    matrix = record["matrix"]
    axes = matrix.get("axes") or []
    if not axes:
        return []
    lines = ["  - Extra swept variables (beyond process x temperature x supply):"]
    for axis in axes:
        detail = f" — {axis['description']}" if axis.get("description") else ""
        lines.append(f"    - `{axis['name']}`{detail}: " + ", ".join(f"`{i}`" for i in axis["ran"]))
        if axis.get("missing"):
            lines.append(
                "      - declared but not run in this record: "
                + ", ".join(f"`{i}`" for i in axis["missing"])
            )
    blocks = matrix.get("blocks") or []
    if matrix.get("thinned"):
        lines.append(
            f"    - **Deliberately non-rectangular**: {record['grid']['points']} points run of the "
            f"{matrix.get('rectangular_points')} a full cross-product of the axes above "
            "would be. The slices actually covered, and why:"
        )
    elif blocks:
        lines.append("    - Slices covered:")
    for block in blocks:
        lines.append(f"      - {block['description']} — {block['points']} point(s)")
    for description in matrix.get("empty_blocks") or []:
        lines.append(
            f"      - **{description} — 0 points**: this invocation narrowed an axis "
            "the block depends on, so the block contributed nothing."
        )
    return lines


def _methodology_lines(record: dict) -> list[str]:
    lines = ["- **Methodology / criteria / limitations**:"]
    if record["methodology"]:
        lines += [f"  - {item}" for item in record["methodology"]]
    else:
        lines.append(
            "  - N/A -- no methodology notes were provided by this testbench's "
            "manifest (`testbench/tb.json`'s `methodology` field)."
        )
    return lines


def _failures_by_corner(failures: list[dict]) -> dict[str, list[str]]:
    """``{corner-id (or "grid"): ["<measurement> <kind>=<limit> (got <value>)"]}``."""
    out: dict[str, list[str]] = {}
    for failure in failures:
        out.setdefault(failure["at"], []).append(
            f"{failure['measurement']} {failure['kind']}={_fmt(failure['limit'])} "
            f"(got {_fmt(failure['value'])})"
        )
    return out


def _point_verdict(point: dict, failures_at: dict[str, list[str]]) -> str:
    """PASS / ``FAIL — ...`` / ``ERROR — ...``, the verdict text for one point.

    The verdict is exactly as wide as the ``failures_at`` map handed in, and
    no wider: :func:`_result_lines` gives each per-topology sub-table only its
    own group's failures (see :func:`_corner_table_lines`), while
    :func:`point_verdicts` passes the unfiltered map. Factored out so that
    both callers *format* a failure the same way, character for character --
    the scope is the caller's decision, the wording is not.
    """
    problems = failures_at.get(point["corner_id"], [])
    if point["status"] != "ok":
        return f"ERROR — {point.get('message', point['status'])}"
    if problems:
        return "FAIL — " + "; ".join(problems)
    return "PASS"


def point_verdicts(tb: Testbench, results: list[PointResult]) -> dict[str, str]:
    """``{corner-id: verdict}``, aggregated over **every** check in the manifest.

    Runs the same ``summarize()`` + ``evaluate_checks()`` pipeline
    :func:`build_record` uses and formats each verdict with the same
    :func:`_point_verdict` helper the Markdown corner table uses, so a caller
    outside the Markdown-record path (``raw_measures.write_raw_measures_csv``)
    never invents its own notion of a failure or its own wording for one.

    **The scope here deliberately differs from a multi-topology record's
    per-group sub-tables.** When a manifest declares ``topology_groups``,
    :func:`_result_lines` renders one sub-table per group and narrows each
    sub-table's pass/fail column to that group's own checks -- an unrelated
    topology's FAIL would be pure noise for a reader looking at one
    sub-circuit. This function does no such narrowing: a point that fails any
    check anywhere in the manifest reads FAIL. That is the right semantics for
    its caller, whose CSV is one flat row per point with a single verdict cell
    and no per-topology sections to scope to; it answers "is this point clean
    at all?", the same question the record's *overall* status answers, rather
    than the sub-table's "is this topology clean at this point?".

    So for a manifest whose checks span more than one topology group (most of
    this repo's grouped manifests), a point can legitimately read PASS in one
    Markdown sub-table and FAIL here. Both are correct; they are different
    questions. Grid-level failures (``at == "grid"``) belong to the sweep, not
    to any point, and are excluded from every point's verdict in both
    artifacts.
    """
    measure_names = tb.measure_names
    optional_names = {n for n in measure_names if tb.is_optional(n)}
    summary = summarize(results, measure_names, optional_names)
    failures = evaluate_checks(tb.checks, results, summary)
    failures_at = _failures_by_corner(failures)
    return {
        point["corner_id"]: _point_verdict(point, failures_at)
        for point in (r.as_dict() for r in results)
    }


def _corner_table_lines(
    record: dict, measure_names: list[str], failures_at: dict[str, list[str]]
) -> list[str]:
    """One ``corner-id | <measure...> | pass/fail`` table.

    ``failures_at`` is passed in rather than derived so a per-topology table
    can be given only its own columns' failures -- an unrelated topology's
    FAIL in this table's pass/fail column would be pure noise. A point that
    failed to simulate at all is reported as ERROR in *every* table, because
    the whole point is missing, not one topology's slice of it. A replayed
    point carries a ``(replayed)`` marker on its verdict whatever that
    verdict is -- a replayed failure must be as distinguishable from a
    freshly-simulated one as a replayed pass is.
    """
    lines = [
        "  | corner-id | " + " | ".join(measure_names) + " | pass/fail |",
        "  |---|" + "---|" * (len(measure_names) + 1),
    ]
    not_measured_label = "not measured"
    for point in record["points"]:
        absent = set(point.get("not_measured") or ())
        cells = [
            not_measured_label
            if name not in point["measurements"] and name in absent
            else _fmt(point["measurements"].get(name))
            for name in measure_names
        ]
        verdict = _point_verdict(point, failures_at)
        if point.get("replayed"):
            # The marker goes on every replayed verdict, not only PASS: a
            # reader must be able to tell a replayed failure from a
            # freshly-simulated one, exactly as for a replayed pass. The
            # verdict word leads ("FAIL -- detail"), so the marker slots in
            # before the detail; PASS, which has no detail, renders exactly
            # as it did before.
            head, sep, tail = verdict.partition(" — ")
            verdict = f"{head} (replayed)" + (sep + tail if sep else "")
        lines.append(f"  | `{point['corner_id']}` | " + " | ".join(cells) + f" | {verdict} |")
    return lines


def _spread_rows(record: dict, groups: list[dict]):
    """``(topology-or-None, name, stats)`` in the order the record renders.

    Grouped records walk the groups in manifest order; anything the grouping
    never mentioned is still emitted (with no topology) at the end, so no
    measurement can fall out of the spread table.
    """
    summary = record["summary"]
    if not groups:
        for name, stats in summary.items():
            yield None, name, stats
        return
    seen: set[str] = set()
    for group in groups:
        for name in group["measures"]:
            if name in summary:
                seen.add(name)
                yield group["name"], name, summary[name]
    for name, stats in summary.items():
        if name not in seen:
            yield None, name, stats


def _spread_table_lines(record: dict, groups: list[dict]) -> list[str]:
    if groups:
        lines = [
            "  | topology | measurement | min | max | mean | spread % | limits |",
            "  |---|---|---|---|---|---|---|",
        ]
    else:
        lines = [
            "  | measurement | min | max | mean | spread % | limits |",
            "  |---|---|---|---|---|---|",
        ]
    for topology, name, stats in _spread_rows(record, groups):
        spec = record["checks"]["spec"].get(name, {})
        limits = ", ".join(
            f"{key}={_fmt(spec[key])}"
            for key in ("min", "max", "max_spread_pct", "min_spread_pct")
            if key in spec
        ) or "—"
        lead = f"| `{topology}` " if groups else ""
        if not stats.get("n"):
            # "no data" for a required measurement means the run failed; for an
            # optional one it is the *result* -- the flag never asserted -- and
            # saying so is the whole point of the optional flag.
            if stats.get("optional"):
                absent = stats.get("n_absent")
                where = f" at all {absent} completed point(s)" if absent else ""
                lines.append(
                    f"  {lead}| `{name}` | not measured{where} | | | | {limits} |"
                )
            else:
                lines.append(f"  {lead}| `{name}` | no data | | | | {limits} |")
            continue
        suffix = ""
        if stats.get("optional") and stats.get("n_absent"):
            suffix = f" (not measured at {stats['n_absent']} point(s))"
        lines.append(
            f"  {lead}| `{name}` | {_fmt(stats['min'])} (`{stats['min_at']}`) "
            f"| {_fmt(stats['max'])} (`{stats['max_at']}`) "
            f"| {_fmt(stats['mean'])}{suffix} | {_fmt(stats['spread_pct'])} | {limits} |"
        )
    return lines


def _derived_table_lines(record: dict) -> list[str]:
    """Render each campaign-supplied derived table into the record.

    These are the record's actual claim -- a setup/hold ladder reduced to two
    numbers, a window-edge table, a cross-record setup-closure join -- so they
    are rendered *before* the raw per-point table they were reduced from.
    """
    tables = record.get("derived_tables") or []
    if not tables:
        return []
    lines: list[str] = []
    for table in tables:
        caption = f"  **{table['name']}** (derived)"
        if table.get("verdict"):
            caption += f" — {table['verdict'].upper()}"
        if table.get("description"):
            caption += f" — {table['description']}"
        lines.append(caption)
        lines.append("")
        for note in table.get("notes") or []:
            lines.append(f"  {note}")
        if table.get("notes"):
            lines.append("")
        columns = table["columns"]
        lines.append("  | " + " | ".join(columns) + " |")
        lines.append("  |" + "---|" * len(columns))
        for row in table["rows"]:
            lines.append(
                "  | " + " | ".join("" if c is None else str(c) for c in row) + " |"
            )
        lines.append("")
        lines.append(f"  Full table: `{table['name']}.csv`, alongside this record's raw logs.")
        lines.append("")
    return lines


def _result_lines(record: dict) -> list[str]:
    """The record's **Result** field.

    Single-topology (the default, and every record written before
    ``topology_groups`` existed): one flat table over every measurement.
    Multi-topology: one captioned sub-table per topology, in manifest order,
    so a deck with several sub-circuits reads as several experiments instead
    of one unreadably wide table.
    """
    groups = record.get("topology_groups") or []
    failures = record["checks"]["failures"]
    failures_at = _failures_by_corner(failures)

    lines = ["- **Result**:", ""]
    lines += _derived_table_lines(record)
    if groups:
        for group in groups:
            caption = f"  **{group['name']}**"
            if group.get("description"):
                caption += f" — {group['description']}"
            own = set(group["measures"])
            lines.append(caption)
            lines.append("")
            lines += _corner_table_lines(
                record,
                list(group["measures"]),
                _failures_by_corner([f for f in failures if f["measurement"] in own]),
            )
            lines.append("")
        lines.pop()  # the shared trailer below re-opens with its own blank line
    else:
        lines += _corner_table_lines(record, list(record["measure"]), failures_at)

    # Grid-level failures are reported once for the whole record, not once per
    # topology: they are properties of the sweep, and a check naming something
    # that is not a declared measurement can only surface here.
    grid_failures = failures_at.get("grid", [])
    if grid_failures:
        lines.append("")
        lines.append("  Grid-level check failures: " + "; ".join(grid_failures) + ".")

    lines.append("")
    lines.append("  Spread across the grid:")
    lines.append("")
    lines += _spread_table_lines(record, groups)

    verdict = {"pass": "PASS", "fail": "FAIL", "error": "ERROR"}[record["status"]]
    lines.append("")
    lines.append(f"  - **Overall: {verdict}**")
    return lines


def render_record(record: dict, experiment: str) -> str:
    """Render the ratified ``records/<record-id>.md`` summary.

    Field set and order follow ``sim/README.md``: Record ID, Claim, Netlist
    provenance, Environment provenance, Corner matrix run, Methodology /
    criteria / limitations, Statistical convention, Result, Links,
    Timestamp / author, Supersedes.
    """
    record_id = record["record_id"]
    env = record["environment"]
    tb = record["testbench"]
    git = env["git"]
    pdk = env["pdk"]

    # The manifest's own directory, not the default name: an experiment that
    # carries more than one testbench (devchar-passives: a capacitor deck and
    # a resistor deck, two distinct claims) must not cite the wrong path.
    tb_dir = tb.get("directory") or TESTBENCH_DIR
    phases = tb.get("phases") or []

    def deck_path(deck: dict) -> str:
        return deck.get("netlist_path") or f"sim/{experiment}/{tb_dir}/{deck['netlist']}"

    provenance = (
        f"schematic (`{deck_path(tb)}`), "
        f"netlist SHA-256 `{tb['netlist_sha256']}`"
    )
    if phases:
        # Several decks, one record: the record has to name every deck it was
        # minted from, with its own sha256, or a reader cannot tell which
        # stimulus produced which half of the result.
        decks = "; ".join(
            f"`{p['name']}` — `{deck_path(p)}` "
            f"(SHA-256 `{p['netlist_sha256']}`)"
            for p in phases
        )
        provenance = f"{len(phases)} stimulus decks, one record: {decks}"
        if tb.get("dut"):
            provenance = (
                "schematic export(s) "
                + " + ".join(
                    f"`{d['path']}` (SHA-256 `{d['sha256']}`)" for d in tb["dut"]
                )
                + f" composed with {provenance}"
            )
        provenance += (
            f"; composed SHA-256 `{tb.get('composed_sha256')}` — this is what the "
            "netlist snapshot holds"
        )
    elif tb.get("dut"):
        # The DUT is a committed export composed in at run time, not a copy
        # pasted into the fragment -- so the record names the export it froze,
        # with its own sha256, and the snapshot is the composed pair.
        provenance = (
            "schematic export(s) "
            + " + ".join(f"`{d['path']}` (SHA-256 `{d['sha256']}`)" for d in tb["dut"])
            + f" composed with stimulus `{deck_path(tb)}` "
            f"(SHA-256 `{tb['netlist_sha256']}`); composed SHA-256 "
            f"`{tb.get('composed_sha256')}` — this is what the netlist snapshot holds"
        )
    if git["dirty"]:
        provenance += (
            f" — **taken against a dirty working tree** at commit `{git['commit']}`; "
            "not citable as a clean-tree result"
        )

    lines = [
        f"# Record {record_id}",
        "",
        f"- **Record ID**: {record_id}",
        f"- **Claim**: {record['claim'] or 'harness self-verification -- no spec or design-input claim'}",
        f"- **Netlist provenance**: {provenance}",
        "- **Environment provenance**:",
        # No pdk path / discovered_via: both are host-specific (absolute or
        # home-relative), and the variant + open_pdks revision identify the PDK.
        f"  - PDK: `{pdk.get('variant')}`, open_pdks `{pdk.get('open_pdks_version')}`",
        "  - Models: `libs.tech/ngspice/sm141064.ngspice`; `design.ngspice` included first",
        f"  - Simulator: {env['ngspice']}. Harness: sim/harness {env['harness_version']}",
        f"  - Repo commit: `{git['commit']}` ({'DIRTY' if git['dirty'] else 'clean'} tree)",
    ]
    # Host / OS / python / klt facts, exactly as klt renders them.
    lines += [f"  - {ln}" for ln in env.get("env_provenance_lines") or []]
    lines += _execution_lines(
        env.get("execution") or {},
        env.get("host") or "",
        env.get("ngspice") or "",
    )
    lines += _resume_lines(record)
    lines += _adoption_lines(record)
    lines += _corner_matrix_lines(record)
    lines += _methodology_lines(record)
    lines.append(
        "- **Statistical convention**: "
        + (record["statistical_convention"]
           or "N/A (corner-matrix claim, not a distribution claim)")
    )
    lines += _result_lines(record)
    fragments = [deck_path(p) for p in phases] or [deck_path(tb)]
    lines += [
        "- **Links**:",
        "  - Testbench: "
        + ", ".join(f"`{path}`" for path in fragments)
        + f", `sim/{experiment}/{tb_dir}/tb.json`",
        f"  - Netlist snapshot: `sim/{experiment}/{SNAPSHOT_DIR}/{record_id}.spice`",
        f"  - Raw logs: `sim/{experiment}/{CORNERS_DIR}/{record_id}/`",
    ]
    for table in record.get("derived_tables") or []:
        lines.append(
            f"  - Extracted metrics: "
            f"`sim/{experiment}/{CORNERS_DIR}/{record_id}/{table['name']}.csv`"
        )
    supersedes = record["supersedes"]
    supersedes_note = record.get("supersedes_note") or ""
    if supersedes and supersedes_note:
        supersedes_line = f"{supersedes} -- {supersedes_note}"
    else:
        supersedes_line = supersedes or "(none)"
    lines += [
        f"- **Timestamp / author**: {record['started_utc']}, {env['user']}",
        f"- **Supersedes**: {supersedes_line}",
        "",
        "---",
        "",
        "Written by `sim/run_corners.py`. Append-only: never edit or delete this",
        "file -- a re-run or correction mints a new record-id and points back here",
        "via **Supersedes** (see `sim/README.md`).",
        "",
    ]
    return "\n".join(lines)


def write_record(record: dict, experiment_dir: Path) -> Path:
    """Write ``records/<record-id>.md``; never overwrite an existing record."""
    out_dir = experiment_dir / RECORDS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{record['record_id']}.md"
    if path.exists():
        raise RecordExists(
            f"{path} already exists; records are append-only -- mint a new record-id"
        )
    _write_exclusive(path, render_record(record, experiment_dir.name))
    return path
