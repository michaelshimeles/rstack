#!/usr/bin/env python3
"""Trigger, wait for, and gate a Greptile review of one GitHub PR revision.

  start    snapshot the PR and post one review trigger
  wait     read results for that trigger; saves <attempt>.result.json when a fresh score arrives
  threads  list unresolved Greptile review threads, all pages
  resolve  resolve review threads by ID once their fixes are pushed
  gate     exit 0 only for a fresh 5/5 on the current head with no unresolved Greptile threads
"""

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path


DEFAULT_BOTS = ("greptile-apps[bot]", "greptile-apps-staging[bot]")
STUCK_CHECK_SECONDS = 1800
IDLE_SECONDS = 180
MAX_ITERATIONS = 10


class ReviewError(RuntimeError):
    pass


def confidence(body):
    lines = []
    fence = None
    for line in body.splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            if fence is None:
                fence = marker[1]
            elif marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
                fence = None
        elif fence is None:
            lines.append(line)
    text = re.sub(r"</?(?:h[1-6]|p|div)\b[^>]*>", "\n", "\n".join(lines))
    text = re.sub(r"<[^>]+>", " ", text).replace("*", "").replace("#", "").replace("_", "")
    scores = set(re.findall(r"^\s*confidence(?:\s+score)?\s*:?\s*([0-5])\s*/\s*5\s*$", text, re.I | re.M))
    return int(scores.pop()) if len(scores) == 1 else None


def reviewed_commit(body):
    match = re.search(r"last reviewed commit:[^\n]*?/commit/([0-9a-f]{40})\b", body, re.I)
    return match[1].lower() if match else None


def evaluate(attempt, current_head, checks, comments, reviews):
    """Return a fresh scored review, or a reason to keep waiting."""
    if current_head != attempt["head"]:
        raise ReviewError("PR head changed; start a new attempt for the new revision")
    triggered = attempt["triggered_at"]
    old_checks = {str(item["id"]): item for item in attempt["checks"]}
    fresh_checks = []
    for check in checks:
        if "greptile" not in check.get("name", "").lower():
            continue
        if check.get("head_sha") != current_head:
            continue
        old = old_checks.get(str(check["id"]))
        started = check.get("started_at") or ""
        if started < triggered:
            continue
        if old and started == old.get("started_at"):
            continue
        fresh_checks.append(check)

    # More than one run can exist for the same commit; use the newest attempt.
    latest = max(fresh_checks, key=lambda item: (item["started_at"], item["id"]), default=None)
    if latest and latest.get("status") != "completed":
        return {"status": "pending", "reason": "fresh check is still running"}
    if latest and latest.get("conclusion") in ("cancelled", "timed_out", "action_required", "skipped", "stale"):
        raise ReviewError(f"fresh check did not finish a review: {latest['conclusion']}")

    bots = attempt["bots"]
    old_reviews = {str(item["id"]): item for item in attempt["reviews"]}
    fresh_reviews = [
        item for item in reviews
        if item.get("user", {}).get("login") in bots
        and item.get("commit_id") == current_head
        and (item.get("submitted_at") or "") > triggered
        and item != old_reviews.get(str(item["id"]))
    ]
    candidates = []
    for review in fresh_reviews:
        if confidence(review.get("body") or "") is not None:
            candidates.append((review["submitted_at"], "review", review))

    skipped_notice = False
    old_comments = {str(item["id"]): item for item in attempt["comments"]}
    for comment in comments:
        if comment.get("user", {}).get("login") not in bots:
            continue
        if (comment.get("updated_at") or "") <= triggered:
            continue
        body = comment.get("body") or ""
        old = old_comments.get(str(comment["id"]))
        if old and body == old.get("body"):
            continue
        score = confidence(body)
        skipped = "too many files changed" in body.lower()
        skipped_notice = skipped_notice or (skipped and score is None)
        if score is None or skipped:
            continue
        commit = reviewed_commit(body)
        # A separate review cannot establish which revision this comment covers.
        if commit != current_head:
            continue
        candidates.append((comment["updated_at"], "comment", comment))

    if not candidates:
        # On the alternate route, an auto-review notice can precede the requested review.
        if skipped_notice and attempt.get("trigger") == "@greptile":
            raise ReviewError("Greptile skipped the review: too many files changed; start a new attempt with --trigger @greptile-apps")
        return {"status": "pending", "reason": "no fresh scored review tied to the current head"}
    updated, kind, result = max(candidates, key=lambda item: (item[0], item[2]["id"]))
    return {
        "status": "review_ready", "head": current_head,
        "score": confidence(result["body"]), "source": kind,
        "source_id": result["id"], "updated_at": updated,
        "body": result["body"], "url": result.get("html_url"),
        "check_id": latest["id"] if latest else None,
    }


class GitHub:
    def command(self, *args):
        result = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise ReviewError(result.stderr.strip() or "gh command failed")
        return json.loads(result.stdout)

    def pages(self, endpoint, key=None):
        pages = self.command("api", "--paginate", "--slurp", endpoint)
        return [item for page in pages for item in (page[key] if key else page)]

    def head(self, repo, pr):
        return self.command("api", f"repos/{repo}/pulls/{pr}")["head"]["sha"]

    def graphql(self, query, **variables):
        args = ["api", "graphql", "-f", f"query={query}"]
        for key, value in variables.items():
            if value is not None:
                args += ["-F" if isinstance(value, int) else "-f", f"{key}={value}"]
        data = self.command(*args)
        if data.get("errors"):
            raise ReviewError("; ".join(error.get("message", "GraphQL error") for error in data["errors"]))
        return data["data"]

    def reactions(self, repo, comment_id):
        return self.pages(f"repos/{repo}/issues/comments/{comment_id}/reactions?per_page=100")

    def snapshot(self, repo, pr, head):
        return {
            "checks": self.pages(f"repos/{repo}/commits/{head}/check-runs?per_page=100&filter=all", "check_runs"),
            "comments": self.pages(f"repos/{repo}/issues/{pr}/comments?per_page=100"),
            "reviews": self.pages(f"repos/{repo}/pulls/{pr}/reviews?per_page=100"),
        }


def utc_now():
    return datetime.now(timezone.utc)


def started_before(check, cutoff):
    started = check.get("started_at")
    return bool(started) and datetime.fromisoformat(started.replace("Z", "+00:00")) < cutoff


def attempts_in(directory):
    return sorted(path for path in directory.glob("*.json") if not path.name.endswith(".result.json"))


def start(github, repo, pr, trigger, output, bots, stuck_after=STUCK_CHECK_SECONDS, ignored_checks=(), now=utc_now,
          max_iterations=MAX_ITERATIONS):
    # Every attempt file in the directory counts toward the cap, including reviews that led to no edits.
    if output.parent.exists() and len(attempts_in(output.parent)) >= max_iterations:
        raise ReviewError(f"iteration cap reached: {max_iterations} attempts in {output.parent}; report the result "
                          "instead of raising the cap")
    # Reserve the path before posting so rerunning a command cannot post twice.
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        json.dump({"status": "preparing", "repo": repo, "pr": pr}, stream)
    try:
        head = github.head(repo, pr)
        snapshot = github.snapshot(repo, pr, head)
        cutoff = now() - timedelta(seconds=stuck_after)
        running = [
            check for check in snapshot["checks"]
            if "greptile" in check.get("name", "").lower()
            and check.get("status") != "completed"
            and check["id"] not in ignored_checks
            and not started_before(check, cutoff)
        ]
        if running:
            check_id = running[0]["id"]
            # GitHub allows a null start time, and check runs have no creation time to age them by.
            raise ReviewError(
                f"Greptile check {check_id} is already running; let it finish before starting another. "
                f"Checks running longer than {stuck_after}s are treated as stuck. "
                f"If this check has no start time and is confirmed stuck, pass --ignore-check {check_id}."
            )
        if github.head(repo, pr) != head:
            raise ReviewError("PR head changed before the trigger")
    except BaseException:
        # Only release the reservation before posting the trigger.
        output.unlink()
        raise
    comment = github.command(
        "api", f"repos/{repo}/issues/{pr}/comments", "--method", "POST",
        "-f", f"body={trigger} review",
    )
    attempt = {
        "status": "triggered", "repo": repo, "pr": pr, "head": head, "trigger": trigger,
        "trigger_id": comment["id"], "triggered_at": comment["created_at"],
        "bots": list(bots), **snapshot,
    }
    output.write_text(json.dumps(attempt, indent=2) + "\n")
    return {key: value for key, value in attempt.items() if key not in snapshot}


def greptile_activity(github, attempt, checks, comments, reviews):
    """Any sign since the trigger that Greptile is working on this PR."""
    triggered, bots = attempt["triggered_at"], attempt["bots"]
    old_checks = {str(item["id"]): item.get("started_at") for item in attempt["checks"]}
    if any("greptile" in check.get("name", "").lower() and (check.get("started_at") or "") >= triggered
           and old_checks.get(str(check["id"])) != check.get("started_at") for check in checks):
        return True
    if any(item.get("user", {}).get("login") in bots and (item.get("updated_at") or "") > triggered for item in comments):
        return True
    if any(item.get("user", {}).get("login") in bots and (item.get("submitted_at") or "") > triggered for item in reviews):
        return True
    try:
        reactions = github.reactions(attempt["repo"], attempt["trigger_id"])
    except (AttributeError, ReviewError):
        return False
    return any(same_login(item.get("user", {}).get("login"), bots) for item in reactions)


def wait_for_review(github, attempt, timeout, interval, clock=time.monotonic, sleep=time.sleep, idle=IDLE_SECONDS):
    if attempt.get("status") != "triggered":
        raise ReviewError("attempt has no confirmed trigger; inspect the PR before retrying")
    began = clock()
    deadline = began + timeout
    active = False
    while True:
        head = github.head(attempt["repo"], attempt["pr"])
        if head != attempt["head"]:
            raise ReviewError("PR head changed; start a new attempt for the new revision")
        snapshot = github.snapshot(attempt["repo"], attempt["pr"], head)
        result = evaluate(attempt, github.head(attempt["repo"], attempt["pr"]), **snapshot)
        if result["status"] == "review_ready":
            return result
        active = active or greptile_activity(github, attempt, **snapshot)
        now = clock()
        if not active and now - began >= idle:
            raise ReviewError(
                f"no Greptile check, reaction, comment, or review {idle}s after the trigger; Greptile may not be "
                "installed on this repository. If it is only slow, rerun wait with a larger --idle-timeout"
            )
        remaining = deadline - now
        if remaining <= 0:
            raise ReviewError(f"review timed out: {result['reason']}")
        sleep(min(interval, remaining))


THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved isOutdated path line
          comments(first: 100) { nodes { author { login } body url createdAt } }
        }
      }
    }
  }
}"""

RESOLVE_MUTATION = """
mutation($thread: ID!) { resolveReviewThread(input: {threadId: $thread}) { thread { id isResolved } } }"""


def same_login(login, bots):
    # GraphQL drops the [bot] suffix that REST shows.
    names = {bot.removesuffix("[bot]") for bot in bots}
    return (login or "").removesuffix("[bot]") in names


def unresolved_threads(github, repo, pr, bots):
    owner, name = repo.split("/", 1)
    threads, cursor = [], None
    while True:
        data = github.graphql(THREADS_QUERY, owner=owner, name=name, number=pr, cursor=cursor)
        page = data["repository"]["pullRequest"]["reviewThreads"]
        for thread in page["nodes"]:
            comments = thread["comments"]["nodes"]
            if thread["isResolved"] or not comments or not same_login((comments[0].get("author") or {}).get("login"), bots):
                continue
            threads.append({
                "id": thread["id"], "path": thread.get("path"), "line": thread.get("line"),
                "outdated": thread.get("isOutdated"),
                "comments": [{"author": (c.get("author") or {}).get("login"), "body": c.get("body"), "url": c.get("url")}
                             for c in comments],
            })
        if not page["pageInfo"]["hasNextPage"]:
            return threads
        cursor = page["pageInfo"]["endCursor"]


def resolve_threads(github, thread_ids):
    resolved = []
    for thread in thread_ids:
        data = github.graphql(RESOLVE_MUTATION, thread=thread)
        resolved.append(data["resolveReviewThread"]["thread"])
    return resolved


def result_path(attempt_path):
    return attempt_path.with_name(attempt_path.stem + ".result.json")


def gate(github, attempt, result, bots):
    """Pass only for a fresh 5/5 of the current head with no unresolved Greptile threads."""
    reasons = []
    head = github.head(attempt["repo"], attempt["pr"])
    if not result or result.get("status") != "review_ready":
        reasons.append("no fresh scored review for this attempt; run wait first")
    else:
        if result.get("score") != 5:
            reasons.append(f"score is {result.get('score')}/5")
        if result.get("head") != head:
            reasons.append("the PR head moved after the review; start a new attempt")
    threads = unresolved_threads(github, attempt["repo"], attempt["pr"], bots)
    if threads:
        reasons.append(f"{len(threads)} unresolved Greptile thread(s)")
    if github.head(attempt["repo"], attempt["pr"]) != head:
        reasons.append("the PR head moved while gate was running; start a new attempt")
    return {"pass": not reasons, "head": head, "score": (result or {}).get("score"),
            "unresolved_threads": len(threads), "reasons": reasons}


def positive(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    begin = commands.add_parser("start", help="snapshot state and post one review trigger")
    begin.add_argument("--repo", required=True, help="owner/repository")
    begin.add_argument("--pr", type=positive, required=True)
    begin.add_argument("--trigger", choices=("@greptile", "@greptile-apps"), default="@greptile")
    begin.add_argument("--output", type=Path, required=True)
    begin.add_argument("--bot", action="append", help="exact trusted login; repeat for multiple bots")
    begin.add_argument("--stuck-after", type=positive, default=STUCK_CHECK_SECONDS,
                       help="seconds after which a running Greptile check no longer blocks a new trigger")
    begin.add_argument("--max-iterations", type=positive, default=MAX_ITERATIONS,
                       help="refuse to start once this many attempt files exist beside --output (default 10)")
    begin.add_argument("--ignore-check", type=positive, action="append", default=[],
                       help="check run ID confirmed stuck; repeat for several")
    wait = commands.add_parser("wait", help="read results without posting another trigger")
    wait.add_argument("attempt", type=Path)
    wait.add_argument("--timeout", type=positive, default=600)
    wait.add_argument("--interval", type=positive, default=10)
    wait.add_argument("--idle-timeout", type=positive, default=IDLE_SECONDS,
                      help="stop when Greptile shows no sign of activity this many seconds after the trigger")
    threads = commands.add_parser("threads", help="list unresolved Greptile review threads")
    threads.add_argument("--repo", required=True, help="owner/repository")
    threads.add_argument("--pr", type=positive, required=True)
    threads.add_argument("--bot", action="append", help="exact trusted login; repeat for multiple bots")
    resolve = commands.add_parser("resolve", help="resolve review threads whose fixes are pushed")
    resolve.add_argument("thread", nargs="+", help="thread ID from the threads command")
    check = commands.add_parser("gate", help="exit 0 only for a fresh 5/5 with no unresolved Greptile threads")
    check.add_argument("attempt", type=Path)
    args = parser.parse_args(argv)
    github = GitHub()
    try:
        if args.command == "start":
            result = start(
                github, args.repo, args.pr, args.trigger, args.output, args.bot or DEFAULT_BOTS,
                args.stuck_after, args.ignore_check, max_iterations=args.max_iterations,
            )
        elif args.command == "wait":
            result = wait_for_review(github, json.loads(args.attempt.read_text()), args.timeout, args.interval,
                                     idle=args.idle_timeout)
            result_path(args.attempt).write_text(json.dumps(result, indent=2) + "\n")
        elif args.command == "threads":
            found = unresolved_threads(github, args.repo, args.pr, args.bot or DEFAULT_BOTS)
            result = {"unresolved": len(found), "threads": found}
        elif args.command == "resolve":
            result = {"resolved": resolve_threads(github, args.thread)}
        else:
            attempt = json.loads(args.attempt.read_text())
            saved = result_path(args.attempt)
            result = gate(github, attempt, json.loads(saved.read_text()) if saved.exists() else None,
                          attempt.get("bots") or DEFAULT_BOTS)
            print(json.dumps(result, indent=2))
            return 0 if result["pass"] else 3
        print(json.dumps(result, indent=2))
        return 0
    except (ReviewError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"status": "error", "message": str(error)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
