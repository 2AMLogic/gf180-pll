"""Deck composition and ngspice execution for one PVT point."""

from __future__ import annotations

import math
import re
import shutil
import string
import subprocess
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .corners import PvtPoint
from .derived import DerivedError, PointView, RawFile, derive_point_measures
from .execution import CapacityRefused, DeckRun, LocalBackend, simulator_of, solver_of
from .siminit import init_of
from .omp import omp_env_overrides
from .pdk import Pdk
from .testbench import Phase, Testbench

NGSPICE = "ngspice"
DEFAULT_TIMEOUT_S = 300

# `print` output for a length-1 vector: "m_vout = 6.9043645202e-01"
_MEAS_LET_RE = re.compile(r"^\s*m_(\w+)\s*=\s*(\S+)\s*$")
# A complete numeric token: a partial one ("1e+", "1.2garbage") must never be
# accepted as its numeric prefix.
_NUMBER_RE = re.compile(r"[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")
_ERROR_RE = re.compile(r"^\s*(?:Error|ERROR|Fatal|fatal error|doAnalyses:)", re.MULTILINE)

# sm141064.ngspice implements this PDK's decoupling/loop-filter moscap family
# (cap_nmos_03v3, cap_pmos_03v3, cap_nmos_06v0, cap_pmos_06v0, and each of
# those with a "_b" body-tie variant) as a nonlinear capacitance -- a `c=`
# behavioral coefficient expression, not a fixed value. One ngspice-47
# release mis-expands that construct into a malformed internal element/node
# ("unknown parameter (e9)", a scientific-notation exponent split off
# mid-token). The measured trigger (#926, 2026-11-14, both 47 builds on the
# reference host) is the `m=` multiplier on the instance line -- NOT
# `.subckt` nesting, as #153 concluded and earlier text here stated: in this
# repo's decks the two properties are perfectly correlated (every `m=`
# instance lives in a nested DUT export, every `m=`-less one in a flat
# device-characterization deck), so no committed deck could have falsified
# the nesting story. A flat instantiation WITH `m=` fails on the broken
# build; a nested one WITHOUT `m=` is clean. Which installed builds are
# affected cannot be read off the version banner either -- the patched
# point build prints the same `ngspice-47` token as the broken one -- so
# the warnings below are decided by a capability probe
# (sim/harness/moscap_probe.py), and the version string only ever appears
# in message text. This is an ngspice codegen regression in the PDK's own
# subcircuit, not a defect in this repo's decks -- see sim/harness/README.md's
# "The nonlinear moscap family needs a build that expands it" note for a
# portable known-good build recipe.
# An instance line of that family carrying an `m=` multiplier -- the
# measured trigger. Anchored on an `X`-prefixed instance token, so the
# family's own `.subckt` definition line never matches; the `m` must start
# its own word (`c_width`, `1m`, ... do not match).
_MOSCAP_M_INSTANCE_RE = re.compile(
    r"^\s*[xX]\S+\s+.*\b(cap_(?:n|p)mos_(?:03v3|06v0)(?:_b)?)\b.*\bm\s*=",
    re.IGNORECASE | re.MULTILINE,
)


class NgspiceMissing(RuntimeError):
    pass


def ngspice_version() -> str:
    exe = shutil.which(NGSPICE)
    if not exe:
        raise NgspiceMissing(
            "ngspice not found on PATH.\n"
            "  macOS:  brew install ngspice\n"
            "  Debian: apt-get install ngspice"
        )
    out = subprocess.run(
        [exe, "--version"], capture_output=True, text=True, check=False
    ).stdout
    for line in out.splitlines():
        if "ngspice-" in line:
            return line.strip().lstrip("* ").strip()
    return out.strip().splitlines()[0] if out.strip() else "unknown"


def ngspice_executable() -> str | None:
    """Absolute path of whatever ``ngspice`` resolves to on ``PATH`` right
    now, or ``None`` if nothing does. Exposed separately from
    :func:`ngspice_version` so a caller (``--check-env``'s pin-awareness
    report) can compare it against ``sim/lib/simenv.sh``'s pinned-binary
    discipline (#259) without re-running ``ngspice --version``."""
    return shutil.which(NGSPICE)


def dut_uses_nonlinear_moscap(sources) -> str | None:
    """The matched family name if any file in ``sources`` instantiates the
    PDK's nonlinear-capacitance moscap family with an ``m=`` multiplier on
    the instance line -- the construct measured (#926) to make a known-bad
    ngspice emit the malformed internal element -- else ``None``.
    Missing/unreadable sources are skipped rather than raising -- callers use
    this for an advisory check, not a hard dependency."""
    for path in sources:
        try:
            text = Path(path).read_text()
        except OSError:
            continue
        match = _MOSCAP_M_INSTANCE_RE.search(text)
        if match:
            return match.group(1)
    return None


def ngspice47_advisory(version: str, loads: bool | None) -> str | None:
    """The generic advisory when the moscap capability probe *failed*
    (``loads is False``), else ``None`` -- unlike
    :func:`nonlinear_moscap_ngspice47_warning`, this needs no DUT or
    fragment netlists to say something useful (#268): a binary that cannot
    expand the family is known-bad for any campaign that instantiates it.
    ``--check-env`` with no experiment argument has only this generic
    verdict; when a DUT *is* known (an experiment was resolved), prefer the
    DUT-aware warning below for a precise per-campaign verdict first.

    The decision is the probe's, never the version string (#926: the
    patched point build prints the same ``ngspice-47`` banner token as the
    broken one, so ``version`` appears in the message text only). An
    inconclusive probe (``loads is None``) says nothing -- abstain rather
    than guess.

    Advisory only, like the DUT-aware warning: a host whose only build
    fails the probe can still attempt a run and see the real error.
    """
    if loads is not False:
        return None
    return (
        f"{version} failed this repo's moscap capability probe: it "
        "mis-expands this PDK's nonlinear-capacitance moscap family "
        "(cap_nmos_03v3, cap_pmos_03v3, cap_nmos_06v0, cap_pmos_06v0, and "
        "each '_b' body-tie variant, instantiated with an 'm=' multiplier) "
        "into a malformed internal element, and every point of an affected "
        "closed-loop campaign -- currently sim/vco-tuning-range and "
        "sim/reference-spur -- fails with \"unknown parameter (eN)\" (a "
        "scientific-notation exponent split off mid-token, #153). "
        "Known-good: ngspice-46, or any build that passes the probe (e.g. "
        "the patched ngspice-47 point build) -- see sim/harness/README.md's "
        "\"The nonlinear moscap family needs a build that expands it\" "
        "note for a portable build recipe."
    )


def nonlinear_moscap_ngspice47_warning(version: str, sources, loads: bool | None) -> str | None:
    """An actionable warning if the moscap capability probe *failed*
    (``loads is False``) and ``sources`` (a testbench's committed DUT +
    fragment netlists) instantiate the PDK's nonlinear-capacitance moscap
    family with the measured ``m=`` trigger -- else ``None``. See #153,
    #926.

    A passing probe licenses only "this build does not emit a malformed
    element" -- it is evidence about loading, never about the *values* a
    build returns (#932). That is why this function warns on ``False``
    only, and stays silent on both ``True`` and an inconclusive ``None``:
    neither is a prediction of failure, and this warning must never state
    one it does not have.

    Advisory only: the caller decides whether to print it and keeps running
    either way, so a host whose only build fails the probe still gets to
    attempt the run (and see the actual ngspice error) rather than being
    hard-blocked by a heuristic content match.
    """
    if loads is not False:
        return None
    family = dut_uses_nonlinear_moscap(sources)
    if family is None:
        return None
    return (
        f"warning: {version} is known to mis-expand this PDK's "
        f"nonlinear-capacitance moscap family ({family}, sm141064.ngspice's "
        "'c=<expr>' behavioral coefficient, instantiated with an 'm=' "
        "multiplier) into a malformed internal element -- every point of "
        "this run is expected to fail with \"unknown parameter (eN)\" (a "
        "scientific-notation exponent split off mid-token). This is an "
        "ngspice codegen regression in the PDK's own subcircuit, not a "
        "design defect (#153). Known-good: ngspice-46, or any build that "
        "passes the moscap capability probe -- see sim/harness/README.md's "
        "\"The nonlinear moscap family needs a build that expands it\" "
        "note for a portable build recipe."
    )


class _KeepUnknown(dict):
    """``format_map`` helper: leave a placeholder alone if we cannot fill it."""

    def __missing__(self, key):
        return "{" + key + "}"


def substitute_params(text: str, params: dict) -> str:
    """Fill ``{name}`` placeholders in ``text`` from the point's parameters.

    Needed for ``analyses``: ngspice's ``.control`` block is not a netlist
    line, so a ``tran {ktstep} {ktstop}`` there is *not* resolved against
    ``.param`` the way the same text is in a top-level ``.tran`` directive --
    it reaches ngspice verbatim and fails with "TSTEP is invalid". Every
    campaign whose timestep and stop time are functions of a swept rate
    (``ktstep = 1/(250*kf)``, ``ktstop = 12/kf``) needs those numbers spliced
    in per point, which is exactly what this does.

    Unknown placeholders are left untouched rather than raising, so a manifest
    that legitimately hands braces through to ngspice keeps working.
    """
    if "{" not in text:
        return text
    try:
        return string.Formatter().vformat(text, (), _KeepUnknown(params))
    except (IndexError, ValueError):  # pragma: no cover - malformed braces
        return text


def compose_deck(
    tb: Testbench, pdk: Pdk, point: PvtPoint, phase: Phase | None = None
) -> str:
    """Build the complete, self-contained ngspice deck for one PVT point.

    ``phase`` is one deck of a manifest that declares ``phases`` (see
    ``testbench.Phase``). It defaults to the testbench's first phase, which for
    every single-deck manifest is the *only* phase -- the implicit, unnamed one
    built from the top-level keys -- so the deck this produces is unchanged.
    """
    phase = phase or tb.run_phases[0]
    lines: list[str] = [
        f"* {tb.name} @ {phase.run_id(point.corner_id)} -- GENERATED by sim/harness, do not edit",
        f"* corner={point.corner.name} ({point.corner.description})",
        f"* temp={point.temp_c} C  vdd={point.vdd} V  pdk={pdk.variant}@{pdk.version}",
    ]
    if phase.name:
        lines.append(
            f"* phase={phase.name}"
            + (f" ({phase.description})" if phase.description else "")
            + f" -- one of {len(tb.run_phases)} decks this record is minted from"
        )
    lines += [
        "",
        "* ---- PVT parameters -------------------------------------------------",
        f".param vdd_nom={tb.nominal_supply_v!r}",
        f".param vdd_val={point.vdd!r}",
        f".param temp_c={point.temp_c!r}",
    ]
    for key, value in tb.params.items():
        lines.append(f".param {key}={value}")
    # A phase's own params come after the manifest's shared ones (so a phase
    # overrides rather than restates them) and before the axis params (so an
    # axis can still override everything, as documented). Gated on the phase
    # having a *name*: the implicit single-deck phase carries no params of its
    # own (see Testbench.run_phases), and an unnamed header would be noise even
    # if it did.
    if phase.name and phase.params:
        lines.append("")
        lines.append(f"* ---- phase {phase.name} parameters")
        for key, value in phase.params.items():
            lines.append(f".param {key}={value}")
    # Per-point parameters from the extra sweep axes come *after* the manifest's
    # fixed params, so an axis can override a default rather than being forced
    # to name a parameter no fixed entry uses.
    axis_params = point.params
    if axis_params:
        lines.append("")
        lines.append(
            "* ---- sweep axes: "
            + ", ".join(f"{axis}={pid}" for axis, pid in point.axes.items())
        )
        for key, value in axis_params.items():
            lines.append(f".param {key}={value}")

    lines += [
        "",
        "* ---- gf180mcu models ------------------------------------------------",
        f'.include "{pdk.design_include}"',
    ]
    for section in point.corner.sections:
        lines.append(f'.lib "{pdk.model_lib}" {section}')
    # Corner-independent sections the bundles do not carry (see
    # testbench._load_extra_lib_sections): added at every PVT point, after the
    # corner's own sections, so they cannot pin a corner-varying axis.
    for section in tb.extra_lib_sections:
        lines.append(f'.lib "{pdk.model_lib}" {section}')

    lines += [
        "",
        f".temp {point.temp_c!r}",
    ]
    for option in tuple(tb.options) + tuple(phase.options):
        lines.append(f".options {option}")

    # tb.resolved_dut resolves a `dut_export` (design/netlist.sh --top <top>)
    # on first access, here or in write_netlist_snapshot()/provenance() --
    # whichever runs first for this Testbench instance. See
    # Testbench.resolved_dut / DutExportSpec.resolve().
    dut_sources = tb.resolved_dut
    if dut_sources:
        lines += [
            "",
            "* ---- DUT (composed at run time) --------------------------------------",
        ]
        lines += [f'.include "{path}"' for path in dut_sources]

    lines += [
        "",
        "* ---- testbench ------------------------------------------------------",
        f'.include "{phase.netlist}"',
    ]

    if phase.raw_measures:
        lines += ["", "* ---- measurements (raw .measure pass-through) ------------------------"]
        for name, rm in phase.raw_measures.items():
            lines.append(f".measure {rm.analysis} {name} {rm.expr}")

    lines += [
        "",
        "* ---- measurement ----------------------------------------------------",
        ".control",
        "set numdgt=10",
        "set noaskquit",
    ]
    substitutions = {
        "vdd_val": point.vdd,
        "vdd_nom": tb.nominal_supply_v,
        "temp_c": point.temp_c,
        **{str(k): v for k, v in tb.params.items()},
        **{str(k): v for k, v in phase.params.items()},
        **axis_params,
    }
    lines += [
        f"  {substitute_params(analysis, substitutions)}" for analysis in phase.analyses
    ]
    for name, expr in phase.measure.items():
        lines.append(f"  let m_{name} = {expr}")
    for name in phase.measure:
        lines.append(f"  print m_{name}")
    if tb.raw_measures:
        # Netlist-level `.measure` cards (emitted above) are serviced by
        # ngspice's *own* post-`.control` re-run of every `.analyses` line --
        # a second full transient/AC/etc pass that reproduces exactly the
        # measurements already taken during the `.control` block's own run of
        # those same analyses (see `analysis` on RawMeasure / the module
        # docstring's `raw_measures` entry). `quit` here ends the ngspice
        # session at the close of the `.control` block, before that
        # redundant pass ever starts, so every campaign that declares
        # `raw_measures` pays for its transient once instead of twice. Must
        # come after the `let`/`print` lines above (those read the analyses'
        # own results, and both are no-ops after `quit`); harmless when
        # `tb.measure` is also set (the `let`/`print` lines already ran).
        lines.append("  quit")
    lines += [".endc", ".end", ""]
    return "\n".join(lines)


#: The provenance keys :meth:`PhaseRun.as_dict` and :meth:`PointResult.as_dict`
#: serialize identically -- each emitted, in this order, only when attributed.
#: One list, so the two record rows cannot drift apart on what counts as
#: provenance (the way the two aggregation paths once did, ``d390cd09``).
_PROVENANCE_FIELDS = ("host", "simulator", "init", "solver")


def _add_provenance(record: dict, run) -> None:
    """Add ``run``'s attributed provenance fields to ``record`` in place."""
    for name in _PROVENANCE_FIELDS:
        value = getattr(run, name)
        if value:
            record[name] = value


@dataclass
class PhaseRun:
    """One deck's ngspice invocation at one PVT point.

    A single-deck manifest produces exactly one of these per point and the
    record does not mention them; a manifest that declares ``phases`` produces
    one per deck, and the record lists them so a reader can find the log of the
    deck a given measurement came from.
    """

    name: str                                     # "" for the implicit phase
    status: str                                   # "ok" | "failed" | "error"
    deck: str
    log: str
    seconds: float = 0.0
    message: str = ""
    #: The machine that actually ran this deck, as reported by the execution
    #: backend (``sim/harness/execution.py``). Empty when the backend could
    #: not attribute it -- never silently filled in with the minting host.
    host: str = ""
    #: The ngspice version that actually ran this deck, read out of the deck's
    #: OWN output (``execution.simulator_of``). Empty when the output does not
    #: say -- never filled in from the submitting host's resolved binary, which
    #: under an off-host backend ran no deck at all (#509).
    simulator: str = ""
    #: Identity (``sha256:<hex>``) of the simulator init file the deck's own
    #: output proves ran (``siminit.init_of``). Empty when the output does not
    #: show it -- a missing or unexecuted init is disclosed, never assumed.
    init: str = ""
    #: The direct linear solver that actually ran this deck, read out of the
    #: deck's OWN output (``execution.solver_of``). Empty when the output does
    #: not name one. The solver selects the DC homotopy path, so two records
    #: that do not agree on it are not comparable however well their decks
    #: match (#755).
    solver: str = ""
    #: The deck completed and its evidence was saved, but a required measurement
    #: was missing. Other scalar measurements can still support a reduction.
    measurement_failure_only: bool = False

    @classmethod
    def from_output(cls, output: str, **fields) -> PhaseRun:
        """A run whose simulator, init and solver are read from ``output``.

        ``output`` is the deck's OWN text, and ``fields`` are the remaining
        :class:`PhaseRun` fields (``name``, ``status``, ``deck``, ``log``,
        ``seconds``, ``message``, ``host``). The one place both the live path
        (:func:`_run_phase`) and the replay path (:func:`replay_point`) derive
        a phase's log provenance, so an attribution added here reaches both --
        the way solver provenance once reached only one (``d390cd09``).
        """
        return cls(
            simulator=simulator_of(output),
            init=init_of(output),
            solver=solver_of(output),
            **fields,
        )

    def as_dict(self) -> dict:
        record = {
            "phase": self.name,
            "status": self.status,
            "deck": self.deck,
            "log": self.log,
            "seconds": round(self.seconds, 3),
        }
        _add_provenance(record, self)
        if self.message:
            record["message"] = self.message
        return record


@dataclass
class _PhaseOutcome:
    """Everything one phase contributed to its point (internal to the runner)."""

    run: PhaseRun
    measurements: dict[str, float] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    raw_files: dict[str, RawFile] = field(default_factory=dict)
    raw_missing: list[str] = field(default_factory=list)
    not_measured: list[str] = field(default_factory=list)


@dataclass
class PointResult:
    point: PvtPoint
    status: str                                   # "ok" | "failed" | "error"
    measurements: dict[str, float] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    #: Declared *optional* (or derived) measurements that produced no value at
    #: this point. This is data -- "the flag never asserted", "the ladder never
    #: tripped" -- not an error, and it never costs the point its other
    #: measurements.
    not_measured: list[str] = field(default_factory=list)
    #: Files the manifest's ``raw_files`` declares, resolved for this point --
    #: whether or not the deck actually wrote them (see ``RawFile.exists()``).
    #: Carried on the result, not just handed to ``derive_point``, so
    #: ``derive_tables`` can reach every point's raw output too.
    raw_files: dict[str, RawFile] = field(default_factory=dict)
    #: Declared raw files this point's deck never wrote. Data, not an error:
    #: an early convergence failure legitimately produces no waveform, and the
    #: reduction over it is then recorded as not-measured -- the same treatment
    #: a derived measure that finds nothing to reduce already gets.
    raw_files_missing: list[str] = field(default_factory=list)
    seconds: float = 0.0
    #: The point's *first* deck and log. A single-deck manifest has only one,
    #: which is why these stay scalars; a phased manifest reports every deck in
    #: :attr:`phases` as well, and the record renders that list.
    deck: str = ""
    log: str = ""
    message: str = ""
    #: One entry per deck this point ran, in phase order. Length 1 (and unnamed)
    #: for every manifest that does not declare ``phases``.
    phases: tuple[PhaseRun, ...] = ()
    #: The machine that ran this point's deck(s), from the execution backend.
    #: A phased point whose decks somehow landed on different machines reports
    #: them joined by ``+`` rather than picking one -- the record must not
    #: claim a single host it does not have.
    host: str = ""
    #: The ngspice version(s) that ran this point's deck(s), read from the decks'
    #: own output. Joined by ``+`` on the (pathological, but reportable) case of
    #: a phased point whose decks ran on different versions.
    simulator: str = ""
    #: Init identity per :attr:`PhaseRun.init`; ``+``-joined across distinct
    #: values, empty if any deck of the point did not show one.
    init: str = ""
    #: Solver per :attr:`PhaseRun.solver`; ``+``-joined across distinct *named*
    #: values. Unlike :attr:`init`, a deck that named no solver is skipped
    #: rather than blanking the point: not naming a solver is missing evidence
    #: about that deck, not evidence that a different solver ran.
    solver: str = ""
    #: True when this result was synthesized from an earlier attempt's raw
    #: log by :func:`replay_point` (``--resume``) instead of simulated by
    #: this process. Carried into the record's point entry so a reader can
    #: tell replayed evidence from freshly simulated evidence.
    replayed: bool = False

    def as_dict(self) -> dict:
        record = self.point.as_dict()
        record.update(
            {
                "status": self.status,
                "measurements": self.measurements,
                "seconds": round(self.seconds, 3),
                "deck": self.deck,
                "log": self.log,
            }
        )
        _add_provenance(record, self)
        # Keyed on a phase having a *name*, not on there being more than one of
        # them, so the point entry and the filenames on disk always agree: a
        # named phase writes `<phase>_<corner-id>.log`, so it must be listed
        # here even when the manifest declares exactly one phase, or when a
        # multi-deck point failed on its first deck and only ran that one. The
        # implicit phase of a manifest with no `phases` key is unnamed, so a
        # single-deck record keeps exactly the shape it had before this key.
        if any(run.name for run in self.phases):
            record["phases"] = [p.as_dict() for p in self.phases]
        if self.missing:
            record["missing_measurements"] = self.missing
        if self.not_measured:
            record["not_measured"] = self.not_measured
        if self.replayed:
            record["replayed"] = True
        written = {
            name: raw.path.name
            for name, raw in self.raw_files.items()
            if raw.exists()
        }
        if written:
            record["raw_files"] = written
        if self.raw_files_missing:
            record["raw_files_missing"] = self.raw_files_missing
        if self.message:
            record["message"] = self.message
        return record


def _finite_number(token: str) -> float | None:
    """The token as a float, or None unless it is a complete, finite number."""
    if not _NUMBER_RE.fullmatch(token):
        return None
    value = float(token)
    return value if math.isfinite(value) else None


def parse_measurements_checked(
    text: str, raw_names: list[str] | tuple[str, ...] = ()
) -> tuple[dict[str, float], dict[str, str]]:
    """Like :func:`parse_measurements`, also returning rejected tokens.

    The second dict maps a measurement name to the value token that was
    rejected (malformed, truncated, or overflowing to infinity). Rejected
    names are absent from the first dict.
    """
    found: dict[str, float] = {}
    invalid: dict[str, str] = {}
    for line in text.splitlines():
        match = _MEAS_LET_RE.match(line)
        if match:
            value = _finite_number(match.group(2))
            if value is None:
                invalid[match.group(1)] = match.group(2)
            else:
                found[match.group(1)] = value
    for name in raw_names:
        # Not end-anchored: ngspice appends extra fields after a trig/targ
        # measurement's value on the same line (e.g.
        # "res_tau = 3.8e-09 targ= 2.0e-07 trig= 1.9e-07"), which an
        # end-anchored pattern would silently fail to match. The value is
        # instead the first whitespace-delimited token, validated whole.
        pattern = re.compile(
            rf"^\s*{re.escape(name)}\s*=\s*(\S+)",
            re.IGNORECASE | re.MULTILINE,
        )
        match = pattern.search(text)
        if match:
            value = _finite_number(match.group(1))
            if value is None:
                invalid[name] = match.group(1)
            else:
                found[name] = value
    return found, invalid


def parse_measurements(text: str, raw_names: list[str] | tuple[str, ...] = ()) -> dict[str, float]:
    """Extract every measurement from raw ngspice batch output.

    Two independent forms are recognised:

    - ``let``-expression measures, printed by the harness as ``m_<name> =
      <value>`` (bandgap's convention, kept verbatim).
    - raw ``.measure`` results, which ngspice prints automatically in batch
      mode as ``<name> = <value>`` (no ``m_`` prefix). These are only
      searched for by *known* name (``raw_names``, from the testbench
      manifest) rather than a generic ``name = value`` pattern, so an
      unrelated log line (e.g. a echoed ``.param``) can never be mistaken
      for a measurement.

    Only complete, finite numeric values are returned; see
    :func:`parse_measurements_checked` for the rejected tokens.
    """
    return parse_measurements_checked(text, raw_names)[0]


#: The banner ``_run_phase`` writes FIRST to a timed-out point's log. A log
#: starting with it is a killed deck's, whatever complete-looking output
#: follows the banner -- it is never replayable success evidence (#973).
_TIMEOUT_MARKER = "TIMEOUT after "


def _replayable_phase_log(
    log_path: Path, phase: Phase
) -> tuple[str, dict[str, float]] | None:
    """This phase's log text and parsed measurements, if it is a completed
    success worth replaying.

    A log qualifies only when it exists, is not empty, does not carry the
    per-point timeout banner (written FIRST, so even a killed deck whose
    retained partial output happens to contain every measurement can never
    pass this check), and parses to every *required* measurement the phase
    declares -- the same completeness rule that fails a live point. Anything
    else returns ``None`` and the caller re-runs the point.

    The measurements are the very parse that qualification reads, handed
    back so the caller does not parse the same text a second time.
    """
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if not text.strip() or text.lstrip().startswith(_TIMEOUT_MARKER):
        return None
    measurements, _ = parse_measurements_checked(text, phase.raw_measures.keys())
    if [n for n in phase.required_measure_names if n not in measurements]:
        return None
    return text, measurements


def replay_point(
    tb: Testbench,
    point: PvtPoint,
    workdir: Path,
    log_dir: Path,
    host: str = "",
) -> PointResult | None:
    """Rebuild one PVT point's result from its existing per-phase logs.

    ``--resume`` calls this before dispatching the grid: a point whose every
    phase's log qualifies (:func:`_replayable_phase_log`) is synthesized here
    instead of being re-simulated. The measurements are a pure function of
    the log text -- ``parse_measurements_checked``, the same parser the live
    path uses -- so this adds no second parser and no new on-disk format
    (#973). Returns ``None`` when any phase's log does not qualify; the
    caller then re-runs the WHOLE point, exactly as an ordinary run would
    (a point is never half-replayed).

    Provenance limits, stated rather than papered over: ``seconds`` is 0
    (the earlier attempt's per-deck wall clock is not in the log), and
    ``host`` is the caller-supplied attribution -- the recording host for a
    local-backend attempt, empty ("unattributed") for an off-host one, whose
    per-point executing hosts a raw log does not name. ``simulator``, ``init``
    and ``solver`` ARE re-derived from the log's own text, the same way the
    live path derives them, so those attributions survive the replay.
    """
    runs: list[PhaseRun] = []
    measurements: dict[str, float] = {}
    raw_files: dict[str, RawFile] = {}
    raw_missing: list[str] = []
    for phase in tb.run_phases:
        run_id = phase.run_id(point.corner_id)
        log_path = log_dir / f"{run_id}.log"
        replayed = _replayable_phase_log(log_path, phase)
        if replayed is None:
            return None
        text, phase_measurements = replayed
        measurements.update(phase_measurements)
        # Mirrors capture_raw_files' resolution, minus the copy: a retained
        # raw file was already banked into log_dir by the attempt that ran
        # the deck; a non-retained one still lives (or lived) in the scratch
        # tree. A file that is gone is data, not an error -- exactly the
        # treatment a live run's absent raw file gets.
        for spec in phase.raw_files:
            if spec.retain:
                path = log_dir / f"{run_id}-{spec.name}"
            else:
                rundir = workdir / f"{run_id}.d" if phase.raw_files else workdir
                path = rundir / spec.name
            # Presence goes through the RawFile wrapper, exactly as the live
            # path's missing-raw detection does -- the replayed record's
            # raw_files_missing must answer the same question with the same
            # predicate, not a plain path.exists().
            raw = RawFile(name=spec.name, path=path, columns=spec.columns)
            raw_files[spec.name] = raw
            if not raw.exists():
                raw_missing.append(spec.name)
        runs.append(
            PhaseRun.from_output(
                text,
                name=phase.name,
                status="ok",
                deck=f"{run_id}.spice",
                log=log_path.name,
                seconds=0.0,
                host=host,
            )
        )

    return _finish_point(
        tb, point, runs, measurements, raw_files, raw_missing, replayed=True
    )


def _finish_point(
    tb: Testbench,
    point: PvtPoint,
    runs: list[PhaseRun],
    measurements: dict[str, float],
    raw_files: dict[str, RawFile],
    raw_missing: list[str],
    *,
    seconds: float = 0.0,
    failed: PhaseRun | None = None,
    missing: Sequence[str] = (),
    not_measured: Sequence[str] = (),
    replayed: bool = False,
) -> PointResult:
    """Reduce a point's per-phase runs into its ONE :class:`PointResult`.

    The single home of the phase-to-point rules, shared by the live path
    (:func:`run_point`) and the replay path (:func:`replay_point`) so a
    replayed point's record row is shaped exactly like a simulated one. Two
    copies of these rules is how solver provenance came to be re-derived on
    one path and not the other (``d390cd09``). Every ``PhaseRun`` of a
    replayed point carries the same caller-supplied ``host``, so the host
    rule below reduces to that host -- or to unattributed when it is empty.
    """
    # Distinct, named hosts only: an unattributed deck must not turn a
    # single-host point into a "host-a+" string, and a phased point that ran
    # entirely on one machine still reports that one machine.
    hosts = list(dict.fromkeys(run.host for run in runs if run.host))
    # Same rule as hosts: distinct, named values only, so a deck whose output
    # did not name a version cannot turn a single-version point into "x+".
    simulators = list(dict.fromkeys(run.simulator for run in runs if run.simulator))
    # Unlike hosts, a deck that did not show the init file makes the whole
    # point unattributed: one deck run without the configuration is exactly
    # the case the record must not paper over.
    inits = list(dict.fromkeys(run.init for run in runs))
    # Same rule as hosts and simulators, not the stricter init rule: a solver
    # the output simply did not name is missing evidence about that deck, not
    # evidence that a different solver ran, so it must not erase a sibling
    # deck's named one.
    solvers = list(dict.fromkeys(run.solver for run in runs if run.solver))
    common = {
        "point": point,
        "raw_files": raw_files,
        "raw_files_missing": raw_missing,
        "seconds": seconds,
        "deck": runs[0].deck,
        "log": runs[0].log,
        "phases": tuple(runs),
        "host": "+".join(hosts),
        "simulator": "+".join(simulators),
        "init": "+".join(inits) if all(inits) else "",
        "solver": "+".join(solvers),
    }

    if failed is not None:
        return PointResult(
            status=failed.status,
            measurements=measurements,
            missing=list(missing),
            not_measured=list(not_measured),
            message=failed.message,
            **common,
        )

    if tb.derived is not None and tb.derived.measures:
        try:
            measurements.update(
                derive_point_measures(
                    tb.derived, _point_view(tb, point, measurements, raw_files)
                )
            )
        except DerivedError as exc:
            # The reduction is evidence too, and a deterministic failure is
            # reported, not retried -- on either path.
            return PointResult(
                status="error",
                measurements=measurements,
                message=str(exc),
                replayed=replayed,
                **common,
            )

    return PointResult(
        status="ok",
        measurements=measurements,
        not_measured=[n for n in tb.measure_names if n not in measurements],
        replayed=replayed,
        **common,
    )


def run_point(
    tb: Testbench,
    pdk: Pdk,
    point: PvtPoint,
    workdir: Path,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    log_dir: Path | None = None,
    omp_env: Mapping[str, str] | None = None,
    backend=None,
) -> PointResult:
    """Simulate one PVT point. Never raises for simulation failure.

    ``workdir`` holds the generated deck (scratch, disposable). ``log_dir``
    -- when given -- is where the raw ngspice output lands as
    ``<corner-id>.log``; that is the ``sim/<slug>/corners/<record-id>/``
    directory from ``sim/README.md``. It defaults to ``workdir`` so a
    throwaway run does not touch the evidence tree.

    When the manifest declares ``raw_files``, ngspice is run from a per-point
    subdirectory ``<workdir>/<corner-id>.d/`` instead of from ``workdir``
    itself, so that two points writing the same ``wrdata`` filename cannot
    overwrite each other under ``-j``. The generated deck stays at
    ``<workdir>/<corner-id>.spice`` (it is passed to ngspice by absolute path),
    so the documented reproduce-by-hand invocation is unchanged.

    A manifest that declares ``phases`` runs **one ngspice invocation per
    phase, per point**, in manifest order, and reduces them into ONE result:
    the measurements merge into one row, the raw files merge into one map, and
    the campaign's ``derive_point()`` runs once over the merged pair. Each
    phase's own files are prefixed with its name -- ``push_ss_125c_3.63v.log``,
    ``jit_ss_125c_3.63v.log`` -- which is the ``[<kind>_]`` corner-id field
    ``sim/README.md`` already ratifies. Phases stop at the first one that fails
    or errors: the record's claim is the whole set, so continuing would only
    produce a point that looks half-measured.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    log_dir = workdir if log_dir is None else log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    measurements: dict[str, float] = {}
    raw_files: dict[str, RawFile] = {}
    raw_missing: list[str] = []
    missing: list[str] = []
    not_measured: list[str] = []
    runs: list[PhaseRun] = []
    elapsed = 0.0
    failed: PhaseRun | None = None

    for phase in tb.run_phases:
        outcome = _run_phase(
            tb, phase, pdk, point, workdir, timeout_s, log_dir,
            omp_env=omp_env, backend=backend,
        )
        runs.append(outcome.run)
        elapsed += outcome.run.seconds
        measurements.update(outcome.measurements)
        raw_files.update(outcome.raw_files)
        raw_missing.extend(outcome.raw_missing)
        missing.extend(outcome.missing)
        not_measured.extend(outcome.not_measured)
        if outcome.run.status != "ok":
            failed = outcome.run
            break

    return _finish_point(
        tb, point, runs, measurements, raw_files, raw_missing,
        seconds=elapsed, failed=failed, missing=missing,
        not_measured=not_measured,
    )


def _write_log(log_path: Path, output: str | bytes) -> str | None:
    """Write raw ngspice output (or a timeout banner) to ``log_path``.

    Returns ``None`` on success, or a short message describing the failure if
    the write raised ``OSError`` -- e.g. the untracked ``corners/<record-id>/``
    directory getting removed mid-run by a concurrent worktree-hygiene pass or
    a ``git clean`` (#271). The point has already produced whatever
    measurements it produced in memory, so losing the log write must degrade
    that one point rather than raising out of :func:`run_grid` and discarding
    every other point the grid already completed.
    """
    try:
        if isinstance(output, bytes):
            log_path.write_bytes(output)
        else:
            log_path.write_text(output)
    except OSError as exc:
        return f"log not written: {exc}"
    return None


def _capture_message(failures: dict[str, str]) -> str:
    return "; ".join(failures.values())


def _raw_missing(
    raw_files: dict[str, RawFile], failures: dict[str, str]
) -> list[str]:
    """Declared raw files with no readable capture at this point.

    A file whose retained copy failed is absent from ``raw_files`` entirely
    (see :func:`capture_raw_files`), so it is listed from ``failures``.
    """
    missing = [name for name, raw in raw_files.items() if not raw.exists()]
    missing.extend(name for name in failures if name not in missing)
    return missing


def _run_phase(
    tb: Testbench,
    phase: Phase,
    pdk: Pdk,
    point: PvtPoint,
    workdir: Path,
    timeout_s: int,
    log_dir: Path,
    omp_env: Mapping[str, str] | None = None,
    backend=None,
) -> _PhaseOutcome:
    """One deck, one PVT point: compose, run, parse, capture.

    Everything that used to be the body of :func:`run_point` up to the derived
    reduction. The reduction is not here: it runs **once** over every phase's
    merged measurements and raw files (:func:`_finish_point`, reached through
    :func:`run_point`) -- reducing the decks together is the whole reason they
    share a record.
    """
    run_id = phase.run_id(point.corner_id)
    deck_path = workdir / f"{run_id}.spice"
    log_path = log_dir / f"{run_id}.log"
    deck_path.write_text(compose_deck(tb, pdk, point, phase))
    rundir = workdir
    if phase.raw_files:
        rundir = workdir / f"{run_id}.d"
        rundir.mkdir(parents=True, exist_ok=True)
        # A resumed point runs in the directory its interrupted attempt used.
        # Only this attempt's files may reach the reduction or the record.
        try:
            for spec in phase.raw_files:
                for stale in (rundir / spec.name, log_dir / f"{run_id}-{spec.name}"):
                    if stale.exists():
                        stale.unlink()
        except OSError as exc:
            return _PhaseOutcome(
                run=PhaseRun(
                    name=phase.name, status="error", deck=deck_path.name,
                    log=log_path.name,
                    message=f"an earlier attempt's raw file could not be removed: {exc}",
                ),
                raw_missing=[spec.name for spec in phase.raw_files],
            )

    # An empty/absent `omp_env` must leave the child's environment BIT-FOR-BIT
    # ambient -- passing `env=dict(os.environ)` instead of `env=None` is not
    # equivalent for every libc/OS combination, and this path is the one every
    # committed evidence record was taken through. The local backend applies
    # exactly that rule; an off-host backend documents why it ignores the pin.
    backend = backend if backend is not None else LocalBackend()
    if hasattr(backend, "declare_outputs"):
        backend.declare_outputs(run_id, [spec.name for spec in phase.raw_files])

    try:
        deck_run = backend.run_deck(deck_path, rundir, timeout_s, omp_env or None)
    except FileNotFoundError as exc:
        raise NgspiceMissing(str(exc)) from exc
    except CapacityRefused as exc:
        # One full fleet must not discard the points already measured.
        deck_run = DeckRun(
            output="", returncode=-1, seconds=0.0, execution_failed=True,
            detail=str(exc),
        )
    if deck_run.timed_out:
        # The marker comes first so a truncated log cannot be mistaken for a
        # completed run; whatever output the backend retained follows it.
        timeout_log = f"TIMEOUT after {timeout_s}s\n"
        if deck_run.output:
            timeout_log += f"--- partial simulator output ---\n{deck_run.output}"
            if not timeout_log.endswith("\n"):
                timeout_log += "\n"
        log_write_error = _write_log(log_path, timeout_log)
        # A killed deck never reached its `wrdata` line, so every declared raw
        # file is reported absent rather than left unexplained.
        capture_failures: dict[str, str] = {}
        timed_out_raw = capture_raw_files(
            tb, point, rundir, log_dir, phase, failures=capture_failures
        )
        message = f"ngspice timed out after {timeout_s}s"
        if deck_run.detail:
            message = f"{message} ({deck_run.detail})"
        if log_write_error:
            message = f"{message}; {log_write_error}"
        if capture_failures:
            message = f"{message}; {_capture_message(capture_failures)}"
        return _PhaseOutcome(
            run=PhaseRun(
                name=phase.name,
                status="error",
                deck=deck_path.name,
                log=log_path.name,
                seconds=deck_run.seconds,
                message=message,
                host=deck_run.host,
            ),
            raw_files=timed_out_raw,
            raw_missing=_raw_missing(timed_out_raw, capture_failures),
        )
    output = deck_run.output
    returncode = deck_run.returncode
    elapsed = deck_run.seconds
    log_write_error = _write_log(log_path, deck_run.log_bytes if deck_run.log_bytes is not None else output)

    # Capture what the deck wrote BEFORE anything else looks at this point: a
    # retained raw file is evidence, and it has to be banked whether the point
    # went on to pass, fail a required measurement, or break its reduction.
    capture_failures = {}
    raw_files = capture_raw_files(
        tb, point, rundir, log_dir, phase, failures=capture_failures
    )
    raw_missing = _raw_missing(raw_files, capture_failures)

    measurements, invalid_values = parse_measurements_checked(
        output, phase.raw_measures.keys()
    )
    # Only *required* measurements can fail a point. An absent optional
    # measurement is the campaign's pass condition ("this must never assert"),
    # and treating it as a failure used to discard every measurement the same
    # point took successfully.
    missing = [n for n in phase.required_measure_names if n not in measurements]
    not_measured = [
        name for name in phase.measure_names
        if tb.is_optional(name) and name not in measurements
    ]

    if missing:
        errors = "; ".join(_ERROR_RE.findall(output)[:3])
        first_error = next(
            (line.strip() for line in output.splitlines() if _ERROR_RE.match(line)), ""
        )
        message = (
            first_error or errors or f"ngspice exit {returncode}, no measurements parsed"
        )
        bad = [f"{n}={invalid_values[n]!r}" for n in missing if n in invalid_values]
        if bad:
            message = (
                f"invalid (non-numeric, incomplete or non-finite) value for "
                f"required measurement(s): {', '.join(bad)}; {message}"
            )
        if deck_run.execution_failed and deck_run.detail:
            message = f"{deck_run.detail}; {message}"
        if log_write_error:
            message = f"{message}; {log_write_error}"
        if capture_failures:
            message = f"{message}; {_capture_message(capture_failures)}"
        status = "failed"
    elif deck_run.execution_failed:
        # The execution layer reported a terminal failure even though every
        # required measurement parsed (a partial log can look complete). The
        # measurements and artefacts stay on the record as evidence, but the
        # point must not pass, and the fail-stop keeps later phases from
        # running on top of it.
        message = deck_run.detail or f"execution failed (exit {returncode})"
        if log_write_error:
            message = f"{message}; {log_write_error}"
        if capture_failures:
            message = f"{message}; {_capture_message(capture_failures)}"
        status = "failed"
    elif log_write_error or capture_failures:
        # The point otherwise measured cleanly, but its evidence log -- the
        # file this record's `log` field names -- or a requested retained raw
        # file does not exist on disk. Reporting "ok" here would misrepresent
        # what actually got recorded, so this degrades the point to "error"
        # instead of discarding it (or the rest of the grid) outright (#271,
        # #724). The fail-stop in `run_point` then skips later phases.
        problems = [m for m in (log_write_error, _capture_message(capture_failures)) if m]
        message = "; ".join(problems)
        status = "error"
    else:
        message = ""
        status = "ok"

    measurement_failure_only = bool(
        missing and returncode == 0 and not deck_run.execution_failed
        and not log_write_error and not capture_failures
        and "simulation(s) aborted" not in output.lower()
    )
    return _PhaseOutcome(
        run=PhaseRun.from_output(
            output,
            name=phase.name,
            status=status,
            deck=deck_path.name,
            log=log_path.name,
            seconds=elapsed,
            message=message,
            host=deck_run.host,
            measurement_failure_only=measurement_failure_only,
        ),
        measurements=measurements,
        missing=missing,
        # Carried even on success so that a *later* phase's failure still
        # reports what this one legitimately did not measure.
        not_measured=not_measured,
        raw_files=raw_files,
        raw_missing=raw_missing,
    )


def capture_raw_files(
    tb: Testbench, point: PvtPoint, rundir: Path, log_dir: Path,
    phase: Phase | None = None,
    failures: dict[str, str] | None = None,
) -> dict[str, RawFile]:
    """Resolve the manifest's ``raw_files`` against what this point wrote.

    Runs immediately after ngspice returns, so the reduction sees the file
    while it is still on disk and a ``retain`` file is banked as evidence
    before anything can go wrong downstream.

    ``phase`` scopes this to one deck of a phased manifest -- only that deck's
    declared files, and its own ``[<kind>_]<corner-id>`` stem for a retained
    copy. Omitted (the single-deck case) it is every declared file, under the
    bare ``<corner-id>`` stem, exactly as before.

    A ``retain`` file is copied out of the point's scratch directory into
    ``log_dir`` (``corners/<record-id>/``) as ``<corner-id>-<name>``, alongside
    the point's own ``<corner-id>.log``, and the returned :class:`RawFile`
    points at that retained copy -- a reduction and a later reader then read
    the same bytes. Everything else stays in the git-ignored scratch tree,
    where it is still readable by ``derive_point`` and, because nothing deletes
    the work directory, by ``derive_tables`` after every point has run.

    A declared file the deck never wrote yields a :class:`RawFile` whose
    ``exists()`` is ``False`` rather than an exception.

    A ``retain`` copy that fails with ``OSError`` (full disk, the evidence
    directory removed mid-run) never raises either. Any partial destination is
    removed, and the file is left out of the returned mapping altogether, so
    no reduction can read a failed copy as evidence even when that removal
    itself fails. When the caller passes a ``failures`` dict,
    ``failures[<name>]`` receives a message naming the file and the copy error,
    plus the cleanup error if the partial copy could not be removed (#724).
    Callers must report every ``failures`` key as missing; use
    :func:`_raw_missing`.
    """
    specs = tb.raw_files if phase is None else phase.raw_files
    run_id = point.corner_id if phase is None else phase.run_id(point.corner_id)
    captured: dict[str, RawFile] = {}
    for spec in specs:
        source = rundir / spec.name
        path = source
        if spec.retain and source.is_file():
            path = log_dir / f"{run_id}-{spec.name}"
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, path)
            except OSError as exc:
                message = f"retained raw file {spec.name!r} not captured: {exc}"
                try:
                    path.unlink(missing_ok=True)
                except OSError as cleanup_exc:
                    # The partial copy may still be on disk. It is kept out of
                    # the returned capture below either way, so no reduction
                    # can reach it; the record has to say it is there.
                    message = (
                        f"{message}; partial copy {path.name!r} could not be "
                        f"removed: {cleanup_exc}"
                    )
                if failures is not None:
                    failures[spec.name] = message
                # Never hand a reduction the destination of a failed copy, even
                # if it is still on disk: the file is absent from the capture
                # and the caller reports it in ``raw_files_missing``.
                continue
        captured[spec.name] = RawFile(
            name=spec.name, path=path, columns=spec.columns
        )
    return captured


def _point_view(
    tb: Testbench,
    point: PvtPoint,
    measurements: dict[str, float],
    raw_files: dict[str, RawFile] | None = None,
) -> PointView:
    """The read-only view handed to a campaign's ``derive_point()``."""
    params = {str(k): str(v) for k, v in tb.params.items()}
    params.update(point.params)
    return PointView(
        corner=point.corner.name,
        corner_id=point.corner_id,
        temp_c=point.temp_c,
        vdd=point.vdd,
        axes=point.axes,
        params=params,
        measurements=dict(measurements),
        raw_files=dict(raw_files or {}),
    )


def run_grid(
    tb: Testbench,
    pdk: Pdk,
    points: list[PvtPoint],
    workdir: Path,
    jobs: int = 1,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    on_result=None,
    log_dir: Path | None = None,
    backend=None,
    replay: dict[str, PointResult] | None = None,
) -> list[PointResult]:
    """Run every PVT point; results come back in grid order regardless of jobs.

    Under ``jobs > 1`` each ngspice worker is given an explicit OpenMP thread
    budget (``sim/harness/omp.py``) so that the grid's process-level fan-out
    does not multiply against ngspice's own internal thread count -- the
    self-oversubscription #241/#244 fixed for the shell campaign path but not
    for this one. A serial run is left exactly as it was.

    ``replay`` (``--resume``, #973) maps corner-id -> a pre-built
    :class:`PointResult` (:func:`replay_point`): those points are handed back
    without any backend call, and every other point runs exactly as before.
    """
    results: list[PointResult | None] = [None] * len(points)
    backend = backend if backend is not None else LocalBackend()
    # The OpenMP budget divides *this* host between *this* host's ngspice
    # workers. It is meaningless -- and actively misleading in provenance --
    # when the workers are not on this host, so it is only computed for a
    # backend that actually runs ngspice here.
    omp_env = omp_env_overrides(jobs) if backend.name == LocalBackend.name else {}
    if hasattr(backend, "prepare"):
        backend.prepare(len(points))

    def _one(index_point):
        index, point = index_point
        result = (replay or {}).get(point.corner_id)
        if result is None:
            result = run_point(
                tb, pdk, point, workdir, timeout_s=timeout_s, log_dir=log_dir,
                omp_env=omp_env, backend=backend,
            )
        results[index] = result
        if on_result is not None:
            on_result(result)
        return result

    if jobs <= 1:
        for item in enumerate(points):
            _one(item)
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            list(pool.map(_one, enumerate(points)))

    return [r for r in results if r is not None]
