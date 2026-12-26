"""data/ledger.csv: every pick is written once (locked) in the morning and graded
the next day from RealGM final scores. Re-running a day never changes a locked pick."""
import csv
from pathlib import Path

LEDGER = Path(__file__).resolve().parent / "data" / "ledger.csv"
FIELDS = ["game_key", "date", "when", "away_id", "away", "home_id", "home",
          "away_rating", "home_rating", "pick", "differential", "strong_pick", "total",
          "fh_pick", "fh_margin", "stats_season", "locked_at",
          "away_pts", "home_pts", "pick_correct", "strong_correct", "total_error", "fh_correct", "neutral",
          "line_fav", "line_spread", "line_total", "line_book",
          # the last line seen before tip-off (the first one, at pick time, stays in the columns above)
          "close_fav", "close_spread", "close_total",
          # the projected total before the daily correction (model.total_fix). "total" is the published,
          # corrected one. Empty on picks from before Dec 2026: their total was never corrected.
          "total_raw"]


def key(date, away_id, home_id):
    return f"{date}|{away_id}|{home_id}"


def load(path=LEDGER):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:                                  # a ledger written before a column existed: the column is empty
        for k in FIELDS:
            if r.get(k) is None:
                r[k] = ""
    return rows


def save(rows, path=LEDGER):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["date"], r["game_key"]))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _fmt(v, nd=4):
    if v is None or v == "":
        return ""
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def lock(rows, date, preds, season, stamp):
    """Add today's predictions that are not already in the ledger. Returns number added."""
    have = {r["game_key"] for r in rows}
    added = 0
    for p in preds:
        if p.get("pick") is None:
            continue
        k = key(date, p["away_id"], p["home_id"])
        if k in have:
            continue
        rows.append({
            "game_key": k, "date": date, "when": p["when"],
            "away_id": p["away_id"], "away": p["away"], "home_id": p["home_id"], "home": p["home"],
            "away_rating": _fmt(p["away_rating"]), "home_rating": _fmt(p["home_rating"]),
            "pick": p["pick"], "differential": _fmt(p["differential"]),
            "strong_pick": p["strong_pick"], "total": _fmt(p["total"], 1),
            "fh_pick": p.get("fh_pick") or "", "fh_margin": _fmt(p.get("fh_margin"), 1),
            "stats_season": season, "locked_at": stamp,
            "away_pts": "", "home_pts": "", "pick_correct": "", "strong_correct": "", "total_error": "",
            "fh_correct": "", "neutral": "1" if p.get("neutral") else "",
            "line_fav": "", "line_spread": "", "line_total": "", "line_book": "",
            "close_fav": "", "close_spread": "", "close_total": "",
            "total_raw": _fmt(p.get("total_raw"), 1),
        })
        have.add(k)
        added += 1
    return added


def attach_lines(rows, date, line_map):
    """Fill in the betting line for that day's games that don't have one yet (keeps the first
    line seen, i.e. the line at pick time). Returns how many games got a line."""
    n = 0
    for r in rows:
        if r["date"] != date or r.get("line_spread") or r.get("line_total"):
            continue
        ln = line_map.get((int(r["away_id"]), int(r["home_id"])))
        if not ln:
            continue
        r["line_fav"] = ln["fav"]
        r["line_spread"] = "" if ln["spread"] is None else f"{ln['spread']:g}"
        r["line_total"] = "" if ln["total"] is None else f"{ln['total']:g}"
        r["line_book"] = ln["book"]
        n += 1
    return n


def track_close(rows, date, line_map):
    """Keep the latest line seen for each of that day's games beside the first one. line_map holds
    only games that have not tipped off, so what is left when a game starts is the last line seen
    before it: the closing line, as near as the build times get (the last refresh runs 5 to 20
    minutes before each tip-off block). A value the feed stops sending is kept, never blanked.
    Whether lines move toward the model's side after a pick is posted is the quickest honest test
    of a betting edge, long before a win-loss record means anything. Returns how many games changed."""
    n = 0
    for r in rows:
        if r["date"] != date:
            continue
        ln = line_map.get((int(r["away_id"]), int(r["home_id"])))
        if not ln:
            continue
        new = {"close_fav": ln.get("fav") or "",
               "close_spread": "" if ln.get("spread") is None else f"{ln['spread']:g}",
               "close_total": "" if ln.get("total") is None else f"{ln['total']:g}"}
        if new["close_spread"] == "":
            new.pop("close_spread")
            new.pop("close_fav")                    # a favorite means nothing without its spread
        if new["close_total"] == "":
            new.pop("close_total")
        if any(r.get(k, "") != v for k, v in new.items()):
            r.update(new)
            n += 1
    return n


def ungraded_dates(rows, before):
    """Dates before `before` with a game still to grade, or a graded game still missing its 1H result."""
    return sorted({r["date"] for r in rows if r["date"] < before and
                   (r["away_pts"] == "" or (r["fh_pick"] and r["fh_correct"] == ""))})


def grade(rows, date, results):
    """results = parsed games for that date. Returns number graded."""
    by = {key(date, g["away_id"], g["home_id"]): g for g in results if g["away_pts"] is not None}
    n = 0
    for r in rows:
        if r["date"] != date:
            continue
        g = by.get(r["game_key"])
        if not g:
            continue
        if r["away_pts"] != "":                 # already graded: only fill in a late halftime score
            ah, hh = g.get("away_h1"), g.get("home_h1")
            if r["fh_pick"] and r["fh_correct"] == "" and ah is not None and hh is not None and ah != hh:
                r["fh_correct"] = "1" if r["fh_pick"] == (r["home"] if hh > ah else r["away"]) else "0"
            continue
        ap, hp = g["away_pts"], g["home_pts"]
        winner = r["home"] if hp > ap else r["away"]
        r["away_pts"], r["home_pts"] = str(ap), str(hp)
        r["pick_correct"] = "1" if r["pick"] == winner else "0"
        r["strong_correct"] = ("1" if r["strong_pick"] == winner else "0") if r["strong_pick"] else ""
        r["total_error"] = f"{ap + hp - float(r['total']):.1f}" if r["total"] else ""
        ah, hh = g.get("away_h1"), g.get("home_h1")
        if r["fh_pick"] and ah is not None and hh is not None and ah != hh:   # halftime tie = no result
            r["fh_correct"] = "1" if r["fh_pick"] == (r["home"] if hh > ah else r["away"]) else "0"
        n += 1
    return n
