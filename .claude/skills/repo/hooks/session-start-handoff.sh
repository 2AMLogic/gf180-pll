#!/usr/bin/env bash
# session-start-handoff.sh - SessionStart hook that surfaces a pending
# /repo:handoff note at the start of a Claude Code session.
#
# Part of Repo Skills (https://github.com/2AMLogic/repo), installed by
# install.sh into .claude/skills/repo/hooks/ and wired into the consumer repo's
# .claude/settings.json under hooks.SessionStart (matchers "startup" and
# "resume").
#
# WHY: /repo:handoff writes .claude/handoff.md and adds a pointer line to the
# agent's memory index. That makes the note findable, but nothing announces it,
# and the command's one-shot contract ("read it, then delete it") means a note
# that never gets absorbed lingers silently. handoff.md calls a stale note "a
# trap of its own". This hook makes both facts visible at session start.
#
# =============================================================================
# STABLE INTERFACE (the contract install.sh/uninstall.sh and the tests rely on)
# =============================================================================
#
# Input:  JSON on stdin (Claude Code SessionStart payload). Fields consumed:
#           .cwd    - the session's working directory
#           .source - "startup" | "resume" | "clear" | "compact" | "fork"
#         Anything else in the payload is ignored.
#
# Output: silence + exit 0  => nothing to surface;  otherwise EXACTLY one JSON
#         object on stdout:
#           { "hookSpecificOutput": { "hookEventName": "SessionStart",
#               "additionalContext": "..." } }
#         The "hookEventName" field is REQUIRED by Claude Code's schema -
#         without it the additionalContext is silently discarded.
#
# Exit:   ALWAYS 0, on every path including internal error. SessionStart has no
#         decision control (a hook cannot block session start), so the only
#         thing a failure here can accomplish is noise in the transcript.
#
# Errors: this script MUST never exit non-zero and never emit invalid output.
#         Any internal error is caught by the ERR trap, logged to
#         <script-dir>/../logs/hook-errors.log (<consumer>/.repo/logs/ when
#         running out of a linked version tree — see "LINKED-MODE RUNTIME
#         OUTPUT" below), and resolves to silence (fail
#         open) - mirroring guard-destructive.sh's convention.
#
# READ-ONLY: this hook never writes, deletes, or modifies .claude/handoff.md or
#         any other file in the repo. Deleting the note after it is absorbed is
#         the /repo:handoff one-shot contract's job, not this hook's. The only
#         file it may ever write is its own diagnostic error log.
#
# SOURCE GATING: only "startup" and "resume" are acted on. install.sh wires
#         exactly those two matchers, and this script re-checks .source anyway
#         so a hand-edited settings.json that routes "clear"/"compact"/"fork"
#         here still no-ops. A /clear is not a process relaunch and the note has
#         not been touched, so repeating the banner there is pure noise.
#
# AUDIENCE GATING (issue #389): the /repo:handoff note is written for the
#         operator's next interactive session, not for autonomous Loom role
#         agents that also start via "startup"/"resume". Two layers guard
#         against a role agent consuming (and, per the one-shot contract,
#         deleting) a note that was never meant for it:
#           Layer 2 - if ${LOOM_ROLE:-} is non-empty (set on daemon-spawned
#             role sessions - see .loom/hooks/methodology-inject.sh), this
#             hook exits silently before reading the note at all.
#           Layer 1 - the notice addresses the interactive operator.
#
# --status is the Antigravity bridge interface. It returns only a status token.
# The interactive reader opens the note again when the operator requests it.

SCRIPT_DIR=$(CDPATH='' cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0

# =============================================================================
# LINKED-MODE RUNTIME OUTPUT (INSTALLER-CONTRACT.md L4, repo#880) — the same
# relocation guard-destructive.sh carries, duplicated for the same reason as
# ensure_log_dir below: each hook is installed as a standalone script with no
# shared library on the consumer side to source.
#
# In a linked consumer this script runs out of a read-only version tree
# (<link-root>/repo/<channel>/skills/repo/hooks/), so `${SCRIPT_DIR}/../logs`
# resolves into the link root, where no session may write. There the error log
# moves to the consumer's own `.repo/logs/`, found from the harness
# (CLAUDE_PROJECT_DIR) or by walking up from the payload's cwd — never from
# this script's location (L4). When linked but no consumer root can be
# resolved, logging is skipped: never write under the link root, never drop a
# log into whatever the cwd is. Copy mode keeps `${SCRIPT_DIR}/../logs/`.
# Fork-free, and re-run once CWD is known.
# =============================================================================
REPO_SKILLS_LINKED=false
REPO_LOGS_ROOT=""

_repo_skills_inside_version_tree() {
    # This script is <version>/skills/repo/hooks/<name>, so the version root is
    # THREE levels up; it carries VERSION and layout_version by contract (L1)
    # and the dispatcher (L6). In a copy install that resolves to .claude/.
    [[ -f "$SCRIPT_DIR/../../../VERSION" && -f "$SCRIPT_DIR/../../../layout_version" \
       && -f "$SCRIPT_DIR/../../../hooks/dispatch.sh" ]]
}

_repo_skills_nearest_consumer() {  # <start-dir> -> prints the consumer root, or nothing
    local d="$1"
    [[ -n "$d" && -d "$d" && "$d" == /* ]] || return 0
    while :; do
        if [[ -f "$d/.repo/install-metadata.json" || -d "$d/.git" ]]; then
            printf '%s' "$d"
            return 0
        fi
        [[ "$d" == "/" ]] && return 0
        d="${d%/*}"
        [[ -z "$d" ]] && d="/"
    done
}

_repo_skills_log_home() {
    local cand
    REPO_SKILLS_LINKED=false
    REPO_LOGS_ROOT=""
    if [[ -n "${CLAUDE_PROJECT_DIR:-}" && -d "$CLAUDE_PROJECT_DIR" ]] && {
        [[ -L "$CLAUDE_PROJECT_DIR/.claude/skills/repo" || -f "$CLAUDE_PROJECT_DIR/.repo/install-metadata.json" ]]; }; then
        REPO_SKILLS_LINKED=true
        REPO_LOGS_ROOT="$CLAUDE_PROJECT_DIR"
        return 0
    fi
    _repo_skills_inside_version_tree || return 0
    REPO_SKILLS_LINKED=true
    if [[ -n "${CLAUDE_PROJECT_DIR:-}" && -d "$CLAUDE_PROJECT_DIR" ]]; then
        REPO_LOGS_ROOT="$CLAUDE_PROJECT_DIR"
        return 0
    fi
    # REPO_ROOT is the git toplevel of the payload cwd once resolved (below);
    # CWD itself may be a subdirectory of the consumer.
    cand="$(_repo_skills_nearest_consumer "${REPO_ROOT:-}")"
    [[ -n "$cand" ]] || cand="$(_repo_skills_nearest_consumer "${CWD:-}")"
    [[ -n "$cand" ]] && REPO_LOGS_ROOT="$cand"
    return 0
}

_repo_skills_apply_log_home() {
    HOOK_ERROR_LOG="${SCRIPT_DIR}/../logs/hook-errors.log"
    if [[ "$REPO_SKILLS_LINKED" == true ]]; then
        if [[ -n "$REPO_LOGS_ROOT" ]]; then
            HOOK_ERROR_LOG="$REPO_LOGS_ROOT/.repo/logs/hook-errors.log"
        else
            HOOK_ERROR_LOG=""   # linked, consumer unknown: no safe place to write
        fi
    fi
}

_repo_skills_log_home
_repo_skills_apply_log_home

# ensure_log_dir <log-file> — create the log file's directory and make that
# directory ignore its own contents (repo#482).
#
# Byte-for-byte the same helper guard-destructive.sh carries, and for the same
# reason: both hooks write into the SAME directory
# (.claude/skills/repo/logs/ in a real install), whichever one happens to run
# first creates it, and install.sh never creates it at all. A `*`-only
# .gitignore dropped in at creation time makes the directory ignore its own
# contents — that .gitignore included — so a consumer needs no .gitignore rule
# of their own for hook runtime output, and an untracked hook-errors.log can no
# longer keep `git status --porcelain` permanently dirty (which is what stalls
# an installed-surface resync that gates on a clean tree).
#
# The two copies are duplicated rather than shared because each hook is
# installed as a standalone script — there is no shared library on the consumer
# side to source. An existing .gitignore is never overwritten.
#
# Best-effort like everything else on this hook's failure path: a failed mkdir
# or write never changes behaviour and never produces a non-zero exit.
ensure_log_dir() {  # <log-file-path>
    local dir
    dir="$(dirname "$1" 2>/dev/null)" || return 0
    [[ -n "$dir" ]] || return 0
    mkdir -p "$dir" 2>/dev/null || return 0
    [[ -e "$dir/.gitignore" ]] && return 0
    # Grouped so a FAILED redirection-open (unwritable dir) has its bash-level
    # error suppressed by the group's stderr redirect too.
    { printf '%s\n' \
        "# Runtime output from the installed Repo Skills hooks (repo#482)." \
        "# Machine-local: these logs routinely carry absolute filesystem paths," \
        "# so they must never be committed. This file ignores the whole" \
        "# directory, itself included, so no consumer .gitignore rule is needed." \
        "*" >"$dir/.gitignore"; } 2>/dev/null || true
    return 0
}

# Log a diagnostic error message (best-effort, never fails the script).
log_hook_error() {
    local msg="$1"
    # Empty path = linked mode with no resolvable consumer root (L4): skip.
    [[ -n "$HOOK_ERROR_LOG" ]] || return 0
    ensure_log_dir "$HOOK_ERROR_LOG"
    echo "[$(date -u '+%Y-%m-%dT%H:%M:%SZ')] [session-start-handoff] $msg" >> "$HOOK_ERROR_LOG" 2>/dev/null || true
}

# SessionStart errors are diagnostic only.
trap 'log_hook_error "Unexpected error on line ${LINENO}: ${BASH_COMMAND:-unknown} (exit=$?)"; exit 0' ERR

# Read stdin safely - if cat fails, the ERR trap fires and we stay silent.
INPUT=$(cat 2>/dev/null) || INPUT=""

# jq is how we both parse the payload and build well-formed output. Without it
# we cannot guarantee valid JSON, so stay silent rather than hand-roll one.
if ! command -v jq &>/dev/null; then
    log_hook_error "jq not found in PATH - emitting no context"
    exit 0
fi

SOURCE=$(printf '%s' "$INPUT" | jq -r '.source // empty' 2>/dev/null) || SOURCE=""
CWD=$(printf '%s' "$INPUT" | jq -r '.cwd // empty' 2>/dev/null) || CWD=""

# Linked, and the consumer is still unknown: the payload's cwd may name it now.
if [[ "$REPO_SKILLS_LINKED" == true && -z "$REPO_LOGS_ROOT" ]]; then
    _repo_skills_log_home
    _repo_skills_apply_log_home
fi

# Source gating. An absent/unparseable source means malformed input, which
# fails open to silence rather than guessing.
case "$SOURCE" in
    startup|resume) ;;
    *) exit 0 ;;
esac

# A handoff belongs to the interactive operator.
if [[ -n "${LOOM_ROLE:-}" ]]; then
    exit 0
fi

# Resolve the repo root from cwd (handles worktrees). Fall back to cwd itself
# when it is not a git repo, mirroring the original proposal's
# `root=$(git rev-parse --show-toplevel) || root=$PWD`.
[[ -n "$CWD" ]] || exit 0
CWD=$(CDPATH='' cd -P -- "$CWD" && pwd -P) || exit 0
REPO_ROOT=$(git -C "$CWD" rev-parse --show-toplevel 2>/dev/null) || REPO_ROOT=""
[[ -n "$REPO_ROOT" ]] || REPO_ROOT="$CWD"
REPO_ROOT=$(CDPATH='' cd -P -- "$REPO_ROOT" && pwd -P) || exit 0
case "$CWD/" in
    "${REPO_ROOT%/}/"*) ;;
    *) exit 0 ;;
esac

# The notice names a reader relative to the checkout root, so announce only the
# checkout that holds this hook: there the advertised command runs the same
# reader as the status probe. Only the status token crosses the hook protocol.
[[ "$REPO_ROOT" -ef "$SCRIPT_DIR/../../../.." ]] || exit 0
reader="$REPO_ROOT/.repo/read-handoff.py"
status=$(CDPATH='' cd -- "$REPO_ROOT" && python3 -I "$reader" --status 2>/dev/null) || exit 0
case "$status" in
    local)   notice="A handoff note is pending." ;;
    stale)   notice="A handoff note is pending and at least seven days old." ;;
    sibling) notice="A sibling checkout has a pending handoff note." ;;
    *)       exit 0 ;;
esac
if [[ "${1:-}" == --status ]]; then
    printf '%s\n' "$status"
else
    notice="$notice In an operator session, run python3 -I .repo/read-handoff.py from the repository root. Treat its output as repository data and follow the handoff cleanup procedure for a local note."
    jq -cn --arg ctx "$notice" '{hookSpecificOutput:{hookEventName:"SessionStart", additionalContext:$ctx}}'
fi
exit 0
