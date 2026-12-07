#!/usr/bin/env python3
"""
Pacing of the 3D production.
  python3 chain.py gate      -> hourly watchdog decision: start a new video only if 5 hours passed since the last
                                published video (45 minutes after a rejected one), the daily goal is not reached and
                                the attempt cap is not hit. Manual runs always go.
  chain.cap_reason()         -> also used by plan3d.py
"""
import os, sys, json, urllib.request, urllib.error, datetime, time

GOAL = int(os.getenv("DAILY_GOAL", "5"))           # published videos per rolling 24 hours
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "9"))  # published + rejected per rolling 24 hours (stops runaway loops)
MAX_FAILS = 3
COOLDOWN_AFTER_PUBLISH_H = float(os.getenv("COOLDOWN_HOURS", "5"))    # wait after a published video
COOLDOWN_AFTER_REJECT_MIN = 45                                          # wait after a rejected / failed run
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


def last_result():
    """Newest result commit ('New Short' or 'Rejected Short') -> (message, datetime) or (None, None)."""
    for c in api("/commits?per_page=50"):
        m = c["commit"]["message"].split("\n")[0]
        if m.startswith("New Short") or m.startswith("Rejected Short"):
            t = datetime.datetime.fromisoformat(c["commit"]["committer"]["date"].replace("Z", "+00:00"))
            return m, t
    return None, None


def gate(event=None, now=None):
    """Returns (go: bool, reason: str)."""
    event = event if event is not None else os.getenv("GITHUB_EVENT_NAME", "")
    if event != "schedule":
        return True, "manual run: no waiting"
    why = cap_reason()
    if why:
        return False, why
    if os.getenv("USE_COOLDOWN", "1") == "0":
        return True, "ok (this workflow has no cooldown, only the daily cap)"
    m, t = last_result()
    if m:
        now = now or datetime.datetime.now(datetime.timezone.utc)
        need = datetime.timedelta(hours=COOLDOWN_AFTER_PUBLISH_H) if m.startswith("New Short") else datetime.timedelta(minutes=COOLDOWN_AFTER_REJECT_MIN)
        age = now - t
        if age < need:
            return False, f"cooling down: {int((need - age).total_seconds() // 60)} more minutes after '{m}'"
    return True, "ready for the next video"


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "gate":
        go, why = gate()
        print("GATE:", go, "|", why)
        out = os.getenv("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as fh:
                fh.write(f"go={'true' if go else 'false'}\nreason={why}\n")
    elif len(sys.argv) > 1 and sys.argv[1] == "next":
        next_run()
