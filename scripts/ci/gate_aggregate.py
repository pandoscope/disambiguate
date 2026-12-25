"""The `aggregate` subcommand: every job of every pull_request-triggered
workflow on this head SHA succeeded — the one required context.

Advisory jobs (#415) are the exception: the repository's list,
`.github/advisory-jobs.json` as ADVISORY_JOBS names it, holds jobs that
run and show their result on the pull request, but that no gate waits
for. The merge bot reads the same list through the same verdict.
"""

import json
import os
import time

import yaml

from gate_api import paginate


def triggers_of(doc):
    """The `on:` mapping of a parsed workflow. YAML 1.1 reads bare
    `on` as boolean True, so both spellings are looked up."""
    if not isinstance(doc, dict):
        return {}
    on = doc.get("on", doc.get(True, {}))
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {name: None for name in on}
    return on if isinstance(on, dict) else {}


def expects_pr_run(text):
    """Does this workflow produce a run for every PR head SHA?

    True when it triggers on pull_request with default types or an
    explicit list containing `synchronize` — anything narrower (say
    `[opened]`) has no run for later pushes, so no run can be awaited.
    """
    triggers = triggers_of(yaml.safe_load(text))
    if "pull_request" not in triggers:
        return False
    spec = triggers["pull_request"] or {}
    types = spec.get("types") if isinstance(spec, dict) else None
    return types is None or "synchronize" in types


def parse_advisory(data, source, workflows):
    """The advisory jobs per workflow path, from the parsed list.

    Args:
        data: the parsed JSON of the list, shaped
            {"advisory_jobs": {workflow path: [job name, ...]}}.
        source: where `data` came from, named in every error.
        workflows: {workflow path: YAML text} of the workflows judged.

    Returns:
        {workflow path: frozenset of job names}; {} for an empty list.

    Raises:
        ValueError: `data` is not of that shape, or it names jobs of a
            workflow whose jobs declare `needs`.
    """
    listed = data.get("advisory_jobs") if isinstance(data, dict) else None
    if not isinstance(listed, dict):
        raise ValueError(
            f"{source}: expected an object whose key 'advisory_jobs' maps "
            f"workflow paths to lists of job names, got {data!r}"
        )
    advisory = {}
    for path, names in listed.items():
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError(
                f"{source}: advisory_jobs[{path!r}] must be a list of job "
                f"names, got {names!r}"
            )
        # DECISION: a workflow with dependent jobs carries no advisory
        # job. A run in flight is judged by the jobs it lists, and a job
        # waiting on `needs` is not listed until its dependency ends: a
        # run whose listed jobs are green could still grow a red one.
        dependent = dependent_jobs(workflows.get(path, ""))
        if dependent:
            raise ValueError(
                f"{source}: {path} lists advisory jobs, but its jobs "
                f"{dependent} declare `needs`; the gate cannot judge such a "
                "run before it completes"
            )
        advisory[path] = frozenset(names)
    return advisory


def load_advisory(source, workflows):
    """The advisory jobs per workflow path, read from the file `source`.

    Returns and raises as `parse_advisory`; a missing file raises
    FileNotFoundError, since every repository the gate runs in owns a
    list, empty or not.
    """
    with open(source, encoding="utf-8") as handle:
        return parse_advisory(json.load(handle), source, workflows)


def dependent_jobs(text):
    """The names of the jobs in workflow `text` that declare `needs`."""
    doc = yaml.safe_load(text) if text else None
    jobs = doc.get("jobs") if isinstance(doc, dict) else None
    if not isinstance(jobs, dict):
        return []
    return sorted(
        name for name, job in jobs.items() if isinstance(job, dict) and "needs" in job
    )


def advisory_line(where, job):
    """One skipped advisory job, with its conclusion or, unfinished, its
    status."""
    if job.get("conclusion"):
        return f"{where}: advisory job '{job['name']}' concluded {job['conclusion']}"
    return f"{where}: advisory job '{job['name']}' is {job['status']}"


def aggregate_verdict(expected, runs, jobs_of, advisory):
    """(pending, failures, skipped) over the expected workflows' newest
    runs.

    A workflow with no run yet is pending, not failed — the poll loop
    waits it out. A completed job with any conclusion but success is a
    failure: a job that was cancelled or skipped did not pass, and a
    gate that shrugged there would read absence as health.

    A job that `advisory` lists for its workflow is neither: it lands in
    `skipped`, named with its conclusion, whatever that is (#415). No
    gate waits for it either, so a run still in flight is judged job by
    job once its workflow lists an advisory job: pending while a
    required job runs or before the run lists any required job.
    """
    pending, failures, skipped = [], [], []
    for path in expected:
        run = runs.get(path)
        if run is None:
            pending.append(f"{path}: no run for this head SHA yet")
            continue
        names = advisory.get(path, frozenset())
        in_flight = run["status"] != "completed"
        if in_flight and not names:
            pending.append(f"{path}: run {run['id']} is {run['status']}")
            continue
        jobs = jobs_of(run["id"])
        required = [job for job in jobs if job["name"] not in names]
        skipped.extend(advisory_line(path, job) for job in jobs if job["name"] in names)
        if in_flight and not required:
            pending.append(
                f"{path}: run {run['id']} is {run['status']}, "
                "no required job listed yet"
            )
            continue
        for job in required:
            if in_flight and job["status"] != "completed":
                pending.append(f"{path}: job '{job['name']}' is {job['status']}")
            elif job["conclusion"] != "success":
                failures.append(
                    f"{path}: job '{job['name']}' concluded {job['conclusion']}"
                )
    return pending, failures, skipped


def own_verdict(jobs, names):
    """(pending, failures, skipped) over the gate's own run — judged job
    by job, because this run cannot complete while the gate is still
    inside it. The `ci-ok` job itself is the one exclusion, or it would
    wait for itself forever; its incomplete siblings are pending, not
    failed, since they are in flight exactly while this loop runs. A
    sibling that `names` lists is advisory and lands in `skipped`.
    """
    pending, failures, skipped = [], [], []
    for job in jobs:
        if job["name"] == "ci-ok":
            continue
        if job["name"] in names:
            skipped.append(advisory_line("own run", job))
        elif job["status"] != "completed":
            pending.append(f"own run: job '{job['name']}' is {job['status']}")
        elif job["conclusion"] != "success":
            failures.append(
                f"own run: job '{job['name']}' concluded {job['conclusion']}"
            )
    return pending, failures, skipped


def report_skipped(skipped):
    """Name each skipped advisory job as a notice on the pull request."""
    for line in skipped:
        print(f"::notice::not awaited — {line}")


def own_workflow_path(workflow_ref, repo):
    """The gate's own workflow file, from GITHUB_WORKFLOW_REF.

    Static, never inferred from the run listing: the gate re-runs on
    review events, and those runs are invisible to a listing filtered
    to `event=pull_request` — the lookup then misses itself and judges
    its own workflow by a sibling run the concurrency group already
    cancelled, failing the head that is in fact green.
    """
    path = workflow_ref.split("@", 1)[0]
    prefix = f"{repo}/"
    return path[len(prefix) :] if path.startswith(prefix) else path


def run_aggregate():
    token = os.environ["GH_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ["HEAD_SHA"]
    own_run = int(os.environ["GITHUB_RUN_ID"])
    own_path = own_workflow_path(os.environ["GITHUB_WORKFLOW_REF"], repo)
    advisory_source = os.environ["ADVISORY_JOBS"]
    deadline = time.monotonic() + int(os.environ.get("CI_OK_TIMEOUT", "1500"))

    workflows = {}
    root = ".github/workflows"
    for name in sorted(os.listdir(root)):
        if name.endswith((".yml", ".yaml")):
            with open(os.path.join(root, name), encoding="utf-8") as handle:
                workflows[f"{root}/{name}"] = handle.read()
    expected = [path for path, text in workflows.items() if expects_pr_run(text)]
    advisory = load_advisory(advisory_source, workflows)
    # Flushed, like each `waiting:` line: Actions reads stdout through a pipe,
    # and a cancelled step loses whatever Python still buffers.
    print("Aggregating:", ", ".join(expected), flush=True)

    while True:
        listed = paginate(
            f"/repos/{repo}/actions/runs?head_sha={sha}&event=pull_request",
            token,
            "workflow_runs",
        )
        # Newest run per workflow path. The gate's own workflow is
        # judged separately, job by job, since its run cannot complete
        # while this loop is inside it.
        runs = {}
        for run in sorted(listed, key=lambda r: r["id"]):
            runs[run["path"]] = run

        def jobs_of(run_id):
            return paginate(f"/repos/{repo}/actions/runs/{run_id}/jobs", token, "jobs")

        pending, failures, skipped = aggregate_verdict(
            [p for p in expected if p != own_path], runs, jobs_of, advisory
        )
        own_pending, own_failures, own_skipped = own_verdict(
            jobs_of(own_run), advisory.get(own_path, frozenset())
        )
        pending.extend(own_pending)
        failures.extend(own_failures)
        skipped.extend(own_skipped)
        if failures:
            report_skipped(skipped)
            for failure in failures:
                print(f"::error::{failure}")
            return 1
        if not pending:
            report_skipped(skipped)
            print("Every required job of every PR workflow succeeded.")
            return 0
        if time.monotonic() > deadline:
            report_skipped(skipped)
            for item in pending:
                print(f"::error::still pending at the gate's timeout — {item}")
            return 1
        print("waiting:", "; ".join(pending), flush=True)
        time.sleep(15)
