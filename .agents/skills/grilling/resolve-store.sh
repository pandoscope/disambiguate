#!/usr/bin/env bash
# Locate the decision store the harness cloned, and report whether a
# previous session's records are still unmerged.
#
# Resolve, never clone. A session that clones a store of its own splits
# it into a written copy and a read copy; both are healthy git clones,
# so the split is silent and the tooling reads the stale half. Missing
# clone is therefore an error naming the fix, never a fallback that
# recreates the split.
#
# Derivation matches the environment's own store setup: SESSION_ROOT
# from ~/.claude/session.env, then the URL's basename under it.
set -euo pipefail

# The functions live in store-lib.sh, sourced here; this script parses
# the arguments and dispatches.
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=derived/grilling/store-lib.sh
. "$HERE/store-lib.sh"

USAGE="usage: resolve-store.sh [mode [--override <sentence>] [--session-branch <branch>]|path|unmerged|preferences|session]"
command="${1:-path}"
[ "$#" -eq 0 ] || shift
while [ "$#" -gt 0 ]; do
    case "$1" in
        --override)
            [ "$command" = mode ] || die "--override BELONGS TO MODE" "$USAGE"
            [ -z "$override" ] || die "--override GIVEN TWICE" "$USAGE" \
                "Pass the principal's one sentence once."
            [ -n "${2:-}" ] || die "AN OVERRIDE NEEDS THE PRINCIPAL'S SENTENCE" \
                "$USAGE" \
                "Pass the principal's sentence from chat, word for word: it is the override."
            override="$2"
            shift 2
            ;;
        --session-branch)
            [ "$command" = mode ] || die "--session-branch BELONGS TO MODE" "$USAGE"
            [ -z "$session_branch" ] || die "--session-branch GIVEN TWICE" "$USAGE" \
                "A session records on one branch: pass it once."
            [ -n "${2:-}" ] || die "--session-branch NEEDS THE BRANCH THIS SESSION RECORDS ON" \
                "$USAGE" \
                "Pass the branch 'record.py open' printed as the session branch."
            session_branch="$2"
            shift 2
            ;;
        *) die "UNEXPECTED ARGUMENT" "Got: $*" "$USAGE" ;;
    esac
done

case "$command" in
    mode) store_mode ;;
    path) store_path ;;
    unmerged) unmerged_records ;;
    preferences) preferences_json ;;
    session) print_this_session ;;
    *) die "UNKNOWN SUBCOMMAND" "$USAGE" ;;
esac
