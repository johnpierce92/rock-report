#!/usr/bin/env python3
"""Watch one NHL game and return as soon as there is something new to show.

Usage: python3 live.py GAME_ID|auto OUT.json [--team NJD] [--max-wait 300]

"auto" picks the team's game that is under way or starts within 3 hours
(or reuses the game already in OUT.json). Writes OUT.json, the live document
the page shows, and prints one line that says what to do next:
  CHANGE ...  score, period or game state changed: save the document, run again
  UPDATE ...  periodic refresh while the game is on: save the document, run again
  WAIT ...    nothing new yet (pregame): run again, nothing to save
  FINAL ...   the game is over: save the document, then stop tracking
  STOP ...    postponed, or tracking ran too long: save the document, stop
  NONE ...    no game to track right now: stop
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.request

API = "https://api-web.nhle.com/v1/"


def get(path):
    for i in range(3):
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "devils-dashboard/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except Exception:
            if i == 2:
                raise
            time.sleep(3)


def nm(d):
    return (d or {}).get("default", "") if isinstance(d, dict) else (d or "")


def now():
    return dt.datetime.now(dt.timezone.utc)


def parse(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def find_game(team):
    sched = get(f"club-schedule-season/{team}/now")
    for g in sched["games"]:
        if g["gameState"] in ("OFF", "FINAL"):
            continue
        start = parse(g["startTimeUTC"])
        if start - dt.timedelta(hours=3) <= now() <= start + dt.timedelta(hours=7):
            return g["id"]
    return None


def snapshot(gid, team):
    g = get(f"gamecenter/{gid}/landing")
    home = g["homeTeam"]["abbrev"] == team
    us, them = (g["homeTeam"], g["awayTeam"]) if home else (g["awayTeam"], g["homeTeam"])
    pd, clock = g.get("periodDescriptor") or {}, g.get("clock") or {}
    goals = []
    for per in (g.get("summary") or {}).get("scoring", []):
        p = per.get("periodDescriptor", {})
        pl = p.get("periodType") if p.get("periodType") in ("OT", "SO") else str(p.get("number"))
        for x in per.get("goals", []):
            a, h = x.get("awayScore"), x.get("homeScore")
            goals.append({
                "p": pl, "t": x.get("timeInPeriod"), "team": nm(x.get("teamAbbrev")),
                "who": nm(x.get("name")) or (nm(x.get("firstName")) + " " + nm(x.get("lastName"))),
                "str": x.get("strength"), "mod": x.get("goalModifier"),
                "us": h if home else a, "them": a if home else h,
            })
    return {
        "gameId": g["id"], "team": team, "state": g.get("gameState"), "sched": g.get("gameScheduleState", "OK"),
        "start": g.get("startTimeUTC"), "home": home,
        "opp": {"abbrev": them["abbrev"], "name": nm(them.get("commonName")), "place": nm(them.get("placeName"))},
        "us": {"score": us.get("score"), "sog": us.get("sog")},
        "them": {"score": them.get("score"), "sog": them.get("sog")},
        "period": pd.get("number"), "ptype": pd.get("periodType"),
        "clock": clock.get("timeRemaining"), "intermission": bool(clock.get("inIntermission")),
        "goals": goals,
    }


def key(s):
    return (s["state"], s["sched"], s["period"], s["intermission"], s["us"]["score"], s["them"]["score"], len(s["goals"]))


def describe(s):
    where = f"P{s['period']} {s['clock']}" + (" intermission" if s["intermission"] else "") if s["period"] else ""
    score = f"{s['us']['score']}-{s['them']['score']}" if s["us"]["score"] is not None else ("vs" if s["home"] else "at")
    return f"{s['team']} {score} {s['opp']['abbrev']} [{s['state']}] {where}".strip()


def save(path, s):
    s["updatedAt"] = now().isoformat(timespec="seconds")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, separators=(",", ":"))
    os.replace(tmp, path)


def main():
    args = sys.argv[1:]
    opt = lambda name, default: args[args.index(name) + 1] if name in args else default
    gid, out = args[0], args[1]
    team, max_wait = opt("--team", "NJD"), int(opt("--max-wait", "300"))
    prev = None
    if os.path.exists(out):
        with open(out) as f:
            prev = json.load(f)
    if gid == "auto":
        gid = prev["gameId"] if prev and prev.get("team") == team else find_game(team)
        if not gid:
            print("NONE no game in progress or starting within 3 hours")
            return
    if prev and prev.get("gameId") != int(gid):
        prev = None

    t0 = time.time()
    while True:
        try:
            s = snapshot(gid, team)
        except Exception as e:
            if time.time() - t0 >= max_wait:
                print(f"WAIT feed unreachable: {e}")
                return
            time.sleep(20)
            continue
        live, done = s["state"] in ("LIVE", "CRIT"), s["state"] in ("OFF", "FINAL")
        if s["sched"] not in ("OK", None) and not live and not done:
            save(out, s)
            print(f"STOP game {s['sched'].lower()}")
            return
        if not done and now() > parse(s["start"]) + dt.timedelta(hours=7):
            save(out, s)
            print("STOP tracking ran too long")
            return
        if prev is None or key(s) != key(prev):
            save(out, s)
            print(("FINAL " if done else "CHANGE ") + describe(s))
            return
        if done:
            print("FINAL " + describe(s))
            return
        if time.time() - t0 >= max_wait:
            if live:
                save(out, s)
                print("UPDATE " + describe(s))
            else:
                print("WAIT " + describe(s))
            return
        if live:
            time.sleep(20)
        else:
            until = (parse(s["start"]) - now()).total_seconds()
            time.sleep(max(20, min(60, until)))


if __name__ == "__main__":
    main()
