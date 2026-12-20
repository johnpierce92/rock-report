#!/usr/bin/env python3
"""Fetch New Jersey Devils data from the NHL's public stats API and write data.json.

Usage:  python3 devils_fetch.py [output_path]     (default: data.json next to this script)

Standard library only. Pulls schedule, standings, player stats, roster, prospects,
and per-game box-score summaries, then writes one compact JSON file that index.html reads.
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import sys
import time
import urllib.request

API = "https://api-web.nhle.com/v1/"
TEAM = "NJD"
SITE = "https://www.nhl.com"


def get(path, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "devils-dashboard/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def nm(d):
    return (d or {}).get("default", "") if isinstance(d, dict) else (d or "")


def frac(s):
    """'2/6' -> (2, 6)"""
    try:
        a, b = str(s).split("/")
        return int(a), int(b)
    except Exception:
        return 0, 0


def team_of(t):
    return {"abbrev": t["abbrev"], "name": nm(t.get("commonName")), "place": nm(t.get("placeName"))}


def trim_game(g):
    home = g["homeTeam"]["abbrev"] == TEAM
    us, them = (g["homeTeam"], g["awayTeam"]) if home else (g["awayTeam"], g["homeTeam"])
    out = {
        "id": g["id"],
        "date": g["gameDate"],
        "start": g["startTimeUTC"],
        "type": g["gameType"],
        "state": g["gameState"],
        "sched": g.get("gameScheduleState", "OK"),
        "home": home,
        "opp": team_of(them),
        "venue": nm(g.get("venue")),
        "tv": [b["network"] for b in g.get("tvBroadcasts", []) if b.get("countryCode") == "US"],
        "link": SITE + g["gameCenterLink"] if g.get("gameCenterLink") else None,
        "tickets": g.get("ticketsLink"),
    }
    if "score" in us:
        out["gf"], out["ga"] = us["score"], them["score"]
        lp = (g.get("gameOutcome") or {}).get("lastPeriodType") or (g.get("periodDescriptor") or {}).get("periodType", "REG")
        out["ended"] = lp
        if g["gameState"] in ("OFF", "FINAL"):
            if out["gf"] > out["ga"]:
                out["result"] = "W"
            else:
                out["result"] = {"OT": "OTL", "SO": "SOL"}.get(lp, "L")
        wg, ws = g.get("winningGoalie"), g.get("winningGoalScorer")
        if wg:
            out["winGoalie"] = nm(wg.get("firstInitial")) + " " + nm(wg.get("lastName"))
        if ws:
            out["winGoal"] = nm(ws.get("firstInitial")) + " " + nm(ws.get("lastName"))
    return out


def game_detail(game):
    """Team stats + scoring summary for one finished game (None on failure)."""
    gid, home = game["id"], game["home"]
    us, them = ("homeValue", "awayValue") if home else ("awayValue", "homeValue")
    try:
        rr = get(f"gamecenter/{gid}/right-rail")
        ld = get(f"gamecenter/{gid}/landing")
    except Exception as e:
        print(f"  skip game {gid}: {e}", file=sys.stderr)
        return None
    st = {s["category"]: s for s in rr.get("teamGameStats", [])}
    v = lambda c, side: st.get(c, {}).get(side)
    ppg, ppo = frac(v("powerPlay", us))
    ppga, ppoa = frac(v("powerPlay", them))
    fw, ft = frac(v("faceoffWins", us))
    d = {
        "sogF": v("sog", us), "sogA": v("sog", them),
        "ppG": ppg, "ppO": ppo, "ppGA": ppga, "ppOA": ppoa,
        "foW": fw, "foT": ft,
        "hits": v("hits", us), "pim": v("pim", us), "blocks": v("blockedShots", us),
        "give": v("giveaways", us), "take": v("takeaways", us),
    }
    pts, goals = {}, []
    for per in ld.get("summary", {}).get("scoring", []):
        pd = per.get("periodDescriptor", {})
        plabel = pd.get("periodType") if pd.get("periodType") in ("OT", "SO") else str(pd.get("number"))
        for g in per.get("goals", []):
            team = nm(g.get("teamAbbrev"))
            goals.append({
                "p": plabel, "t": g.get("timeInPeriod"), "team": team,
                "who": nm(g.get("name")) or (nm(g.get("firstName")) + " " + nm(g.get("lastName"))),
                "n": g.get("goalsToDate"), "str": g.get("strength"), "mod": g.get("goalModifier"),
                "ast": [nm(a.get("name")) for a in g.get("assists", [])],
                "score": f'{g.get("awayScore")}-{g.get("homeScore")}',
            })
            if team == TEAM and pd.get("periodType") != "SO":
                pts.setdefault(str(g["playerId"]), [0, 0])[0] += 1
                for a in g.get("assists", []):
                    pts.setdefault(str(a["playerId"]), [0, 0])[1] += 1
    d["pts"] = pts
    d["goals"] = goals
    d["stars"] = [{"n": s.get("star"), "who": nm(s.get("name")), "team": s.get("teamAbbrev"),
                   "pos": s.get("position"), "g": s.get("goals"), "a": s.get("assists"),
                   "svp": s.get("savePctg")} for s in ld.get("summary", {}).get("threeStars", [])]
    d["lines"] = [{"p": (b["periodDescriptor"].get("periodType") if b["periodDescriptor"].get("periodType") in ("OT", "SO")
                         else str(b["periodDescriptor"]["number"])),
                   "f": b["home"] if home else b["away"], "a": b["away"] if home else b["home"]}
                  for b in rr.get("linescore", {}).get("byPeriod", [])]
    return d


def person(p, bio=False):
    o = {"id": p.get("playerId") or p.get("id"), "first": nm(p.get("firstName")), "last": nm(p.get("lastName")),
         "pos": p.get("positionCode")}
    if bio:
        o.update({
            "num": p.get("sweaterNumber"), "shoots": p.get("shootsCatches"),
            "ht": p.get("heightInInches"), "wt": p.get("weightInPounds"), "born": p.get("birthDate"),
            "from": ", ".join(x for x in [nm(p.get("birthCity")), nm(p.get("birthStateProvince")), p.get("birthCountry")] if x),
        })
    return o


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
    print("Fetching core data ...", file=sys.stderr)
    sched = get(f"club-schedule-season/{TEAM}/now")
    stats = get(f"club-stats/{TEAM}/now")
    standings = get("standings/now")
    roster = get(f"roster/{TEAM}/current")
    try:
        prospects = get(f"prospects/{TEAM}")
    except Exception:
        prospects = {}

    games = [trim_game(g) for g in sched["games"] if g["gameType"] in (2, 3)]
    done = [g for g in games if g.get("result")]
    print(f"Fetching {len(done)} game summaries ...", file=sys.stderr)
    details = {}
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for g, d in zip(done, ex.map(game_detail, done)):
            if d:
                details[str(g["id"])] = d

    # Season series vs. the next opponent
    nxt = next((g for g in games if g["state"] in ("FUT", "PRE", "LIVE", "CRIT")), None)
    if nxt:
        try:
            rr = get(f"gamecenter/{nxt['id']}/right-rail")
            nxt["series"] = [{"date": s["gameDate"], "state": s["gameState"], "away": s["awayTeam"]["abbrev"],
                              "home": s["homeTeam"]["abbrev"], "as": s["awayTeam"].get("score"),
                              "hs": s["homeTeam"].get("score")} for s in rr.get("seasonSeries", [])]
        except Exception:
            pass

    rows = []
    for r in standings["standings"]:
        rows.append({
            "abbrev": nm(r["teamAbbrev"]), "name": nm(r["teamName"]), "short": nm(r.get("teamCommonName")),
            "conf": r.get("conferenceName"), "div": r.get("divisionName"),
            "gp": r["gamesPlayed"], "w": r["wins"], "l": r["losses"], "otl": r["otLosses"], "pts": r["points"],
            "pct": r["pointPctg"], "gf": r["goalFor"], "ga": r["goalAgainst"], "diff": r["goalDifferential"],
            "rw": r["regulationWins"], "row": r["regulationPlusOtWins"],
            "home": f'{r["homeWins"]}-{r["homeLosses"]}-{r["homeOtLosses"]}',
            "road": f'{r["roadWins"]}-{r["roadLosses"]}-{r["roadOtLosses"]}',
            "l10": f'{r["l10Wins"]}-{r["l10Losses"]}-{r["l10OtLosses"]}',
            "streak": f'{r.get("streakCode", "")}{r.get("streakCount", "")}',
            "divSeq": r["divisionSequence"], "confSeq": r["conferenceSequence"], "leagueSeq": r["leagueSequence"],
            "wcSeq": r.get("wildcardSequence", 0), "clinch": r.get("clinchIndicator"),
        })

    skaters = []
    for p in stats.get("skaters", []):
        o = person(p)
        o.update({k: p.get(k) for k in ("gamesPlayed", "goals", "assists", "points", "plusMinus", "penaltyMinutes",
                                         "powerPlayGoals", "shorthandedGoals", "gameWinningGoals", "shots",
                                         "shootingPctg", "avgTimeOnIcePerGame", "faceoffWinPctg")})
        skaters.append(o)
    goalies = []
    for p in stats.get("goalies", []):
        o = person(p)
        o["pos"] = "G"
        o.update({k: p.get(k) for k in ("gamesPlayed", "gamesStarted", "wins", "losses", "overtimeLosses",
                                         "goalsAgainstAverage", "savePercentage", "shotsAgainst", "saves",
                                         "goalsAgainst", "shutouts", "timeOnIce")})
        goalies.append(o)

    data = {
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "season": stats.get("season") or sched.get("currentSeason"),
        "team": TEAM,
        "standingsAt": standings.get("standingsDateTimeUtc"),
        "games": games,
        "details": details,
        "standings": rows,
        "skaters": skaters,
        "goalies": goalies,
        "roster": {k: [person(p, True) for p in roster.get(k, [])] for k in ("forwards", "defensemen", "goalies")},
        "prospects": {k: [person(p, True) for p in prospects.get(k, [])] for k in ("forwards", "defensemen", "goalies")},
    }
    tmp = out_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    os.replace(tmp, out_path)
    print(f"Wrote {out_path}: {len(games)} games, {len(details)} box scores, "
          f"{len(skaters)} skaters, {len(goalies)} goalies, {os.path.getsize(out_path)//1024} KB", file=sys.stderr)


if __name__ == "__main__":
    main()
