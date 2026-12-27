#!/usr/bin/env bash
# Delete one confirmed SAFE branch. git branch retains its own upstream,
# worktree, rebase/bisect and config-cleanup semantics. The transaction hook
# checks the approved tip while Git holds the ref lock.
set -euo pipefail

if [[ $# == 2 && $1 == --transaction ]]; then
    [[ $2 == prepared ]] || exit 0
    read -r _ new ref
    [[ $ref == "$REPO_PRUNE_REF" && $new == "${REPO_PRUNE_OID//?/0}" ]]
    if read -r _; then exit 1; fi
    # Include the type and symbolic target so that a symbolic or broken
    # branch cannot qualify by resolving to the same object.
    locked=$(git for-each-ref --format='%(refname) %(objectname) %(objecttype) %(symref)' -- "$ref")
    [[ $locked == "$ref $REPO_PRUNE_OID commit " ]] || {
        echo "KEEP $ref: the locked ref differs from the reviewed commit" >&2
        exit 1
    }
    exit 0
fi

[[ $# == 3 ]] || { echo "Usage: $0 <branch> <reviewed-oid> <-d|-D>" >&2; exit 2; }
branch=$1
export REPO_PRUNE_REF="refs/heads/$branch" REPO_PRUNE_OID=$2
[[ $3 == -d || $3 == -D ]]
[[ $REPO_PRUNE_OID =~ ^([0-9a-f]{40}|[0-9a-f]{64})$ ]]
git check-ref-format "$REPO_PRUNE_REF"

# A command-scoped hook adds the check alongside any existing hooks. Older
# Git versions ignore hook.* config, so require positive capability evidence.
export REPO_PRUNE_HELPER
REPO_PRUNE_HELPER="$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)/$(basename -- "$0")"
hook_name="repo-skills-prune-$$"
options=(-c "hook.$hook_name.event=reference-transaction"
         -c "hook.$hook_name.command=bash \"\$REPO_PRUNE_HELPER\" --transaction"
         -c "hook.$hook_name.enabled=true")
# An exact active entry excludes a disabled hook or disabled event. Pin the
# event setting for the deletion too, even if config changes after this probe.
if ! listing=$(git "${options[@]}" hook list --show-scope reference-transaction 2>/dev/null) ||
   ! grep -Fxq -- $'command\t'"$hook_name" <<<"$listing"; then
    echo "KEEP $branch: Git cannot enforce the reviewed tip during branch deletion" >&2
    exit 1
fi
git "${options[@]}" -c hook.reference-transaction.enabled=true branch "$3" -- "$branch"
