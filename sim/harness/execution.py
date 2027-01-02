"""Where one composed deck's ``ngspice -b`` invocation actually runs.

Until #496 the harness had exactly one answer: a local ``subprocess.run``,
fanned out across a ``ThreadPoolExecutor`` by :func:`sim.harness.runner.run_grid`
and budgeted against the local core count by :mod:`sim.harness.omp`. That is
the right answer on a workstation and the *only* answer on a host with no
execution layer behind it -- but it is also why this repo's 45-point
closed-loop campaigns have no records: the hosts the agent fleet dispatches
onto are shared, and a 45-point closed-loop transient grid is not something
they may launch.

This module is the seam that makes "where" a choice instead of an assumption.
It is deliberately the *narrowest* seam that does the job:

- A backend is handed **one already-composed, self-contained deck** and a
  working directory, and returns what ngspice printed plus how it exited.
  Everything else -- deck composition, measurement parsing, optional/required
  classification, raw-file capture, the campaign's ``derive_point`` reduction,
  record minting, the checks -- stays exactly where it was, backend-agnostic,
  and is therefore identical whichever backend ran the point. A record minted
  through a remote backend is not a *different kind* of record.
- The deck is self-describing: ``compose_deck`` writes every dependency it has
  as an absolute ``.include``/``.lib`` path, so a backend that has to ship the
  point somewhere else can discover exactly what to ship by reading the deck,
  with no second channel from the manifest.

Per-point attribution
---------------------
:class:`DeckRun` carries ``host``: the machine that actually executed this
deck. Under the local backend that is this host for every point and the
record says so once. Under an off-host backend it varies point to point, which
is precisely the single-host assumption ``sim/README.md``'s Environment
provenance used to bake in -- so it is carried per point, from the backend
that knows it, rather than sampled once at record time from whichever host
happened to *mint* the record. See ``report._execution_lines``.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import siminit

NGSPICE = "ngspice"

#: ``.include "<path>"`` / ``.inc "<path>"`` -- the form ``compose_deck``
#: writes for the PDK's design include, the DUT export, and the stimulus
#: fragment. Quoted and unquoted are both accepted because a hand-written
#: fragment may use either, and a backend that has to relocate a deck must
#: not silently miss a dependency over a quoting style.
INCLUDE_RE = re.compile(r'^\s*\.inc(?:lude)?\s+"?([^"\s]+)"?\s*$', re.IGNORECASE)

#: ``.lib "<path>" <section>`` -- the model-library card, one per corner
#: section. The section name is not a path and is deliberately not captured.
LIB_RE = re.compile(r'^\s*\.lib\s+"?([^"\s]+)"?\s+(\S+)\s*$', re.IGNORECASE)


class BackendError(RuntimeError):
    """A backend could not run the deck for a reason that is not the deck's
    fault -- an unresolvable configuration, a transport failure, a refused
    submission. Distinct from "ngspice ran and the point failed", which is an
    ordinary :class:`DeckRun` with a non-zero ``returncode``."""


class CapacityRefused(BackendError):
    """The execution layer had no room for this deck within the wait budget.

    Nothing ran and nothing is wrong with the submission, so the runner fails
    the one point and lets the rest of the grid carry on. Any other
    :class:`BackendError` (a bad configuration, a missing credential) would
    meet every point alike and still stops the run.
    """


@dataclass(frozen=True)
class DeckRun:
    """One deck's execution, as the runner needs to see it.

    ``output`` is the combined stdout/stderr text the measurement parser reads.
    For a completed batch deck, ``log_bytes`` retains the worker's exact
    output for the per-corner record, including carriage returns.

    ``host`` names the machine that ran *this* deck. It is never inferred by
    the caller: a backend that cannot determine it reports the empty string,
    which provenance renders as "unattributed" rather than silently
    substituting the minting host.

    How the failure signals interact:

    * ``timed_out`` is its own terminal outcome (point status ``error``).
    * ``execution_failed`` is set *only* by a backend that was told, by the
      execution layer itself, that the deck's run ended unsuccessfully (the
      batch backend's ``failed`` / ``interrupted`` job states). The runner
      fails the point even when every required measurement was parsed, keeps
      those measurements and artefacts as evidence, and stops later phases.
      It is never inferred from ``returncode`` or from ``detail`` text.
    * A plain non-zero ``returncode`` with every required measurement present
      is NOT a failure by itself: ngspice's exit status is not known to be
      reliable for an absent optional measurement, so the existing
      required-measurement check remains the pass condition.
    """

    output: str
    returncode: int
    seconds: float
    host: str = ""
    timed_out: bool = False
    #: Free-text detail a backend wants preserved on an unsuccessful run
    #: (a job id, a status document's own message). Surfaced in the point's
    #: ``message`` so a failed remote point is diagnosable from the record.
    detail: str = ""
    #: The execution layer reported a terminal failure for this deck. See the
    #: class docstring for how this differs from ``returncode``.
    execution_failed: bool = False
    log_bytes: bytes | None = None


def deck_dependencies(deck_text: str) -> list[str]:
    """Every file path ``deck_text`` names in a ``.include``/``.lib`` card.

    Order-preserving and de-duplicated. This is what a relocating backend has
    to ship alongside the deck; a backend that runs in place ignores it.

    Only *paths* are returned -- a ``.lib``'s section name is a selector
    inside the named file, not a second file.
    """
    seen: dict[str, None] = {}
    for line in deck_text.splitlines():
        match = INCLUDE_RE.match(line)
        if match:
            seen.setdefault(match.group(1), None)
            continue
        match = LIB_RE.match(line)
        if match:
            seen.setdefault(match.group(1), None)
    return list(seen)


def _text_of(stream: str | bytes | None) -> str:
    """A captured stream as text; absent -> ``""``, bad UTF-8 -> replacement.

    ``TimeoutExpired`` carries bytes even under ``text=True`` on some Python
    versions, and a kill can truncate a multibyte sequence mid-character.
    """
    if stream is None:
        return ""
    if isinstance(stream, bytes):
        return stream.decode("utf-8", errors="replace")
    return stream


def _timeout_output(stdout: str | bytes | None, stderr: str | bytes | None) -> str:
    """Partial output of a timed-out run, joined like a completed run's."""
    out, err = _text_of(stdout), _text_of(stderr)
    if not out and not err:
        return ""
    return out + "\n" + err


class LocalBackend:
    """``ngspice -b <deck>`` as a child process of this harness.

    Byte-for-byte the invocation every committed record was taken through:
    same argv, same ``cwd``, same ``capture_output``/``text``, same
    ``stdout + "\\n" + stderr`` join, same ambient-environment rule (an empty
    ``env`` override passes ``env=None`` rather than a reconstructed
    ``os.environ``, which is not equivalent on every libc). Nothing about the
    local path changed when this seam was introduced, and nothing about it
    should: it is the reference behaviour every other backend is compared to.
    """

    name = "local"

    def __init__(self, executable: str = NGSPICE, *, stage_init: bool = True) -> None:
        self.executable = executable
        #: Stage the shared simulator init file (:mod:`sim.harness.siminit`)
        #: in the run directory before ngspice starts. ``False`` is the
        #: negative control that exposes the no-init state split.
        self.stage_init = stage_init

    def describe(self) -> dict:
        return {"backend": self.name}

    def prepare(self, points: int) -> None:  # noqa: D401 - no-op hook
        """Nothing to set up for a local run."""

    def run_deck(
        self,
        deck_path: Path,
        rundir: Path,
        timeout_s: int,
        env: Mapping[str, str] | None = None,
    ) -> DeckRun:
        child_env = {**os.environ, **env} if env else None
        started = time.monotonic()
        if self.stage_init:
            # Before the child exists, so the init file is in place when
            # ngspice reads the netlist. A working-directory .spiceinit
            # shadows ~/.spiceinit; no HOME or user file is touched.
            siminit.stage(rundir)
        try:
            proc = subprocess.run(
                [self.executable, "-b", str(deck_path)],
                capture_output=True,
                text=True,
                timeout=timeout_s,
                cwd=rundir,
                check=False,
                env=child_env,
            )
        except subprocess.TimeoutExpired as exc:
            # Whatever the child wrote before the kill is the only evidence of
            # why it was slow; keep it rather than discarding it.
            return DeckRun(
                output=_timeout_output(exc.stdout, exc.stderr),
                returncode=-1,
                seconds=time.monotonic() - started,
                host=socket.gethostname(),
                timed_out=True,
            )
        return DeckRun(
            output=proc.stdout + "\n" + proc.stderr,
            returncode=proc.returncode,
            seconds=time.monotonic() - started,
            host=socket.gethostname(),
        )


#: ngspice's own closing banner -- ``ngspice-46 done`` -- printed by the binary
#: that actually ran the deck. This is the only statement of the simulator
#: version that travels *with* the measurement: everything else the harness
#: knows about ``ngspice`` was resolved on the submitting host, which under an
#: off-host backend never ran the deck at all (#509).
SIMULATOR_RE = re.compile(r"^\s*(ngspice-\d+)\s+done\s*$", re.IGNORECASE | re.MULTILINE)


#: ngspice's "Using <name> as Direct Linear Solver" line, printed once per
#: invocation by the binary that actually ran the deck. The solver is a
#: *property of the run*, not of the deck: the same netlist takes a different
#: DC homotopy path under SPARSE 1.3 than under KLU, and
#: ``sim/BATCH-IMAGE-DIAGNOSIS-2026-10-08.md`` (Addendum 7) measured that on
#: this repo's closed-loop deck -- 204 of 414 initial-solution node values
#: differ between the two. So a record that does not say which solver ran
#: cannot support a cross-backend comparison (#755).
SOLVER_RE = re.compile(
    r"^\s*Using\s+(.+?)\s+as\s+Direct\s+Linear\s+Solver\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def solver_of(output: str) -> str:
    """The direct linear solver that produced ``output``, or ``""`` if unstated.

    Reads the *last* such line, for the same reason :func:`simulator_of` reads
    the last banner: a transport that concatenates streams, or a backend that
    retries, may carry more than one, and the run that produced the
    measurements is the last one.

    Abstains rather than guessing. An empty string means "this output does not
    name a solver", which provenance renders as unattributed -- never as
    whatever the submitting host's own build would have defaulted to, which
    under an off-host backend never ran the deck at all.
    """
    found = SOLVER_RE.findall(output or "")
    return found[-1].strip() if found else ""


def simulator_of(output: str) -> str:
    """The ngspice version that produced ``output``, or ``""`` if it did not say.

    Reads the *last* banner in the text: a deck's output is one invocation, but
    a transport that concatenates stdout and stderr (or a future backend that
    retries) may carry more than one, and the run that produced the
    measurements is the last one.

    Abstains rather than guessing. An empty string means "this output does not
    name a simulator", which provenance renders as unattributed -- never as the
    recording host's own version, which is exactly the substitution this
    function exists to stop.
    """
    found = SIMULATOR_RE.findall(output or "")
    return found[-1].lower() if found else ""


@dataclass
class HostTally:
    """Which hosts ran a grid's points, and how many each ran.

    Assembled from the per-point ``host`` fields rather than from the backend,
    so it reports what actually happened (including points a backend could not
    attribute) instead of what was intended.

    Also used, unchanged, to tally the **executing simulator** per point
    (:func:`simulator_of`): the question has the identical shape -- "which
    distinct values ran how many points, and how many were unattributed" --
    and giving it a second, near-identical class would only invite the two to
    drift apart.
    """

    counts: dict[str, int] = field(default_factory=dict)

    def add(self, host: str) -> None:
        key = host or ""
        self.counts[key] = self.counts.get(key, 0) + 1

    @property
    def distinct(self) -> int:
        """Number of *named* hosts. Unattributed points are not a host."""
        return len([h for h in self.counts if h])

    def as_dict(self) -> dict:
        """``{host: points}``, unattributed points under the empty key."""
        return dict(sorted(self.counts.items()))
