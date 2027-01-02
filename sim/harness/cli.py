"""Command line front end: ``python3 sim/run_corners.py <testbench> [...]``."""

from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys
import time
from pathlib import Path

from . import HARNESS_VERSION, corners as corners_mod, report, runner, testbench as tb_mod
from . import artifacts as artifacts_mod
from . import batch as batch_mod
from . import derived as derived_mod
from . import execution as execution_mod
from . import moscap_probe
from . import omp
from . import raw_measures as raw_measures_mod
from .pdk import PdkNotFound, find_pdk
from .runner import NgspiceMissing

REPO_ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = REPO_ROOT / "sim"

EXIT_OK = 0
EXIT_CHECK_FAILED = 1
EXIT_SIM_ERROR = 2
EXIT_ENVIRONMENT = 3


def _has_manifest(candidate: Path) -> bool:
    if candidate.is_file() and candidate.name == tb_mod.MANIFEST_NAME:
        return True
    if (candidate / tb_mod.MANIFEST_NAME).is_file():
        return True
    return (candidate / tb_mod.TESTBENCH_DIRNAME / tb_mod.MANIFEST_NAME).is_file()


def _resolve_tb_path(argument: str) -> Path:
    """Accept an experiment slug, an experiment dir, or a testbench dir."""
    candidates = [Path(argument), SIM_DIR / argument]
    for candidate in candidates:
        if _has_manifest(candidate):
            return candidate
    raise FileNotFoundError(
        f"no experiment {argument!r}; tried: "
        + ", ".join(str(c) for c in candidates)
        + ".\nAvailable: "
        + ", ".join(p.name for p in tb_mod.discover(SIM_DIR))
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_corners.py",
        description="Run a testbench across the gf180mcu PVT corner grid.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python3 sim/run_corners.py harness-selftest\n"
            "  python3 sim/run_corners.py harness-selftest --corners typical --temps 27 \\\n"
            "      --subset-reason 'debugging convergence, not evidence'\n"
            "  python3 sim/run_corners.py harness-selftest --corner-set full -j 8\n"
            "  python3 sim/run_corners.py divider-ratio --axis n=n64 --axis rate=f200 \\\n"
            "      --subset-reason 'retiming worst case only'\n"
            "  python3 sim/run_corners.py divider-ratio \\\n"
            "      --join dff=divider-ratio/corners/<record-id>/dff_setup_hold.csv\n"
            "  python3 sim/run_corners.py period-jitter-band-top --backend batch\n"
            "  python3 sim/run_corners.py period-jitter-band-top --backend batch \\\n"
            "      --batch-apply -j 12\n"
            "  python3 sim/run_corners.py --list\n"
            "  python3 sim/run_corners.py --check-env\n"
            "  python3 sim/run_corners.py --check-env vco-tuning-range\n"
        ),
    )
    parser.add_argument(
        "testbench",
        nargs="?",
        metavar="EXPERIMENT",
        help="experiment slug under sim/ (i.e. sim/<slug>/testbench/tb.json); "
        "with --check-env, an optional experiment for a precise "
        "per-campaign verdict instead of the generic one (#268)",
    )
    parser.add_argument("--list", action="store_true", help="list testbenches and corners")
    parser.add_argument(
        "--check-env",
        action="store_true",
        help="report ngspice / PDK availability and exit; warns (not a hard "
        "block) if the resolved ngspice fails this repo's moscap capability "
        "probe -- known-bad for campaigns instantiating the PDK's nonlinear "
        "moscap family with an 'm=' multiplier (#153, #926) -- pass "
        "EXPERIMENT for a DUT-aware verdict",
    )
    parser.add_argument(
        "--print-env",
        action="store_true",
        help="print shell exports for the resolved PDK (used by sim/env.sh)",
    )
    parser.add_argument(
        "--corners",
        nargs="+",
        metavar="NAME",
        help="explicit corner or corner-set names (overrides the manifest)",
    )
    parser.add_argument(
        "--corner-set",
        choices=sorted(corners_mod.CORNER_SETS),
        help="shorthand for --corners <set>",
    )
    parser.add_argument(
        "--temps",
        nargs="+",
        type=float,
        metavar="C",
        help="temperatures in degrees C (overrides the manifest)",
    )
    parser.add_argument(
        "--supply",
        type=float,
        metavar="V",
        help="nominal supply in volts (overrides the manifest)",
    )
    parser.add_argument(
        "--supply-tol",
        type=float,
        metavar="FRAC",
        help="supply tolerance as a fraction, e.g. 0.10 (0 disables the V axis)",
    )
    parser.add_argument(
        "--axis",
        action="append",
        default=[],
        metavar="NAME=ID[,ID...]",
        help="restrict an extra sweep axis declared in the manifest's 'sweeps' to "
        "the named point ids (repeatable); a run thinned this way is a PVT/axis "
        "subset and needs --subset-reason or --no-write like any other",
    )
    parser.add_argument(
        "--join",
        action="append",
        default=[],
        metavar="ALIAS=PATH",
        help="supply or override a derived-metric join input: a CSV written by "
        "another record, path relative to sim/ (repeatable)",
    )
    parser.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=0,
        help="parallel ngspice runs; under --backend batch this bounds how "
        "many off-host jobs are in flight at once, not how many local "
        "processes, so it may exceed the local core count",
    )
    parser.add_argument(
        "--backend",
        choices=("local", "batch"),
        default="local",
        help="where each point's ngspice invocation runs (sim/harness/"
        "execution.py). 'local' is this host, exactly as before. 'batch' "
        "dispatches one job per point to an external batch execution layer "
        "and, without --batch-apply, only PRINTS the submission plan and "
        "exits without running or recording anything",
    )
    parser.add_argument(
        "--batch-apply",
        action="store_true",
        help="with --backend batch, actually submit the planned jobs. "
        "Launching jobs spends from a shared budget, so submission is a "
        "deliberate second step, never the default",
    )
    parser.add_argument(
        "--batch-cores-per-job",
        type=int,
        default=1,
        help="cores requested per off-host job (--backend batch); one "
        "closed-loop transient point is a single ngspice process, so the "
        "default is 1",
    )
    parser.add_argument(
        "--batch-transport-timeout",
        type=float,
        default=batch_mod.DEFAULT_TRANSPORT_TIMEOUT_S,
        metavar="SECONDS",
        help="(--backend batch) budget for each job upload and each "
        "status read on this host; a stalled one fails or re-polls that "
        "point instead of holding the grid (default %(default)gs)",
    )
    parser.add_argument(
        "--batch-launch-timeout",
        type=float,
        default=batch_mod.DEFAULT_LAUNCH_TIMEOUT_S,
        metavar="SECONDS",
        help="(--backend batch) budget for one invocation of the layer's "
        "launch script. A launch that exceeds it fails its point and is "
        "never relaunched, since it may already have submitted "
        "(default %(default)gs)",
    )
    parser.add_argument(
        "--batch-collect-timeout",
        type=float,
        default=batch_mod.DEFAULT_COLLECT_TIMEOUT_S,
        metavar="SECONDS",
        help="(--backend batch) budget for downloading one job's outputs; "
        "files that arrived before it expired are kept, but the point "
        "fails (default %(default)gs)",
    )
    parser.add_argument(
        "--batch-wait-for-capacity",
        type=float,
        default=batch_mod.DEFAULT_CAPACITY_WAIT_S,
        metavar="SECONDS",
        help="(--backend batch) how long to keep re-offering a launch the "
        "layer refused for want of capacity (instance ceiling, vCPU budget, "
        "no pool with room) before failing that point. The budget is per "
        "launch, not per run (default %(default)gs)",
    )
    parser.add_argument(
        "--batch-ledger",
        default="",
        metavar="FILE",
        help="(--backend batch) JSON-lines file mapping each deck's run id to the "
        "job that ran it. A listed job is collected instead of resubmitted "
        "when its command, inputs and PDK revision are identical to this "
        "run's; new submissions are appended to it. Without --batch-apply "
        "the run only collects: nothing is submitted and a point with no "
        "such job is recorded as failed",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=runner.DEFAULT_TIMEOUT_S,
        help="per-point ngspice timeout in seconds",
    )
    parser.add_argument(
        "--claim",
        default="",
        help="spec line or design-input question this run substantiates, e.g. "
        "'spec/pll.md#lock-time' or '#4 -> #8: ...' (overrides the manifest's 'claim')",
    )
    parser.add_argument(
        "--supersedes",
        default="",
        metavar="RECORD_ID",
        help="prior record-id this record corrects or replaces",
    )
    parser.add_argument(
        "--supersedes-note",
        default="",
        metavar="TEXT",
        help="free-text qualifier for --supersedes stating which part of the "
        "predecessor is superseded, e.g. 'switching-timing half only' -- "
        "rendered as '**Supersedes**: <id> -- <note>' (see sim/README.md's "
        "per-bench supersession scoping); ignored if --supersedes is not set",
    )
    parser.add_argument(
        "--statistical-convention",
        default="",
        metavar="TEXT",
        help="N samples / sigma level, for distribution (Monte Carlo) claims",
    )
    parser.add_argument(
        "--subset-reason",
        default="",
        metavar="TEXT",
        help="why this run is not the full mandated PVT matrix; required before "
        "a subset run may be recorded as evidence",
    )
    parser.add_argument(
        "--resume",
        default="",
        metavar="RECORD_ID",
        help="re-adopt this experiment's interrupted reservation and replay "
        "its completed points from corners/<record-id>/ instead of "
        "re-simulating them; only an 'interrupted' reservation may be "
        "resumed (a live peer, a published record, another host's "
        "reservation or an unreadable ownership file is refused, naming the "
        "state), and this invocation's grid must match the one the "
        "reservation was taken for. Composes with --backend batch "
        "--batch-apply, --supersedes/--supersedes-note and --artifact-store; "
        "refused with --no-write (no evidence reservation exists to resume)",
    )
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="run but do not record evidence (debugging only)",
    )
    parser.add_argument(
        "--artifact-store",
        action="store_true",
        help="store the run's raw output (per-corner logs, raw_measures.csv, "
        "retained raw files) with sim/lib/artifact-put.sh and commit only its "
        "manifest; each completed point's raw logs are also banked in the "
        "store as it finishes (keyed by the grid fingerprint), so a later run "
        "on any host with an identical log-only grid adopts them instead of "
        "re-simulating. Points declaring raw files run afresh since the per-point "
        "store lacks those files. Fails closed -- before dispatching and before any "
        "record is published -- when the broker is unreachable (needs "
        "$KLT_ARTIFACT_BROKER; ignored with --no-write)",
    )
    parser.add_argument("--quiet", action="store_true", help="only print the summary")
    parser.add_argument("--version", action="version", version=f"gf180-pll harness {HARNESS_VERSION}")
    return parser


def cmd_list() -> int:
    print("Experiments (sim/<slug>/testbench/tb.json):")
    for directory in tb_mod.discover(SIM_DIR):
        try:
            tb = tb_mod.load(directory)
            print(f"  {directory.name:<20} {tb.description or tb.name}")
        except Exception as exc:  # noqa: BLE001 - surface bad manifests, keep listing
            print(f"  {directory.name:<20} !! {exc}")
    print("\nCorner sets:")
    for name, members in sorted(corners_mod.CORNER_SETS.items()):
        print(f"  {name:<20} {', '.join(members)}")
    print("\nCorners:")
    for name, corner in corners_mod.CORNERS.items():
        print(f"  {name:<20} {corner.description}")
        print(f"  {'':<20} sections: {' '.join(corner.sections)}")
    return EXIT_OK


def _ngspice_pin_report() -> str:
    """One line on ``sim/lib/simenv.sh``'s pinned-binary discipline (#259):
    whether the pin ($SIM_NGSPICE_BIN, default ``~/.local/bin/ngspice``)
    exists, and whether it -- not some other PATH entry -- is what actually
    resolved. ``simenv.sh`` is bash, not importable from here, so this
    replicates its ``SIM_NGSPICE_BIN`` override precedence rather than
    sourcing it (#268)."""
    pin_override = os.environ.get("SIM_NGSPICE_BIN")
    pin_path = Path(pin_override) if pin_override else Path.home() / ".local" / "bin" / "ngspice"
    resolved = runner.ngspice_executable()
    pin_exists = pin_path.is_file()
    if resolved is None:
        return f"  pin     : {pin_path} ({'present' if pin_exists else 'absent'}); ngspice not found on PATH"
    if pin_exists and Path(resolved).resolve() == pin_path.resolve():
        return f"  pin     : {pin_path} (resolved -- matches sim/lib/simenv.sh's #259 pin)"
    if pin_exists:
        return (
            f"  pin     : {pin_path} exists but PATH resolved {resolved} instead -- "
            "a plain --check-env run does not apply simenv.sh's PATH prepend; "
            "see sim/lib/simenv.sh's #259 pinned-binary discipline"
        )
    return (
        f"  pin     : {pin_path} not found (set SIM_NGSPICE_BIN to override) -- "
        f"resolved {resolved} from PATH instead; see sim/lib/simenv.sh's #259 "
        "pinned-binary discipline"
    )


def _moscap_probe_verdict() -> tuple[bool | None, str | None]:
    """The moscap capability verdict for ``--check-env``, plus a note when it
    is inconclusive.

    The probe needs the PDK, which ``--check-env`` otherwise resolves *after*
    ngspice; a PdkNotFound here is reported as "could not tell" rather than
    failing the check -- the PDK report block below still prints its own
    MISSING line, so this helper deliberately leaves that reporting alone.
    """
    try:
        pdk = find_pdk()
    except PdkNotFound as exc:
        return None, (
            "moscap capability probe could not run: no gf180mcu PDK found "
            f"({exc.args[0].splitlines()[0]})"
        )
    loads = moscap_probe.nonlinear_moscap_loads(pdk)
    if loads is None:
        return None, (
            "moscap capability probe was inconclusive (a probe timeout, or "
            "output that carried neither the success marker nor the failure "
            "signature) -- this check could not tell whether this ngspice "
            "expands the PDK's nonlinear moscap family cleanly"
        )
    return loads, None


def cmd_check_env(experiment: str | None = None) -> int:
    status = EXIT_OK
    try:
        version = runner.ngspice_version()
        # #153/#926: whether the resolved binary expands the PDK's
        # nonlinear-capacitance moscap family cleanly is a *capability*,
        # decided by a probe deck, not by the version token (the patched
        # ngspice-47 point build prints the same banner as the broken one).
        # Warn only when the probe actually fails; say "could not tell" when
        # it is inconclusive; never hard-block (a host whose only build
        # fails the probe can still attempt a run and see the real error).
        # If an experiment was given, prefer the DUT-aware warning for a
        # precise per-campaign verdict; otherwise (or when the experiment
        # could not be resolved) fall back to the generic advisory.
        loads, probe_note = _moscap_probe_verdict()
        warning = None
        if experiment:
            try:
                tb_path = _resolve_tb_path(experiment)
                tb = tb_mod.load(tb_path)
                sources = tuple(tb.dut) + tuple(phase.netlist for phase in tb.run_phases)
                warning = runner.nonlinear_moscap_ngspice47_warning(version, sources, loads)
            except FileNotFoundError as exc:
                print(f"  (could not resolve {experiment!r} for a DUT-aware check: {exc})")
        if warning is None:
            warning = runner.ngspice47_advisory(version, loads)
        if warning:
            print(f"ngspice : WARN  {version}")
            print(f"  {warning}")
        else:
            print(f"ngspice : OK   {version}")
            if probe_note:
                print(f"  ({probe_note})")
        print(_ngspice_pin_report())
    except NgspiceMissing as exc:
        print(f"ngspice : MISSING\n{exc}")
        status = EXIT_ENVIRONMENT
    try:
        pdk = find_pdk()
        print(f"PDK     : OK   {pdk.path} (open_pdks {pdk.version}, via {pdk.source})")
        print(f"  models: {pdk.model_lib}")
        print(f"  xschem: {pdk.xschem_dir}")
    except PdkNotFound as exc:
        print(f"PDK     : MISSING\n{exc}")
        status = EXIT_ENVIRONMENT
    return status


def cmd_print_env() -> int:
    """Emit shell exports so xschem/ngspice see the same PDK the harness picked."""
    try:
        pdk = find_pdk()
    except PdkNotFound as exc:
        print(f"# gf180mcu PDK not found\n# {exc.args[0].splitlines()[0]}", file=sys.stderr)
        return EXIT_ENVIRONMENT
    library_path = ":".join(
        str(p)
        for p in [REPO_ROOT / "design"]
        + [d / tb_mod.TESTBENCH_DIRNAME for d in tb_mod.discover(SIM_DIR)]
    )
    print(f'export PDK_ROOT="{pdk.path.parent}"')
    print(f'export PDK="{pdk.variant}"')
    print(f'export GF180_PDK_PATH="{pdk.path}"')
    print(f'export GF180_PDK_ROOT="{pdk.path}"')
    print(f'export GF180_MODELS="{pdk.ngspice_dir}"')
    print(f'export XSCHEM_USER_LIBRARY_PATH="{library_path}"')
    return EXIT_OK


def parse_key_value(entries: list[str], flag: str) -> dict[str, str]:
    """``["a=b", "c=d"]`` -> ``{"a": "b", "c": "d"}``, for ``--axis`` / ``--join``."""
    out: dict[str, str] = {}
    for entry in entries or []:
        if "=" not in entry:
            raise ValueError(f"{flag} expects NAME=VALUE, got {entry!r}")
        key, _, value = entry.partition("=")
        key = key.strip()
        if not key or not value.strip():
            raise ValueError(f"{flag} expects NAME=VALUE, got {entry!r}")
        out[key] = value.strip()
    return out


def parse_axis_filters(entries: list[str]) -> dict[str, list[str]]:
    """``--axis n=n04,n64`` -> ``{"n": ["n04", "n64"]}``."""
    return {
        name: [i for i in value.split(",") if i]
        for name, value in parse_key_value(entries, "--axis").items()
    }


def build_derived_tables(tb, results, join_args: list[str], planned=()) -> list:
    """Run the campaign's ``derive_tables()``, if the manifest declares any.

    Join inputs come from the manifest's ``derived.joins`` map, overridden per
    invocation by ``--join alias=path``: a cross-record join names *another
    record's* CSV, and a committed manifest cannot know which record id a given
    run is being closed against.

    Each point's own ``raw_files`` are carried through onto its ``PointView``
    as well, so a whole-run reduction over per-point waveforms (a jitter table,
    a family of I-V curves) can reach them the same way ``derive_point`` does.
    Nothing deletes the run's work directory, so the scratch copies are still
    on disk here, after every point has run.

    ``params`` is assembled exactly as :func:`runner._point_view` assembles it
    for ``derive_point`` -- the manifest's top-level ``params`` first, then the
    point's own values over the top. Both hooks must see the same mapping: a
    reduction that reads a shared constant (a deck's internal supply sweep
    ``vs1..vs7``, a ripple amplitude ``arip``) has no way to tell which hook it
    is running in, and silently reading ``{}`` there does not fail loudly -- it
    yields an empty curve or a zero-valued constant that then propagates into a
    committed record as "no shared point" or "0 mV". Keep the two in step.
    """
    spec = getattr(tb, "derived", None)
    if spec is None or not spec.tables:
        return []
    wanted = dict(spec.joins)
    wanted.update(parse_key_value(join_args, "--join"))
    joins = {}
    for alias, rel in wanted.items():
        path = Path(rel)
        if not path.is_absolute():
            path = SIM_DIR / rel
        joins[alias] = derived_mod.read_join_csv(alias, path)
    points, failed_points = [], []
    for result in results:
        point = result.point
        succeeded = result.status == "ok"
        measured = succeeded or (
            result.status == "failed" and result.phases and result.phases[-1].measurement_failure_only
        )
        entry = derived_mod.PointView(
            corner=point.corner.name,
            corner_id=point.corner_id,
            temp_c=point.temp_c,
            vdd=point.vdd,
            axes=point.axes,
            params={**{str(k): str(v) for k, v in tb.params.items()}, **point.params},
            measurements=dict(result.measurements) if measured else {},
            raw_files=dict(result.raw_files) if succeeded else {},
        )
        (points if succeeded else failed_points).append(entry)
    view = derived_mod.RunView(
        experiment=tb.experiment,
        measure_names=tuple(tb.measure_names),
        points=tuple(points),
        joins=joins,
        failed_points=tuple(failed_points),
        planned_ids=tuple(point.corner_id for point in planned),
    )
    return derived_mod.derive_run_tables(spec, view)


def build_backend(args: argparse.Namespace, pdk):
    """The execution backend this invocation asked for.

    Constructed once per run and handed to ``runner.run_grid``, so every
    point of a record goes through the same backend and the record's
    ``execution.backend`` field cannot disagree with what actually ran.
    """
    if args.backend == "local":
        return execution_mod.LocalBackend()
    return batch_mod.BatchBackend(
        pdk_variant_dir=pdk.path,
        pdk_variant=pdk.variant,
        apply=bool(args.batch_apply),
        cores_per_job=args.batch_cores_per_job,
        transport_timeout_s=args.batch_transport_timeout,
        launch_timeout_s=args.batch_launch_timeout,
        collect_timeout_s=args.batch_collect_timeout,
        capacity_wait_s=args.batch_wait_for_capacity,
        ledger=(
            batch_mod.JobLedger(Path(args.batch_ledger)) if args.batch_ledger else None
        ),
        pdk_version=pdk.version,
    )


def print_batch_plan(tb, pdk, points, workdir, backend, timeout_s) -> int:
    """Shape every point's job and print it. Submits nothing, records nothing.

    This is the first half of ``--backend batch``: the deliberate look before
    the leap that the execution layer's own "nothing mutates without --apply"
    discipline asks for. It composes the decks (locally, cheaply -- deck
    composition never runs a simulator) and relocates each one, so a broken
    dependency or a name collision surfaces here rather than after 45
    submissions.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    plans = []
    for point in points:
        for phase in tb.run_phases:
            run_id = phase.run_id(point.corner_id)
            deck_path = workdir / f"{run_id}.spice"
            deck_path.write_text(runner.compose_deck(tb, pdk, point, phase))
            plans.append((run_id, backend.plan_deck(deck_path, timeout_s)))

    print()
    print(f"batch submission plan: {len(plans)} job(s), one per composed deck")
    print("  NOTHING IS SUBMITTED AND NO RECORD IS MINTED -- re-run with "
          "--batch-apply to submit.")
    print()
    first_id, first = plans[0]
    print(f"first job ({first_id}), in full:")
    print(first.render())
    print()
    print("uploaded inputs are identical in shape for every job: "
          + ", ".join(sorted(first.inputs)))
    print()
    print("every job:")
    for run_id, plan in plans:
        print(f"  {run_id:<32} -> {plan.job_uri}")
    print()
    print(f"total: {len(plans)} job(s) at {timeout_s}s each, "
          f"{first.spec['cores_per_job']} core(s) per job")
    return EXIT_OK


def run(args: argparse.Namespace) -> int:
    if args.resume and args.no_write:
        print(
            "error: --resume re-adopts an evidence reservation; --no-write "
            "reserves no evidence, so there is nothing to resume into",
            file=sys.stderr,
        )
        return EXIT_ENVIRONMENT
    tb_path = _resolve_tb_path(args.testbench)
    tb = tb_mod.load(tb_path)

    try:
        pdk = find_pdk()
        ngspice = runner.ngspice_version()
        # Up front: fail before the grid, not after it, if klt is unusable.
        env_provenance_lines = report.klt_env_provenance_lines()
    except (PdkNotFound, NgspiceMissing, report.EnvProvenanceError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ENVIRONMENT

    # #153/#926: whether the resolved ngspice expands the PDK's nonlinear-
    # capacitance moscap family cleanly is a *capability*, decided by a
    # probe deck run once per process, not by a version token (the patched
    # ngspice-47 point build prints the same banner as the broken one). A
    # failed probe on a DUT that carries the measured 'm=' trigger is
    # warned up front with an actionable message rather than let every
    # point fail with an opaque per-point ngspice error deep inside the
    # sweep; the run still proceeds (advisory, never a hard gate) so a host
    # whose only build fails the probe is not blocked. An inconclusive
    # probe says so without predicting anything.
    moscap_sources = tuple(tb.dut) + tuple(phase.netlist for phase in tb.run_phases)
    moscap_loads = moscap_probe.nonlinear_moscap_loads(pdk)
    moscap_warning = runner.nonlinear_moscap_ngspice47_warning(
        ngspice, moscap_sources, moscap_loads
    )
    if moscap_warning:
        print(moscap_warning, file=sys.stderr)
    elif moscap_loads is None and runner.dut_uses_nonlinear_moscap(moscap_sources):
        print(
            "note: this DUT instantiates the PDK's nonlinear-capacitance "
            "moscap family, but the moscap capability probe could not tell "
            "whether this ngspice expands it cleanly (a probe timeout, or "
            "output with neither the success marker nor the failure "
            "signature) -- proceeding without a prediction.",
            file=sys.stderr,
        )

    corner_names = args.corners or ([args.corner_set] if args.corner_set else list(tb.corners))
    corner_list = corners_mod.resolve_corners(corner_names)
    temperatures = args.temps if args.temps is not None else list(tb.temperatures_c)
    nominal = args.supply if args.supply is not None else tb.nominal_supply_v
    tolerance = args.supply_tol if args.supply_tol is not None else tb.supply_tolerance
    supplies = corners_mod.supply_points(nominal, tolerance)
    points = corners_mod.build_sweep_grid(
        corner_list,
        temperatures,
        supplies,
        axes=tb.sweeps,
        blocks=tb.grid_blocks,
        axis_filter=parse_axis_filters(args.axis),
    )
    if not points:
        print(
            "error: this run resolved to zero points -- the manifest's grid blocks "
            "and the axes you asked for do not intersect.",
            file=sys.stderr,
        )
        return EXIT_ENVIRONMENT

    # sim/README.md: an evidence record must cover the full mandated PVT
    # matrix unless it states why a subset was used. Refuse to record a thin
    # run without that justification rather than quietly banking weak evidence.
    conformance = report.matrix_conformance(tb, points)
    # A deliberately thinned *extra* axis is justified by the manifest's own
    # per-block descriptions and needs no CLI flag. An axis the CLI narrowed
    # (--axis) or a block that came up empty is a different thing: the record
    # would claim coverage this invocation does not have, so it is treated
    # exactly like a PVT subset and needs a written reason.
    axis_gaps = [
        f"sweep axis {a['name']}: missing point(s) " + ", ".join(a["missing"])
        for a in conformance.get("axes", [])
        if a["missing"]
    ] + [
        f"grid block produced no points: {d}"
        for d in conformance.get("empty_blocks", [])
    ]
    if axis_gaps:
        conformance = dict(conformance)
        conformance["full"] = False
        conformance["missing"] = list(conformance["missing"]) + axis_gaps
    if not args.no_write and not conformance["full"] and not args.subset_reason:
        print(
            "error: this run is a subset of the PVT matrix CLAUDE.md/sim/README.md mandate:\n  - "
            + "\n  - ".join(conformance["missing"])
            + "\nRecord it with --subset-reason '<why>', or re-run the full matrix,"
            "\nor use --no-write if this is just a debugging run.",
            file=sys.stderr,
        )
        return EXIT_ENVIRONMENT

    try:
        backend = build_backend(args, pdk)
    except execution_mod.BackendError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ENVIRONMENT

    experiment_dir = tb.experiment_dir
    records_dir = experiment_dir / report.RECORDS_DIR

    jobs = args.jobs or min(8, (os.cpu_count() or 2))
    # Resolved once, here, so the value the record discloses is provably the
    # same one run_grid hands to every ngspice worker (omp_env_overrides is
    # pure given `jobs` and the ambient environment). Only meaningful for a
    # backend that runs ngspice on *this* host: under an off-host backend the
    # recording host runs nothing, so pinning (and disclosing) its thread
    # budget would describe a machine that did no work (#496).
    omp_pin = omp.omp_env_overrides(jobs) if backend.name == "local" else {}
    started = _dt.datetime.now(_dt.timezone.utc)
    # Sample git state *before* the run: the harness writes its own per-corner
    # logs into the tracked evidence tree, so sampling afterwards would mark
    # every record as taken against a dirty tree.
    git = report.git_provenance(REPO_ROOT)
    # A ledger without --batch-apply is a collection: it submits nothing, but it
    # measures, so it is a run and not a plan.
    plan_only = (
        backend.name == "batch" and not args.batch_apply and not args.batch_ledger
    )
    # #720: the record id is *reserved* -- acquired by an exclusive mkdir --
    # before anything is written under it, so two invocations of this
    # experiment started in the same second at the same commit can never
    # share a corners/<record-id>/ directory and overwrite each other's logs.
    # A plan or a --no-write run only claims its scratch work/<record-id>/,
    # and so never occupies an evidence id.
    evidence = not (args.no_write or plan_only)
    # Recorded with every evidence reservation so a later --resume can prove
    # the grid it resolved is the one this run was taking (#973). A resumed
    # run recomputes it from its own grid for the same comparison.
    fingerprint = report.grid_fingerprint(tb, points) if evidence else None
    resume_info: dict | None = None
    if args.resume:
        if plan_only:
            print(
                "error: --resume names an evidence reservation, but a batch "
                "plan (--backend batch without --batch-apply) submits nothing "
                "and records nothing, so there is no run to resume into",
                file=sys.stderr,
            )
            return EXIT_ENVIRONMENT
        try:
            reservation, resume_info = report.adopt_interrupted_reservation(
                experiment_dir, args.resume, fingerprint, started=started,
            )
        except report.ResumeRefused as exc:
            print(f"error: --resume: {exc}", file=sys.stderr)
            return EXIT_ENVIRONMENT
    else:
        reservation = report.reserve_record_id(
            REPO_ROOT, experiment_dir, started, git=git, evidence=evidence,
            grid_fingerprint=fingerprint,
        )
    record_id = reservation.record_id
    if evidence:
        for info in report.interrupted_reservations(experiment_dir):
            print(
                f"note: {report.describe_reservation(info)}; that id and any "
                "partial evidence under it are left untouched and are never "
                "reused (--resume <id> re-adopts one deliberately)",
                file=sys.stderr,
            )
    try:
        return _run_reserved(
            args, tb, pdk, ngspice, points, corner_list, temperatures, supplies,
            nominal, tolerance, conformance, backend, plan_only, jobs, omp_pin,
            started, git, reservation, env_provenance_lines, resume_info,
            fingerprint=fingerprint,
        )
    finally:
        # Whatever ended the run before its summary was published -- an
        # early return, a refused write, an exception, Ctrl-C -- the id stays
        # reserved. Say so, rather than recycle it or delete its evidence.
        # The resume adoption lock goes either way: it only serializes the
        # ownership rewrite, and a dead holder's stale lock is stolen by the
        # next attempt's bounded wait.
        reservation.release_resume_lock()
        if evidence and not (records_dir / f"{record_id}.md").exists():
            _report_unpublished(reservation)


def _report_unpublished(reservation: "report.RecordReservation") -> None:
    print(
        f"note: record id {reservation.record_id} stays reserved without a summary "
        f"record (ownership: {reservation.ownership_path}); it will not be reused, "
        "and any partial evidence under it is left in place.",
        file=sys.stderr,
    )


def _adopt_stored_points(
    tb, points, workdir: Path, log_dir: Path, fingerprint: str,
    skip: tuple[str, ...] = (),
) -> tuple[dict, list[str]]:
    """Adopt this grid's already-stored points from the artifact store (#1048).

    A fresh invocation under ``--artifact-store`` calls this before
    dispatching: every point whose per-phase logs sit in the store under THIS
    grid fingerprint is fetched (``klt artifact get``, each byte stream
    sha256-re-verified), written into this attempt's ``log_dir`` and replayed
    through :func:`runner.replay_point` -- the same parser and the same
    all-or-nothing qualification gate a ``--resume`` uses, so a stored log
    that fails to parse (a killed deck's timeout banner, a truncated write)
    simply re-simulates its point. The executing host of a stored log is not
    recorded anywhere durable, so adopted points are unattributed -- the
    store proves *what* ran, never *where*.

    ``skip`` names corners an earlier mechanism (``--resume``'s same-host
    replay) already supplied: they are not fetched, and not counted as
    adoption -- a point resumed from local logs keeps that attribution
    rather than being demoted to an unattributed store fetch.

    The per-point store carries logs only. A bench declaring raw files needs
    the waveform evidence from the same simulation as its logs, which this
    store cannot supply or authenticate. Dispatch those points afresh.

    Returns ``({corner_id: PointResult}, [source record ids])``; a point that
    does not qualify is simply absent from the dict and runs as usual.
    """
    if tb.raw_files:
        return {}, []
    stored, sources = artifacts_mod.lookup_stored_points(tb.experiment, fingerprint)
    adopted: dict[str, runner.PointResult] = {}
    if not stored:
        return adopted, sources
    points_by_id = {point.corner_id: point for point in points}
    for corner_id, stems in sorted(stored.items()):
        if corner_id in skip:
            continue
        point = points_by_id.get(corner_id)
        if point is None:
            continue
        expected = [phase.run_id(corner_id) for phase in tb.run_phases]
        # A point is adoptable only whole: one entry per phase of THIS grid.
        # A stray or partial entry set re-simulates -- never half-adopts.
        if sorted(stems) != sorted(expected):
            continue
        if not all(
            artifacts_mod.fetch_stored_log(stems[run_id], log_dir / f"{run_id}.log")
            for run_id in expected
        ):
            continue
        result = runner.replay_point(tb, point, workdir, log_dir, host="")
        if result is not None and result.status == "ok":
            adopted[corner_id] = result
    return adopted, sources


def _run_reserved(
    args, tb, pdk, ngspice, points, corner_list, temperatures, supplies,
    nominal, tolerance, conformance, backend, plan_only, jobs, omp_pin,
    started, git, reservation, env_provenance_lines, resume_info=None,
    fingerprint=None,
) -> int:
    experiment_dir = tb.experiment_dir
    record_id = reservation.record_id
    workdir = reservation.workdir
    log_dir = reservation.log_dir

    # `--backend batch` without `--batch-apply` is a plan, not a run: shape
    # every job, print it, and stop. Deliberately *after* the PVT-subset gate
    # above, so a plan for a thinned grid is refused on the same terms a
    # record of one would be -- the plan is what an operator reads before
    # spending, and it must describe a run that would be recordable.
    if plan_only:
        try:
            return print_batch_plan(tb, pdk, points, workdir, backend, args.timeout)
        except execution_mod.BackendError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_ENVIRONMENT

    # --artifact-store (#1048): the store path has no fallback to committed
    # bytes, so a run that needs the broker must find out before dispatching
    # a single point. A broker discovered missing after a thousand points is
    # exactly the stranded-compute failure this flow exists to end. This
    # covers adoption below too, which fetches through the same broker.
    evidence = not args.no_write
    if args.artifact_store and evidence:
        try:
            artifacts_mod.require_store("--artifact-store")
        except artifacts_mod.ArtifactUploadError as exc:
            print(f"error: --artifact-store: {exc}", file=sys.stderr)
            return EXIT_ENVIRONMENT

    # --resume (#973): before dispatching anything, split the grid into the
    # points whose every phase's log qualifies for replay and the points that
    # must be re-simulated. Both branches stay visible in the progress
    # output, so the operator always knows which evidence is old and which
    # is fresh.
    replay: dict[str, runner.PointResult] = {}
    if resume_info is not None:
        # A replayed point keeps the executing host of the attempt that ran
        # it: the recording host for a local-backend attempt (the only host a
        # resumable reservation can name -- another host's reservation reads
        # "unknown" and is refused), unattributed for an off-host one. Which
        # backend that was must be read from the attempt entries, not the
        # ownership file's top-level argv: adoption rewrites that argv to
        # name *this* invocation, and this invocation is always the local
        # one (--resume refuses off-host backends), so the top level would
        # stamp the recording host onto logs a batch attempt produced.
        # Replayed logs may come from any earlier attempt, so they share the
        # recording host only when every earlier attempt ran local: a
        # history that switched backends leaves them unattributed rather
        # than claiming a host some of them never ran on.
        prior_attempts = (resume_info.get("attempts") or [])[:-1]
        prior_backends = [report.reservation_backend(a) for a in prior_attempts]
        replay_host = (
            resume_info.get("host", "")
            if prior_backends and all(b == "local" for b in prior_backends)
            else ""
        )
        for point in points:
            result = runner.replay_point(tb, point, workdir, log_dir, host=replay_host)
            if result is None:
                continue
            replay[point.corner_id] = result
        # Captured before adoption (below) adds its own points to `replay`,
        # so the resume line keeps describing only what --resume supplied.
        resume_replayed = len(replay)

    # --artifact-store adoption (#1048): start this attempt from what an
    # earlier one already banked under an identical grid fingerprint --
    # on any host, where --resume (above) reaches only same-host workdirs.
    # Adopted points enter the same replay map, so the grid dispatches only
    # what neither mechanism can supply.
    adoption: dict | None = None
    if args.artifact_store and evidence:
        adopted, adopt_sources = _adopt_stored_points(
            tb, points, workdir, log_dir, fingerprint, skip=tuple(replay)
        )
        for corner_id, result in adopted.items():
            replay.setdefault(corner_id, result)
        if adopted:
            adoption = {
                "adopted_points": len(adopted),
                "fresh_points": len(points) - len(replay),
                "fingerprint": fingerprint,
                "sources": adopt_sources,
            }

    if not args.quiet:
        print(f"experiment: {tb.experiment}"
              + (f"  ({tb.description})" if tb.description else ""))
        print(f"pdk       : {pdk.variant} @ {pdk.version}  ({pdk.path})")
        print(f"ngspice   : {ngspice}")
        print(f"corners   : {', '.join(c.name for c in corner_list)}")
        print(f"temps (C) : {', '.join(report._fmt(t) for t in temperatures)}")
        print(f"supply (V): {', '.join(report._fmt(v) for v in supplies)} "
              f"(nominal {report._fmt(nominal)} +/-{tolerance * 100:g}%)")
        for axis in conformance.get("axes", []):
            print(f"axis {axis['name']:<6}: {', '.join(axis['ran'])}")
        if tb.is_phased:
            # One record, several decks: say so up front, because it doubles
            # (or triples) the ngspice invocations behind the point count below.
            print(
                f"phases    : {', '.join(p.name for p in tb.phases)}  "
                f"({len(tb.phases)} decks per point, one record)"
            )
        print(f"points    : {len(points)}  (jobs={jobs})")
        if omp_pin:
            print(
                "omp pin   : "
                + ", ".join(f"{k}={v}" for k, v in sorted(omp_pin.items()))
                + "  (ngspice links an OpenMP runtime; capping per-worker threads)"
            )
        print(f"record id : {record_id}")
        if resume_info is not None:
            print(
                f"resume    : {resume_replayed} point(s) replayed from the earlier "
                f"attempt's logs, {len(points) - len(replay)} re-run"
            )
        if adoption is not None:
            print(
                f"adopted   : {adoption['adopted_points']} point(s) fetched from "
                "the artifact store (grid fingerprint match), "
                f"{adoption['fresh_points']} simulated by this attempt"
            )
        print()
    for description in conformance.get("empty_blocks", []):
        print(
            f"warning: grid block produced no points: {description}", file=sys.stderr
        )

    completed = 0
    # Every point that finished before a possible mid-grid exception (#271) --
    # kept independently of `runner.run_grid`'s own return value so that if it
    # raises, whatever already ran is not lost along with it.
    completed_results: list[runner.PointResult] = []

    # --artifact-store (#1048): bank each freshly simulated point's raw logs
    # as it finishes, before the next point is reported complete -- the
    # store, not this process's workdir, is what the next attempt on another
    # host can reach. Replayed points (resumed or adopted) already have
    # their evidence banked, and a point that did not succeed has nothing
    # adoptable to bank -- its log still reaches the end-of-run store, as
    # always. The first upload failure stops banking and minting a record:
    # evidence this run cannot store is evidence the campaign can lose.
    # (Serially the grid stops with the failing point; with -j > 1 points
    # already dispatched keep running to completion, but nothing after the
    # failure is banked -- so the record is refused either way.)
    artifact_upload = None
    if args.artifact_store and evidence:
        def artifact_upload(corner_id: str) -> None:
            artifacts_mod.store_point_logs(
                tb.experiment, record_id, fingerprint, corner_id,
                artifacts_mod.point_log_files(tb, corner_id, log_dir),
            )

    upload_failure = ""

    def progress(result):
        nonlocal completed, upload_failure
        if (
            artifact_upload is not None
            and not upload_failure
            and not result.replayed
            and result.status == "ok"
        ):
            try:
                artifact_upload(result.point.corner_id)
            except artifacts_mod.ArtifactUploadError as exc:
                upload_failure = str(exc)
                raise
        completed += 1
        completed_results.append(result)
        if args.quiet:
            return
        flag = {"ok": "ok  ", "failed": "FAIL", "error": "ERR "}[result.status]
        detail = ""
        if result.status == "ok":
            detail = "  ".join(
                f"{name}={report._fmt(result.measurements[name])}" for name in tb.measure_names
                if name in result.measurements
            )
        else:
            detail = result.message
        marker = "  [replayed from earlier attempt]" if result.replayed else ""
        print(f"[{completed:>3}/{len(points)}] {flag} {result.point.corner_id:<26} {detail}{marker}")

    wall_start = time.monotonic()
    abort_reason = ""
    try:
        results = runner.run_grid(
            tb,
            pdk,
            points,
            workdir,
            jobs=jobs,
            timeout_s=args.timeout,
            on_result=progress,
            log_dir=log_dir,
            backend=backend,
            replay=replay or None,
        )
    except artifacts_mod.ArtifactUploadError as exc:
        # Fail closed (#1048): without this point's raw output in the store,
        # the campaign's next attempt would silently re-buy it -- and minting
        # a record over raw output that could not even be banked would hide
        # the gap. The logs already written stay in place; the points already
        # banked stay adoptable.
        print(
            f"error: --artifact-store: {exc}\n"
            f"  {len(completed_results)}/{len(points)} point(s) had completed "
            "when banking failed; the run stops banking and no summary "
            "record will be published (with -j > 1, points already "
            "dispatched may still finish, but nothing after the failure is "
            "banked). Logs written so far stay in place under "
            f"{log_dir}, and the points already banked in the store remain "
            "adoptable by the next attempt.",
            file=sys.stderr,
        )
        return EXIT_ENVIRONMENT
    except NgspiceMissing as exc:
        # Kept fail-fast and separate from the broad net below: no ngspice on
        # PATH means no point could have meaningfully run, so there is nothing
        # partial to salvage.
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ENVIRONMENT
    except Exception as exc:  # noqa: BLE001 - last-resort net, see #271
        # An unexpected fault (e.g. an OSError escaping some code path this
        # harness does not otherwise guard against -- the untracked
        # corners/<record-id>/ directory getting removed mid-run) must not
        # discard every point that already completed. Mint an explicitly
        # partial record from them instead of losing hours of ngspice wall
        # time to one late-run exception.
        abort_reason = f"{type(exc).__name__}: {exc}"
        results = completed_results
        print(
            f"error: {abort_reason}\n"
            f"  {len(results)}/{len(points)} point(s) completed before this "
            "exception -- minting a partial record from them instead of "
            "discarding.",
            file=sys.stderr,
        )
    wall = time.monotonic() - wall_start

    if abort_reason and args.supersedes:
        # A partial record that names --supersedes could be mistaken for a full
        # re-take of the record it claims to replace. Mint nothing; leave the
        # workdir and logs for inspection.
        print(
            f"error: run aborted after {len(results)}/{len(points)} point(s); "
            "not writing a record because --supersedes was given and a "
            "partial record must not stand in for a full re-take. Workdir "
            f"and logs are left in place under {workdir}.",
            file=sys.stderr,
        )
        return EXIT_ENVIRONMENT

    # Derived metrics: the campaign's own reduction over the table above, which
    # is what its record actually claims. Run before the record is built so a
    # broken reduction fails the run rather than minting a record without it.
    try:
        derived_tables = build_derived_tables(tb, results, args.join, points)
    except (derived_mod.DerivedError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_SIM_ERROR

    record = report.build_record(
        tb=tb,
        pdk=pdk,
        points=points,
        results=results,
        ngspice=ngspice,
        repo_root=REPO_ROOT,
        record_id=record_id,
        started_utc=started.isoformat(timespec="seconds"),
        wall_seconds=wall,
        claim=args.claim,
        supersedes=args.supersedes,
        supersedes_note=args.supersedes_note,
        statistical_convention=args.statistical_convention,
        subset_reason=args.subset_reason,
        git=git,
        derived_tables=derived_tables,
        conformance=conformance,
        execution={
            "jobs": jobs,
            "omp": omp_pin,
            **backend.describe(),
            **({"adopted": backend.adopted} if getattr(backend, "adopted", None) else {}),
        },
        abort_reason=abort_reason,
        env_provenance_lines=env_provenance_lines,
        resume=(
            {
                "resumed": True,
                # --resume's own replay count; points adopted from the
                # artifact store are disclosed separately (artifact_adoption).
                "replayed_points": resume_replayed,
                "rerun_points": len(points) - len(replay),
                # The adopted ownership file's attempt history: attempt 1's
                # start plus one entry per resume, ending with this one.
                "attempts": list(resume_info.get("attempts") or []),
            }
            if resume_info is not None
            else None
        ),
        adoption=adoption,
    )

    print()
    print(f"summary ({record['grid']['points_ok']}/{len(points)} points ok, {wall:.1f}s):")
    header = f"  {'measurement':<16}{'min':>16}{'max':>16}{'mean':>16}{'spread %':>12}"
    print(header)
    for name, stats in record["summary"].items():
        if not stats.get("n"):
            label = "not measured" if stats.get("optional") else "no data"
            print(f"  {name:<16}{label:>16}")
            continue
        print(
            f"  {name:<16}{report._fmt(stats['min']):>16}{report._fmt(stats['max']):>16}"
            f"{report._fmt(stats['mean']):>16}{report._fmt(stats['spread_pct']):>12}"
        )

    for line in report.execution_console_lines(record.get("environment", {}).get("execution")):
        print(f"  {line}")

    for failure in record["checks"]["failures"]:
        print(
            f"  CHECK FAIL {failure['measurement']} {failure['kind']}={report._fmt(failure['limit'])} "
            f"got {report._fmt(failure['value'])} at {failure['at']}"
        )

    # A declared raw file the deck never wrote is data, not an error -- but it
    # is data worth saying out loud, because it silently starves whatever
    # reduction was supposed to read it.
    for name in tb.raw_file_names:
        absent = [r.point.corner_id for r in results if name in r.raw_files_missing]
        if absent:
            print(
                f"  raw file {name!r} not written at {len(absent)}/{len(results)} "
                f"point(s): {', '.join(absent[:3])}"
                + (" ..." if len(absent) > 3 else "")
            )

    if not args.no_write:
        snapshot = report.write_netlist_snapshot(tb, experiment_dir, record_id)
        written = derived_mod.write_derived_tables(derived_tables, log_dir)
        # Always written, regardless of whether the manifest declares any
        # derived.tables -- the per-point raw measurements are evidence in
        # their own right, and a testbench with no derived table would
        # otherwise leave nothing machine-readable behind (sim/harness#110).
        raw_measures_path = raw_measures_mod.write_raw_measures_csv(tb, results, log_dir)
        artifact_manifest = None
        if args.artifact_store:
            raw_out = artifacts_mod.raw_output_files(log_dir, results, tb, raw_measures_path)
            rc = artifacts_mod.store(tb.experiment, record_id, raw_out)
            if rc != 0:
                return EXIT_ENVIRONMENT
            artifact_manifest = artifacts_mod.manifest_path(tb.experiment, record_id)
        record_path = report.write_record(record, experiment_dir)
        reservation.mark_published()
        print()
        print(f"record    : {record_path}")
        print(f"snapshot  : {snapshot}")
        if artifact_manifest is not None:
            print(f"artifacts : {artifact_manifest}")
        print(f"raw logs  : {log_dir}")
        for spec in tb.raw_files:
            if not spec.retain or artifact_manifest is not None:
                continue
            kept = sum(
                1
                for r in results
                if spec.name in r.raw_files and r.raw_files[spec.name].exists()
            )
            print(f"raw files : {kept} x <corner-id>-{spec.name} in {log_dir}")
        if artifact_manifest is None:
            print(f"raw table : {raw_measures_path}")
        for path in written:
            print(f"derived   : {path}")
    else:
        print()
        print("evidence  : not recorded (--no-write)")
    print(f"work dir  : {workdir}")
    print(f"status    : {record['status'].upper()}")

    if record["status"] == "error":
        return EXIT_SIM_ERROR
    if record["status"] == "fail":
        return EXIT_CHECK_FAILED
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list:
        return cmd_list()
    if args.check_env:
        return cmd_check_env(args.testbench)
    if args.print_env:
        return cmd_print_env()
    if not args.testbench:
        parser.print_help()
        return EXIT_ENVIRONMENT
    try:
        return run(args)
    except (
        FileNotFoundError,
        ValueError,
        KeyError,
        report.RecordExists,
        derived_mod.DerivedError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ENVIRONMENT
