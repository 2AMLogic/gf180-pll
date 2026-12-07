"""output-range divergence probe (#1176): one operating point, re-run under each differing input.

**This directory measures the environment, not the design.** It mints no
evidence record, and no number here describes this PLL. It exists so that the
attribution of the non-nominal divergence between the output-range baseline
(``20260819-160843-4e32f91``) and the grid record compared with it
(``20261111-184929-73837b9``) can be re-derived by a reader instead of
asserted. The findings are in ``README.md``; this file only makes them.

A *cell* is one combination, at ``ff`` / -40 C / 2.97 V / ``hi``
(``op=hiin1p364``), of the inputs that differ between those two records:

``build``   the simulator binary: the pinned build (``47p1``) or ``42``
            (``/usr/bin``). Neither record's ngspice-46 was available.
``pin``     the open_pdks tree the deck includes: the committed pin or the
            baseline's ``c6d73a35``.
``init``    the simulator init file staged in ngspice's working directory:
            ``wnflag`` (the DR-040 reference bytes), ``none`` (no settings),
            ``hsa`` (``set ngbehavior=hsa``, the only setting the baseline's
            own log evidences), ``hsa+wnflag`` (both).
``deck``    ``harness`` (the committed manifest, composed as a run composes
            it), ``august`` (the baseline's own deck: its generated header,
            read from its committed log, including its committed snapshot;
            two path substitutions), or ``augusthf`` (the baseline's DUT and
            stimulus elements inside the harness's deck form).

The two decks are not the same netlist: between the two records the DUT
export gained the lock-detector window trim (``LDT0..LDT3``) and moved
loop-filter C2 to the option-B MIM. Three deck edits split that:
``--c2`` switches C2's MIM variant, ``--delaywin august`` gives
``delaywin_3v3`` the baseline's body (port list kept), and ``--dangling``
adds the harness's four ``vldt`` sources to ``augusthf``, driving nodes the
baseline DUT has no port for.

A cell runs through ``sim.harness.execution``: the ``local`` backend (a
child process, the invocation every committed local record was taken through)
or, at the committed pin, init and build only, one job on the ``batch``
fleet. Either way nothing is written under ``records/`` or ``corners/``; the
cell's log is appended to ``logs/`` and never overwritten. The pinned-pin
override is in-process and lasts for the run: ``sim/pdk.json`` is never
edited. Run local cells with ``OMP_NUM_THREADS=1``: the thread count is not a
deck input (the first cell, run with the build's own threading, prints the
same measurements as its single-threaded repeat, in twice the wall time).

Usage:
    OMP_NUM_THREADS=1 probe.py run --build 47p1 --pin f6eeac7d \
        --init wnflag --deck harness
    probe.py run --backend batch --build 47p1 --pin f6eeac7d \
        --init wnflag --deck augusthf --dangling trim
    probe.py table     # every cell beside the two committed rows
    probe.py groups    # cells whose every printed number is identical
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import hashlib
import io
import os
import platform
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
SIM_DIR = REPO_ROOT / "sim"
sys.path.insert(0, str(SIM_DIR))

from harness import (  # noqa: E402
    batch,
    cli,
    corners as corners_mod,
    execution,
    pdk as pdk_mod,
    runner,
    siminit,
    testbench,
)

LOGS = HERE / "logs"
SCRATCH = SIM_DIR / "output-range" / "work" / "divergence-probe"

BASELINE_RECORD = "20260819-160843-4e32f91"
GRID_RECORD = "20261111-184929-73837b9"
BASELINE_LOG = (SIM_DIR / "output-range" / "corners" / BASELINE_RECORD
                / "ff_-40c_2.97v_hi.log")
BASELINE_SNAPSHOT = (SIM_DIR / "output-range" / "netlist-snapshots"
                     / f"{BASELINE_RECORD}.spice")
GRID_LOG = (SIM_DIR / "output-range" / "corners" / GRID_RECORD
            / "ff_-40c_2.97v_hiin1p364.log")
DUT_EXPORT = REPO_ROOT / "design" / "netlist" / "pll_top.spice"
HARNESS_STIMULUS = SIM_DIR / "output-range" / "testbench" / "tb_output_range_harness.sp"
#: ``august`` is the baseline's own deck; ``augusthf`` is its DUT and
#: stimulus elements in the harness's deck form (``compose_august_hf_deck``).
DECK_FORMS = ("harness", "august", "augusthf")
C2_RE = re.compile(r"^(XCF5 VCTRL VSS )cap_mim_2f0_m\dm\d(_noshield .*)$", re.MULTILINE)
C2_VARIANTS = ("m2m3", "m4m5")
BASELINE_PDK_DIR = "/Users/rwalters/.volare/gf180mcuD"
BASELINE_DUT_INCLUDE = (
    "/Users/rwalters/GitHub/gf180-pll/.loom/worktrees/issue-164"
    "/sim/output-range/work/dut_output_range.sp")

PINS = {
    "f6eeac7d": "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7",
    "c6d73a35": "c6d73a35f524070e85faff4a6a9eef49553ebc2b",
}
OLD_PIN_TREE = Path(
    "~/.volare/volare/gf180mcu/versions"
    f"/{PINS['c6d73a35']}/gf180mcuD").expanduser()

BUILDS = {
    "47p1": None,
    "42": "/usr/bin",
}

PROBE_MARK = "gf180-pll-output-range-divergence-probe"
INITS = {
    "wnflag": siminit.INIT_TEXT,
    "none": f"* probe control: no simulator settings\n"
            f"echo {PROBE_MARK} init=none\n",
    # One token: `set ngbehavior=hs a` would set the variable to `hs` and
    # start a second (empty) variable called `a` -- ngspice echoes only
    # "Compatibility modes selected: hs" for it.
    "hsa": f"set ngbehavior=hsa\n"
           f"echo {PROBE_MARK} init=hsa\n",
    "hsa+wnflag": f"set ngbehavior=hsa\n"
                  f"set wnflag=1\n"
                  f"echo {PROBE_MARK} init=hsa+wnflag\n",
}

OP = "hiin1p364"
CORNER, TEMP, SUPPLY = "ff", "-40", "2.97"


def sha256(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def compose_august_deck(pdk_dir: Path) -> str:
    """The baseline's deck for this point, verbatim but for the PDK directory.

    The header is read from the baseline's own committed log (everything
    between its first ``.include`` and its ``.end``), so nothing is retyped;
    the two substitutions are the PDK directory (the ``pin`` axis) and the
    DUT+stimulus include, which points at a long-gone work directory and is
    repointed at the committed snapshot the baseline record names.
    """
    lines = BASELINE_LOG.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(".include "))
    end = next(i for i, line in enumerate(lines[start:], start) if line == ".end")
    header = lines[start:end + 1]
    pdk_lines = [line for line in header if BASELINE_PDK_DIR in line]
    dut_lines = [line for line in header if BASELINE_DUT_INCLUDE in line]
    if len(pdk_lines) != 5 or len(dut_lines) != 1:
        raise SystemExit(
            "baseline header is not the shape this probe was written against: "
            f"{len(pdk_lines)} PDK line(s), {len(dut_lines)} DUT include(s)")
    out = [line.replace(BASELINE_PDK_DIR, str(pdk_dir)) for line in header]
    out = [line.replace(BASELINE_DUT_INCLUDE, str(BASELINE_SNAPSHOT)) for line in out]
    return "\n".join(out) + "\n"


def with_c2(text: str, variant: str) -> str:
    """``text`` with loop-filter C2's MIM variant set to ``variant``.

    The one ``XCF5`` instance line is the only thing touched; a deck without
    exactly one such line is refused rather than silently left as it was.
    """
    changed, count = C2_RE.subn(
        lambda m: f"{m.group(1)}cap_mim_2f0_{variant}{m.group(2)}", text)
    if count != 1:
        raise SystemExit(f"expected exactly one XCF5 line, found {count}")
    return changed


DELAYWIN_RE = re.compile(r"^\.subckt delaywin_3v3 [^\n]*\n(.*?)^\.ends", re.DOTALL | re.MULTILINE)


def with_delaywin(dut_text: str, body_from: str) -> str:
    """``dut_text`` with the body of ``delaywin_3v3`` taken from ``body_from``.

    The header line -- the port list, which the trimmed DUT's callers wire --
    is ``dut_text``'s own; only what sits between it and ``.ends`` is swapped,
    so the trim inputs stay listed and simply go unused.
    """
    here, there = DELAYWIN_RE.search(dut_text), DELAYWIN_RE.search(body_from)
    if not here or not there:
        raise SystemExit("expected one delaywin_3v3 subcircuit in each text")
    # The match runs to the end of ``.ends``; the header is what precedes
    # the captured body.
    header_length = len(here.group(0)) - len(here.group(1)) - len(".ends")
    return (dut_text[:here.start() + header_length] + there.group(1)
            + dut_text[here.end() - len(".ends"):])


def edit_dut(dut_text: str, edits: dict[str, str]) -> str:
    """Apply the requested DUT edits, in a fixed order, to a copy of the text."""
    if "delaywin" in edits:
        if edits["delaywin"] != "august":
            raise SystemExit(f"unknown delaywin edit {edits['delaywin']!r}")
        dut_text = with_delaywin(dut_text, BASELINE_SNAPSHOT.read_text())
    if "c2" in edits:
        dut_text = with_c2(dut_text, edits["c2"])
    return dut_text


def compose_harness_deck() -> str:
    """The committed manifest's deck for this point, composed the way a run
    composes it, without running anything (deck composition never does)."""
    tb = testbench.load(cli._resolve_tb_path("output-range"))
    pdk = pdk_mod.find_pdk()
    points = corners_mod.build_sweep_grid(
        corners_mod.resolve_corners([CORNER]), [float(TEMP)],
        corners_mod.supply_points(float(SUPPLY), 0),
        axes=tb.sweeps, blocks=tb.grid_blocks,
        axis_filter=cli.parse_axis_filters([f"op={OP}"]),
    )
    matching = [point for point in points if point.corner_id.endswith(f"v_{OP}")]
    if len(matching) != 1:
        raise SystemExit(f"expected one point for op={OP}, got {len(matching)}")
    return runner.compose_deck(tb, pdk, matching[0])


#: Parameters the baseline's elements name that the harness header does not
#: define (the harness fragment renamed the transient controls ``kt*``).
AUGUST_ONLY_PARAMS = ("iunit", "t_force", "tmax", "tstop")


def compose_august_hf_deck(pdk_dir: Path, dangling: str = "") -> str:
    """The baseline's DUT and stimulus elements inside the harness's deck form.

    Everything the harness writes around a DUT -- the parameter block and the
    model includes in the harness's order, ``.temp``, the ``.options`` cards,
    the ``.measure`` cards, the ``.control`` block -- is the committed
    manifest's own, byte for byte; the two ``.include`` cards it would send
    to the current DUT export and stimulus fragment are replaced by the
    baseline snapshot's text, from its top through its ``.model SWFORCE``
    line. What that cuts off is the snapshot's own tail -- its ``.options``,
    ``.csparam``, ``.measure`` and ``.control`` cards -- because the harness
    form supplies those. The baseline's elements name five parameters the
    harness header does not define; ``vsup`` becomes an alias of ``vdd_val``
    (as the harness fragment has it) and the other four are read from the
    baseline's own header, not retyped.

    With ``dangling`` the harness fragment's four lock-detector trim sources
    (``vldt0`` .. ``vldt3``, copied from the fragment) are added, either where
    the fragment has them (``trim``, after ``vcpb1``) or as the last elements
    of the deck (``last``). The baseline's DUT has no trim ports, so they
    drive four nodes nothing else touches: the circuit the loop sees is
    unchanged; the netlist the simulator orders and solves is not, and the
    two placements order it differently.
    """
    snapshot = BASELINE_SNAPSHOT.read_text()
    model_line = snapshot.index(".model SWFORCE")
    elements = snapshot[:snapshot.index("\n", model_line) + 1]
    if dangling:
        trim = [line for line in HARNESS_STIMULUS.read_text().splitlines()
                if line.startswith(".param") is False and line.startswith("vldt")
                and " ldt" in line]
        if len(trim) != 4:
            raise SystemExit(f"expected four vldt source lines, found {len(trim)}")
        lines = elements.splitlines()
        if dangling == "trim":
            anchor = [i for i, line in enumerate(lines) if line.startswith("vcpb1 ")]
            if len(anchor) != 1:
                raise SystemExit("expected one vcpb1 line in the baseline stimulus")
            lines[anchor[0] + 1:anchor[0] + 1] = [""] + trim
        elif dangling == "last":
            lines += [""] + trim
        else:
            raise SystemExit(f"unknown dangling placement {dangling!r}")
        elements = "\n".join(lines) + "\n"
    header = compose_august_deck(pdk_dir).splitlines()
    needed = [".param vsup='vdd_val'"]
    for name in AUGUST_ONLY_PARAMS:
        found = [line for line in header if line.startswith(f".param {name}=")]
        if len(found) != 1:
            raise SystemExit(f"baseline header defines {name} {len(found)} times")
        needed.append(found[0])
    deck = compose_harness_deck()
    dut_include = f'.include "{DUT_EXPORT}"'
    stimulus_include = f'.include "{HARNESS_STIMULUS}"'
    if deck.count(dut_include) != 1 or deck.count(stimulus_include) != 1:
        raise SystemExit("harness deck is not the two-include shape this was written against")
    return (deck.replace(dut_include, elements.rstrip("\n"))
            .replace(stimulus_include, "\n".join(needed)))


def dc_op(output: str) -> dict[str, str]:
    """Node -> voltage from ngspice's ``Initial Transient Solution`` table."""
    match = re.search(
        r"Initial Transient Solution\n-+\n\n(.*?)\n\s*\n", output, re.DOTALL)
    table = {}
    if match:
        for line in match.group(1).splitlines():
            parts = line.split()
            if len(parts) == 2:
                table[parts[0]] = parts[1]
    return table


def measure(output: str, name: str) -> str:
    found = re.findall(rf"^{re.escape(name)}\s*=\s*(\S+)", output, re.MULTILINE)
    return found[-1] if found else ""


def gmin_path(output: str) -> str:
    steps = []
    for kind, state in re.findall(
            r"(?:Note|Warning): (Dynamic|True) gmin stepping (starting|failed|completed)",
            output, re.IGNORECASE):
        tag = kind.lower() + " " + state.lower()
        if tag not in steps:
            steps.append(tag)
    return " > ".join(steps) or "none"


def summarize(output: str) -> dict[str, str]:
    # Batch mode prints the banner only at exit (``ngspice-46 done``); a
    # version line is read from whichever end of the log carries one.
    banner = (re.search(r"\*\*\s*(ngspice-\d+)\s*:", output)
              or re.search(r"^\s*(ngspice-\d+)\s+done\s*$", output, re.MULTILINE | re.IGNORECASE))
    compat = re.search(r"Compatibility modes selected: (.*)", output)
    marker = re.search(rf"gf180-pll-(?:spiceinit-applied|{PROBE_MARK})\s*\S+.*", output)
    solver = re.search(r"Using (.+?) as Direct Linear Solver", output)
    op = dc_op(output)
    rows = re.search(r"No\. of Data Rows :\s*(\d+)", output)
    elapsed = re.search(r"Total elapsed time \(seconds\) =\s*([\d.]+)", output)
    lock_rise = "measured" if re.search(r"^t_lock_last_rise\s*=", output, re.MULTILINE) else "failed"
    return {
        "simulator": banner.group(1) if banner else "",
        "compat": compat.group(1).strip() if compat else "none",
        "init_marker": marker.group(0) if marker else "",
        "solver": solver.group(1).strip() if solver else "",
        "gmin": gmin_path(output),
        "dc_fb": op.get("fb", ""),
        "dc_dn": op.get("xdut.dn", ""),
        "dc_up": op.get("xdut.up", ""),
        "dc_vctrl": op.get("vctrl", ""),
        "vctrl_final": measure(output, "vctrl_final"),
        "dn_lvl": measure(output, "dn_lvl"),
        "lock_at_end": measure(output, "lock_at_end"),
        "lock_rise": lock_rise,
        "rows": rows.group(1) if rows else "",
        "elapsed_s": elapsed.group(1) if elapsed else "",
    }


def real_binary(executable: str) -> tuple[Path, str]:
    """The binary that finally runs, and its sha256.

    The pinned ``ngspice`` is a shell wrapper that execs the real build, so a
    wrapper is followed to its exec target rather than hashed as the build.
    """
    path = Path(executable).resolve()
    data = path.read_bytes()
    if data.startswith(b"#!") and b"exec " in data:
        target = re.search(rb"^exec (\S+)", data, re.MULTILINE).group(1).decode()
        path = Path(target)
        data = path.read_bytes()
    return path, sha256(data)


def normalise(text: str) -> str:
    """``<REPO>`` and ``<HOME>`` in place of this machine's directories.

    Same rule as every committed evidence record (issue #701): a log names
    what ran by version and checksum, never by a contributor's home directory
    or agent worktree. No measurement line names a path.
    """
    for path in (REPO_ROOT, Path.home()):
        text = text.replace(str(path) + "/", f"<{'REPO' if path == REPO_ROOT else 'HOME'}>/")
        text = text.replace(str(path), f"<{'REPO' if path == REPO_ROOT else 'HOME'}>")
    return text


def platform_fact() -> str:
    cpu = ""
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        found = re.search(r"^model name\s*:\s*(.*)$", cpuinfo.read_text(), re.MULTILINE)
        cpu = f", {found.group(1).strip()}" if found else ""
    try:
        load = f", load average {os.getloadavg()[0]:.2f} at start"
    except OSError:
        load = ""
    return (f"{platform.system()} {platform.machine()}, release {platform.release()}{cpu}, "
            f"{os.cpu_count()} logical CPUs{load}")


HARNESS_SUMMARY_PREFIXES = (
    "  - Simulator", "  - Executing simulator", "  - Simulator init",
    "  - Active solver", "  - PDK", "  - Execution:",
)


def write_log(cell: str, facts: list[tuple[str, str]], output: str) -> Path:
    LOGS.mkdir(exist_ok=True)
    target = LOGS / f"{cell}.log"
    if target.exists():
        raise SystemExit(f"{target} exists -- evidence is append-only; use --tag")
    head = [f"# gf180-pll output-range divergence probe (#1176) -- cell {cell}",
            f"# when: {_dt.datetime.now(_dt.timezone.utc).isoformat(timespec='seconds')}",
            f"# platform: {platform_fact()}"]
    head += [f"# {key}: {value}" for key, value in facts]
    target.write_text(normalise("\n".join(head) + "\n# ---- ngspice output ----\n" + output))
    return target


def pdk_facts(pin: str, pdk_dir: Path) -> list[tuple[str, str]]:
    models = pdk_dir / "libs.tech" / "ngspice"
    tree = pdk_mod.Pdk(path=pdk_dir, variant=pdk_dir.name, source="probe")
    return [
        ("pdk_pin", PINS[pin]),
        # The tree's own stamp, read back: the pin above is what was asked
        # for, this is what the directory on disk says it is.
        ("pdk_sources_open_pdks", tree.version),
        ("pdk_path", str(pdk_dir)),
        ("design.ngspice_sha256", sha256((models / "design.ngspice").read_bytes())),
        ("sm141064.ngspice_sha256", sha256((models / "sm141064.ngspice").read_bytes())),
    ]


def committed_pin() -> str:
    """The ``PINS`` name of the open_pdks revision ``sim/pdk.json`` pins now.

    Read by ``run`` alone: a cell at the committed pin is the ``~/.ciel`` tree
    the harness checks against that file, and a batch cell runs on an image
    carrying it. The committed logs name their own pins, so ``table`` and
    ``groups`` never ask, and a re-pin of ``sim/pdk.json`` stops neither.
    """
    live = pdk_mod.pinned_open_pdks()
    for name, sha in PINS.items():
        if sha == live:
            return name
    raise SystemExit(
        f"sim/pdk.json pins open_pdks {live}, not a revision this probe knows; "
        f"a cell can be named for {', '.join(f'{name} ({sha})' for name, sha in sorted(PINS.items()))} "
        "only. Check out a commit that pins one of these, or add the new pin to PINS.")


def make_backend(args: argparse.Namespace, pdk_dir: Path, committed: str):
    """Where the deck runs: a local child process, or one job on the fleet.

    The fleet serves the committed configuration only -- its image carries
    the pinned open_pdks tree, stages the DR-040 init file and runs its own
    build -- so a batch cell is refused for any other pin, init or build
    rather than run in an environment other than the one its name claims.
    ``committed`` is ``committed_pin()`` as ``run_cell`` read it before the
    old pin's override was installed: read after, it would be the override,
    and a batch cell at the old pin would pass.
    Every budget here is sized so one cell returns inside a few minutes.
    """
    if args.backend == "local":
        return execution.LocalBackend()
    if (args.pin != committed or args.init != "wnflag" or args.build != "47p1"):
        raise SystemExit(
            f"the batch backend serves pin {committed}, init wnflag and the "
            f"image's build only; got --pin {args.pin} --init {args.init} "
            f"--build {args.build}")
    return batch.BatchBackend(
        pdk_variant_dir=pdk_dir, pdk_variant=pdk_dir.name, apply=True,
        capacity_wait_s=600, poll_interval_s=10, provision_grace_s=240,
        transport_timeout_s=120, launch_timeout_s=240, collect_timeout_s=120,
    )


def batch_env_facts(rundir: Path, run: execution.DeckRun) -> list[tuple[str, str]]:
    """What the job's own ``ngspice.env`` says about its simulator and PDK."""
    facts: list[tuple[str, str]] = [
        ("backend", "batch"),
        ("execution_host", run.host or "unattributed"),
        ("job", run.detail),
    ]
    env = rundir / f".batch-{run.detail.removeprefix('job ')}" / "outputs" / batch.ENV_NAME
    if not env.is_file():
        return facts + [("simulator_banner", f"{batch.ENV_NAME} not collected")]
    for line in env.read_text().splitlines():
        text = line.strip().lstrip("*").strip()
        if text.startswith("ngspice-") and "Circuit level" in text:
            facts.append(("simulator_banner", text))
        elif text.startswith(("Creation Date:", "Compiled with")):
            key = "simulator_creation_date" if text.startswith("Creation") else "simulator_compiled_with"
            facts.append((key, text))
        elif text.startswith("OMP_NUM_THREADS="):
            facts.append(("omp_num_threads", text.split("=", 1)[1]))
        elif text.startswith("open_pdks"):
            facts.append(("pdk_sources_open_pdks_on_instance", text.split()[1]))
    return facts


def run_cell(args: argparse.Namespace) -> int:
    committed = committed_pin()
    if args.dangling and args.deck != "augusthf":
        raise SystemExit("--dangling applies to --deck augusthf only")
    edits = filter(None, [f"c2{args.c2}" if args.c2 else "",
                          f"dw{args.delaywin}" if args.delaywin else "",
                          f"dangling{args.dangling}" if args.dangling else ""])
    cell = "_".join(filter(None, [args.deck, args.build, args.pin, args.init, *edits, args.tag]))
    log_path = LOGS / f"{cell}.log"
    if log_path.exists():
        raise SystemExit(f"{log_path} exists -- evidence is append-only; use --tag")

    if args.build == "42":
        os.environ["PATH"] = f"{BUILDS['42']}:{os.environ['PATH']}"
    executable = runner.ngspice_executable()
    if executable is None:
        raise SystemExit("ngspice not found on PATH")

    pdk_dir = Path.home() / ".ciel" / "gf180mcuD"
    if args.pin == "c6d73a35":
        if not (OLD_PIN_TREE / "libs.tech" / "ngspice" / "sm141064.ngspice").is_file():
            raise SystemExit(f"open_pdks {PINS['c6d73a35']} tree not found at {OLD_PIN_TREE}")
        pdk_dir = OLD_PIN_TREE
        os.environ["GF180_PDK_PATH"] = str(pdk_dir)
        pdk_mod.pinned_open_pdks = lambda: PINS["c6d73a35"]

    siminit.INIT_BYTES = INITS[args.init].encode()
    backend = make_backend(args, pdk_dir, committed)

    binary, binary_sha = real_binary(executable)
    facts: list[tuple[str, str]] = [
        ("op", f"{OP} corner={CORNER} temp_c={TEMP} supply_v={SUPPLY}"),
        ("deck_form", args.deck),
        ("backend", backend.name),
        ("simulator_executable", executable),
        ("simulator_binary", str(binary)),
        ("simulator_binary_sha256", binary_sha),
        ("init_form", args.init),
        ("spiceinit_sha256", sha256(siminit.INIT_BYTES)),
        ("omp_num_threads", os.environ.get("OMP_NUM_THREADS", "unset")),
        ("harness_version", getattr(cli, "HARNESS_VERSION", "")),
    ]
    facts += [("spiceinit_text", line) for line in siminit.INIT_BYTES.decode().splitlines()]
    facts += pdk_facts(args.pin, pdk_dir)

    captured: dict[str, object] = {}
    original = execution.LocalBackend.run_deck

    def capturing(self, deck_path, rundir, timeout_s, env=None):
        captured["deck"] = Path(deck_path).read_text()
        run = original(self, deck_path, rundir, timeout_s, env)
        captured["staged_init"] = (Path(rundir) / siminit.INIT_NAME).read_text()
        captured["run"] = run
        return run

    execution.LocalBackend.run_deck = capturing
    deck = ""
    source = DUT_EXPORT if args.deck == "harness" else BASELINE_SNAPSHOT
    snapshot_run = args.deck != "harness"
    edits = {name: value for name, value in (("c2", args.c2), ("delaywin", args.delaywin))
             if value}
    try:
        if args.deck == "august":
            deck = compose_august_deck(pdk_dir)
        elif args.deck == "augusthf":
            deck = compose_august_hf_deck(pdk_dir, dangling=args.dangling)
        elif edits or args.backend == "batch":
            deck = compose_harness_deck()
        else:
            harness_out = io.StringIO()
            with contextlib.redirect_stdout(harness_out):
                harness_rc = cli.main([
                    "output-range", "--backend", "local",
                    "--corners", CORNER, "--temps", TEMP,
                    "--supply", SUPPLY, "--supply-tol", "0",
                    "--axis", f"op={OP}", "--no-write", "-j", "1",
                    "--timeout", str(args.timeout),
                ])
            captured["harness"] = harness_out.getvalue()
        if deck:
            rundir = SCRATCH / cell
            shutil.rmtree(rundir, ignore_errors=True)
            rundir.mkdir(parents=True)
            dut_text = source.read_text()
            if edits:
                # A hybrid: the deck's own composition with one DUT edit,
                # made in a scratch copy so no committed file is touched.
                dut_text = edit_dut(dut_text, edits)
                include = f'.include "{source}"'
                if deck.count(include) != 1:
                    raise SystemExit(f"expected exactly one {include!r} in the deck")
                deck = deck.replace(include, f'.include "{rundir / "dut.spice"}"')
                (rundir / "dut.spice").write_text(dut_text)
            deck_path = rundir / "deck.spice"
            deck_path.write_text(deck)
            captured["deck"] = deck
            captured["run"] = backend.run_deck(deck_path, rundir, args.timeout)
            if args.backend == "batch":
                facts += batch_env_facts(rundir, captured["run"])
            shutil.rmtree(rundir, ignore_errors=True)
            harness_rc = 0
    finally:
        execution.LocalBackend.run_deck = original

    deck = str(captured.get("deck", deck))
    run = captured.get("run")
    if run is None:
        raise SystemExit("the harness ran no deck on this host")
    facts += [("deck_sha256", sha256(deck))]
    if args.deck == "harness":
        facts += [
            ("stimulus_sha256", sha256(HARNESS_STIMULUS.read_bytes())),
        ]
    if snapshot_run:
        facts += [("baseline_snapshot_sha256", sha256(BASELINE_SNAPSHOT.read_bytes()))]
    if edits or args.dangling:
        described = [f"{name}={value}" for name, value in edits.items()]
        if args.dangling:
            described.append(f"vldt sources added, dangling, {args.dangling} placement")
        facts += [
            ("dut_edits", " ".join(described)),
            ("dut_sha256", sha256(edit_dut(source.read_text(), edits))),
        ]
    elif args.deck == "harness":
        facts += [("dut_sha256", sha256(DUT_EXPORT.read_bytes()))]
    facts += [
        ("harness_exit", str(harness_rc)),
        ("returncode", str(run.returncode)),
        ("timed_out", str(run.timed_out)),
        ("seconds", f"{run.seconds:.1f}"),
    ]
    if "harness" in captured:
        facts += [("harness_summary_line", line) for line in captured["harness"].splitlines()
                  if line.startswith(HARNESS_SUMMARY_PREFIXES)]
    write_log(cell, facts, run.output)
    summary = summarize(run.output)
    print(f"{cell}: vctrl_final={summary['vctrl_final'] or 'N/A'} "
          f"dc_fb={summary['dc_fb']} dc_dn={summary['dc_dn']} "
          f"dn_lvl={summary['dn_lvl']} lock_at_end={summary['lock_at_end']} "
          f"gmin=[{summary['gmin']}] rows={summary['rows']} "
          f"{run.seconds:.0f}s -> {log_path}")
    return 0


HISTORICAL = (
    # label, committed log, deck form, init as the record's provenance states it
    ("baseline `20260819-160843`", BASELINE_LOG, "august", "ambient `ngbehavior=hs a`"),
    ("grid `20261111-184929`", GRID_LOG, "harness", "`wnflag=1` staged"),
)


def printed_numbers(output: str) -> tuple[list[str], list[str], str]:
    """What ngspice printed that is a number: the DC table, the measurements,
    the data-row count.

    Banner notes, timing, the progress line and a failed measure's own error
    text are not. The measurement block is read from its last occurrence
    (the baseline's deck form evaluates the measures twice) up to the closing
    banner, as the lines that carry a ``name = value`` -- a batch log merges
    stderr into the block, a local one appends it, and neither may matter.
    """
    dc = re.search(r"Initial Transient Solution\n-+\n\n(.*?)\n\s*\n", output, re.DOTALL)
    headers = list(re.finditer(r"Measurements for Transient Analysis", output))
    meas: list[str] = []
    if headers:
        tail = output[headers[-1].end():]
        closing = re.search(r"\nngspice-\d+ done", tail)
        block = tail[:closing.start()] if closing else tail
        for line in block.splitlines():
            match = re.match(r"^\s*([a-z_0-9]+)\s*=\s*(\S.*)$", line)
            if match:
                meas.append(f"{match.group(1)}={match.group(2).strip()}")
    rows = re.search(r"No\. of Data Rows :\s*(\d+)", output)
    return (dc.group(1).splitlines() if dc else [], meas,
            rows.group(1) if rows else "")


def print_groups(_args: argparse.Namespace) -> int:
    """Cells whose every printed number is identical, grouped.

    Two cells land in one group when their DC tables (every node line), their
    measurement lines and their data-row counts are equal -- "identical" here
    always means that, never equal trajectories between printed points.
    """
    groups: dict[str, list[str]] = {}
    for log in sorted(LOGS.glob("*.log")):
        _, output = read_log(log)
        dc, meas, rows = printed_numbers(output)
        digest = sha256("\n".join(dc + meas + [rows]))
        groups.setdefault(digest, []).append(log.stem)
    for members in groups.values():
        label = f"{len(members)} cell(s)" if len(members) > 1 else "1 cell"
        print(f"{label}, every printed number identical:")
        for member in members:
            print(f"  - `{member}`")
    return 0


def read_log(log: Path) -> tuple[dict[str, str], str]:
    """(header facts, ngspice output) of one probe log."""
    head, _, output = log.read_text().partition("# ---- ngspice output ----\n")
    return dict(re.findall(r"^# ([a-z_.0-9]+): (.*)$", head, re.MULTILINE)), output


def simulator_label(banner: str, binary: str) -> str:
    """``ngspice-47`` from the closing banner, else the build the binary path
    names (a log in the baseline's deck form has no closing banner)."""
    if banner:
        return banner
    if "ngspice-47p1" in binary:
        return "ngspice-47p1 (no banner in this deck form; from the binary path)"
    if binary.rstrip("/").endswith("/usr/bin/ngspice"):
        return "ngspice-42 (no banner in this deck form; from the binary path)"
    return binary


def print_table(_args: argparse.Namespace) -> int:
    cols = ["cell", "deck", "backend", "simulator", "open_pdks", "init", "DC path",
            "`fb` at DC", "`vctrl_final`", "vs baseline", "vs grid", "`dn_lvl`",
            "`lock_at_end`", "rows", "s"]
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))

    rows: list[list[str]] = []
    reference: dict[str, float] = {}
    for label, log, deck, init in HISTORICAL:
        s = summarize(log.read_text())
        pin = "c6d73a35" if deck == "august" else "f6eeac7d"
        simulator = s["simulator"] or "ngspice-46 (record provenance)"
        rows.append([label, deck, "batch" if deck == "harness" else "local", simulator,
                     pin, init, s["gmin"], s["dc_fb"], s["vctrl_final"], "", "",
                     s["dn_lvl"], s["lock_at_end"], s["rows"], s["elapsed_s"]])
        reference[deck] = float(s["vctrl_final"])
    base, grid = reference["august"], reference["harness"]

    for log in sorted(LOGS.glob("*.log")):
        facts, output = read_log(log)
        s = summarize(output)
        v = float(s["vctrl_final"]) if s["vctrl_final"] else None
        vs_base = f"{(v - base) * 1000:+.2f}" if v is not None else ""
        vs_grid = f"{(v - grid) * 1000:+.2f}" if v is not None else ""
        simulator = simulator_label(s["simulator"], facts.get("simulator_binary", ""))
        init = facts.get("init_form", "")
        if init == "wnflag":
            init = "`wnflag=1` staged"
        rows.append([
            f"`{log.stem}`", facts.get("deck_form", ""), facts.get("backend", "local"),
            simulator, facts.get("pdk_pin", "")[:8], init, s["gmin"], s["dc_fb"],
            s["vctrl_final"] or "N/A", vs_base, vs_grid, s["dn_lvl"],
            s["lock_at_end"], s["rows"], facts.get("seconds", ""),
        ])
    for row in rows:
        print("| " + " | ".join(row) + " |")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one cell; appends logs/<cell>.log")
    run.add_argument("--build", choices=sorted(BUILDS), required=True)
    run.add_argument("--pin", choices=sorted(PINS), required=True)
    run.add_argument("--init", choices=sorted(INITS), required=True)
    run.add_argument("--deck", choices=DECK_FORMS, required=True)
    run.add_argument("--c2", choices=C2_VARIANTS, default="",
                    help="switch loop-filter C2's MIM variant (a hybrid deck)")
    run.add_argument("--delaywin", choices=("august",), default="",
                    help="give delaywin_3v3 the baseline's body (a hybrid deck)")
    run.add_argument("--dangling", choices=("trim", "last"), default="",
                    help="augusthf only: add the harness's four vldt sources, "
                         "driving nodes the baseline DUT cannot reach, where the "
                         "harness has them (trim) or as the deck's last elements (last)")
    run.add_argument("--tag", default="", help="suffix for a deliberate repeat")
    run.add_argument("--backend", choices=("local", "batch"), default="local",
                    help="batch: one job on the fleet, committed pin/init/build only")
    run.add_argument("--timeout", type=int, default=3600)
    sub.add_parser("table", help="summarize every log in logs/")
    sub.add_parser("groups", help="group the cells whose printed numbers are identical")
    args = parser.parse_args(argv)
    handlers = {"run": run_cell, "table": print_table, "groups": print_groups}
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
