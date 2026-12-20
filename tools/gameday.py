"""Follow today's Devils game and save live.json to the data branch as it changes.

Run by the "Game day" workflow a few hours before typical puck drops. Exits at once when
no game is under way or due within 3 hours. When the game ends it also refreshes data.json.
"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import live      # noqa: E402  (snapshot, find_game, key, now, parse)
import ghdata    # noqa: E402

TEAM = "NJD"


def save(s):
    s["updatedAt"] = live.now().isoformat(timespec="seconds")
    ghdata.put("live.json", json.dumps(s, separators=(",", ":")).encode(), f"Live: {live.describe(s)}")
    print("saved", live.describe(s), flush=True)


def main():
    gid = live.find_game(TEAM)
    if not gid:
        print("No Devils game under way or due within 3 hours.")
        return
    prev, last_save = None, 0.0
    while True:
        try:
            s = live.snapshot(gid, TEAM)
        except Exception as e:
            print("feed error:", e, flush=True)
            time.sleep(30)
            continue
        on, done = s["state"] in ("LIVE", "CRIT"), s["state"] in ("OFF", "FINAL")
        changed = prev is None or live.key(s) != live.key(prev)
        if changed or (on and time.time() - last_save >= 60):
            save(s)
            last_save = time.time()
        prev = s
        if done:
            break
        if s["sched"] not in ("OK", None) and not on:
            print("Game", s["sched"].lower())
            return
        if live.now() > live.parse(s["start"]) + live.dt.timedelta(hours=7):
            print("Stopped: game ran past 7 hours")
            return
        time.sleep(20 if on else 60)
    # Final: refresh the season data so results, stats and standings update right away.
    time.sleep(90)
    subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "devils_fetch.py"), "data.json"], check=True)
    ghdata.put("data.json", open("data.json", "rb").read(), "Data after the game")
    print("data.json refreshed")


if __name__ == "__main__":
    main()
