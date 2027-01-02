"""Chronological backtest of predict_nhl_margin()'s assumed uncertainty.

First run against the OLD plain-GF/GA model (pre-2027-01-02): 145 real
settled puck-line recommendations had come in at a 35.2% win rate and a
net loss. The initial hypothesis was that margin_std (then the population
std of ACTUAL goal margins) understated the model's true uncertainty
versus its own residual std -- but this script's own numbers ruled that
out: 2.63 (population std) vs 2.65 (residual std) were nearly identical.
The real cause, found separately by comparing the settled sample's stated
probabilities against real outcomes: the model's own win-rate claims
(51.0%) were HIGHER than the market's devigged implied probability
(40.9%), while real results (34.8%) landed BELOW even the market's
number -- i.e. the market was the better predictor on exactly the games
picked, because the old model had no opponent-strength or recency
adjustment at all and mistook its own blind spots for edge whenever it
disagreed with the market most.

build_nhl_scoring_model()/predict_nhl_margin() were then rewritten onto
NBA's own proven SRS (strength-of-schedule) + capped recent-form
structure instead of plain season-to-date GF/GA averages. This script
validates that rewrite the same way backtest_margin_calibration.py does
for NBA: walk every completed NHL game of the season in chronological
order, build team ratings from only strictly earlier games (never the
game's own result), predict that game's margin, and compare it to the
actual final margin.

Run manually: `python scripts/backtest_nhl_margin_calibration.py`. No API
key needed -- NHL results come from ESPN's free scoreboard
(fetch_nhl_season_games()), the same source the daily run already uses.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nba_bot as nb

MIN_PRIOR_GAMES = 5  # per team, before trusting its rating enough to test on


def main(games=None):
    if games is None:
        games = nb.fetch_nhl_season_games()
    if not games:
        print("No NHL games returned -- aborting.")
        return 1

    final_games = [g for g in games if g["home"] in nb.NHL_TEAM_CN and g["away"] in nb.NHL_TEAM_CN]
    final_games.sort(key=lambda g: g["date"])
    print("Total completed NHL games this season: %d" % len(final_games))

    games_played = {}
    residuals = []
    skipped_cold_start = 0

    for i, g in enumerate(final_games):
        home, away = g["home"], g["away"]
        h_prior = games_played.get(home, 0)
        a_prior = games_played.get(away, 0)

        if h_prior >= MIN_PRIOR_GAMES and a_prior >= MIN_PRIOR_GAMES:
            scoring_model = nb.build_nhl_scoring_model(final_games[:i])  # strictly earlier games only
            if (scoring_model.get("league_avg") is not None
                    and home in scoring_model["ratings"] and away in scoring_model["ratings"]):
                pred_margin = nb.predict_nhl_margin(home, away, scoring_model)
                actual_margin = g["hs"] - g["vs"]
                residuals.append(pred_margin - actual_margin)
        else:
            skipped_cold_start += 1

        games_played[home] = h_prior + 1
        games_played[away] = a_prior + 1

    n = len(residuals)
    print("Skipped (cold start, <%d prior games for a team): %d" % (MIN_PRIOR_GAMES, skipped_cold_start))
    print("Evaluated games (out-of-sample, as-of-date ratings): %d" % n)
    if n < 20:
        print("Too few evaluated games for a meaningful read -- stopping here.")
        return 0

    mae = sum(abs(r) for r in residuals) / n
    bias = sum(residuals) / n
    variance = sum((r - bias) ** 2 for r in residuals) / n
    std = variance ** 0.5

    print("")
    print("MAE (mean absolute error of predicted margin): %.2f goals" % mae)
    print("Signed bias (mean of predicted-minus-actual):   %+.2f goals" % bias)
    print("Empirical std of model RESIDUALS (the number analyze_nhl() should actually use): %.2f goals" % std)
    return 0


if __name__ == "__main__":
    sys.exit(main())
