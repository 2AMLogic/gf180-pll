"""Off-host execution of one composed deck, via an S3 job-contract batch layer.

This is the consumer half of the "submit / wait / collect" seam an external
EDA batch execution layer leaves to the repository that owns the tool
knowledge. The layer itself runs jobs on ephemeral Spot capacity and knows
nothing about ngspice; this module knows nothing about instances, fleets, or
budgets. The whole of the contract between them is four steps and one small
document:

    1. write   s3://<bucket>/<jobs>/<job-id>/job.json  (+ inputs/)
    2. launch  <provision-script> launch --job <job-id> --apply
    3. poll    s3://<bucket>/<jobs>/<job-id>/status.json
               until state in {done, failed, timeout, interrupted}
    4. collect s3://<bucket>/<jobs>/<job-id>/outputs/

``job.json`` is a *shell-command* contract -- ``{tool, cmd, pdk_variant,
pdk_root, cores_per_job, timeout_seconds}``, everything optional but ``cmd``
-- which the layer runs with ``EDA_INPUT_DIR`` / ``EDA_OUTPUT_DIR`` /
``EDA_JOB_DIR`` and a resolved ``PDK_ROOT`` in the environment, collecting
whatever lands in ``$EDA_OUTPUT_DIR``.

Nothing here is credential-bearing or site-specific: the bucket, region,
profile, jobs prefix, and provision-script path all resolve from
configuration (``SIM_BATCH_*`` in the environment, then the ``KLT_BATCH_*``
names an installed ``klt`` already uses for the same layer, then the layer's
own env file sitting beside the provision script). An unresolvable value
raises :class:`~sim.harness.execution.BackendError` naming all three sources
rather than guessing one.

Why one job per deck
--------------------
The harness's per-point contract is the thing worth protecting: one point
that times out, fails to converge, or loses its log must degrade *that point*
and leave the other 44 intact and recorded. One fleet job per deck preserves
that exactly -- a job's ``timeout_seconds`` is the point's own ``--timeout``,
and a lost job is a lost point, not a lost grid. Concurrency then comes for
free from the fan-out the harness already has: under a batch backend
``run_grid``'s ``-j`` bounds how many *jobs are in flight*, not how many
ngspice processes run locally, so the submitting host does no simulation
work at all and ``-j`` may exceed its core count.

Relocating the deck
-------------------
``compose_deck`` writes absolute host paths for its ``.include``/``.lib``
cards, which do not exist on a job instance. Rather than teach the composer
about remote execution, this module rewrites the *composed* deck:

- a path under the resolved PDK variant directory becomes
  ``@PDK_VARIANT_DIR@/<relative>``, and the job command substitutes the
  instance's own resolved variant directory before invoking ngspice. The PDK
  is baked into the job image, so it is never uploaded.
- any other referenced file (the DUT export, the stimulus fragment) is
  uploaded to ``inputs/`` under its base name and referenced by that name;
  the job command runs ngspice from the directory those land in.

Both rewrites are content-addressed by the *deck itself* (see
``execution.deck_dependencies``), so a manifest that adds a fragment needs no
change here.

One directory per job, in both directions
-----------------------------------------
The job contract's own output names are fixed
(:data:`CONTRACT_OUTPUT_NAMES`), while the ``rundir`` the harness hands a
point is *shared* by every point of a grid unless the manifest declares
``raw_files``. So both halves of the transport are scoped to
``<rundir>/.batch-<job-id>/``: the upload stages ``job.json``/``inputs/``
there, and the download collects ``outputs/`` there -- never into the shared
rundir, where a concurrent point's download would otherwise overwrite those
contract files between this point's own download and its read of them, and
silently attribute another PVT point's log, exit code and host to this one
(#507). What the *deck* wrote is then published into the rundir, because that
is where the harness resolves a manifest's ``raw_files``.

Every transport command is bounded
----------------------------------
Each upload, launch, status read and output download runs under its own
wall-clock budget (:data:`DEFAULT_TRANSPORT_TIMEOUT_S` and siblings), and an
overrun degrades only the affected point: a failed :class:`DeckRun` naming
the job id and the stage, with whatever partial output and downloaded files
exist kept as evidence. A launch that overruns is never retried, because it
may already have submitted a job (#727).

Jobs outlive the process that submitted them
---------------------------------------------
A grid can outlast the host session that launched it, and a finished job's
outputs stay in the layer's storage after the submitter is gone. A *ledger*
(:class:`JobLedger`, ``--batch-ledger FILE``) records each job id against its
deck's run id before launch, and a later invocation collects from it instead
of paying for the point again. A ledger line is a claim, not evidence: a job is
adopted only when the ``job.json`` command and every input it was given are
byte-identical to what this invocation would upload for the same deck, and its
instance reports the PDK revision this host resolved. Only an accepted job
publishes its files. An unresolved read prevents a new submission even with
``apply`` (:meth:`BatchBackend._adopt`).

Safety: nothing is submitted without ``apply``
----------------------------------------------
Launching jobs spends real money from a shared budget. Mirroring the
execution layer's own "nothing mutates without ``--apply``" discipline, a
:class:`BatchBackend` constructed with ``apply=False`` (the CLI default for
``--backend batch``) will shape and report every job it *would* submit and
refuse to submit any of them. ``sim/run_corners.py --backend batch`` prints
that plan and exits without minting a record; ``--batch-apply`` is the
deliberate second step.
"""

from __future__ import annotations

import fcntl
import json
import logging
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from . import siminit
from .execution import BackendError, CapacityRefused, DeckRun, deck_dependencies

_LOG = logging.getLogger(__name__)

#: Placeholder the relocated deck carries in place of the submitting host's
#: PDK variant directory. Resolved on the job instance, not here.
PDK_TOKEN = "@PDK_VARIANT_DIR@"

#: Files the job command writes into ``$EDA_OUTPUT_DIR`` in addition to
#: whatever the deck itself produced.
LOG_NAME = "ngspice.log"
RC_NAME = "ngspice.rc"
HOST_NAME = "ngspice.host"
#: What the instance actually ran on: the ngspice banner, the PDK revision
#: stamp beside the resolved variant, the image manifest, CPU and thread
#: environment. Written best-effort (never fails the job) so a batch result
#: that disagrees with a local one can be attributed to a concrete image delta
#: instead of guessed at (#533).
ENV_NAME = "ngspice.env"

#: The four above, as a set. These names are fixed by the job contract, so two
#: jobs' copies of them may never share a directory -- they are collected into
#: a per-job directory and deliberately not published into a point's (possibly
#: shared) rundir. See :meth:`BatchBackend._collect`.
CONTRACT_OUTPUT_NAMES = frozenset({LOG_NAME, RC_NAME, HOST_NAME, ENV_NAME})

#: Terminal ``status.json`` states. ``interrupted`` is terminal *for one
#: submission*: the layer's own reconcile step may relaunch it, but this
#: backend reports the point rather than silently waiting forever.
TERMINAL_STATES = ("done", "failed", "timeout", "interrupted")

#: How long to wait beyond the deck's own timeout before giving up on a job
#: that never reached a terminal state. Spot capacity has to be acquired and
#: an instance booted before the deck starts, so the submitter's deadline
#: cannot be the deck's timeout alone.
DEFAULT_PROVISION_GRACE_S = 1800

DEFAULT_POLL_INTERVAL_S = 20

#: The execution layer caps how many instances it will have running at once,
#: **fleet-wide and shared with every other campaign submitting to it**, and
#: refuses a launch that would exceed it:
#:
#:     error: 9 instance(s) already running + 1 requested exceeds
#:     BATCH_MAX_CONCURRENT_INSTANCES=8
#:
#: That refusal is *transient by construction* -- the running instances are
#: finishing -- and it is not a thing a submitter can avoid by choosing its own
#: ``-j``: the ceiling counts instances this run did not launch. Matched on the
#: layer's own contract name, the same coupling :func:`_env_file_value` already
#: has, rather than on the sentence around it.
#:
#: The same applies to the layer's other capacity refusals, which clear as
#: other work finishes: the vCPU budget (``BATCH_MAX_VCPU``) and an exhausted
#: pool set (``no capacity in any of N pools``).
CAPACITY_REFUSAL_RE = re.compile(
    r"BATCH_MAX_CONCURRENT_INSTANCES|BATCH_MAX_VCPU|no capacity in any of",
    re.IGNORECASE,
)

#: Default wall-clock budget, in seconds, for re-offering a capacity-refused
#: launch before the point is given up on. It is per launch (per point), not
#: per run, and matches ``klt sim --wait-for-capacity 600``.
DEFAULT_CAPACITY_WAIT_S = 600.0

#: Wall-clock budgets for each *transport* command, in seconds (#727).
#:
#: The polling deadline in :meth:`BatchBackend.run_deck` bounds how long the
#: submitter waits for a job to reach a terminal state, but it is checked
#: *between* commands -- it cannot interrupt one. A stalled upload, launch
#: script, status read or output download therefore held a grid worker
#: forever, and ``run_grid`` waits for every worker before any record is
#: minted, so one hung socket withheld every sibling point's result. Each
#: transport command now carries its own budget:
#:
#: - :data:`DEFAULT_TRANSPORT_TIMEOUT_S` -- the job-document/inputs upload
#:   and each ``status.json`` read. Both move kilobytes.
#: - :data:`DEFAULT_LAUNCH_TIMEOUT_S` -- one invocation of the layer's launch
#:   script, which itself makes several provider API calls.
#: - :data:`DEFAULT_COLLECT_TIMEOUT_S` -- the recursive output download,
#:   which carries the deck's waveforms and so can be large.
#:
#: These are *not* the simulator's budget (``--timeout``, carried in the job
#: document and enforced on the instance) and not the provisioning grace
#: (:data:`DEFAULT_PROVISION_GRACE_S`, which bounds the wait for a terminal
#: state). They bound only how long this host waits on one command it ran.
DEFAULT_TRANSPORT_TIMEOUT_S = 300
DEFAULT_LAUNCH_TIMEOUT_S = 600
DEFAULT_COLLECT_TIMEOUT_S = 1800

#: After a timed-out command's process group is killed, how long to wait for
#: its pipes to drain before giving up on the remaining partial output.
_REAP_GRACE_S = 5.0

#: Transport stages, as they are named in a point's diagnostic detail.
STAGE_UPLOAD = "upload"
STAGE_LAUNCH = "launch"
STAGE_STATUS = "status"
STAGE_COLLECT = "collect"

#: Each attempt reads into a clean directory. Only downloads are retried here.
_LEDGER_READ_ATTEMPTS = 3

#: Default ``aws`` CLI profile name. A profile *name* is not a secret -- the
#: credential it resolves to lives in the operator's own AWS config, and a
#: host without that profile gets a clean CLI error naming it.
DEFAULT_PROFILE = "batch-runner-submit"

DEFAULT_JOBS_PREFIX = "jobs"

#: A job id is one path component of the jobs prefix, and nothing else.
JOB_ID_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*")

#: The PDK revision line the instance's ``SOURCES`` file carries.
_PDK_REVISION_RE = re.compile(r"^open_pdks\s+(\S+)\s*$", re.MULTILINE)


def _default_runner(
    argv: Sequence[str], timeout: float | None = None, **kwargs
) -> subprocess.CompletedProcess:
    """Run one transport command, capturing its output.

    **Output capture, text mode and the never-raise-on-exit-status rule are
    this function's to set, and a call site must not repeat them** -- passing
    ``capture_output``/``text``/``check`` raises ``TypeError`` (a duplicated
    or unknown keyword), which is a submission that dies *after* its inputs
    are already uploaded (#512). See the regression tests in
    ``sim/tests/test_execution_backend.py`` (``StrictRunnerSignatureTests``,
    ``DefaultRunnerTests``), which apply these keyword rules to every call
    site the submission path makes. ``timeout`` is the one keyword call sites
    are expected to pass.

    ``timeout`` (seconds, or ``None`` for unbounded) is enforced against the
    command's **whole process group**, not just its direct child. The child
    is started in a session of its own, and on expiry that session is killed
    and :class:`subprocess.TimeoutExpired` is raised carrying whatever
    stdout/stderr had arrived. ``subprocess.run``'s own ``timeout`` kills only
    the direct child, which for the launch script -- a shell script that runs
    provider CLI calls of its own -- would leave the actual stalled call
    running unobserved after this host had given up on it (#727).
    """
    argv = list(argv)
    with subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
        **kwargs,
    ) as proc:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _kill_group(proc)
            try:
                stdout, stderr = proc.communicate(timeout=_REAP_GRACE_S)
            except subprocess.TimeoutExpired:
                # A descendant that left the session still holds a pipe open.
                # Do not wait on it: report what had arrived when time ran out.
                stdout, stderr = exc.stdout, exc.stderr
                proc.kill()
            raise subprocess.TimeoutExpired(
                argv, timeout, output=stdout, stderr=stderr
            ) from None
        except BaseException:
            _kill_group(proc)
            raise
    return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)


def _kill_group(proc: subprocess.Popen) -> None:
    """Kill ``proc`` and everything in its session; never raises."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, AttributeError):
        # Already gone, or no process groups on this platform.
        try:
            proc.kill()
        except OSError:
            pass


def _text(value) -> str:
    """Partial output from a :class:`subprocess.TimeoutExpired`, as text.

    On POSIX the exception carries *bytes* even for a ``text=True`` call,
    because the partial read never reached the decoder.
    """
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


class StageTimeout(Exception):
    """One transport command exceeded its budget (#727).

    Internal to this module: :meth:`BatchBackend.run_deck` converts it into
    a failed :class:`DeckRun` for the affected point and never lets it reach
    ``run_grid``.
    """

    def __init__(self, stage: str, job_id: str, budget_s: float, stdout="", stderr=""):
        self.stage = stage
        self.job_id = job_id
        self.budget_s = budget_s
        self.stdout = _text(stdout)
        self.stderr = _text(stderr)
        super().__init__(self.describe())

    def describe(self) -> str:
        return f"job {self.job_id} {self.reason}"

    @property
    def reason(self) -> str:
        return f"{self.stage} stage timed out after {self.budget_s:g}s"


def _transport_error(proc: subprocess.CompletedProcess) -> str:
    """Only fixed categories may reach the record. stderr can contain site paths."""
    for category in ("NoSuchKey", "AccessDenied", "connection reset", "subnet"):
        if category in (proc.stderr or ""):
            return f"{category}, exit {proc.returncode}"
    return f"exit {proc.returncode}"


class _LedgerReadError(Exception):
    """A read did not establish whether the ledger job is usable."""


class _Incomplete(str):
    """Why a job that did run this deck is not preferred: an output is missing."""


def _env_file_value(path: Path, key: str) -> str:
    """Read ``KEY="value"`` out of a shell env file without sourcing it.

    The execution layer's own env file is the single source of truth for the
    bucket/region its IAM policy is bound to, so reading it is strictly
    better than re-declaring those values here -- but it is shell, and this
    is Python, so it is *parsed*, never executed.
    """
    try:
        text = path.read_text()
    except OSError:
        return ""
    pattern = re.compile(rf'^\s*(?:export\s+)?{re.escape(key)}=(.*)$', re.MULTILINE)
    match = pattern.search(text)
    if not match:
        return ""
    value = match.group(1).strip()
    # The values this reads are simple identifiers (a bucket name, a region,
    # a profile), so a conservative unquote plus trailing-comment strip is
    # enough -- and is strictly safer than sourcing the file.
    if value[:1] in ('"', "'"):
        quote = value[0]
        end = value.find(quote, 1)
        return value[1:end] if end > 0 else value[1:]
    return value.split("#", 1)[0].strip()


@dataclass(frozen=True)
class BatchConfig:
    """Everything the batch layer needs, and nothing it does not.

    Resolution order per field, most specific first: an explicit constructor
    argument, ``SIM_BATCH_<NAME>`` in the environment, ``KLT_BATCH_<NAME>``
    (the same names an installed ``klt`` resolves for this same layer, so one
    host export drives both), then the layer's own env file beside the
    provision script.
    """

    bucket: str
    region: str
    profile: str
    provision_script: Path
    jobs_prefix: str = DEFAULT_JOBS_PREFIX

    @property
    def jobs_uri_base(self) -> str:
        return f"s3://{self.bucket}/{self.jobs_prefix.strip('/')}"

    def job_uri(self, job_id: str) -> str:
        return f"{self.jobs_uri_base}/{job_id}"

    def as_dict(self) -> dict:
        """The provenance-safe subset, for a record that will be committed.

        Deliberately **not** the whole config. ``sim/`` records are committed
        evidence in a repository prepared to be public, so two fields are
        withheld on purpose:

        - ``bucket`` -- an object-store bucket name commonly embeds the
          owning account identifier, and a record does not need it to be
          reproducible: the bucket is where the *job* transited, not where
          the measurement came from, and it is configuration on the
          operator's side either way.
        - ``provision_script`` -- an absolute path on the submitting host,
          i.e. a leaked home directory, which this repo's evidence records
          must not carry.

        ``region`` stays, because "which region's capacity produced this
        evidence" is a real provenance fact and carries nothing private.
        """
        return {"region": self.region}


def _resolve(name: str, explicit: str, env_file: Path | None, env_key: str) -> str:
    if explicit:
        return explicit
    for prefix in ("SIM_BATCH_", "KLT_BATCH_"):
        value = os.environ.get(prefix + name, "").strip()
        if value:
            return value
    if env_file is not None:
        value = _env_file_value(env_file, env_key)
        if value:
            return value
    return ""


def resolve_config(
    bucket: str = "",
    region: str = "",
    profile: str = "",
    provision_script: str = "",
    jobs_prefix: str = "",
) -> BatchConfig:
    """Resolve the batch layer's configuration or say exactly what is missing."""
    script = _resolve("PROVISION_SCRIPT", provision_script, None, "")
    if not script:
        raise BackendError(
            "batch backend: no provision script. Set $SIM_BATCH_PROVISION_SCRIPT "
            "(or $KLT_BATCH_PROVISION_SCRIPT) to the execution layer's "
            "`... launch --job <id> --apply` entry point."
        )
    script_path = Path(script).expanduser()
    env_file = script_path.parent / "batch-fleet.env"

    resolved_bucket = _resolve("JOB_BUCKET", bucket, env_file, "BATCH_JOB_BUCKET")
    resolved_region = _resolve("REGION", region, env_file, "BATCH_REGION")
    resolved_profile = (
        _resolve("PROFILE", profile, env_file, "BATCH_SUBMIT_PROFILE") or DEFAULT_PROFILE
    )
    resolved_prefix = (
        _resolve("JOBS_PREFIX", jobs_prefix, env_file, "BATCH_JOBS_PREFIX")
        or DEFAULT_JOBS_PREFIX
    )

    missing = [
        label
        for label, value in (("bucket", resolved_bucket), ("region", resolved_region))
        if not value
    ]
    if missing:
        raise BackendError(
            "batch backend: could not resolve " + ", ".join(missing) + ". Tried, in "
            f"order: $SIM_BATCH_*, $KLT_BATCH_*, and {env_file}."
        )
    return BatchConfig(
        bucket=resolved_bucket,
        region=resolved_region,
        profile=resolved_profile,
        provision_script=script_path,
        jobs_prefix=resolved_prefix,
    )


class JobLedger:
    """Which job ran which deck: one JSON object per line, appended only.

    ``{"run_id": "<deck stem>", "job_id": "<id>"}`` is written before a launch.
    A second line with ``"outcome": "refused"`` records that the layer turned
    that job away, so it never ran. Other keys are ignored. A run id may appear
    more than once (a point that was resubmitted), and the newest entry is
    offered first.

    Several runs on one host may share a ledger, so the file is the only state:
    every read and append goes back to it under an advisory lock.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._read()  # refuse a malformed ledger before anything runs

    def _read(self) -> tuple[dict[str, list[str]], set[str]]:
        try:
            with self.path.open() as handle:
                fcntl.flock(handle, fcntl.LOCK_SH)
                return self._parse(handle.read())
        except FileNotFoundError:
            return {}, set()
        except OSError as exc:
            raise BackendError(f"batch backend: job ledger: {exc}") from None

    def _parse(self, text: str) -> tuple[dict[str, list[str]], set[str]]:
        """``({run id: [job id, ...]}, {refused job id, ...})``, oldest first."""
        jobs: dict[str, list[str]] = {}
        refused: set[str] = set()
        for lineno, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                run_id, job_id = entry["run_id"], entry["job_id"]
            except (ValueError, KeyError, TypeError):
                raise BackendError(
                    f"batch backend: job ledger {self.path} line {lineno} is not "
                    'a {"run_id": ..., "job_id": ...} object'
                ) from None
            if not (
                isinstance(run_id, str) and isinstance(job_id, str) and JOB_ID_RE.fullmatch(job_id)
            ):
                raise BackendError(
                    f"batch backend: job ledger {self.path} line {lineno} does "
                    "not name a run id and a job id"
                )
            jobs.setdefault(run_id, []).append(job_id)
            if entry.get("outcome") == "refused":
                refused.add(job_id)
        return jobs, refused

    @staticmethod
    def _launched(run_id: str, jobs: dict[str, list[str]], refused: set[str]) -> list[str]:
        newest_first = dict.fromkeys(reversed(jobs.get(run_id, [])))
        return [job_id for job_id in newest_first if job_id not in refused]

    def jobs_for(self, run_id: str) -> list[str]:
        """Jobs that ran or may have run ``run_id``, newest first, no repeats."""
        return self._launched(run_id, *self._read())

    def refused(self, job_id: str) -> bool:
        """Whether the layer is on record as having turned ``job_id`` away."""
        return job_id in self._read()[1]

    def append(
        self, run_id: str, job_id: str, *, outcome: str = "",
        considered: Sequence[str] | None = None,
    ) -> bool:
        """Append one entry; ``False``, writing nothing, if a peer got in first.

        ``considered`` names the jobs the caller has already ruled out. Any
        other job for ``run_id`` was added by another run since, and launching
        as well would pay for the point twice. The check and the append share
        one exclusive lock.
        """
        entry = {"run_id": run_id, "job_id": job_id}
        if outcome:
            entry["outcome"] = outcome
        with self.path.open("a+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.seek(0)
            text = handle.read()
            if considered is not None and (
                set(self._launched(run_id, *self._parse(text))) - set(considered)
            ):
                return False
            separator = "\n" if text and not text.endswith("\n") else ""
            handle.write(separator + json.dumps(entry) + "\n")
        return True


@dataclass
class JobPlan:
    """One deck, shaped for submission -- and printable without submitting."""

    job_id: str
    job_uri: str
    #: ``job.json``'s exact content.
    spec: dict
    #: ``{uploaded name: local source path}``. The relocated deck is included
    #: under its own name with a ``None`` source (its bytes are in ``deck``).
    inputs: dict[str, Path | None]
    #: The relocated deck text actually uploaded.
    deck: str
    deck_name: str
    #: The simulator init bytes uploaded as ``siminit.UPLOAD_NAME`` ("" = none
    #: staged, the negative control).
    init: str = ""

    def render(self) -> str:
        uploads = ", ".join(sorted(self.inputs))
        return (
            f"  job {self.job_id}\n"
            f"    uri     : {self.job_uri}\n"
            f"    inputs  : {uploads}\n"
            f"    timeout : {self.spec.get('timeout_seconds')}s"
            f"  cores/job: {self.spec.get('cores_per_job')}\n"
            f"    cmd     : {self.spec.get('cmd')}"
        )


class BatchBackend:
    """Run each composed deck as one job on an external batch execution layer.

    With ``apply=False`` (the default), :meth:`run_deck` can only collect
    existing jobs and raises :class:`BackendError` without a ledger. Callers
    that want a plan use :meth:`plan_deck` directly, which never touches the network.
    """

    name = "batch"

    def __init__(
        self,
        pdk_variant_dir: Path,
        pdk_variant: str,
        *,
        config: BatchConfig | None = None,
        apply: bool = False,
        cores_per_job: int = 1,
        poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
        provision_grace_s: float = DEFAULT_PROVISION_GRACE_S,
        runner=None,
        job_prefix: str = "gf180-pll-sim",
        transport_timeout_s: float = DEFAULT_TRANSPORT_TIMEOUT_S,
        launch_timeout_s: float = DEFAULT_LAUNCH_TIMEOUT_S,
        collect_timeout_s: float = DEFAULT_COLLECT_TIMEOUT_S,
        stage_init: bool = True,
        capacity_wait_s: float = DEFAULT_CAPACITY_WAIT_S,
        ledger: JobLedger | None = None,
        pdk_version: str = "",
    ) -> None:
        self.pdk_variant_dir = Path(pdk_variant_dir)
        self.pdk_variant = pdk_variant
        self.config = config if config is not None else resolve_config()
        self.apply = apply
        self.cores_per_job = cores_per_job
        self.poll_interval_s = poll_interval_s
        #: Per-launch budget for waiting out a capacity refusal.
        self.capacity_wait_s = capacity_wait_s
        #: Clock/sleep seams so the bounded wait is testable without waiting.
        self._clock = time.monotonic
        self._sleep = time.sleep
        self.provision_grace_s = provision_grace_s
        for label, value in (
            ("transport", transport_timeout_s),
            ("launch", launch_timeout_s),
            ("collect", collect_timeout_s),
        ):
            if not value or value <= 0:
                raise BackendError(
                    f"batch backend: the {label} timeout must be a positive "
                    f"number of seconds, not {value!r}; an unbounded transport "
                    "command can hold a grid worker forever (#727)."
                )
        #: Per-command budgets; see :data:`DEFAULT_TRANSPORT_TIMEOUT_S`.
        self.transport_timeout_s = transport_timeout_s
        self.launch_timeout_s = launch_timeout_s
        self.collect_timeout_s = collect_timeout_s
        self._run = runner if runner is not None else _default_runner
        self.job_prefix = job_prefix
        #: Ship the shared simulator init file (:mod:`sim.harness.siminit`)
        #: with every job; ``False`` is the no-init negative control.
        self.stage_init = stage_init
        #: Every plan this backend shaped, in submission order -- the record's
        #: audit trail of which job id ran which point.
        self.jobs: list[JobPlan] = []
        #: Job ids to collect from before submitting, and where new ones go.
        self.ledger = ledger
        #: The PDK revision an adopted job's instance must report ("" = the
        #: host could not name one, and no job can be adopted against it).
        self.pdk_version = pdk_version
        #: ``{run id: {job_id, instance_type, seconds, pdk}}`` for every point
        #: collected from the ledger -- the record's disclosure of them.
        self.adopted: dict[str, dict] = {}
        #: ``{run id: output files its manifest declares}``.
        self._declared: dict[str, tuple[str, ...]] = {}

    # -- provenance ------------------------------------------------------ #

    def describe(self) -> dict:
        return {
            "backend": self.name,
            "submitted": bool(self.apply),
            "cores_per_job": self.cores_per_job,
            **({"adopted": self.adopted} if self.ledger is not None else {}),
            **self.config.as_dict(),
        }

    def prepare(self, points: int) -> None:  # noqa: D401 - no-op hook
        """Nothing to set up: each deck carries its own job."""

    def declare_outputs(self, run_id: str, names: Sequence[str]) -> None:
        """Name the files ``run_id``'s reduction needs beyond the log.

        A ledger job that lacks one is collected only when no other job for
        the deck has them all.
        """
        self._declared[run_id] = tuple(names)

    # -- shaping (no network) -------------------------------------------- #

    def relocate(self, deck_text: str) -> tuple[str, dict[str, Path]]:
        """Rewrite a composed deck's absolute paths; return it plus uploads.

        Raises :class:`BackendError` for a dependency that is neither under
        the PDK variant directory nor a readable file -- a deck that would
        arrive at the instance with a dangling include is a worse outcome
        than a refused submission.
        """
        uploads: dict[str, Path] = {}
        replacements: dict[str, str] = {}
        variant_dir = self.pdk_variant_dir.resolve()
        for dependency in deck_dependencies(deck_text):
            path = Path(dependency)
            try:
                resolved = path.resolve()
            except OSError:  # pragma: no cover - defensive
                resolved = path
            if resolved.is_relative_to(variant_dir):
                replacements[dependency] = (
                    f"{PDK_TOKEN}/{resolved.relative_to(variant_dir).as_posix()}"
                )
                continue
            if not resolved.is_file():
                raise BackendError(
                    f"batch backend: deck references {dependency!r}, which is "
                    "neither under the PDK variant directory "
                    f"({variant_dir}) nor a readable file -- it could not be "
                    "shipped to the job instance."
                )
            name = resolved.name
            if uploads.get(name, resolved) != resolved:
                raise BackendError(
                    f"batch backend: two different files named {name!r} are "
                    f"referenced by one deck ({uploads[name]} and {resolved}); "
                    "the job contract uploads inputs flat, so their base names "
                    "must be distinct."
                )
            uploads[name] = resolved
            replacements[dependency] = name

        out: list[str] = []
        for line in deck_text.splitlines():
            for original, replacement in replacements.items():
                if original in line:
                    line = line.replace(original, replacement)
                    break
            out.append(line)
        return "\n".join(out) + "\n", uploads

    def job_command(self, deck_name: str, stage_init: bool | None = None) -> str:
        """The ``cmd`` field: resolve the PDK, run the deck, return everything.

        Deliberately never fails the *job* on a failing deck (`exit 0`): a
        non-zero ngspice exit is a property of the point, carried back in
        ``ngspice.rc`` and classified by the harness exactly as a local
        non-zero exit is. A job marked ``failed`` would instead be
        indistinguishable from a transport fault.
        """
        variant = shlex.quote(self.pdk_variant)
        deck = shlex.quote(deck_name)
        token = PDK_TOKEN
        stage_init = self.stage_init if stage_init is None else stage_init
        # The init file is installed in the directory ngspice starts from,
        # after the inputs are copied and before ngspice runs, so it is read
        # ahead of the netlist. A working-directory .spiceinit shadows any
        # ~/.spiceinit or system init on the instance; HOME is not changed.
        # A failed copy stops the job before ngspice starts: running without
        # the configuration would produce a record from the wrong state.
        install_init = (
            f'cp -f {siminit.UPLOAD_NAME} {siminit.INIT_NAME} || '
            f'{{ echo "init staging failed" > "$EDA_OUTPUT_DIR/{LOG_NAME}"; '
            f'printf 1 > "$EDA_OUTPUT_DIR/{RC_NAME}"; exit 0; }}; '
            if stage_init
            else f'rm -f {siminit.INIT_NAME}; '
        )
        init_evidence = (
            f'echo "== spiceinit"; sha256sum {siminit.INIT_NAME} 2>&1; '
            f'cat {siminit.INIT_NAME} 2>&1; '
        )
        return (
            'set -u; '
            'work="$EDA_JOB_DIR/ngspice"; mkdir -p "$work"; '
            'cp -R "$EDA_INPUT_DIR"/. "$work"/; cd "$work"; '
            f'variant_dir="${{PDK_ROOT%/}}/{variant}"; '
            f'for f in *.spice *.sp; do [ -f "$f" ] || continue; '
            f'sed -i "s|{token}|$variant_dir|g" "$f"; done; '
            f'{install_init}'
            f'ngspice -b {deck} > {LOG_NAME} 2>&1; rc=$?; '
            f'printf "%s" "$rc" > "$EDA_OUTPUT_DIR/{RC_NAME}"; '
            f'hostname > "$EDA_OUTPUT_DIR/{HOST_NAME}" 2>/dev/null || true; '
            f'{{ echo "== ngspice"; ngspice --version 2>&1 | head -12; '
            f'{init_evidence}'
            f'echo "== pdk_variant_dir $variant_dir"; '
            f'cat "$variant_dir/SOURCES" 2>&1 | head -5; '
            f'echo "== image manifest"; cat /etc/eda-batch-image.json 2>&1; '
            f'echo "== cpu"; grep -m1 "model name" /proc/cpuinfo; nproc; '
            f'echo "OMP_NUM_THREADS=${{OMP_NUM_THREADS:-<unset>}}"; }} '
            f'> "$EDA_OUTPUT_DIR/{ENV_NAME}" 2>&1 || true; '
            'find . -maxdepth 1 -type f -exec cp -f {} "$EDA_OUTPUT_DIR/" \\; ; '
            'exit 0'
        )

    def plan_deck(self, deck_path: Path, timeout_s: int) -> JobPlan:
        """Shape one deck's job without touching the network."""
        deck_text = deck_path.read_text()
        relocated, uploads = self.relocate(deck_text)
        job_id = f"{self.job_prefix}-{deck_path.stem}-{uuid.uuid4().hex[:8]}"
        inputs: dict[str, Path | None] = {deck_path.name: None}
        inputs.update(uploads)
        if self.stage_init:
            if siminit.UPLOAD_NAME in inputs:
                raise BackendError(
                    f"batch backend: a deck dependency is named "
                    f"{siminit.UPLOAD_NAME!r}, which the job contract reserves "
                    "for the simulator init file."
                )
            inputs[siminit.UPLOAD_NAME] = None
        spec = {
            "tool": "ngspice",
            "cmd": self.job_command(deck_path.name),
            "pdk_variant": self.pdk_variant,
            "cores_per_job": self.cores_per_job,
            # The layer kills the job at this budget; the deck's own timeout is
            # the point's, so they are deliberately the same number.
            "timeout_seconds": int(timeout_s),
        }
        return JobPlan(
            job_id=job_id,
            job_uri=self.config.job_uri(job_id),
            spec=spec,
            inputs=inputs,
            deck=relocated,
            deck_name=deck_path.name,
            init=siminit.INIT_TEXT if self.stage_init else "",
        )

    # -- transport ------------------------------------------------------- #

    def _aws_argv(self, *args: str) -> list[str]:
        return [
            "aws",
            "--region",
            self.config.region,
            "--profile",
            self.config.profile,
            *args,
        ]

    def _bounded(
        self, stage: str, plan: JobPlan, argv: Sequence[str], timeout_s: float
    ) -> subprocess.CompletedProcess:
        """Run one transport command under ``timeout_s``, or raise
        :class:`StageTimeout` naming the stage and the job.

        Every transport command goes through here, so none of them can be
        issued without a budget (#727).
        """
        try:
            proc = self._run(list(argv), timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            _LOG.debug("job %s %s timed out: %s", plan.job_id, stage, exc.stderr)
            raise StageTimeout(
                stage, plan.job_id, timeout_s, exc.stdout, exc.stderr
            ) from None
        if proc.returncode:
            _LOG.debug("job %s %s failed: %s", plan.job_id, stage, proc.stderr)
        return proc

    def _upload(self, plan: JobPlan, staging: Path) -> None:
        staging.mkdir(parents=True, exist_ok=True)
        (staging / "job.json").write_text(json.dumps(plan.spec, indent=2) + "\n")
        inputs_dir = staging / "inputs"
        inputs_dir.mkdir(parents=True, exist_ok=True)
        (inputs_dir / plan.deck_name).write_text(plan.deck)
        if plan.init:
            (inputs_dir / siminit.UPLOAD_NAME).write_text(plan.init)
        for name, source in plan.inputs.items():
            if source is None:
                continue
            (inputs_dir / name).write_bytes(Path(source).read_bytes())
        proc = self._bounded(
            STAGE_UPLOAD,
            plan,
            self._aws_argv(
                "s3", "cp", str(staging), plan.job_uri + "/",
                "--recursive", "--only-show-errors",
            ),
            self.transport_timeout_s,
        )
        if proc.returncode != 0:
            raise BackendError(
                f"batch backend: job {plan.job_id} upload failed ({_transport_error(proc)})"
            )

    def _launch(self, plan: JobPlan) -> None:
        # `--region`/`--profile` are passed for the same reason `_aws` passes
        # them: the resolved config is the submission's identity, and every
        # transport call must run under it. Omitting them here let the launch
        # script fall back to its OWN default profile -- its *admin*
        # provisioning identity, which a day-to-day submitting host has no
        # credential for -- and the failure was neither a permission error nor
        # a refusal but a silently empty subnet list, surfacing several layers
        # later as `only 0 subnet/AZ(s) resolved, floor is 3`. That reads as
        # "the fleet is not provisioned" when the fleet was fine and the
        # submitter had simply asked as the wrong principal (#509). The layer's
        # own env file says as much -- its admin profile "can create the bucket
        # / launch template / SG", while "day-to-day launches use
        # --profile <submit>" -- so passing the resolved profile is what the
        # contract already asked for, not a new policy.
        #
        # No subprocess keywords here: `_default_runner` already applies
        # capture_output/text/check, and repeating them made every real
        # submission die with `TypeError: subprocess.run() got multiple values
        # for keyword argument 'capture_output'` -- after `_upload` had already
        # put the job document and inputs in the bucket. Every other call site
        # passes argv alone; this one is now uniform with them.
        # A refusal that names the layer's fleet-wide concurrency ceiling is
        # waited out, not propagated. The ceiling counts instances *other*
        # campaigns launched, so no choice of `-j` here can stay under it, and
        # letting it out of this method aborted a whole grid at the first
        # refusal: a 288-point run of `sim/reference-input-contract` at `-j 24`
        # died after 118 points with 170 never submitted, because one launch
        # out of twenty-four was told to come back later (#499). Every other
        # per-point degradation in this harness follows the rule `_write_log`
        # states -- "must degrade that one point rather than raising out of
        # run_grid and discarding every other point the grid already
        # completed" -- and a transient slot shortage has even less claim to
        # abort a grid than a lost log write does.
        argv = [
            str(self.config.provision_script),
            "launch",
            "--job",
            plan.job_id,
            "--apply",
            "--region",
            self.config.region,
            "--profile",
            self.config.profile,
        ]
        #
        # Each attempt is bounded by `launch_timeout_s`. A launch that times
        # out is NOT retried, ceiling or not: the script may have submitted the
        # job (and started spending) before it stalled, and this host cannot
        # tell. The `StageTimeout` propagates to `run_deck`, which fails the
        # point and says the outcome is ambiguous (#727).
        deadline = self._clock() + self.capacity_wait_s
        attempt = 0
        while True:
            attempt += 1
            proc = self._bounded(STAGE_LAUNCH, plan, argv, self.launch_timeout_s)
            if proc.returncode == 0:
                return
            stderr = (proc.stderr or "").strip()
            if not CAPACITY_REFUSAL_RE.search(stderr):
                raise BackendError(
                    f"batch backend: launching {plan.job_id} failed "
                    f"({_transport_error(proc)})"
                )
            if self._clock() + self.poll_interval_s > deadline:
                raise CapacityRefused(
                    f"batch backend: launching {plan.job_id} was refused for "
                    f"want of capacity (a concurrency slot or vCPU budget) "
                    f"on all {attempt} attempt(s) within the "
                    f"{self.capacity_wait_s:g}s capacity-wait budget; the "
                    f"layer's fleet-wide limits are held by other work, not "
                    "by this run's -j."
                )
            self._sleep(self.poll_interval_s)

    def _status(self, plan: JobPlan, timeout_s: float | None = None) -> dict:
        """Read ``status.json`` once; ``{}`` when it cannot be read.

        Raises :class:`StageTimeout` when the read itself exceeds
        ``timeout_s`` (default :attr:`transport_timeout_s`); the polling loop
        treats that as one unanswered poll, since a status read is idempotent.
        """
        budget = self.transport_timeout_s if timeout_s is None else timeout_s
        proc = self._bounded(
            STAGE_STATUS,
            plan,
            self._aws_argv(
                "s3", "cp", plan.job_uri + "/status.json", "-", "--only-show-errors"
            ),
            budget,
        )
        if proc.returncode != 0:
            return {}
        try:
            status = json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return {}
        return status if isinstance(status, dict) else {}

    @staticmethod
    def _staging(plan: JobPlan, rundir: Path) -> Path:
        """This job's private directory under the (possibly shared) rundir.

        One directory per job id, used for both halves of the transport: the
        upload's staged ``job.json``/``inputs/``, and the download's collected
        ``outputs/``. Job ids are unique per submission, so nothing another
        point is doing can be inside it.
        """
        return rundir / f".batch-{plan.job_id}"

    def _collect(
        self, plan: JobPlan, rundir: Path
    ) -> tuple[Path, str]:
        """Download one job's outputs into a directory only that job writes.

        **The download target must be job-scoped, not the rundir itself.** A
        testbench that declares no ``raw_files`` gives every point of a grid
        the same ``rundir`` (``runner._run_phase``), points run concurrently at
        the CLI's own default ``-j``, and the job contract's output names are
        fixed (:data:`CONTRACT_OUTPUT_NAMES`). Collecting
        straight into the shared rundir therefore let one point's download
        overwrite those contract files between another point's own download
        and its read of them -- silently recording a *different* PVT point's
        ngspice log, exit code and executing host (#507). The upload side was
        already isolated this way; this is the same isolation on the way back.

        Return the directory and a record-safe failure reason (empty on
        success). A fresh submission keeps partial evidence even on failure
        (#714, #727). A ledger candidate must pass all checks before publishing.
        """
        collected = self._staging(plan, rundir) / "outputs"
        collected.mkdir(parents=True, exist_ok=True)
        argv = self._aws_argv(
            "s3",
            "cp",
            plan.job_uri + "/outputs/",
            str(collected),
            "--recursive",
            "--only-show-errors",
        )
        try:
            proc = self._bounded(STAGE_COLLECT, plan, argv, self.collect_timeout_s)
        except StageTimeout as exc:
            return collected, exc.reason
        return collected, _transport_error(proc) if proc.returncode else ""

    def _publish(self, plan: JobPlan, collected: Path, rundir: Path) -> None:
        """Copy what the *deck* produced out of the job directory into rundir.

        The harness resolves a manifest's ``raw_files`` against the point's
        ``rundir`` (``runner.capture_raw_files``), so a collected waveform has
        to arrive there for a reduction to read it -- job isolation is for the
        contract files *this module's* job command writes, not for the deck's
        own output.

        Two classes of collected file are deliberately **not** published, and
        both are about not overwriting something the harness owns:

        - the fixed contract names (:data:`CONTRACT_OUTPUT_NAMES`), which
          are already carried back in the returned :class:`DeckRun` and whose
          shared-rundir collision is the whole point of this isolation. The
          point's log is written to ``corners/<record-id>/<run-id>.log`` by the
          runner, not from here;
        - the job's own **inputs**. ``job_command`` copies every file in the
          instance's work directory to ``$EDA_OUTPUT_DIR``, so the *relocated*
          deck comes back with the instance's PDK path substituted into it --
          and for a testbench without ``raw_files`` the rundir *is* the workdir
          holding ``<run-id>.spice``, the file the record's ``deck`` field names
          as the reproduction input. Publishing it would replace a deck composed
          for this host with one naming a path that exists only on a job
          instance.

        A copy that fails is not fatal here: a declared raw file that does not
        arrive is reported as missing by the record (``raw_files_missing``),
        which is a disclosed degradation of one point rather than a lost grid.
        """
        withheld = CONTRACT_OUTPUT_NAMES | set(plan.inputs) | {siminit.INIT_NAME}
        rundir.mkdir(parents=True, exist_ok=True)
        for source in sorted(collected.rglob("*")):
            relative = source.relative_to(collected)
            if relative.as_posix() in withheld:
                continue
            destination = rundir / relative
            try:
                if source.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(source.read_bytes())
            except OSError:
                continue

    @staticmethod
    def _stage_failure(exc: StageTimeout, started: float, consequence: str) -> DeckRun:
        """A transport stage that timed out before the job could be awaited.

        Reported as an *execution failure*, not a simulator timeout: the deck
        may never have run, and ``timed_out`` would have the point's log say
        ``TIMEOUT after <--timeout>s``, which is a claim about ngspice. The
        partial transport output stays local. Only the job id, stage, budget
        and consequence go in the point's message.
        """
        return DeckRun(
            output="",
            returncode=-1,
            seconds=time.monotonic() - started,
            execution_failed=True,
            detail=f"{exc.describe()}; {consequence}",
        )

    # -- collecting a job an earlier invocation launched ------------------- #

    def _mismatch(self, plan: JobPlan, rundir: Path) -> str:
        """Why the ledger job did not run exactly ``plan``'s deck; ``""`` if it did.

        Everything that decides the result is compared as bytes: the job's
        command and resources, and the deck, DUT, fragment and init file it was
        given. Only ``timeout_seconds`` may differ, since a budget the job
        finished inside had no effect on what it computed.
        """
        given = self._staging(plan, rundir) / "submitted"
        given.mkdir(parents=True, exist_ok=True)
        for name, flags in (
            ("job.json", ()),
            ("inputs/", ("--recursive",)),
        ):
            argv = self._aws_argv(
                "s3", "cp", f"{plan.job_uri}/{name}", str(given / name),
                *flags, "--only-show-errors",
            )
            try:
                proc = self._bounded(STAGE_COLLECT, plan, argv, self.transport_timeout_s)
            except StageTimeout:
                raise _LedgerReadError(f"{name} download timed out") from None
            if proc.returncode != 0:
                raise _LedgerReadError(f"{name} download failed ({_transport_error(proc)})")
        try:
            spec = json.loads((given / "job.json").read_text())
        except (OSError, ValueError):
            raise _LedgerReadError("its job.json is unreadable") from None
        if isinstance(spec, dict):
            spec["timeout_seconds"] = plan.spec["timeout_seconds"]
        if spec != plan.spec:
            return "its job.json is not this deck's"
        inputs = given / "inputs"
        names = {p.relative_to(inputs).as_posix() for p in inputs.rglob("*") if p.is_file()}
        if names != set(plan.inputs):
            return "its inputs are different from this deck's"
        for name, source in plan.inputs.items():
            if name == plan.deck_name:
                want = plan.deck.encode()
            elif source is None:
                want = plan.init.encode()
            else:
                want = Path(source).read_bytes()
            if (inputs / name).read_bytes() != want:
                return f"its {name} differs from this tree's"
        return ""

    def _candidate(
        self, plan: JobPlan, scratch: Path, rundir: Path, timeout_s: int, started: float,
        partial: bool,
    ) -> DeckRun | str:
        """Return an accepted run or a definite rejection. Uncertain reads raise.

        ``partial`` accepts a job that lacks a declared output.
        """
        why = self._mismatch(plan, scratch)
        if why:
            return why
        run, status = self._await(
            plan, scratch, timeout_s, started,
            abandoned=lambda: self.ledger.refused(plan.job_id),
        )
        state = status.get("state")
        if state not in TERMINAL_STATES:
            if self.ledger.refused(plan.job_id):
                return "its launch was refused for want of capacity"
            raise _LedgerReadError("status polling deadline expired")
        if state != "done":
            return f"it ended {state}"
        if run.execution_failed:
            raise _LedgerReadError(run.detail.removeprefix(f"job {plan.job_id} "))
        if not run.output.strip():
            return f"missing or empty {LOG_NAME}"

        staged = self._staging(plan, scratch)
        try:
            text = (staged / "outputs" / ENV_NAME).read_text(errors="replace")
        except FileNotFoundError:
            text = ""
        except OSError:
            raise _LedgerReadError(f"could not read {ENV_NAME}") from None
        found = _PDK_REVISION_RE.search(text)
        pdk = found.group(1) if found else ""
        if not pdk or pdk != self.pdk_version:
            return (f"its instance reports PDK {pdk or 'nothing'}, "
                    f"not {self.pdk_version or 'a known revision'}")
        absent = [
            name for name in self._declared.get(Path(plan.deck_name).stem, ())
            if not (staged / "outputs" / name).is_file()
        ]
        if absent and not partial:
            return _Incomplete(f"missing declared output {', '.join(absent)}")

        # Keep the chosen job's private log and environment for provenance.
        # Replace a previous staging directory as a unit, never merge files.
        selected = self._staging(plan, rundir)
        if selected.exists():
            selected.rename(scratch / "previous")
        staged.rename(selected)
        self._publish(plan, selected / "outputs", rundir)
        try:
            seconds = float(status.get("elapsed_seconds"))
        except (TypeError, ValueError):
            seconds = 0.0
        self.adopted[Path(plan.deck_name).stem] = {
            "job_id": plan.job_id,
            "instance_type": str(status.get("instance_type") or ""),
            "seconds": seconds,
            "pdk": pdk,
        }
        return replace(run, seconds=seconds)

    def _adopt(
        self, deck_path: Path, rundir: Path, timeout_s: int, job_ids: Sequence[str]
    ) -> DeckRun | None:
        """Try newest first. Only confirmed rejections permit a paid fallback.

        A job that ran this deck but lacks a declared output is still its
        result, so the newest such job is collected once no complete one is
        found.
        """
        refusals: list[str] = []
        unresolved = False
        rundir.mkdir(parents=True, exist_ok=True)
        queue = [(job_id, False) for job_id in job_ids]
        incomplete = ""
        while queue or incomplete:
            if not queue:
                queue, incomplete = [(incomplete, True)], ""
            job_id, partial = queue.pop(0)
            plan = self.plan_deck(deck_path, timeout_s)
            plan.job_id, plan.job_uri = job_id, self.config.job_uri(job_id)
            started = time.monotonic()
            deadline = started + timeout_s + self.provision_grace_s
            for attempt in range(1, _LEDGER_READ_ATTEMPTS + 1):
                try:
                    # A recursive download can leave partial files behind even
                    # on timeout. Give each attempt an empty staging directory.
                    with tempfile.TemporaryDirectory(dir=rundir) as tmp:
                        result = self._candidate(
                            plan, Path(tmp), rundir, timeout_s, started, partial
                        )
                except _LedgerReadError as exc:
                    if (attempt < _LEDGER_READ_ATTEMPTS
                            and time.monotonic() + self.poll_interval_s < deadline):
                        self._sleep(self.poll_interval_s)
                        continue
                    unresolved = True
                    refusals.append(f"job {job_id} unresolved: {exc}")
                else:
                    if isinstance(result, DeckRun):
                        return result
                    if isinstance(result, _Incomplete):
                        incomplete = incomplete or job_id
                    refusals.append(f"job {job_id}: {result}")
                break
        if self.apply and not unresolved:
            return None
        return DeckRun(
            output="", returncode=-1, seconds=0.0, execution_failed=True,
            detail="no job in the ledger could be adopted and nothing was submitted: "
            + ("; ".join(refusals) or "the ledger names none for this deck"),
        )

    # -- the backend interface ------------------------------------------- #

    def run_deck(
        self,
        deck_path: Path,
        rundir: Path,
        timeout_s: int,
        env: Mapping[str, str] | None = None,
    ) -> DeckRun:
        """Submit, wait, collect. ``env`` is deliberately ignored.

        A local OpenMP budget divides *this* host between *this* host's
        workers (``sim/harness/omp.py``); a job instance's thread budget is
        the layer's own ``cores_per_job``/``EDA_JOB_CONCURRENCY``, so
        forwarding the submitting host's pin would misdescribe the run. The
        record says which of the two applied -- see ``report._execution_lines``.
        """
        while True:
            considered: list[str] = []
            if self.ledger is not None:
                considered = self.ledger.jobs_for(deck_path.stem)
                adopted = self._adopt(deck_path, rundir, timeout_s, considered)
                if adopted is not None:
                    return adopted
            if not self.apply:
                raise BackendError(
                    "batch backend: refusing to submit without --batch-apply. "
                    "Run `sim/run_corners.py <experiment> --backend batch` first to "
                    "print the submission plan, then re-run with --batch-apply."
                )
            plan = self.plan_deck(deck_path, timeout_s)
            self.jobs.append(plan)
            staging = self._staging(plan, rundir)
            started = time.monotonic()
            # Upload and launch are bounded per command (`_bounded`). A timeout
            # in either is a failed point, never an exception out of `run_grid`
            # (#727). Neither is retried here: a re-upload is pointless without
            # a launch, and a launch that timed out may already have submitted.
            try:
                self._upload(plan, staging)
            except StageTimeout as exc:
                return self._stage_failure(
                    exc, started, "the job was not launched"
                )
            # Recorded before the launch, because a launch that stalls may still
            # have submitted. A job another run recorded meanwhile is
            # collected instead of launching a second one.
            if self.ledger is None or self.ledger.append(
                deck_path.stem, plan.job_id, considered=considered
            ):
                break
            self.jobs.remove(plan)
            shutil.rmtree(staging, ignore_errors=True)
        try:
            self._launch(plan)
        except CapacityRefused:
            # Every attempt was turned away, so nothing is running under this
            # id and a later run may launch the point again.
            if self.ledger is not None:
                self.ledger.append(deck_path.stem, plan.job_id, outcome="refused")
            raise
        except StageTimeout as exc:
            return self._stage_failure(
                exc, started,
                "the launch outcome is unknown -- the job may have been "
                "submitted -- so it was not relaunched; check the layer for "
                f"job {plan.job_id} before resubmitting this point",
            )

        run, status = self._await(plan, rundir, timeout_s, started)
        # Fresh jobs keep partial evidence even on failure (#714, #727).
        if status.get("state") in TERMINAL_STATES:
            self._publish(plan, staging / "outputs", rundir)
        return run

    def _await(
        self, plan: JobPlan, rundir: Path, timeout_s: int, started: float,
        abandoned=lambda: False,
    ) -> tuple[DeckRun, dict]:
        """Poll one launched job and collect it without publishing any files.

        Returns the run and the last ``status.json`` document read. Polling
        stops early once ``abandoned()`` says the job will never start.
        """
        # The polling budget is the deck's own timeout plus the provisioning
        # grace, measured from submission start on the monotonic clock. Each
        # status read is bounded by the smaller of its own budget and what is
        # left of this one, and so is each sleep, so the loop cannot overrun
        # the deadline by more than one command's reap time.
        deadline = started + timeout_s + self.provision_grace_s
        state = ""
        status: dict = {}
        status_timeouts = 0
        last_status_timeout: StageTimeout | None = None
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                status = self._status(
                    plan, min(self.transport_timeout_s, remaining)
                )
            except StageTimeout as exc:
                # One unanswered poll. A status read is idempotent, so it is
                # simply re-asked until the polling budget runs out.
                status_timeouts += 1
                last_status_timeout = exc
                status = {}
            state = str(status.get("state") or "")
            if state in TERMINAL_STATES:
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0 or abandoned():
                break
            time.sleep(min(self.poll_interval_s, remaining))

        seconds = time.monotonic() - started
        host = str(status.get("instance_id") or "")

        if state not in TERMINAL_STATES:
            detail = (
                f"job {plan.job_id} never reached a terminal state "
                f"(last state {state or 'unknown'!r}) within "
                f"{timeout_s}s + {self.provision_grace_s:g}s provisioning grace"
            )
            if status_timeouts:
                detail += (
                    f"; {status_timeouts} {STAGE_STATUS} read(s) timed out, "
                    f"the last: {last_status_timeout.describe()}"
                )
            return DeckRun(
                output="",
                returncode=-1,
                seconds=seconds,
                host=host,
                timed_out=True,
                detail=detail,
            ), status

        # Read this job's own log/rc/host out of ITS OWN collect directory. A
        # concurrent point collecting into the same rundir writes only inside
        # its own `.batch-<job-id>/`, so nothing it does can reach these three
        # reads (#507).
        collected, download_error = self._collect(plan, rundir)
        log_path = collected / LOG_NAME
        log_bytes = log_path.read_bytes() if log_path.is_file() else None
        output = (log_bytes or b"").decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        host_path = collected / HOST_NAME
        if host_path.is_file():
            host = host_path.read_text().strip() or host
        rc_path = collected / RC_NAME
        try:
            returncode = int((rc_path.read_text() or "").strip())
        except (OSError, ValueError):
            returncode = -1
        # A download that exited nonzero is a known-incomplete collection: the
        # point must not read as a success just because the files that did
        # arrive happen to hold every measurement (#714). The files stay.
        collect_detail = ""
        if download_error:
            collect_detail = f"job {plan.job_id} output collection failed ({download_error})"
            if not (log_path.is_file() or rc_path.is_file()):
                collect_detail += "; no job outputs were downloaded"

        def _compose(detail: str) -> str:
            return f"{detail}; {collect_detail}" if collect_detail else detail

        if state == "timeout":
            return DeckRun(
                output=output,
                returncode=returncode,
                seconds=seconds,
                host=host,
                timed_out=True,
                detail=_compose(
                    f"job {plan.job_id} hit the layer's {timeout_s}s budget"
                ),
            ), status
        if state in ("failed", "interrupted"):
            return DeckRun(
                output=output,
                log_bytes=log_bytes,
                returncode=returncode if returncode else 1,
                seconds=seconds,
                host=host,
                execution_failed=True,
                detail=_compose(f"job {plan.job_id} ended {state}"),
            ), status
        return DeckRun(
            output=output,
            log_bytes=log_bytes,
            returncode=returncode,
            seconds=seconds,
            host=host,
            execution_failed=bool(download_error),
            detail=collect_detail or f"job {plan.job_id}",
        ), status
