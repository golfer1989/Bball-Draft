# Tipoff Edge

The code and the pages of [tipoffedge.com](https://tipoffedge.com): college basketball predictions from a four-factor
model, posted before tip-off, locked, and graded in public against the final score.

It began as a spreadsheet (`NEWBBALLMODEL2024-FUTURE.xlsm`). The same idea now runs by itself every day.

## How it runs

The site is this repository's top folder, served by GitHub Pages. One workflow, **Daily picks**
(`.github/workflows/daily.yml`), builds it. A Cloudflare Worker (`tipoffedge-timer`) starts that workflow on time;
GitHub's own schedule is the backup. Each run checks what is due and stops in seconds when nothing is.

| When (Central) | What the run does |
|---|---|
| About 3:23 AM | Overnight build: grades yesterday, downloads fresh team stats, locks the day's picks, rewrites every page |
| Before 9 AM, 11 AM, 2 PM, 5 PM and 8 PM | Refresh: current betting lines, picks for games added late, results of games that have ended |
| 8:30 PM to 12:30 AM, once an hour | Score update: grades the games that have gone final |

The data comes from the CollegeBasketballData API. Its key is the repository secret `CBBD_API_KEY` and appears nowhere
in the code.

## The files

| File | What it is |
|---|---|
| `build.py` | One run from start to finish: download, grade, rate, pick, write the pages |
| `fetch.py` | The data feed and the code that reads its answers |
| `model.py` | The ratings, the game-by-game opponent adjustment, the early-season blend and the prediction |
| `gamelines.py` | `data/game_lines_<season>.json`: one stat line per team per game, kept from the daily stats feed |
| `config.py` | Every setting, with the evidence behind each one |
| `ledger.py` | `data/ledger.csv`: every pick, written once and graded once |
| `bets.py` | Best Bets: the model's numbers against the betting lines |
| `writeup.py` | The plain-English reasons under each pick |
| `teamdata.py` | What the Rankings and the team pages show |
| `webpage.py` | Every page of the site |
| `share.py`, `video.py` | The share image and the daily clip |
| `tests.py` | The tests |

## The model in short

Every Division I team is rated on four things on offense and the same four on defense: shooting (effective field goal
%), turnovers, offensive rebounding and free throws made per shot attempt, weighted 42 / 37 / 14 / 7. Since December
2026 this season is rated game by game: each game's four factors are weighed against the opponent and the floor they
were put up on, and the result is stretched to the spread a full season shows. Last season's rating fades out over a
team's first 20 games, and from Dec 27 of each season, when conference play begins, it is dropped altogether: every team
with 8 games played is rated on this season's games alone (`THIS_SEASON_ONLY_FROM` in `config.py`; `""` switches that
off). The gap between two ratings plus home court becomes a projected margin and score. The full
account, written from the code, is the site's [How the model works](https://tipoffedge.com/model.html) page.

The projected total uses the same blend on a faster clock (after 8 games it goes by this season's scoring alone) and is
corrected each morning from the last 21 days of final scores.

Both changes were chosen on a replay of the season's first 2,212 games, each predicted from that morning's data. The
average miss on the margin went from 10.13 points to 9.92 (December: 10.02 to 9.53, with the betting line at 9.18). The
totals correction was also checked on all of last season: 13.96 points to 13.74 over 3,956 games. The evidence for
every setting is beside it in `config.py`; `GAME_BY_GAME = False` and `TOTAL_FIX_DAYS = 0` switch the two changes off.

The overnight build adds each day's stat lines to `data/game_lines_<season>.json` by itself, from the change in the
season totals the stats feed reports, so it costs no extra data calls. If that file is ever lost or damaged,
`python gamelines.py --from-history` rebuilds it from this repository's own history. Without it the build still runs:
it rates this season from its totals and says so in the log.

## What is switched off

The Best Bets page shows the day's top six single bets and one three-leg parlay. Its record (the win-loss tiles, the
units figure, the running count and yesterday's graded bets) has been off the page since Nov 28, 2026. Nothing was
dropped: every day's bets are still locked and graded in `data/bets.csv`. To show the record again, with the days it
was hidden included, change one line in `config.py` to `SHOW_BETS_RECORD = True`.

## Checking a change

```
pip install -r requirements.txt pytest
python -m pytest -q tests.py
```

`python build.py` runs a full build (it needs the data key in the `CBBD_API_KEY` environment variable);
`--refresh` and `--scores` run the two lighter kinds.
