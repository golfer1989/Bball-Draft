"""Settings for the CBB model. Edit the numbers here; nothing else needs touching."""
from datetime import datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")   # the game day and the tip times in the ledger are Eastern
CT = ZoneInfo("America/Chicago")    # site timestamps

# --- model knobs ---
# Four-factor weights: shooting (effective field goal %), turnovers, offensive rebounding and
# free throws (made per shot attempt), the same on offense and defense. See model.py.
# Until Nov 22, 2026 these were the 40/25/20/15 rule of thumb on plain field goal % and free
# throw %. Fitted on the 5,752 games between Division I teams in 2025-26 they come out
# 42/37/14/7: turnovers count for more than the rule of thumb says, rebounding and free throws
# for less (five different slices of that season gave the same weights within 3 points).
# Replay of every game of Nov 2-22, 2026 from that morning's data: 728-202 (78.3%) and an average
# miss of 10.37 points on the margin, against 715-215 and 10.53 for the old inputs and weights.
W_SHOOT, W_TOV, W_REB, W_FT = 0.42, 0.37, 0.14, 0.07
# The ratings changed scale with the formula above. Anything saved from an older formula that
# compares ratings across days (the Rankings page's "moved up / down") starts over when this
# number changes. 3 = Dec 2026: this season rated game by game (GAME_BY_GAME below).
MODEL_VERSION = 3

# "Strong Pick" when the projected edge (rating gap incl. home court, in rating units) is
# bigger than this. 0.10 = a 17-point projected margin (17 / POINTS_PER_RATING).
# Replay of Nov 2-22, 2026 with the formula above: 303-7 (97.7%) on those picks, a third of all
# games. (The line was 15 points, 0.088, with the old formula: 336-8 in the same replay. At 15
# points the new formula goes 339-15, so the line moved to keep a Strong Pick as safe as it was.)
STRONG_PICK_GAP = 0.10

# Over/under play: flagged when the model's projected total is at least this many points
# above (Over) or below (Under) the betting line's over/under.
OU_EDGE_POINTS = 10

# Season record totals: the tiles at the top of the Results page, the record on the share image
# and the record table on the "How the model works" page. They were hidden for the first weeks of
# the season while the sample was small; back on from Nov 21, 2026 with 850+ graded games.
# Set to False to hide them again (the per-game results always show).
SHOW_RESULTS_STATS = True

# The Best Bets record on the Best Bets page: the win-loss tiles at the top (yesterday, the season,
# units), the running count of today's bets, yesterday's graded list and the note on reading the
# record. Hidden from Nov 28, 2026. Nothing is lost while it is off: the day's top bets are still
# locked every morning and graded in data/bets.csv exactly as before, and each of today's bets
# still shows its own W or L when its game ends. Set this to True and the whole record is back
# on the page, with every day it was hidden included.
SHOW_BETS_RECORD = False

# First-half pick = the full-game pick, and the projected halftime lead = this share of the
# projected final margin. (The old method, each team's first-half scoring over its last three
# games, went 316-177; replayed with today's settings, the full-game pick led at the half in
# 363 of those same 493 games, and gives a first-half pick for every game.)
FIRST_HALF_SHARE = 0.55

# Early season: last season's rating fades into this season's as each team plays games.
# A team's weight on this season = games played / BLEND_GAMES (100% from that game on), so
# rosters that changed over the summer take over gradually instead of a 3-game sample
# of mismatches replacing a full season at once.
BLEND_GAMES = 20
# The projected total leans on this season sooner than the rating does: how many points a team's
# games produce this season counts fully after this many games (the rating takes BLEND_GAMES).
# Until Nov 28, 2026 the total used BLEND_GAMES as well, and with seven games played it was still
# two thirds last season. Replayed on all 1,220 games of Nov 2-28, each from that morning's data,
# 8 games in place of 20 took the average miss on the total from 13.64 to 13.40 points for
# Nov 2-22 and from 14.96 to 14.59 for Nov 23-28 (the betting line: 13.13 and 13.66). Anything
# from 6 to 10 games did about as well; 15, 20 and 30 were worse in both stretches. The same test
# on the margin found nothing to gain: 20 games is at or near the best there, so the rating keeps it.
# What this does not do is beat the line: run through this code on the six mornings of Nov 23-28,
# the Best Bets would have gone 12-24 with either setting.
TOTAL_BLEND_GAMES = 8
# A team new to Division I has no last season to fade from. It starts from the numbers of the
# team at this percentile of last season's ratings (10 = near the bottom) and earns its way
# up over BLEND_GAMES like everyone else.
NEW_TEAM_PERCENTILE = 10


def season_for(d):
    """RealGM labels a season by the year it ends: Nov 2026 - Apr 2027 -> 2027."""
    return d.year + 1 if d.month >= 7 else d.year


# ---------------- This season only, from conference play on ----------------
# From this day of each season (month-day) last season's ratings are dropped: a team that has
# played THIS_SEASON_ONLY_GAMES games is rated on this season's games alone, instead of waiting
# for its BLEND_GAMES-th. Cory's call on Dec 27, 2026, with conference play about to start.
#
# What the replay of this season says (every game predicted from that morning's data, with and
# without last season in the ratings):
#                              with last season    this season only
#   week of Nov 23  (397)          9.61               10.40      last season still helps
#   week of Dec 2   (309)          9.08                9.93
#   week of Dec 9   (232)          9.26                9.82
#   Dec 13 to 23    (412)          9.94               10.00      level: 79.9% and 79.6% of winners
# So dropping last season cost about half a point a game through mid-December and nothing that
# can be measured by the last ten days of games before Christmas, when the typical team had 13
# games behind it. On this season alone the margins are also the right size: actual margins ran
# 1.02 x the model's in the last week (1.05 x with last season blended in, which pulls the
# ratings together a little). Dropping it earlier is worse at every setting tried (last season
# gone after 16, 14, 12, 10 or 8 games: December misses 9.57, 9.65, 9.75, 9.84 and 9.94 against
# 9.53), and so is keeping it longer (24, 28, 32 games: 9.56, 9.60, 9.63).
#
# Two things still come from last season after this date, and neither is a team's stats: the
# yardstick for how far apart a full season's ratings sit (model.game_by_game stretches this
# season's ratings to it), and the settings fitted on last season's games (the factor weights,
# POINTS_PER_RATING). A team with fewer than THIS_SEASON_ONLY_GAMES games on that day (none in
# 2026-27: the fewest was 11) keeps fading in over that many games.
# "" = never: last season fades by games alone, as it did until Dec 27, 2026.
THIS_SEASON_ONLY_FROM = "12-27"
THIS_SEASON_ONLY_GAMES = 8


def this_season_only(d):
    """Has conference play begun in the season the date d falls in (THIS_SEASON_ONLY_FROM)?"""
    if not THIS_SEASON_ONLY_FROM:
        return False
    month, day = (int(x) for x in THIS_SEASON_ONLY_FROM.split("-"))
    season = season_for(d)
    return (d.year, d.month, d.day) >= (season - 1 if month >= 7 else season, month, day)


def fade_games(d):
    """How many games a team must have played on the date d before last season is out of its
    rating altogether: BLEND_GAMES, or THIS_SEASON_ONLY_GAMES once conference play has begun."""
    return min(BLEND_GAMES, THIS_SEASON_ONLY_GAMES) if this_season_only(d) else BLEND_GAMES


def now_et():
    return datetime.now(ET)

# Predicted margin (points) = POINTS_PER_RATING x rating gap + HOME_COURT_POINTS for the
# home team (none at neutral sites). Each team's predicted score = total/2 +/- margin/2.
# POINTS_PER_RATING was fit on 2,415 games played after Jan 21, 2026.
# HOME_COURT_POINTS was 2.7 until Nov 17, 2026. Replaying every game of Nov 2-16, 2026 with
# only the data available each morning, home teams did about 4 points better than their
# ratings. Worth re-checking once conference play starts.
# Nov 22, 2026 audit (replay of 930 games with the four-factor formula above): the average miss
# is the same to a tenth of a point for any scale from 150 to 190, and home court fits 3.4 to 3.9,
# so both stay where they are.
POINTS_PER_RATING = 170
HOME_COURT_POINTS = 4.0

# Strength of schedule: rating += SOS_WEIGHT x (average results-based strength of the
# opponents played, in points / POINTS_PER_RATING). 1.0 = full adjustment, 0 = off.
SOS_WEIGHT = 1.0
# The same adjustment for LAST season's ratings, the ones that carry over into the early
# season (see BLEND_GAMES). The league a team plays in says more about next year's team than
# its own four-factor numbers do, so the carried-over rating leans on schedule twice as hard.
# In the Nov 2-16, 2026 replay this took the average miss on the margin from 11.9 points to
# 10.5 and stopped mismatches from being projected too close (a "12-point" pick was winning
# by 19). It fades out by itself as this season's games replace last season's.
# Nov 22, 2026 audit: 2.0 is still the best value (average miss 10.35 points, against 10.57 at
# 1.5 and 10.49 at 2.5). This season's own weight (SOS_WEIGHT) makes no measurable difference
# yet, with six games a team; test both again in January.
SOS_WEIGHT_PREV = 2.0

# ---------------- Dec 2026: this season rated game by game ----------------
# Until now this season's rating came from each team's season totals, with one correction for how
# strong its schedule was (SOS_WEIGHT). With this on, every game's four factors are credited
# against the opponent they were put up against and the floor they were put up on
# (model.game_by_game), from per-game stat lines the build keeps in data/game_lines_<season>.json
# (gamelines.py; no extra data calls). The result is stretched each morning to the spread last
# season's ratings had: in December this season's ratings spread 7 points across teams where last
# season's spread 10, and games the model had by 20 to 30 points (24 on average) ended 32 apart.
#
# Replay of all 2,212 graded games of Nov 1 - Dec 23, 2026, each from that morning's data:
#                          winners   average miss on the margin
#   season totals (before)  75.5%     10.13 points   (December: 75.4%, 10.02)
#   game by game            75.8%      9.92          (December: 76.7%,  9.53)
#   the betting line        75.7%      9.42          (December: 75.4%,  9.18; games with a spread)
# The gain is all from Nov 23 on (9.75 to 9.61, then 10.02 to 9.53); the first three weeks are level
# (10.39 and 10.41). Game for game the new version misses by 0.21 points less (95% range: 0.08 to
# 0.34, with whole days resampled), and by 0.48 less in December (0.18 to 0.78). About a third of
# that is the stretch (season totals stretched: 10.06, December 9.84) and two thirds the game-by-game
# crediting on top of it.
# It does not beat the spread. The model's side covers about half the time (1094-1083), and once
# the betting line is known the results give the model's own number no weight (-0.03, give or take
# 0.06; the old version: 0.00). The Best Bets rules replayed on December's real lines come out the
# same coin flip with either version: 62-59 as published, 53-52 with this one.
# Also tried on the same replay and left out: blending this season in faster (worse), a heavier
# schedule weight (worse), keeping a schedule term on top of the adjusted factors (worse), a
# results-only rating mixed in (no gain), rest days, three-point and free-throw luck (no signal),
# and counting recent games for more (a little worse at every half-life from 15 to 120 days).
# The four factor weights above were checked again and left alone: the textbook 40/25/20/15 is
# 0.05 points worse, and every nearby set replays within 0.03 of 42/37/14/7.
# False = this season from its season totals again (the formula above), nothing else changes.
GAME_BY_GAME = True
# Games at the average added to every team before its adjusted factors are worked out, so two or
# three games cannot make a team look extreme. Anything from 0.02 to 0.25 replays within 0.01 of
# the same miss; 0.5 is 0.03 worse and 1.0 is 0.11 worse.
GAME_LINES_PRIOR = 0.25
# A team's first games are phased in: until it has this many stat lines its rating is part season
# totals, part game by game. Only matters in November (10.45 without it, 10.41 with 4 to 10 games).
GAME_LINES_FULL = 8
# The safeguard for a lost or damaged stat-lines file. The build would start the file again from
# the season totals, which gives every team one line lumping all its games so far together, and
# rating from those is far worse than not using them: replayed with the file lost on Dec 19, the
# next 248 games missed by 13.7 points (9.9 as built, 10.5 from the season totals, stretched) and
# the winners fell from 78% to 69%. So a line of more than GAME_LINES_MAX_GAMES games is never
# used (two- and three-game lines are normal: a team that played twice before the feed caught up),
# and unless the usable lines cover GAME_LINES_COVER of the games the teams have played, this
# season is rated from its totals, stretched, and the build log says so with a "!". The file is
# rebuilt with `python gamelines.py --from-history`. Normal coverage was 99% or more on every
# morning from Nov 3 on. A week without overnight builds is no trouble either: replayed with none
# from Dec 5 to Dec 11, the lines that week's games arrived in still covered 98.9% and the week
# after came out the same (9.70 against 9.71).
GAME_LINES_MAX_GAMES = 3
GAME_LINES_COVER = 0.8

# ---------------- Dec 2026: the projected total is corrected every morning ----------------
# The projected total (the two teams' average game totals added) ran 2.3 points above the final
# score through December 2026, and it is squeezed toward the middle: where it said 130 the games
# averaged about 124. Each morning a straight line is fitted on the last TOTAL_FIX_DAYS days of
# final scores (what happened against what was projected, before any correction) and applied to
# the day's totals. No betting lines are used. Same replay: the average miss on the total goes
# from 13.95 to 13.75 points in December and from 13.83 to 13.78 for the season (the betting line:
# 13.22 and 13.28), and the model's total sits above the line in 53% of December games instead of 71%.
# 14, 21 and 28 days and 200 to 600 games all replay within 0.02 of each other. 0 days = off.
#
# Checked on a season it was not designed on: all of 2025-26 from its final scores (3,956 games
# from mid-December on, both teams with 8 games played, each projected from that morning's
# averages). The average miss went from 13.96 points to 13.74 and the projections stopped running
# 1.7 points high (+0.1 after). Game for game 0.23 points closer, give or take 0.04. A shift
# without the stretch gets half of that (13.85). 21 days was the best window there too (10 days
# 13.81, 14 days 13.78, 28 days 13.74).
TOTAL_FIX_DAYS = 21
TOTAL_FIX_MIN_GAMES = 400          # fewer finished games than this in the window: no correction (a season's first days)
# The fitted stretch is kept inside this range. It ran 1.05 to 1.24 through Dec 26, 2026. Last
# season, left free, it wandered between 1.10 and 1.47 and a limit of 1.4, 1.5 or none replayed
# the same as 1.25 (13.73 against 13.74), so the limit costs nothing and stops a freak fit.
TOTAL_FIX_STRETCH = (0.9, 1.25)

# ---------------- website ----------------
SITE_NAME = "Tipoff Edge"
SITE_URL = "https://tipoffedge.com"
# Google AdSense publisher id, e.g. "ca-pub-1234567890123456". Empty = no ad code on the pages.
# Fill it in after AdSense approves the site; the ad slots are already laid out.
ADSENSE_CLIENT = "ca-pub-3574726017237257"

# Visitor counts: Cloudflare Web Analytics (free, no cookies). Paste the token from the
# Cloudflare dashboard (Web Analytics > your site > Manage site) between the quotes.
# Empty = no tracking code on the pages.
CF_ANALYTICS_TOKEN = "4eb81b5e8fd14715934e936b8fccbc87"

# Your private posting page (download the daily clip, copy the caption). Not linked from the
# site, not in the sitemap, marked no-index. Change the name to anything you like.
STUDIO_PAGE = "studio-95ea9e.html"

# ---- About page: who runs the site and how to reach it ----
# Whatever is typed between these quotes is published on the site, so use a name and an address
# you are happy to make public. Left empty, nothing is shown.
OWNER_NAME = ""          # e.g. "Cory" or a full name: "built and run by ..."
CONTACT_EMAIL = "contact@tipoffedge.com"   # shown on the About and Privacy pages; forwards to your inbox (Cloudflare Email Routing)
# Accounts the About page links to. Remove a line to drop the link, add one in the same shape.
SOCIAL_LINKS = {
    "TikTok": "https://www.tiktok.com/@tipoffedge",
}

# A game's own page is listed for search engines for this many days after the game. Older game
# pages stay on the site (Results and the team pages link to them) but are marked "noindex":
# hundreds of one-game pages are not what the site should be judged by. The rankings, the team
# pages and the current games are.
GAME_PAGE_DAYS = 7
