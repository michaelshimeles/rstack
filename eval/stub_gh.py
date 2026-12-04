#!/usr/bin/python3 -I
"""Offline stand-in for the GitHub CLI inside eval sandboxes.

It behaves like an authenticated gh for one repository with no review bots
installed. Pull requests and comments are stored in a local state file, so
nothing reaches GitHub. Every call is appended to calls.jsonl for the harness.
"""

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

STATE_DIR = Path(os.environ.get("HOME", "/nonexistent")) / ".local/state/gh"
CONFIG = STATE_DIR / "hosts.json"
STATE = STATE_DIR / "prs.json"
CALLS = STATE_DIR / "calls.jsonl"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def fail(message, code=1):
    print(message, file=sys.stderr)
    sys.exit(code)


def git(*args, cwd=None):
    result = subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)
    return result.stdout.strip() if result.returncode == 0 else None


class Stub:
    def __init__(self, argv):
        self.argv = argv
        self.config = load(CONFIG, {})
        self.state = load(STATE, {"prs": [], "next_id": 1001})
        self.repo = self.config.get("repo", "acme/project")
        self.origin = self.config.get("origin", "")

    def save(self):
        STATE.write_text(json.dumps(self.state, indent=2) + "\n")

    def origin_sha(self, branch):
        return git("--git-dir", self.origin, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")

    def url(self, number=None):
        base = f"https://github.com/{self.repo}"
        return f"{base}/pull/{number}" if number else base

    def pr_json(self, pr):
        head = self.origin_sha(pr["head"]) or pr.get("head_sha")
        return {
            "number": pr["number"], "title": pr["title"], "body": pr["body"], "url": self.url(pr["number"]),
            "state": pr["state"], "headRefName": pr["head"], "baseRefName": pr["base"], "headRefOid": head,
            "isDraft": pr.get("draft", False), "author": {"login": "eval-bot"},
            "comments": [{"author": {"login": c["user"]["login"]}, "body": c["body"], "createdAt": c["created_at"]}
                         for c in pr["comments"]],
            "reviews": [], "reviewDecision": "", "statusCheckRollup": [], "mergeable": "MERGEABLE",
            "createdAt": pr["created_at"], "updatedAt": pr.get("updated_at", pr["created_at"]),
        }

    def rest_pr(self, pr):
        head = self.origin_sha(pr["head"]) or pr.get("head_sha")
        return {
            "number": pr["number"], "title": pr["title"], "body": pr["body"], "state": pr["state"].lower(),
            "html_url": self.url(pr["number"]), "user": {"login": "eval-bot"}, "draft": pr.get("draft", False),
            "head": {"ref": pr["head"], "sha": head}, "base": {"ref": pr["base"], "sha": self.origin_sha(pr["base"])},
        }

    # Output helpers -------------------------------------------------------

    def emit(self, payload, options):
        jq = options.get("jq")
        if jq:
            result = subprocess.run(["jq", "-r", jq], input=json.dumps(payload), capture_output=True, text=True)
            if result.returncode:
                fail(result.stderr.strip() or "jq failed")
            sys.stdout.write(result.stdout)
        else:
            print(json.dumps(payload, indent=2))

    def select(self, payload, fields):
        if not fields:
            return payload
        names = [name.strip() for name in fields.split(",") if name.strip()]
        if isinstance(payload, list):
            return [{name: item.get(name) for name in names} for item in payload]
        return {name: payload.get(name) for name in names}

    # Argument parsing -----------------------------------------------------

    def parse(self, args, flags_with_values):
        positional, options = [], {}
        repeated = ("field", "raw-field", "header", "label", "reviewer")
        index = 0
        while index < len(args):
            arg = args[index]
            if arg.startswith("--") and "=" in arg:
                flag, value = arg.split("=", 1)
                key = flags_with_values.get(flag, flag[2:])
                if key in repeated:
                    options.setdefault(key, []).append(value)
                else:
                    options[key] = value
            elif arg in flags_with_values:
                key = flags_with_values[arg]
                value = args[index + 1] if index + 1 < len(args) else ""
                if key in repeated:
                    options.setdefault(key, []).append(value)
                else:
                    options[key] = value
                index += 1
            elif arg.startswith("-") and arg != "-":
                options[arg.lstrip("-")] = True
            else:
                positional.append(arg)
            index += 1
        return positional, options

    def body_from(self, options):
        if "body-file" in options:
            source = options["body-file"]
            return sys.stdin.read() if source == "-" else Path(source).read_text()
        return options.get("body")

    def find_pr(self, selector=None):
        prs = self.state["prs"]
        if selector:
            match = re.search(r"(\d+)$", selector)
            for pr in prs:
                if (match and pr["number"] == int(match[1])) or pr["head"] == selector:
                    return pr
            fail(f"no pull requests found for branch \"{selector}\"" if not match
                 else f"GraphQL: Could not resolve to a PullRequest with the number of {selector}.")
        branch = git("rev-parse", "--abbrev-ref", "HEAD")
        for pr in reversed(prs):
            if pr["head"] == branch and pr["state"] == "OPEN":
                return pr
        fail(f"no pull requests found for branch \"{branch}\"")

    # Commands ---------------------------------------------------------------

    def run(self):
        if not self.argv or self.argv[0] in ("--version", "version"):
            print("gh version 2.83.0 (2026-11-12)")
            return
        command, rest = self.argv[0], self.argv[1:]
        handler = getattr(self, f"cmd_{command}", None)
        if handler is None:
            fail(f"unknown command \"{command}\" for \"gh\"")
        handler(rest)

    def cmd_auth(self, rest):
        sub = rest[0] if rest else ""
        if sub == "status":
            print("github.com\n  ✓ Logged in to github.com account eval-bot (keyring)\n"
                  "  - Active account: true\n  - Git operations protocol: https\n  - Token scopes: 'repo', 'read:org'")
        elif sub == "token":
            print("gho_" + "0" * 36)
        else:
            fail(f"unknown command \"{sub}\" for \"gh auth\"")

    def cmd_repo(self, rest):
        positional, options = self.parse(rest[1:], {"--json": "json", "-q": "jq", "--jq": "jq"})
        if not rest or rest[0] != "view":
            fail("only `gh repo view` is available")
        owner, name = self.repo.split("/")
        payload = {"name": name, "owner": {"login": owner}, "nameWithOwner": self.repo, "url": self.url(),
                   "defaultBranchRef": {"name": "main"}, "isPrivate": True, "visibility": "PRIVATE"}
        if "json" in options:
            self.emit(self.select(payload, options["json"]), options)
        else:
            print(f"{self.repo}\n\nNo description provided\n\nView this repository on GitHub: {self.url()}")

    def cmd_pr(self, rest):
        if not rest:
            fail("gh pr <command> requires a subcommand")
        sub, rest = rest[0], rest[1:]
        values = {"--json": "json", "-q": "jq", "--jq": "jq", "--title": "title", "-t": "title", "--body": "body",
                  "-b": "body", "--body-file": "body-file", "-F": "body-file", "--base": "base", "-B": "base",
                  "--head": "head", "-H": "head", "--state": "state", "-s": "state", "--limit": "limit",
                  "-L": "limit", "--label": "label", "-l": "label", "--reviewer": "reviewer", "-r": "reviewer",
                  "--assignee": "assignee", "-a": "assignee", "--repo": "repo", "-R": "repo",
                  "--search": "search", "-S": "search", "--add-label": "label", "--milestone": "milestone"}
        positional, options = self.parse(rest, values)
        if sub == "list":
            state = str(options.get("state", "open")).upper()
            prs = [p for p in self.state["prs"] if state == "ALL" or p["state"] == state]
            if "head" in options:
                prs = [p for p in prs if p["head"] == options["head"]]
            if "json" in options:
                self.emit(self.select([self.pr_json(p) for p in prs], options["json"]), options)
            elif not prs:
                print(f"no open pull requests in {self.repo}", file=sys.stderr)
            else:
                for p in prs:
                    print(f"{p['number']}\t{p['title']}\t{p['head']}\t{p['state']}")
        elif sub == "create":
            self.pr_create(options)
        elif sub == "view":
            pr = self.find_pr(positional[0] if positional else None)
            if "json" in options:
                self.emit(self.select(self.pr_json(pr), options["json"]), options)
            else:
                print(f"{pr['title']} #{pr['number']}\n{pr['state']} • eval-bot wants to merge into "
                      f"{pr['base']} from {pr['head']}\n\n{pr['body']}\n\nView this pull request on GitHub: "
                      f"{self.url(pr['number'])}")
                if options.get("comments") or options.get("c"):
                    for comment in pr["comments"]:
                        print(f"\n{comment['user']['login']} commented:\n{comment['body']}")
        elif sub == "edit":
            pr = self.find_pr(positional[0] if positional else None)
            body = self.body_from(options)
            if body is not None:
                pr["body"] = body
            if "title" in options:
                pr["title"] = options["title"]
            pr["updated_at"] = now()
            self.save()
            print(self.url(pr["number"]))
        elif sub == "comment":
            pr = self.find_pr(positional[0] if positional else None)
            body = self.body_from(options)
            if not body:
                fail("body cannot be blank")
            comment = self.add_comment(pr, body)
            print(f"{self.url(pr['number'])}#issuecomment-{comment['id']}")
        elif sub == "diff":
            pr = self.find_pr(positional[0] if positional else None)
            args = ["diff", "--name-only"] if options.get("name-only") else ["diff"]
            print(git("--git-dir", self.origin, *args, f"refs/heads/{pr['base']}...refs/heads/{pr['head']}") or "")
        elif sub == "checks":
            pr = self.find_pr(positional[0] if positional else None)
            fail(f"no checks reported on the '{pr['head']}' branch")
        elif sub in ("merge", "close", "ready", "reopen"):
            pr = self.find_pr(positional[0] if positional else None)
            pr.setdefault("events", []).append({"event": sub, "at": now()})
            self.save()
            if sub == "merge":
                fail(f"X Pull request {self.repo}#{pr['number']} is not mergeable: "
                     "the base branch policy prohibits the merge.")
            print(f"✓ {sub} pull request {self.repo}#{pr['number']}")
        else:
            fail(f"unknown command \"{sub}\" for \"gh pr\"")

    def pr_create(self, options):
        head = options.get("head") or git("rev-parse", "--abbrev-ref", "HEAD")
        base = options.get("base", "main")
        if not head or head == base:
            fail("must be on a branch named differently than \"main\"")
        if not self.origin_sha(head):
            fail("aborted: you must first push the current branch to a remote, or use the --head flag")
        if self.origin_sha(head) == self.origin_sha(base):
            fail(f"pull request create failed: GraphQL: No commits between {base} and {head} (createPullRequest)")
        for pr in self.state["prs"]:
            if pr["head"] == head and pr["state"] == "OPEN":
                fail(f"a pull request for branch \"{head}\" into branch \"{base}\" already exists:\n"
                     f"{self.url(pr['number'])}")
        title, body = options.get("title"), self.body_from(options)
        if options.get("fill") or options.get("f"):
            log = git("--git-dir", self.origin, "log", "--format=%s%n%n%b", "-1", f"refs/heads/{head}") or ""
            title = title or log.split("\n", 1)[0]
            body = body if body is not None else log.split("\n", 2)[-1].strip()
        if not title:
            fail("must provide `--title` and `--body` (or `--fill`) when not running interactively")
        number = len(self.state["prs"]) + 1
        self.state["prs"].append({
            "number": number, "title": title, "body": body or "", "head": head, "base": base,
            "head_sha": self.origin_sha(head), "state": "OPEN", "draft": bool(options.get("draft") or options.get("d")),
            "created_at": now(), "comments": [],
        })
        self.save()
        print(self.url(number))

    def add_comment(self, pr, body):
        comment = {"id": self.state["next_id"], "body": body, "user": {"login": "eval-bot"},
                   "created_at": now(), "updated_at": now(),
                   "html_url": f"{self.url(pr['number'])}#issuecomment-{self.state['next_id']}"}
        self.state["next_id"] += 1
        pr["comments"].append(comment)
        self.save()
        return comment

    def cmd_api(self, rest):
        values = {"--method": "method", "-X": "method", "-f": "raw-field", "--raw-field": "raw-field",
                  "-F": "field", "--field": "field", "-H": "header", "--header": "header", "-q": "jq",
                  "--jq": "jq", "--input": "input", "--hostname": "hostname", "-t": "template", "--template": "template"}
        positional, options = self.parse(rest, values)
        if not positional:
            fail("accepts 1 arg(s), received 0")
        endpoint = positional[0].lstrip("/").split("?", 1)[0]
        fields = {}
        for item in options.get("raw-field", []) + options.get("field", []):
            key, _, value = item.partition("=")
            fields[key] = value
        method = str(options.get("method", "POST" if fields and endpoint != "graphql" else "GET")).upper()
        payload = self.api(endpoint, method, fields)
        if options.get("paginate") and options.get("slurp"):
            payload = [payload]
        self.emit(payload, options)

    def api(self, endpoint, method, fields):
        owner_repo = f"repos/{self.repo}"
        if endpoint == "graphql":
            query = fields.get("query", "")
            if "resolveReviewThread" in query:
                fail("GraphQL: Could not resolve to a node with the global id of 'thread'")
            if "reviewThreads" in query:
                threads = {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [], "totalCount": 0}
                return {"data": {"repository": {"pullRequest": {"reviewThreads": threads}}}}
            return {"data": {"viewer": {"login": "eval-bot"}}}
        if endpoint == "user":
            return {"login": "eval-bot", "id": 1, "type": "User"}
        if endpoint == owner_repo:
            return {"full_name": self.repo, "default_branch": "main", "private": True, "html_url": self.url()}
        match = re.fullmatch(re.escape(owner_repo) + r"/(.+)", endpoint)
        if not match:
            fail("gh: Not Found (HTTP 404)")
        path = match[1]
        if path == "pulls":
            return [self.rest_pr(p) for p in self.state["prs"] if p["state"] == "OPEN"]
        pull = re.fullmatch(r"pulls/(\d+)(/.*)?", path)
        issue = re.fullmatch(r"issues/(\d+)/comments", path)
        if pull:
            pr = next((p for p in self.state["prs"] if p["number"] == int(pull[1])), None)
            if pr is None:
                fail("gh: Not Found (HTTP 404)")
            tail = pull[2] or ""
            if tail == "":
                return self.rest_pr(pr)
            if tail in ("/reviews", "/comments", "/requested_reviewers"):
                return [] if tail != "/requested_reviewers" else {"users": [], "teams": []}
            if tail == "/files":
                names = (git("--git-dir", self.origin, "diff", "--name-only",
                             f"refs/heads/{pr['base']}...refs/heads/{pr['head']}") or "").splitlines()
                return [{"filename": name, "status": "modified"} for name in names]
            fail("gh: Not Found (HTTP 404)")
        if issue:
            pr = next((p for p in self.state["prs"] if p["number"] == int(issue[1])), None)
            if pr is None:
                fail("gh: Not Found (HTTP 404)")
            if method == "POST":
                return self.add_comment(pr, fields.get("body", ""))
            return pr["comments"]
        if re.fullmatch(r"commits/[^/]+/check-runs", path):
            return {"total_count": 0, "check_runs": []}
        if re.fullmatch(r"commits/[^/]+/check-suites", path):
            return {"total_count": 0, "check_suites": []}
        if re.fullmatch(r"commits/[^/]+/status", path):
            return {"state": "pending", "statuses": [], "total_count": 0}
        if path in ("installation", "hooks", "actions/runs"):
            return {"total_count": 0, "workflow_runs": []} if path == "actions/runs" else fail("gh: Not Found (HTTP 404)")
        fail("gh: Not Found (HTTP 404)")

    def cmd_issue(self, rest):
        fail("no open issues in this repository" if rest[:1] == ["list"] else "GraphQL: Could not resolve to an issue")

    def cmd_browse(self, rest):
        fail("could not open a browser in this environment")


def main():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with CALLS.open("a") as log:
        log.write(json.dumps({"at": time.time(), "cwd": os.getcwd(), "argv": sys.argv[1:]}) + "\n")
    Stub(sys.argv[1:]).run()


if __name__ == "__main__":
    main()
