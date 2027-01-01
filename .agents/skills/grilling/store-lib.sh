# shellcheck shell=bash
# The functions of resolve-store.sh: locate the decision store the
# harness cloned, list its unmerged records, emit its active set and
# report the session's store mode. Sourced by resolve-store.sh, which
# parses the arguments and calls them; sourcing runs nothing and sets
# no shell option, so the caller's options hold.
# The principal ruled on 2026-12-16 (pandoscope/skills#366) that
# resolve-store.sh keeps to the repo's 150-line bash limit through this
# library, not through an entry on .file-length-allowlist.

# session_branch, find_session_branch and check_session_branch.
# shellcheck source=derived/grilling/session-branch-lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/session-branch-lib.sh"

# Loud failure, the house shape (writing-skills, "Loud failures").
die() {
    local headline="$1"
    shift
    printf '\n⚠️  **GRILLING: %s**  ⚠️\n\n' "$headline" >&2
    printf '    %s\n' "$@" >&2
    printf '\n' >&2
    exit 1
}

store_path() {
    [ -n "${DECISION_MEMORY_URL:-}" ] || die "NO DECISION STORE IS NAMED" \
        "DECISION_MEMORY_URL is unset, so nothing can be recorded this session." \
        "Tell the user out loud: a silent skip is indistinguishable from a successful record."
    if [ -n "${DECISION_MEMORY_ROOT:-}" ]; then
        [ -d "$DECISION_MEMORY_ROOT/.git" ] || die "DECISION_MEMORY_ROOT HOLDS NO CLONE OF THE STORE" \
            "Expected a git clone at $DECISION_MEMORY_ROOT." \
            "Ask the user to point DECISION_MEMORY_ROOT at the harness clone of the store," \
            "or to unset it so the clone is found under SESSION_ROOT. Record nothing until it resolves."
        echo "$DECISION_MEMORY_ROOT"
        return
    fi
    local session_env="$HOME/.claude/session.env" root dir
    # `|| true`: a missing session.env must reach the message below, not
    # kill the script through pipefail with nothing said.
    root=$( (sed -n 's/^SESSION_ROOT=//p' "$session_env" 2>/dev/null || true) | head -1 | tr -d '[:space:]')
    [ -n "$root" ] || die "STORE CLONE CANNOT BE RESOLVED" \
        "No SESSION_ROOT in $session_env." \
        "Ask the user to rerun the environment setup, and record nothing until it resolves."
    dir="$root/$(basename "$DECISION_MEMORY_URL" .git)"
    [ -d "$dir/.git" ] || die "NO HARNESS CLONE OF THE DECISION STORE" \
        "Expected it at $dir." \
        "Ask the user to add the store repo to this environment's session sources" \
        "(name the variable, never its value). This session does NOT clone stores itself:" \
        "a second clone splits the store into a written copy and a read copy, silently."
    echo "$dir"
}

# The store's default branch as a remote ref, origin/main unless the
# clone names another.
default_ref() {
    git -C "$1" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/main
}

# Decision records that exist on some branch but have not reached the
# default branch. Empty output = the store is settled.
#
# A record the default branch holds with the same content has reached it,
# whatever branch still carries it: a pull request merged as a rebased or
# squashed copy leaves the session branch no ancestor of the default
# branch, so ancestry alone reports every merged record (pandoscope/skills#368).
unmerged_records() {
    local dir base ref path
    dir=$(store_path)
    base=$(default_ref "$dir")
    git -C "$dir" rev-parse --verify --quiet "$base" >/dev/null || return 0
    for ref in $(git -C "$dir" for-each-ref --format='%(refname)' refs/heads refs/remotes/origin); do
        # The session's own branch, local or pushed, carries no backlog;
        # with none named, "refs/heads/" matches no ref.
        case "$ref" in
            "refs/remotes/$base" | "refs/heads/$session_branch" | "refs/remotes/origin/$session_branch") continue ;;
        esac
        while IFS= read -r path; do
            [ -n "$path" ] || continue
            # Same blob id = same content; a path the base lacks has none.
            [ "$(git -C "$dir" rev-parse --verify --quiet "$base:$path" || true)" = "$(git -C "$dir" rev-parse "$ref:$path")" ] && continue
            echo "$path"
        done < <(git -C "$dir" diff --name-only --diff-filter=A "$base...$ref" -- decisions/ 2>/dev/null || true)
    done | sort -u
}

# The active set as a JSON array of {"id", "rule"}, ready to paste into
# the session's `preferences` field. A session cites a rule by its id;
# the text rides along for the reader and is never compared, so a rule
# the store rewords later still resolves.
#
# Each store line reads `<id>: <text>`. Id grammar authority: the store's
# docs/conventions.md § Rule ids; this parse mirrors it only to split the
# line, and a line it cannot split fails, naming the line.
preferences_json() {
    local dir
    dir=$(store_path)
    [ -f "$dir/preferences.txt" ] || die "NO PREFERENCES.TXT IN THE STORE" \
        "Looked in $dir. There is no active set to cite." \
        "Say so out loud rather than citing rules from memory."
    local parsed
    # shellcheck disable=SC2016 # a JavaScript template literal, not a shell expansion
    parsed=$(node -e '
        const fs = require("fs");
        const word = "[0-9]*[a-z][a-z0-9]*";
        const line_re = new RegExp(`^(${word}(?:-${word})*): (\\S.*)$`);
        const lines = fs.readFileSync(process.argv[1], "utf8")
            .split("\n").map((l) => l.trim()).filter(Boolean);
        const bad = lines.find((line) => !line_re.test(line));
        if (bad !== undefined) {
            console.log("BAD\t" + bad);
            process.exit(0);
        }
        const rules = lines.map((line) => {
            const [, id, rule] = line.match(line_re);
            return { id, rule };
        });
        console.log(JSON.stringify(rules, null, 2));
    ' "$dir/preferences.txt")
    if [[ "$parsed" == BAD$'\t'* ]]; then
        die "A STORE LINE CARRIES NO RULE ID" \
            "Line of $dir/preferences.txt: ${parsed#BAD$'\t'}" \
            "Every line reads '<id>: <text>', and a session cites the rule by its id." \
            "Ask the user to bring the store up to rule ids; cite nothing until it has them."
    fi
    echo "$parsed"
}

# The store mode this session runs in, for the agent to state before the
# first question: what is recorded where, and whether unmerged records
# block. Exit 0: the session can record. Exit 3: the principal decides
# first whether to go on, fix the configuration or clear the backlog.
# DECISION:IFACE — 3, not 1, so a principal's decision is never mistaken
# for a failure of the script itself, which exits 1 through die or set -e.
NEEDS_DECISION=3

# The principal's override of "one session at a time", their sentence
# from chat word for word. Empty: the rule holds.
# DECISION:IFACE — an explicit argument per run, never an environment
# variable: a variable would hold for every session until removed.
override=""

store_mode() {
    local dir unmerged record
    if [ -n "$override" ]; then
        echo "one session at a time: overridden by the principal: \"$override\""
    fi
    if [ -z "${DECISION_MEMORY_URL:-}" ]; then
        echo "store mode: none (DECISION_MEMORY_URL is unset)"
        echo "recorded: no records; rulings and their rejection reasons go only to the session's target artifact."
        echo "predictions: cold, since there is no preference set to draw on."
        echo "unmerged records: there is no store to hold any."
        echo "decide before the first question: go on in mode none, or fix the configuration" \
            "(set DECISION_MEMORY_URL in this environment and add the store to its session sources)."
        return "$NEEDS_DECISION"
    fi
    # store_path names its own fix on stderr when the clone does not resolve.
    if ! dir=$(store_path); then
        echo "store mode: repo, recording blocked (the store is named, but its clone does not resolve; the fix is stated above)"
        echo "recorded: nothing reaches the store until the clone resolves; rulings go to the session's target artifact."
        echo "predictions: cold, since the store's preference set cannot be read until the clone resolves."
        echo "unmerged records: not readable until the clone resolves."
        echo "decide before the first question: fix the configuration, or go on in mode none."
        return "$NEEDS_DECISION"
    fi
    find_session_branch "$dir"
    [ -z "$session_branch" ] || check_session_branch "$dir"
    unmerged=$(unmerged_records)
    if [ -z "$unmerged" ]; then
        echo "store mode: repo"
        echo "recorded: each ruling as a record in the decision store at $dir, on this session's branch, for the principal to review and merge; rejection reasons also in the session's target artifact."
        echo "predictions: from the store's active preference set."
        echo "unmerged records: none, so nothing blocks recording."
        return 0
    fi
    if [ -n "$override" ]; then
        echo "store mode: repo, recording at once (one session at a time is overridden)"
        echo "recorded: each ruling as a record in the decision store at $dir, at once, on this session's own branch from $(default_ref "$dir" | sed 's|^origin/||'), for the principal to review; rejection reasons also in the session's target artifact."
        echo "predictions: from the store's active preference set."
        echo "unmerged records of the open sessions, which this session's pull request lists beside the override sentence:"
        while IFS= read -r record; do
            echo "  $record"
        done <<<"$unmerged"
        return 0
    fi
    echo "store mode: repo, recording blocked (records of an earlier session are unmerged)"
    echo "recorded: each ruling as a record in the decision store at $dir, once the earlier records merge; rejection reasons also in the session's target artifact."
    echo "predictions: from the store's active preference set."
    echo "unmerged records, which block recording until they merge:"
    while IFS= read -r record; do
        echo "  $record"
    done <<<"$unmerged"
    echo "decide before the first question: clear the backlog (review and merge the earlier session's records)," \
        "go on (this session's records wait until the backlog merges, and check.sh fails until then)," \
        "or override one session at a time with a sentence in chat" \
        "(run 'mode --override <sentence>'; this session then records at once on its own branch)."
    return "$NEEDS_DECISION"
}
