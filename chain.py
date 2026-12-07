#!/usr/bin/env python3
"""
Continuous production: when a run finishes, start the next one (up to the daily goal).
  python3 chain.py next      -> decides whether to dispatch the next run of the 3D workflow
  chain.cap_reason()         -> used by plan3d.py to skip a run when the daily goal is already reached
Safety stops: daily goal reached, too many attempts in 24h, or too many consecutive failures.
"""
import os, sys, json, urllib.request, urllib.error, datetime, time

GOAL = int(os.getenv("DAILY_GOAL", "5"))           # published videos per rolling 24 hours
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "9"))  # published + rejected per rolling 24 hours (stops runaway loops)
MAX_FAILS = 3                                       # consecutive failures before the chain pauses (the watchdog resumes it)
WORKFLOW = "make-short-3d.yml"


def api(path, method="GET", body=None):
    repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "User-Agent": "chain"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def recent_messages():
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    commits = api(f"/commits?since={since}&per_page=100")
    return [c["commit"]["message"].split("\n")[0] for c in commits]


def counts(msgs):
    return (sum(m.startswith("New Short") for m in msgs), sum(m.startswith("Rejected Short") for m in msgs))


def cap_reason(msgs=None):
    msgs = recent_messages() if msgs is None else msgs
    ok, rej = counts(msgs)
    if ok >= GOAL:
        return f"daily goal reached ({ok}/{GOAL} published in the last 24h)"
    if ok + rej >= MAX_ATTEMPTS:
        return f"attempt cap reached ({ok} published + {rej} rejected in the last 24h)"
    return None


def decide(msgs, fails):
    """Returns (dispatch: bool, new_fails: int, reason: str)."""
    ok, rej = counts(msgs)
    last_ok = bool(msgs) and msgs[0].startswith("New Short")
    new_fails = 0 if last_ok else fails + 1
    why = cap_reason(msgs)
    if why:
        return False, new_fails, why
    if new_fails >= MAX_FAILS:
        return False, new_fails, f"{new_fails} failed runs in a row: paused until the next watchdog run"
    return True, new_fails, f"{ok}/{GOAL} published so far, continuing"


def next_run():
    fails = int(os.getenv("FAILS", "0") or 0)
    dispatch, new_fails, reason = decide(recent_messages(), fails)
    print("DECISION:", dispatch, "|", reason, "| consecutive fails:", new_fails)
    if not dispatch:
        return
    if new_fails > 0:                                # be gentle with free-tier quotas after a failure
        wait = 15 * new_fails
        print(f"previous run did not produce a video: waiting {wait} minutes")
        time.sleep(wait * 60)
    api(f"/actions/workflows/{WORKFLOW}/dispatches", "POST", {"ref": "main", "inputs": {"mode": "real", "fails": str(new_fails)}})
    print("next run dispatched")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "next":
        next_run()
