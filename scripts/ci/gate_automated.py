"""The skip that lets a bot's maintenance PR past the ticket gate and the
approval gate (#137, #187), shared by both gates and the merge bot.

The PR's author and label do not say who wrote what it would merge: any
session that can push to the bot's branch can add a commit to it or
rebase it. The skip therefore holds only while every commit is the bot's
own (#326).
"""

from gate_api import paginate

# The account GitHub commits as when it creates a commit itself, as it
# does for a bot that commits through the API.
GITHUB_COMMITTER = "web-flow"
# The most commits `GET /pulls/{n}/commits` lists. A list this long may
# be a cut one.
MAX_COMMITS = 250
# What follows for a PR whose skip ended; both gates say it.
CONSEQUENCE = (
    "so the skip for automated pull requests ended and the gates apply "
    "as to any other pull request"
)


def is_automated(pr):
    """Whether `pr` asks for the skip: a bot opened it and it carries the
    `automated` label.

    `pr` is a pull request as the REST API returns it; read are
    `user.login` and `labels`. An agent doing manual work cannot honestly
    hold either half.
    """
    labels = [label["name"] for label in pr.get("labels", [])]
    return "automated" in labels and pr["user"]["login"].endswith("[bot]")


def foreign_commit(commits, bot):
    """What ends the skip among `commits`, or None when all are `bot`'s own.

    `commits` are entries of `GET /pulls/{n}/commits`, `bot` the login of
    the PR's author. A commit is the bot's own when its author is the
    bot, its committer is GitHub and GitHub verified its signature. No
    single one suffices: a rebase by another account keeps the author and
    can carry a verified signature of that account. Returns one sentence
    that names the first other commit.
    """
    for entry in commits:
        # Both are null where the e-mail address belongs to no account.
        author = (entry["author"] or {}).get("login")
        committer = (entry["committer"] or {}).get("login")
        verified = entry["commit"]["verification"]["verified"]
        if author == bot and committer == GITHUB_COMMITTER and verified:
            continue
        return (
            f"commit {entry['sha'][:7]} is not {bot}'s own (author "
            f"{author or 'unknown'}, committer {committer or 'unknown'}, "
            f"signature {'verified' if verified else 'not verified'}), {CONSEQUENCE}"
        )
    return None


def cut_off(commits, count):
    """Why `commits` may not be the PR's whole list, or None when it is.

    `count` is the PR's own number of commits, None where the event's
    snapshot carries none. A commit the list leaves out was never judged.
    """
    if len(commits) == count and count < MAX_COMMITS:
        return None
    total = "an unknown number" if count is None else count
    return (
        f"the API lists {len(commits)} commits of this pull request's {total} "
        f"and never more than {MAX_COMMITS}, {CONSEQUENCE}"
    )


def automated_skip(repo, pr, token):
    """Whether the skip holds for `pr`, and what ended it.

    `pr` is the pull request of `repo` as `GET /pulls/{n}` returns it;
    its commits are read from the API, and an HTTP error propagates.
    Returns a pair. `(True, None)`: the skip holds. `(False, None)`: the
    PR never asked for it (`is_automated`). `(False, reason)`: the PR
    asked for it, and `reason` says in one sentence what ended it.
    """
    if not is_automated(pr):
        return False, None
    commits = paginate(f"/repos/{repo}/pulls/{pr['number']}/commits", token)
    ended = foreign_commit(commits, pr["user"]["login"]) or cut_off(
        commits, pr.get("commits")
    )
    return ended is None, ended
