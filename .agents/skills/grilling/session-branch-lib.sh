# shellcheck shell=bash
# The session's own branch, for store-lib.sh: the branch this session
# records on, whose pull request is its own and no backlog. A promotion
# session follows its own Record step (promoting.md), so its records sit
# unmerged there when it starts (pandoscope/skills#424). Sourced by
# store-lib.sh; sourcing runs nothing. A library of its own because
# store-lib.sh is at the repo's 150-line bash limit, which the principal
# ruled on pandoscope/skills#366 is kept through libraries, not through
# an allowlist entry.

# The branch, named by `mode --session-branch`, or else found by
# find_session_branch. Empty: every branch's records count.
session_branch=""

# Sets $session_branch, when no run named it, to the branch the store
# clone at $1 is on, if `record.py open` made that branch for this
# session: its state file in the clone names the branch and the session,
# and the session is the one find_this_session names. No state file, or
# the clone on any other branch, or detached: nothing is left out. A
# state file that does not read fails, whatever the clone is on. On the
# branch of another session, or of none: nothing is left out, and the
# report says why.
# DECISION:IFACE — the branch the clone is on, the state file and the
# session must all agree, so a branch checked out by hand, the clone
# moved off the session branch, or a reused clone still on an earlier
# session's branch leaves no record out: that branch is backlog, named
# and blocking (the principal's ruling on the second review of sk!427).
# DECISION:FALLBACK — missing: every source of find_this_session, or the
# session in the state file. In its place: no branch is left out, so
# every unmerged record counts as backlog, as before
# pandoscope/skills#424. The session is told: the report's line on the
# store branch names both sessions, "unset" or "none" for the missing
# one, and the sources it read. Tests: "plain mode counts the records of
# the session branch when nothing names this session" and "plain mode
# counts the records of a branch whose state file names no session"
# (tests/derived/grilling/store-gates.bats).
find_session_branch() {
    local head state="$1/.recorder-session.json" made opener
    [ -z "$session_branch" ] || return 0
    # The state file reads before the branch is asked for, so a file that
    # does not read fails also on a detached HEAD or another branch.
    [ -f "$state" ] || return 0
    # shellcheck disable=SC2016 # JavaScript, not a shell expansion
    made=$(node -e '
        const s = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"));
        if (typeof s.branch !== "string" || s.branch === "") process.exit(1);
        console.log(s.branch + "\t" + (s.session ?? ""));
    ' "$state") \
        || die "THE RECORDER'S STATE FILE DOES NOT READ" \
            "Got: $state, which 'record.py open' writes; it holds no JSON with a branch." \
            "Ask the user to check the store clone; it is not known which records are this session's own."
    IFS=$'\t' read -r made opener <<<"$made"
    head=$(git -C "$1" symbolic-ref --quiet --short HEAD) || return 0
    [ "$made" = "$head" ] || return 0
    find_this_session
    if [ -n "$opener" ] && [ "$opener" = "$this_session" ]; then
        session_branch="$head"
        return 0
    fi
    echo "store branch $head: its records count as backlog; 'record.py open' made it for the session ${opener:-none}, and this session is ${this_session:-unset} ($this_session_from)."
}

# Sets $this_session to this session's id, session_<id> in a cloud
# session, and $this_session_from to where it was read, in the order of
# pandoscope/meta#302 (the principal's ruling on the third review of
# sk!427): SESSION_ID, then SESSION_URL, in ~/.claude/session.env; then
# the harness's CLAUDE_CODE_REMOTE_SESSION_ID=cse_<id>, which is the
# session session_<id>, by the rule measured on 2026-09-03; then
# CLAUDE_SESSION_ID, for a local session that sets it. None of them:
# both are empty, and $this_session_from names every source read. A
# value not of its source's form fails, naming it.
find_this_session() {
    local file="$HOME/.claude/session.env" v value
    this_session="" this_session_from=""
    for v in SESSION_ID SESSION_URL; do
        value=$( (sed -n "s/^\(export \)\{0,1\}$v=//p" "$file" 2>/dev/null || true) | tail -1 | tr -d '[:space:]"')
        [ -n "$value" ] || continue
        this_session=${value%/} this_session_from="$v in $file"
        this_session=${this_session##*/}
        [[ "$this_session" =~ ^session_[A-Za-z0-9_]+$ ]] || die "$v IN $file NAMES NO SESSION" \
            "Got: $v=$value, not session_<id> or a URL that ends in it." \
            "Ask the user to rerun the environment setup; it is not known which records are this session's own."
        return 0
    done
    if [ -n "${CLAUDE_CODE_REMOTE_SESSION_ID:-}" ]; then
        [[ "$CLAUDE_CODE_REMOTE_SESSION_ID" =~ ^cse_[A-Za-z0-9_]+$ ]] || die "THE HARNESS NAMES NO SESSION" \
            "Got: CLAUDE_CODE_REMOTE_SESSION_ID=$CLAUDE_CODE_REMOTE_SESSION_ID, not cse_<id>." \
            "Ask the user how the harness now names the session; it is not known which records are this session's own."
        this_session="session_${CLAUDE_CODE_REMOTE_SESSION_ID#cse_}" this_session_from="CLAUDE_CODE_REMOTE_SESSION_ID"
    elif [ -n "${CLAUDE_SESSION_ID:-}" ]; then
        this_session="$CLAUDE_SESSION_ID" this_session_from="CLAUDE_SESSION_ID"
    else
        this_session_from="no SESSION_ID or SESSION_URL in $file, no CLAUDE_CODE_REMOTE_SESSION_ID, no CLAUDE_SESSION_ID"
    fi
}

# Prints this session's id, for the opener `record.py open --session`
# writes; fails, naming every source, when none names the session.
print_this_session() {
    find_this_session
    [ -n "$this_session" ] || die "NOTHING NAMES THIS SESSION" "Got: $this_session_from." \
        "Ask the user to rerun the environment setup, which writes SESSION_URL to session.env."
    echo "$this_session"
}

# Fails unless the clone at $1 holds $session_branch, locally or pushed,
# and it is not the store's default branch, whose records are merged;
# then says in the report which records are left out.
check_session_branch() {
    [ "$session_branch" != "$(default_ref "$1" | sed 's|^origin/||')" ] || die "THE SESSION BRANCH IS THE STORE'S DEFAULT BRANCH" \
        "Got: the session branch $session_branch, the default branch. Pass the branch 'record.py open' printed as the session branch."
    git -C "$1" rev-parse --verify --quiet "refs/heads/$session_branch" >/dev/null \
        || git -C "$1" rev-parse --verify --quiet "refs/remotes/origin/$session_branch" >/dev/null \
        || die "THE SESSION BRANCH IS NOT IN THE STORE CLONE" \
            "Got: the session branch $session_branch; neither it nor origin/$session_branch is in $1."
    echo "this session's own records: left out of the backlog, on its branch $session_branch, whose pull request is this session's own."
}
