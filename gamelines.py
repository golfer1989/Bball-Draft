"""data/game_lines_<season>.json: one stat line per team per game.

The stats feed only gives each team's season-to-date totals. The build downloads it every morning,
so the change since the morning before is what the team did in the game it played in between:
field goals, threes, free throws, rebounds, turnovers and points, for the team and for its opponent.
Those per-game lines are what model.game_by_game() rates this season from.

Each team moves forward on its own. When the feed shows more games for a team than the file has
accounted for, the new games are looked up in the season's results (build.season_games keeps them)
and the points are checked: the totals must have grown by exactly the points scored and allowed in
those games. Only then is a line written. Anything that does not add up waits for the next build
(the feed and the results can be a few hours apart). A game that still does not add up STALE_DAYS
later is let go, so one bad number can never hold a team's later games back. Costs no data calls.

    python gamelines.py --from-history      rebuild the file from the stats files saved in the
                                            repository's history (needs the full git history)
"""
import itertools
import json
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
FORMAT = 1
STALE_DAYS = 4            # a game still unmatched this many days later is skipped for good
N = 9                     # numbers kept per side: FGM FGA 3PM FTM FTA ORB DRB TOV PTS (model.FGM ... model.PTS)


def path(season):
    return DATA / f"game_lines_{season}.json"


def empty(season):
    return {"format": FORMAT, "season": season, "teams": {}, "lines": []}


def load(season, p=None):
    """The saved state: {"teams": {id: [games accounted for, date of the last one, 9 totals done, 9 allowed]},
    "lines": [[team, first date, last date, games, [opponents], site, [9 done], [9 allowed]], ...]}."""
    p = p or path(season)
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty(season)
    if not isinstance(state, dict) or state.get("format") != FORMAT or state.get("season") != season:
        return empty(season)
    return state


def save(state, p=None):
    p = p or path(state["season"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")


def lines(state):
    """The lines as model.adjusted_factors() takes them."""
    return [{"team": ln[0], "first": ln[1], "last": ln[2], "n": ln[3], "opps": ln[4], "site": ln[5], "t": ln[6], "o": ln[7]}
            for ln in state["lines"]]


def _side(s):
    fg, ft, rb = s["fieldGoals"], s["freeThrows"], s["rebounds"]
    three = (s.get("threePointFieldGoals") or {}).get("made") or 0
    return [fg["made"], fg["attempted"], three, ft["made"], ft["attempted"],
            rb["offensive"], rb["defensive"], s["turnovers"]["total"], s["points"]["total"]]


def feed_totals(rows):
    """{team_id: (games, 9 totals done, 9 allowed)} for every team in the stats feed that has played.
    That includes the schools outside Division I the feed carries (they come back with no
    conference): they are never rated, but a line of their own makes them a known opponent, which
    is better than lumping them with every other outside school."""
    out = {}
    for r in rows or []:
        try:
            if not r.get("games"):
                continue
            out[int(r["teamId"])] = (int(r["games"]), _side(r["teamStats"]), _side(r["opponentStats"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def update(state, rows, games, today):
    """Move every team forward to what the stats feed shows now.
    rows = the feed (season-to-date), games = the season's results as build.season_games saves them
    ([date, away_id, home_id, away_pts, home_pts, neutral]), today = the build's day (ISO): only
    games before it count, the feed never holds more than that at the morning build.
    Returns {"new": lines written, "waiting": teams whose new games do not add up yet,
    "skipped": games given up on, "corrected": teams whose totals changed with no new game}."""
    sched = {}
    for g in games:
        d, a, h, ap, hp, neutral = g[0], g[1], g[2], g[3], g[4], g[5]
        if d >= today or ap == hp:
            continue
        sched.setdefault(a, []).append((d, h, ap, hp, 0 if neutral else -1))
        sched.setdefault(h, []).append((d, a, hp, ap, 0 if neutral else 1))
    for v in sched.values():
        v.sort()
    stale = (date.fromisoformat(today) - timedelta(days=STALE_DAYS)).isoformat()
    done = {"new": 0, "waiting": 0, "skipped": 0, "corrected": 0}
    teams = state["teams"]
    for tid, (gp, t, o) in feed_totals(rows).items():
        key = str(tid)
        old = teams.get(key) or [0, "", [0] * N, [0] * N]
        more = gp - old[0]
        if more <= 0:
            # no new game. A corrected box score changes the totals without adding one: take the
            # correction now, or it would be counted as part of the team's next game.
            if more < 0 or t != old[2] or o != old[3]:
                teams[key] = [gp, old[1], t, o]
                done["corrected"] += 1
            continue
        todo = [g for g in sched.get(tid, []) if g[0] > old[1]]          # its games not accounted for yet, oldest first
        dt = [a - b for a, b in zip(t, old[2])]
        do = [a - b for a, b in zip(o, old[3])]
        pick = _fit(todo, more, dt[8], do[8]) if dt[1] > 0 and do[1] > 0 and min(dt) >= 0 and min(do) >= 0 else None
        if pick:
            state["lines"].append([tid, pick[0][0], pick[-1][0], more, [g[1] for g in pick],
                                   round(sum(g[4] for g in pick) / more, 3), dt, do])
            # everything up to the newest game used is accounted for: an older game passed over here
            # never added up, and is let go with this
            teams[key] = [gp, pick[-1][0], t, o]
            done["new"] += 1
        elif todo and todo[0][0] < stale:
            # an old game still does not add up (it is missing a number that was corrected later, or
            # the feed counts a game the results do not have): let what is there go and start again
            # from the totals as they are now
            teams[key] = [gp, todo[-1][0], t, o]
            done["skipped"] += more
        else:
            done["waiting"] += 1
    return done


def _fit(todo, more, pts, allowed):
    """The `more` games among `todo` (oldest first) whose points scored and allowed add up to what
    the totals grew by, or None. Almost always these are simply the first `more`; the search over
    the others is what lets a team get past a game that never added up."""
    if more > len(todo):
        return None
    first = todo[:more]
    if sum(g[2] for g in first) == pts and sum(g[3] for g in first) == allowed:
        return first
    if len(todo) > 10:                                      # too many to search: wait, or let go when stale
        return None
    for combo in itertools.combinations(todo, more):
        if sum(g[2] for g in combo) == pts and sum(g[3] for g in combo) == allowed:
            return list(combo)
    return None


def coverage(state, rows):
    """Share of the games Division I teams have played (by the feed) that have a stat line."""
    feed = {int(r["teamId"]): v for r in rows or [] if r.get("games") and r.get("conference")
            for v in [feed_totals([r]).get(int(r["teamId"]))] if v}
    played = sum(v[0] for v in feed.values())
    have = sum(ln[3] for ln in state["lines"] if ln[0] in feed)
    return have / played if played else 0.0


# ---------------- one-time rebuild from the repository's history ----------------
def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True, cwd=DATA.parent).stdout


def from_history(season, upto=None):
    """Rebuild the file from every stats file an overnight build ever saved (the first build of each
    day), with the same update() the daily build uses. upto = stop before this day (ISO)."""
    et = timezone(timedelta(hours=-5))
    log = _git("log", "--reverse", "--format=%H %cI", "--", f"data/raw/stats_{season}.json").decode().split("\n")
    games = json.loads((DATA / "raw" / f"season_games_{season}.json").read_text(encoding="utf-8"))["games"]
    state, seen, totals = empty(season), set(), {"new": 0, "waiting": 0, "skipped": 0, "corrected": 0}
    for entry in log:
        if not entry.strip():
            continue
        commit, when = entry.split(" ", 1)
        # the site's day turns over at 3 AM Eastern (build.main)
        day = (datetime.fromisoformat(when).astimezone(et) - timedelta(hours=3)).date().isoformat()
        if day in seen or (upto and day >= upto):
            continue
        seen.add(day)
        try:
            rows = json.loads(_git("show", f"{commit}:data/raw/stats_{season}.json"))
        except (subprocess.CalledProcessError, ValueError):
            continue
        for k, v in update(state, rows, games, day).items():
            totals[k] = v if k == "waiting" else totals[k] + v
    return state, totals, len(seen)


if __name__ == "__main__":
    if "--from-history" in sys.argv:
        import config
        season = config.season_for(config.now_et().date())
        state, totals, days = from_history(season)
        save(state)
        print(f"{len(state['lines'])} stat lines from {days} mornings of season {season}: "
              f"{totals['skipped']} games skipped, {totals['waiting']} teams still waiting")
    else:
        print(__doc__)
