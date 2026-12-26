"""The rating model from the spreadsheet's Combined Stats / WINNERS sheets,
with the formula mistakes fixed:

  1. Turnover %  = TOV / (FGA + 0.44*FTA + TOV)
     (sheet computed TOV / (FGA + FTA + APG/100) because of a misplaced parenthesis)
  2. Offense rebounding weight 0.2 (sheet had 2, ten times defense's 0.2)
  3. Team ppg = (points scored + points allowed) / 2
     (sheet's average got folded into the VLOOKUP's match argument, so it used points scored only)
  4. Teams are matched exactly by RealGM team id
     (sheet's lookup ranges stopped at row 362 of 366)

Everything else is the spreadsheet's logic, a four-factor rating:
  Offense = shooting + ball security + offensive rebounding + free throws
  Defense = the same four things, as the opponents managed them against this team
  Rating  = Offense + Defense

Nov 2026 audit: the four factors are now measured the way they are defined, and weighted by a
fit to results instead of the 40/25/20/15 rule of thumb:
  Shooting    = effective field goal % (a made three counts as 1.5 makes); was plain FG%
  Free throws = free throws made per field goal attempt (how often a team gets to the line and
                converts, and how often a defense sends opponents there); was FT%, which on
                defense rewarded a team for its opponents missing free throws (luck, not skill)
  Weights     = 42 / 37 / 14 / 7 (config.W_SHOOT, W_TOV, W_REB, W_FT), fitted on the 5,752 games
                between Division I teams in 2025-26
  Offense = .42*eFG% + .37*(1-TOV%) + .14*ORB% + .07*FTR
  Defense = .42*(1-opp eFG%) + .37*opp TOV% + .14*(1-opp ORB%) + .07*(1-opp FTR)
Replayed on every game of Nov 2-22, 2026 with only that morning's data: 728-202 (78.3%) against
715-215 for the old inputs, and the average miss on the margin fell from 10.53 to 10.37 points.

Dec 2026: this season is rated game by game (game_by_game below). Each game's four factors are
credited against the opponent they were produced against and the floor they were produced on,
instead of one schedule correction on the season totals, and the result is stretched to the spread
last season's ratings had. Replayed on every game of Nov 1 - Dec 23, 2026 from each morning's data:
the average miss on the margin fell from 10.13 to 9.92 points (December: 10.02 to 9.53; the betting
line: 9.18), and December's winners rose from 75.4% to 76.7%. The projected total is corrected each
morning from the last three weeks of final scores (total_fix below): it had been running 2.3 points
high in December and was squeezed toward the middle.

Added on top of the spreadsheet (Oct 2026):
  Strength of schedule: the rating is credited (or docked) for how strong the opponents
    each team actually played were, measured from game results (schedule_adjust below).
    Last season's ratings, which carry over into the early season, lean on it twice as hard
    (config.SOS_WEIGHT_PREV).
  Home court: the home team gets HOME_COURT_POINTS (none at neutral sites).
  Pick = whoever the projected margin favors.
  Total = away ppg + home ppg
  1H pick = the full-game pick, projected halftime lead = FIRST_HALF_SHARE x the margin
    (Nov 2026: replaced "higher first-half scoring over the last 3 games", which was right
    64% of the time against 73% for the full-game pick on the same games)
"""
import numpy as np

import config


def tov_pct(s):
    return s["TOV"] / (s["FGA"] + 0.44 * s["FTA"] + s["TOV"])


def team_rating(team, opp):
    """team = the team's own per-game stats, opp = what its opponents averaged against it."""
    orb = team["ORB"] / (team["ORB"] + opp["DRB"])          # Rebound %
    opp_orb = opp["ORB"] / (opp["ORB"] + team["DRB"])       # Opp Rebound %
    tov, opp_tov = tov_pct(team), tov_pct(opp)
    offense = (config.W_SHOOT * team["eFG%"] + config.W_TOV * (1 - tov)
               + config.W_REB * orb + config.W_FT * team["FTR"])
    defense = (config.W_SHOOT * (1 - opp["eFG%"]) + config.W_TOV * opp_tov
               + config.W_REB * (1 - opp_orb) + config.W_FT * (1 - opp["FTR"]))
    return {
        "reb_pct": orb, "tov_pct": tov, "opp_reb_pct": opp_orb, "opp_tov_pct": opp_tov,
        "efg": team["eFG%"], "opp_efg": opp["eFG%"], "ftr": team["FTR"], "opp_ftr": opp["FTR"],
        "ppg": (team["PPG"] + opp["PPG"]) / 2,
        "offense": offense, "defense": defense, "rating": offense + defense,
    }


def ratings(team_stats, opp_stats):
    out = {}
    for tid, t in team_stats.items():
        o = opp_stats.get(tid)
        if not o:
            continue
        try:
            r = team_rating(t, o)
        except (TypeError, ZeroDivisionError):
            continue
        r["name"] = t["name"]
        out[tid] = r
    return out


def results_ratings(games, cap=25, ridge=1.0, iters=400):
    """Results-based team strength in points (Massey-style, like the ratings sites use):
    home margin = r_home - r_away + home court (none at neutral sites).
    games = [(away_id, home_id, away_pts, home_pts, neutral), ...]; blowouts capped at `cap`
    points so running up the score doesn't count; a small `ridge` keeps teams with few games
    near average. Returns {team_id: rating}, centered on 0.

    Each round re-estimates home court from the current ratings, then every team's rating from its
    games (its capped margins plus its opponents' ratings), then re-centers. The rounds run on
    arrays: the same arithmetic as the game-by-game loop this replaced, about 50 times faster
    (a season of 6,300 games took 2.3 seconds of every build; it now takes 0.04)."""
    index = {}
    for a, h, *_ in games:
        index.setdefault(a, len(index))
        index.setdefault(h, len(index))
    if not index:
        return {}
    n = len(index)
    away = np.fromiter((index[g[0]] for g in games), dtype=np.int64, count=len(games))
    home = np.fromiter((index[g[1]] for g in games), dtype=np.int64, count=len(games))
    margin = np.clip(np.fromiter((g[3] - g[2] for g in games), dtype=float, count=len(games)), -cap, cap)
    at_home = np.fromiter((not g[4] for g in games), dtype=bool, count=len(games))
    played = np.bincount(home, minlength=n) + np.bincount(away, minlength=n) + ridge
    n_home = int(at_home.sum())
    r = np.zeros(n)
    for _ in range(iters):
        hca = float((margin[at_home] - (r[home[at_home]] - r[away[at_home]])).sum() / n_home) if n_home else 0.0
        m = margin - hca * at_home
        total = (np.bincount(home, weights=m + r[away], minlength=n)
                 + np.bincount(away, weights=r[home] - m, minlength=n))
        r = total / played
        r = r - r.mean()
    return {t: float(r[i]) for t, i in index.items()}


def schedule_adjust(rat, games, weight=None):
    """Strength of schedule for your four-factor rating.
    A team's four-factor numbers are earned against its opponents, so a team that played
    strong opponents is better than its raw numbers say. Opponent strength comes from game
    results (results_ratings), which non-conference games tie together across leagues:
      SOS    = average results-rating of the D-I opponents played (points) / POINTS_PER_RATING
      Rating = Offense + Defense + weight x SOS
    games = [(away_id, home_id, away_pts, home_pts, neutral), ...] played this season."""
    w = config.SOS_WEIGHT if weight is None else weight
    for r in rat.values():
        r["raw_rating"] = r["rating"]
        r["sos"] = 0.0
    if not games or not w:
        return rat
    strength = results_ratings(games)
    d1 = [v for t, v in strength.items() if t in rat]
    center = sum(d1) / len(d1) if d1 else 0.0          # average D-I opponent = 0
    opps = {}
    for a, h, *_ in games:
        if a in rat and h in rat:
            opps.setdefault(a, []).append(strength[h] - center)
            opps.setdefault(h, []).append(strength[a] - center)
    for t, r in rat.items():
        if opps.get(t):
            r["sos"] = sum(opps[t]) / len(opps[t]) / config.POINTS_PER_RATING
            r["rating"] = r["raw_rating"] + w * r["sos"]
    return rat


def new_team_prior(prev, pct=None):
    """Stand-in "last season" for a team that has none because it is new to Division I: the
    numbers of the team sitting at the NEW_TEAM_PERCENTILE of last season's ratings (new programs
    start near the bottom), with a middle-of-the-pack scoring level. None if prev is empty."""
    pct = getattr(config, "NEW_TEAM_PERCENTILE", 10) if pct is None else pct
    rated = sorted((r for r in prev.values() if "rating" in r), key=lambda r: r["rating"])
    if not rated:
        return None
    base = rated[min(len(rated) - 1, int(pct / 100 * len(rated)))]
    prior = {k: base[k] for k in ("rating", "raw_rating", "sos", "offense", "defense") if k in base}
    ppg = sorted(r["ppg"] for r in prev.values() if "ppg" in r)
    if ppg:
        prior["ppg"] = ppg[len(ppg) // 2]
    return prior


def blend(prev, cur, games_played, n_full=None, n_total=None):
    """Early-season ratings: last season's rating (prev) fades into this season's (cur) as a
    team plays games. weight on this season = min(1, GP / BLEND_GAMES). A team that hasn't
    played yet keeps last season's numbers. A team with no last season (new to Division I)
    fades in from new_team_prior() instead, so a handful of games, some of them against
    non-Division I opponents, can't make it look like a top team (West Florida, Nov 2026: picked
    by 47, 23 and 22 points in its first three D-I games and lost all three).
    The scoring level behind the projected total ("ppg") fades in the same way on a faster clock
    of its own, min(1, GP / TOTAL_BLEND_GAMES) (n_total; see config.py for why). "blend" in the
    result is the rating's weight, the one the pages quote.
    Returns a new {team_id: rating dict}."""
    n_full = config.BLEND_GAMES if n_full is None else n_full
    n_total = getattr(config, "TOTAL_BLEND_GAMES", n_full) if n_total is None else n_total
    stand_in = new_team_prior(prev)
    out = {}
    for tid in set(prev) | set(cur):
        a, b = prev.get(tid), cur.get(tid)
        if not b:
            r = dict(a)
            r["blend"] = 0.0
            out[tid] = r
            continue
        new = not a
        if new and stand_in is None:
            r = dict(b)
            r["blend"] = 1.0
            out[tid] = r
            continue
        a = stand_in if new else a
        played = games_played.get(tid, 0)
        w = max(0.0, min(1.0, played / n_full)) if n_full else 1.0
        w_total = max(0.0, min(1.0, played / n_total)) if n_total else 1.0
        r = dict(b)
        for k in ("rating", "raw_rating", "sos", "offense", "defense", "ppg"):
            if k in a and k in b:
                wk = w_total if k == "ppg" else w
                r[k] = (1 - wk) * a[k] + wk * b[k]
        r["blend"] = w
        if new:
            r["new_team"] = True
        out[tid] = r
    return out


# ---------------- Dec 2026: this season rated game by game ----------------
FACTORS = ("efg", "tov", "orb", "ftr")
# the totals in a stat line (gamelines.py keeps them), in this order: what the team did, and what it allowed
FGM, FGA, TPM, FTM, FTA, ORB, DRB, TOV, PTS = range(9)


def _factor_obs(t, o):
    """Each factor's (value, weight) for an offense with totals `t` against a defense that allowed `o`:
    effective FG% per shot, turnovers per play, offensive rebounds per chance, free throws made per shot."""
    plays = t[FGA] + 0.44 * t[FTA] + t[TOV]
    chances = max(1.0, t[ORB] + o[DRB])
    return (((t[FGM] + 0.5 * t[TPM]) / t[FGA], t[FGA]), (t[TOV] / plays, plays),
            (t[ORB] / chances, chances), (t[FTM] / t[FGA], t[FGA]))


def adjusted_factors(lines, prior=None):
    """Opponent-adjusted four factors from per-game stat lines.
    lines = [{"team": id, "opps": [ids], "site": +1 home / -1 away / 0 neutral, "t": totals the team
    put up, "o": totals it allowed}, ...] (one per game; a line covering several games carries their
    opponents and the average site).

    For each factor every game says: value = average + this offense + that defense + home edge x site.
    Solving all games at once (least squares, weighted by shots, plays or rebound chances) gives each
    team an offense number and a defense number that no longer depend on who it happened to play.
    `prior` games at the average are added for every team, so two or three games cannot make a team
    look extreme. Opponents from outside Division I share one slot.

    Returns {team_id: {"efg": (on offense, allowed on defense), "tov": ..., "orb": ..., "ftr": ...}}:
    what the team would do against an average opponent on a neutral floor."""
    prior = getattr(config, "GAME_LINES_PRIOR", 0.25) if prior is None else prior
    lines = [ln for ln in lines if ln["t"][FGA] > 0 and ln["o"][FGA] > 0 and ln["opps"]]
    if not lines:
        return {}
    teams = sorted({ln["team"] for ln in lines})
    pos = {t: i for i, t in enumerate(teams)}
    nt = len(teams) + 1
    other = nt - 1                                        # every non-Division I opponent
    n = 2 * nt + 2                                        # offenses, defenses, the average, the home edge
    off_i, def_i, site, ys, ws = [], [], [], [[] for _ in FACTORS], [[] for _ in FACTORS]
    several = []                                          # the few lines that cover more than one game

    def add(o, d, s, obs):
        off_i.append(o)
        def_i.append(d)
        site.append(s)
        for k, (y, w) in enumerate(obs):
            ys[k].append(y)
            ws[k].append(w)

    for ln in lines:
        me = pos[ln["team"]]
        opps = [pos.get(x, other) for x in ln["opps"]]
        mine = _factor_obs(ln["t"], ln["o"])
        if len(opps) == 1:
            add(me, opps[0], ln["site"], mine)
        else:                                             # one number against the average of those defenses
            several.append(([me] + [nt + d for d in opps] + [2 * nt, 2 * nt + 1],
                            [1.0] + [1.0 / len(opps)] * len(opps) + [1.0, float(ln["site"])], mine))
        if all(x == other for x in opps):                 # that opponent has no line of its own: its offense is in this one
            add(other, me, -ln["site"], _factor_obs(ln["o"], ln["t"]))
    cols = np.stack([np.array(off_i), np.array(def_i) + nt, np.full(len(off_i), 2 * nt), np.full(len(off_i), 2 * nt + 1)])
    vals = np.stack([np.ones(len(off_i)), np.ones(len(off_i)), np.ones(len(off_i)), np.array(site, dtype=float)])
    sol = {}
    for k, f in enumerate(FACTORS):
        y, w = np.array(ys[k]), np.array(ws[k])
        a, b = np.zeros((n, n)), np.zeros(n)
        for i in range(4):
            np.add.at(b, cols[i], w * vals[i] * y)
            for j in range(4):
                np.add.at(a, (cols[i], cols[j]), w * vals[i] * vals[j])
        for idx, val, obs in several:
            yk, wk = obs[k]
            for i, vi in zip(idx, val):
                b[i] += wk * vi * yk
                for j, vj in zip(idx, val):
                    a[i, j] += wk * vi * vj
        pen = np.zeros(n)
        pen[:2 * nt] = prior * w.mean()                   # `prior` average games at the middle value
        s = np.linalg.solve(a + np.diag(pen) + 1e-9 * np.eye(n), b)
        # How much of a number is "the average" and how much is the team is arbitrary until the team
        # numbers are centered: then a team's offense reads as what it does against an average defense.
        mo, md = s[:nt - 1].mean(), s[nt:2 * nt - 1].mean()
        s[:nt] -= mo
        s[nt:2 * nt] -= md
        s[2 * nt] += mo + md
        sol[f] = s
    return {t: {f: (float(sol[f][2 * nt] + sol[f][i]), float(sol[f][2 * nt] + sol[f][nt + i])) for f in FACTORS}
            for t, i in pos.items()}


def _to_last_seasons_spread(rat, prev, games_played):
    """Stretch (or shrink) a set of this season's ratings around its average so that it is spread
    across teams the way last season's ratings were. How far apart Division I's teams are changes
    little from year to year; what a partial season measures does: in December 2026 this season's
    ratings spread 7 points where last season's spread 10, and games the model had by 24 ended 32
    apart. Offense and defense move with the rating. Returns (new ratings, the stretch); the
    ratings come back untouched with a stretch of 1.0 when there is too little to measure."""
    ids = [t for t in rat if t in prev and games_played.get(t, 0) >= 1 and "rating" in prev[t]]
    if len(ids) < 30:
        return rat, 1.0
    now = float(np.std([rat[t]["rating"] for t in ids]))
    then = float(np.std([prev[t]["rating"] for t in ids]))
    if not now or not then:
        return rat, 1.0
    k = then / now
    mid = {f: float(np.mean([rat[t][f] for t in ids])) for f in ("rating", "offense", "defense")}
    return {t: dict(r, **{f: mid[f] + k * (r[f] - mid[f]) for f in mid}) for t, r in rat.items()}, k


def game_by_game(cur, lines, prev, games_played):
    """This season's ratings, rated game by game.
    cur = this season's ratings from the season totals (ratings() + schedule_adjust()), prev = last
    season's, lines = the season's per-game stat lines (see adjusted_factors).

      1. adjusted_factors() credits every game against its opponent and floor;
      2. the same weights as team_rating() turn the adjusted factors into offense + defense;
      3. the result is stretched to the spread last season's ratings had;
      4. a team's first GAME_LINES_FULL games are phased in: until then its rating is part season
         totals (stretched the same way), part game by game. A team with no lines keeps the season
         totals.

    The schedule number ("sos") stays for the schedule ranks, but it is no longer added to the
    rating: the opponents are already in the factors, and adding it again made the replay worse.

    Only lines of one to GAME_LINES_MAX_GAMES games are used: a line that lumps many games together
    (a stat-lines file started again in mid-season begins with one such line per team) says almost
    nothing about any one opponent, and rating from those is far worse than the season totals. With
    fewer than 200 usable lines (a new season's first days), or usable lines for less than
    GAME_LINES_COVER of the games the teams have played (a lost file), the season totals are used,
    stretched. Returns (ratings, facts for the build log)."""
    full = getattr(config, "GAME_LINES_FULL", 8)
    most = getattr(config, "GAME_LINES_MAX_GAMES", 3)
    live, k_live = _to_last_seasons_spread(cur, prev, games_played)
    lines = [ln for ln in lines if 1 <= ln.get("n", 1) <= most]
    played = {}
    for ln in lines:
        played[ln["team"]] = played.get(ln["team"], 0) + ln.get("n", 1)
    season = sum(games_played.get(t, 0) for t in cur)
    covered = sum(min(played.get(t, 0), games_played.get(t, 0)) for t in cur) / season if season else 0.0
    info = {"lines": len(lines), "teams": 0, "stretch": k_live, "game_by_game": False, "covered": covered}
    enough = len(lines) >= 200 and covered >= getattr(config, "GAME_LINES_COVER", 0.8)
    adj = adjusted_factors(lines) if enough else {}
    if not adj:
        return live, info
    rated = {}
    for tid, r in cur.items():
        v = adj.get(tid)
        if not v:
            continue
        offense = (config.W_SHOOT * v["efg"][0] + config.W_TOV * (1 - v["tov"][0])
                   + config.W_REB * v["orb"][0] + config.W_FT * v["ftr"][0])
        defense = (config.W_SHOOT * (1 - v["efg"][1]) + config.W_TOV * v["tov"][1]
                   + config.W_REB * (1 - v["orb"][1]) + config.W_FT * (1 - v["ftr"][1]))
        rated[tid] = dict(r, offense=offense, defense=defense, rating=offense + defense)
    rated, k = _to_last_seasons_spread(rated, prev, games_played)
    out = {}
    for tid, r in live.items():
        g = rated.get(tid)
        if not g:
            out[tid] = r
            continue
        w = min(1.0, played.get(tid, 0) / full) if full else 1.0
        m = dict(g, **{f: (1 - w) * r[f] + w * g[f] for f in ("rating", "offense", "defense")})
        m["raw_rating"] = m["rating"]                      # no schedule term on top (see above)
        out[tid] = m
    info.update(teams=len(rated), stretch=k, game_by_game=True)
    return out, info


def total_fix(pairs, min_games=None, limits=None):
    """The correction for the projected total, fitted on recent games: (shift, stretch), applied as
    total = shift + stretch x total.
    pairs = [(the uncorrected projected total, the actual total), ...] for the last few weeks.
    The projected total is the two teams' average game totals added. That number drifts (it ran 2.3
    points high through December 2026) and it is squeezed toward the middle: two slow, low-scoring
    teams finish lower than their averages added up say. A straight-line fit of what happened on
    what was projected takes both out. The stretch is kept inside `limits`; with fewer than
    `min_games` games there is no correction: (0.0, 1.0)."""
    min_games = getattr(config, "TOTAL_FIX_MIN_GAMES", 400) if min_games is None else min_games
    lo, hi = getattr(config, "TOTAL_FIX_STRETCH", (0.9, 1.25)) if limits is None else limits
    if len(pairs) < max(2, min_games):
        return 0.0, 1.0
    x = np.array([p[0] for p in pairs], dtype=float)
    y = np.array([p[1] for p in pairs], dtype=float)
    if float(np.std(x)) < 1e-9:
        return 0.0, 1.0
    b = float(np.polyfit(x, y, 1)[0])
    b = min(max(b, lo), hi)
    return float(y.mean() - b * x.mean()), b


def apply_total_fix(rat, fix):
    """Put total_fix's correction into the ratings: each team's scoring level ("ppg") becomes
    shift / 2 + stretch x ppg, so the two teams' numbers still add up to the game's total and every
    page that adds them gets the corrected one. The uncorrected level stays in "ppg_raw"."""
    shift, k = fix
    for r in rat.values():
        if "ppg" in r:
            r["ppg_raw"] = r.get("ppg_raw", r["ppg"])
            r["ppg"] = shift / 2.0 + k * r["ppg_raw"]
    return rat


def predict(game, rat, first_half=None):
    """game has away_id/home_id/away/home. first_half is no longer used (the 1H pick now
    follows the full-game projection); the argument stays so older callers keep working."""
    a, h = rat.get(game["away_id"]), rat.get(game["home_id"])
    row = dict(game)
    if not a or not h:
        row.update(away_rating=None, home_rating=None, pick=None, differential=None,
                   strong_pick="", total=None, total_raw=None, fh_pick=None, fh_margin=None)
        return row
    home_edge = 0.0 if game.get("neutral") else config.HOME_COURT_POINTS
    margin = config.POINTS_PER_RATING * (h["rating"] - a["rating"]) + home_edge   # + = home wins
    pick = game["home"] if margin > 0 else game["away"]
    # differential stays in rating units (like the sheet) but now includes home court:
    # |margin| / points-per-rating
    diff = abs(margin) / config.POINTS_PER_RATING
    row.update(
        away_rating=a["rating"], home_rating=h["rating"], pick=pick,
        differential=diff, margin=margin,
        strong_pick=pick if diff > config.STRONG_PICK_GAP else "",
        total=a["ppg"] + h["ppg"],
        # the same total before total_fix's correction (the ledger keeps it: the next corrections are fitted on it)
        total_raw=a.get("ppg_raw", a["ppg"]) + h.get("ppg_raw", h["ppg"]),
        # first half: same side as the game pick, leading by its usual share of the final margin
        fh_pick=pick, fh_margin=max(getattr(config, "FIRST_HALF_SHARE", 0.55) * abs(margin), 0.5),
    )
    return row
