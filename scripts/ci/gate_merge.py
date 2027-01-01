"""The `merge` subcommand (bot-merge.yml, agentic-engineering-template#260):
the release bot merges a private repo's PR once every job of every PR
workflow on its head succeeded. Not one of ci-ok.yml's jobs.

Ruled on pandoscope/meta#132. GitHub Free enforces no rulesets on a
private repo. There ci-ok is advisory and the merge button works on
red. Repository permissions still hold, so the plan uses them: no human
holds write to main, and this job, acting as the bot, is the one path
in. The job re-judges live data with the aggregate's own verdict. It
never fabricates green: a PR that the gate rejects stays open.

A PR's checks run with the PR's own scripts, so green jobs do not show
which rule let a bot's PR skip the approval. For a PR that asks for the
bot skip the job therefore works out the approval verdict itself (#326).

After a merge the job closes the tickets of this repository that the
PR's body closes (#386): GitHub left them open on merges by the bot.
"""

import base64
import os
import time
import urllib.error

from gate_aggregate import (
    aggregate_verdict,
    expects_pr_run,
    load_advisory,
    report_skipped,
)
from gate_api import fetch, paginate, patch_json, post_json, put_json
from gate_approval import approval_problems
from gate_automated import is_automated
from gate_ticket import closing_refs, reference_config

SWITCH = "BOT_MERGE_ENABLED"
WORKFLOWS = ".github/workflows"
APPROVAL_SWITCH = "MERGE_APPROVAL_REQUIRED"
PERMISSIONS = "contents: write and pull_requests: write"
# DECISION:SCOPE — #386 asks for the tickets "still open a few seconds
# after the merge"; five seconds is the reading taken. A ticket that
# GitHub closes later gets a second close, which changes nothing.
CLOSE_GRACE_SECONDS = 5
# The answers that mean the bot's token may not read or close a ticket.
REFUSED = (401, 403, 404)


def eligibility(repo_private, switch):
    """Why the bot does not merge in this repository, or None.

    Two conditions hold the bot back, and each names itself, so a run
    that does nothing says which one held it. First, the repository
    must be private: a public repo keeps its rulesets, and this job
    must never double as a second gate there. Second, the org variable
    BOT_MERGE_ENABLED must be "true": meta's credential sync sets it on
    exactly the private repos that need branch protection, and excludes
    session-memory there by name.
    """
    if str(repo_private).lower() != "true":
        return "repository is public — rulesets gate it, the bot does not merge here"
    if str(switch).lower() != "true":
        return f"{SWITCH} is not 'true' — the bot does not merge in this repository"
    return None


def approval_required():
    """Whether this repository asks for an approval before a merge.

    MERGE_APPROVAL_REQUIRED renders the repository's answer to
    `agentic_merge_approval_gate`. Raises KeyError when it is unset and
    ValueError when it is neither "true" nor "false".
    """
    # DECISION:IFACE — bot-merge.yml passes a new variable, and it is
    # required: a workflow that lost it stops the bot on a bot's PR
    # instead of letting that PR past the approval (#326).
    value = os.environ[APPROVAL_SWITCH]
    if value not in ("true", "false"):
        raise ValueError(f"{APPROVAL_SWITCH} is {value!r}, neither 'true' nor 'false'")
    return value == "true"


def skip_or_approval_holds(repo, pr, token):
    """Whether the bot may merge `pr`, whose jobs are green.

    `pr` is an entry of `merge_candidates`. True for a PR that does not
    ask for the bot skip (`gate_automated.is_automated`): its jobs judged
    it. True as well where the repository asks for no approval. Any other
    PR is read live and judged as the approval gate judges it
    (`gate_approval.approval_problems`); when it may not merge, prints
    one line per reason and returns False.
    """
    if not is_automated(pr) or not approval_required():
        return True
    live = fetch(f"/repos/{repo}/pulls/{pr['number']}", token)
    problems = approval_problems(repo, live, token)
    for problem in problems:
        print(f"Not merging #{pr['number']}: {problem}")
    return not problems


def merge_candidates(pulls, head_sha):
    """The open, non-draft PRs whose head is `head_sha`, oldest first.

    A draft means the author said "not yet", and no green overrides
    that. A PR whose head moved on waits for its next event; this one
    does not judge it.
    """
    return sorted(
        (
            pr
            for pr in pulls
            if pr.get("state") == "open"
            and not pr.get("draft")
            and (pr.get("head") or {}).get("sha") == head_sha
        ),
        key=lambda pr: pr["number"],
    )


def head_workflows(repo, sha, token):
    """{path: YAML text} of every workflow at the head under judgement.

    A workflow_run fires on the default branch and checks that branch
    out, so the files on disk are not the head's. From those files the
    bot would await forever a workflow that the head removed, and never
    await one that the head added. The contents API at the head SHA
    serves the head itself.
    """
    workflows = {}
    for entry in fetch(f"/repos/{repo}/contents/{WORKFLOWS}?ref={sha}", token):
        if not entry["name"].endswith((".yml", ".yaml")):
            continue
        blob = fetch(f"/repos/{repo}/contents/{entry['path']}?ref={sha}", token)
        workflows[entry["path"]] = base64.b64decode(blob["content"]).decode("utf-8")
    return workflows


def open_tickets(issues):
    """The tickets among `issues` that are still open.

    `issues` maps a ticket, as owner/repo#n, to the issue the API
    serves for it. Returns those whose state is "open", sorted; a
    ticket that GitHub or a person already closed is left alone.
    """
    # DECISION:SCOPE — the issues API serves a pull request under its
    # number too, and a close there closes the PR. GitHub's closing
    # keywords close issues only, so a PR named as a ticket stays open.
    return sorted(
        ticket
        for ticket, issue in issues.items()
        if issue["state"] == "open" and "pull_request" not in issue
    )


def closing_comment(pr_ref, merge_ref):
    """The one comment on a ticket that the bot closes.

    `pr_ref` is the merged PR as owner/repo#n, `merge_ref` its merge
    commit as owner/repo@sha; both autolink in any repository. Returns
    the comment's Markdown body.
    """
    return (
        f"Closed by the merge bot: {pr_ref} names this ticket with a closing "
        f"keyword and merged as {merge_ref}."
    )


def refusal_line(ticket, pr_ref, status):
    """The log line for a ticket that the bot may not read or close.

    `ticket` is owner/repo#n, `pr_ref` the merged PR, `status` the HTTP
    status of the refusal. Returns one `::error::` line that names the
    ticket, the PR and the permission the token lacks on the ticket's
    repository, before the status.
    """
    ticket_repo = ticket.rpartition("#")[0]
    return (
        f"::error::{ticket} stays open after the merge of {pr_ref} — a missing "
        f"permission: the release bot needs issues: write on {ticket_repo} "
        f"(HTTP {status})."
    )


def same_repository(name, repo):
    """Whether `name` and `repo`, each owner/repo, name one repository.

    GitHub compares owner and repository names without regard to letter
    case, so `Owner/Repo` and `owner/repo` name the same repository
    (#416). Returns True when they do, False otherwise.
    """
    # DECISION:SCOPE — GitHub folds letter case of ASCII names only, and
    # owner and repository names are ASCII, so lower() matches it.
    return name.lower() == repo.lower()


def split_by_repository(tickets, repo):
    """Split `tickets`, each owner/repo#n, by whether `repo` holds them.

    A ticket belongs to `repo` when `same_repository` says so, in any
    letter case (#416). Returns a pair of sorted lists without
    duplicates: the tickets of `repo`, spelled as `repo` spells it, which
    the bot closes, and the tickets of every other repository, spelled
    as given, which it leaves open.
    """
    own = set()
    foreign = set()
    for ticket in tickets:
        ticket_repo, _, number = ticket.rpartition("#")
        if same_repository(ticket_repo, repo):
            own.add(f"{repo}#{number}")
        else:
            foreign.add(ticket)
    return sorted(own), sorted(foreign)


def foreign_line(ticket, pr_ref, repo):
    """The log line for a ticket of another repository.

    `ticket` is owner/repo#n outside `repo`, `pr_ref` the merged PR.
    Returns one `::warning::` line that names the ticket and says that
    the merge bot closes tickets of its own repository only.
    """
    return (
        f"::warning::{ticket} stays open after the merge of {pr_ref}: the "
        f"merge bot closes tickets of its own repository {repo} only."
    )


def issue_path(ticket):
    """The API path of `ticket`, given as owner/repo#n."""
    ticket_repo, _, number = ticket.rpartition("#")
    return f"/repos/{ticket_repo}/issues/{number}"


def close_tickets(repo, number, token, config):
    """Close the tickets that the merged PR `number` closes (#386).

    GitHub left such tickets open on merges by the bot, for a cause no
    session can read, so the bot does not rely on GitHub's own close.
    It reads the PR's body live and takes the tickets of its closing
    keywords, as the ticket gate defines them in `config`. A ticket of
    another repository gets one `foreign_line` and stays open: the
    bot's token is minted for `repo` only. After a grace wait the bot
    closes each ticket of `repo` still open as completed, with one
    comment. Returns 0 when every ticket of `repo` is closed or was
    already, 1 when a read or close was refused: each refused ticket
    then has one `refusal_line` in the log, and the merge stands.

    Raises `urllib.error.HTTPError` on any status other than 401, 403
    or 404, since no permission explains it.
    """
    pr = fetch(f"/repos/{repo}/pulls/{number}", token)
    pr_ref = f"{repo}#{number}"
    tickets, foreign = split_by_repository(
        closing_refs(pr.get("body"), config, repo), repo
    )
    for ticket in foreign:
        print(foreign_line(ticket, pr_ref, repo))
    if not tickets:
        return 0
    merge_ref = f"{repo}@{pr['merge_commit_sha']}"
    time.sleep(CLOSE_GRACE_SECONDS)

    issues = {}
    refused = []
    for ticket in tickets:
        try:
            issues[ticket] = fetch(issue_path(ticket), token)
        except urllib.error.HTTPError as error:
            if error.code not in REFUSED:
                raise
            refused.append((ticket, error.code))
            continue
        if issues[ticket]["state"] != "open":
            print(f"{ticket} is already closed — left alone.")

    for ticket in open_tickets(issues):
        path = issue_path(ticket)
        # DECISION:IRREV — the bot closes tickets of its own repository
        # as the release bot. The close comes before the comment, so a
        # refused close never leaves a comment that claims a close.
        try:
            patch_json(path, {"state": "closed", "state_reason": "completed"}, token)
            post_json(
                f"{path}/comments", {"body": closing_comment(pr_ref, merge_ref)}, token
            )
        except urllib.error.HTTPError as error:
            if error.code not in REFUSED:
                raise
            refused.append((ticket, error.code))
            continue
        print(f"Closed {ticket}, which {pr_ref} closes.")

    for ticket, status in sorted(refused):
        print(refusal_line(ticket, pr_ref, status))
    return 1 if refused else 0


def run_merge():
    """Merge each candidate PR once its head is green. Exit 0 on every
    orderly path: a red head is the gate's verdict, not this job's
    failure, and a still-pending head waits for the next event."""
    token = os.environ["GH_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ["HEAD_SHA"]
    reason = eligibility(os.environ.get("REPO_PRIVATE", ""), os.environ.get(SWITCH, ""))
    if reason:
        print(f"Not merging: {reason}.")
        return 0
    # DECISION:IFACE — the merge verb now requires REFERENCE_KEYWORDS.
    # It is read before any merge: without the keyword file the bot
    # cannot tell which tickets a merge closes (#386).
    config = reference_config()
    advisory_source = os.environ["ADVISORY_JOBS"]
    deadline = time.monotonic() + int(os.environ.get("BOT_MERGE_TIMEOUT", "1500"))

    pulls = fetch(f"/repos/{repo}/commits/{sha}/pulls", token)
    candidates = merge_candidates(pulls, sha)
    if not candidates:
        print(f"Not merging: no open non-draft PR has head {sha[:7]}.")
        return 0

    workflows = head_workflows(repo, sha, token)
    expected = sorted(path for path, text in workflows.items() if expects_pr_run(text))
    # DECISION: the advisory list comes from the checkout, the default
    # branch, while the workflows come from the head. A pull request
    # cannot make its own red job advisory and walk past the bot.
    advisory = load_advisory(advisory_source, workflows)

    def jobs_of(run_id):
        return paginate(f"/repos/{repo}/actions/runs/{run_id}/jobs", token, "jobs")

    while True:
        # List every run at this head, whatever event produced it. The
        # push's run keeps `merge approval` red for good; the approval's
        # own pull_request_review run holds the live verdict. Per
        # workflow, the newest run wins.
        try:
            listed = paginate(
                f"/repos/{repo}/actions/runs?head_sha={sha}", token, "workflow_runs"
            )
            runs = {}
            for run in sorted(listed, key=lambda r: r["id"]):
                runs[run["path"]] = run
            pending, failures, skipped = aggregate_verdict(
                expected, runs, jobs_of, advisory
            )
        except urllib.error.HTTPError as error:
            # Reading runs and jobs needs actions: read on the app token.
            # Without it GitHub answers 403; name the permission (#280).
            if error.code != 403:
                raise
            print(
                "::error::Listing the runs at this head was refused — a missing "
                "permission: the release bot needs actions: read on this "
                f"repository (HTTP {error.code})."
            )
            return 1
        if failures:
            report_skipped(skipped)
            for failure in failures:
                print(f"Not merging: {failure}")
            return 0
        if not pending:
            report_skipped(skipped)
            break
        if time.monotonic() > deadline:
            report_skipped(skipped)
            print("::warning::PR workflows still pending at the bot-merge timeout.")
            return 0
        print("waiting:", "; ".join(pending))
        time.sleep(15)

    outcome = 0
    for pr in candidates:
        number = pr["number"]
        if not skip_or_approval_holds(repo, pr, token):
            continue
        try:
            status = put_json(
                f"/repos/{repo}/pulls/{number}/merge",
                {"merge_method": "merge", "sha": sha},
                token,
            )
        except urllib.error.HTTPError as error:
            # A refused merge is the bot's own failure, not the gate's
            # verdict: the token lacks a permission, or the PR changed
            # under us. The message names the permission first (#260).
            print(
                f"::error::Merge of #{number} refused — a missing permission: the "
                f"release bot needs {PERMISSIONS} on this repository "
                f"(HTTP {error.code})."
            )
            return 1
        print(f"Merged #{number} at {sha[:7]} (HTTP {status}).")
        if close_tickets(repo, number, token, config):
            outcome = 1
    return outcome
