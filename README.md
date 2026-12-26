# DraftScout

**We don't predict the game. We predict their next ban — and we show you who they turn to instead.**

DraftScout is a pre-match scouting tool for League of Legends coaches, built
for the Cloud9 x JetBrains hackathon (Track 2: Automated Scouting and Draft
Preparation). Enter one opponent; patch, side and format are inferred. You
get a 3-champion ban shortlist with evidence, an explicit abstention when the
sample is too thin, and a removal-effect panel showing how the opponent's
ban distribution shifts if you ban a champion first.

**Live synthetic demo:** https://xxlhcvv.github.io/draftscout/ (synthetic data;
real results are aggregate-only, see the backtest table below)

**Demo video (2:48):** https://youtu.be/DWVJMQj_R-4

**Devpost:** Cloud9 x JetBrains Hackathon, Category 2 (LoL)

## Evaluation (pre-registered)

Primary headline: 3-champion shortlist coverage + abstention rate.
Secondary: first-two-ban Top-1 vs strong baseline B3 (one-sided 95% CI),
rolling-origin evaluation, series-grouped paired bootstrap.
Pick prediction is a pre-registered negative control (expected not significant).

Sample construction: 1,736 raw games, 1,696 with a valid session and patch;
the first 200 games are warm-up history only, leaving 1,496 scored games x
4 predictions (each team's first two bans) = n=5,984. No fold overlap:
history expands game by game and a game is scored before it enters history.

| Method | n | Top-1 | Top-3 (shortlist coverage) |
|---|---|---|---|
| Random pick from ~156 champions | 5984 | ~0.007 | ~0.019 |
| B0 global frequency | 5984 | 0.103 | 0.268 |
| B1 patch presence | 5984 | 0.150 | 0.359 |
| B3 patch + decay + side | 5984 | 0.165 | 0.369 |
| DraftScout model | 5984 | 0.186 | 0.398 |

Model vs B3 delta: +2.1pp, 95% CI [+1.4pp, +2.9pp] (series-cluster bootstrap).

Robustness checks (`python3 src/evaluate.py`, same rolling-origin history):

- **Time folds**: model beats B3 on Top-1 in 4 of 5 chronological quintiles
  (4W/1L, the loss is fold 3 at -0.2pp (0.179 vs 0.181)) and on Top-3 in all 5.
- **Abstention**: teams with <5 games on record are 1.3% of predictions;
  on the retained subset every baseline is recomputed (model 0.186 vs
  B3 0.165 Top-1), so the gain is not an artifact of dropping hard cases.
- **Pick negative control**: the ban model scored against first picks
  shows no comparable edge (Top-1 0.088 vs B3 0.083, Top-3 0.216 vs
  0.217), as pre-registered.
- **OP-strip**: removing predictions whose actual ban was a current
  top-5 presence champion (35.9% of bans, the "obvious" ones) drops
  absolute accuracy for everyone, but the model still leads B3
  (Top-3 0.203 vs 0.181).
- **Power**: paired discordant-pair SE is 0.32pp; minimum detectable
  delta at 80% power is 0.88pp, well under the observed +2.12pp.
- Rankings are invariant to champion iteration order (tested).
- **Coverage curve**: Top-1 0.186 / Top-3 0.398 / Top-5 0.523 /
  Top-10 0.696. Three names cover 40% of first-two bans; ten cover 70%.
- **Shrinkage diagnostic**: at prediction time a team has 54 games on
  record on average, so the shrunk team rate carries mean posterior
  weight 0.82 on the team's own data (effective 0.37 in the final mix).
  The team layer is thin but real, not decoration.
- Region is deliberately not a feature: B1 is patch presence only, and
  no region term is claimed anywhere in the ladder.

**Finding**: across 5,984 ban decisions, predictability comes almost
entirely from patch-level meta plus a thin team-preference layer.
Series-internal reactions add nothing (negative ablation), player-pool
comfort adds little, and the same model has no edge on picks. We call
the approach **confidence-gated ban reduction**: shrink everything,
shortlist three, abstain when the sample cannot support a number.

Not affiliated with Riot Games. League of Legends is a trademark of
Riot Games, Inc.

## Run

Real data (hackathon participants): set `STL_DATA_DIR` to the GRID starter
dataset path, then `python3 src/pipeline.py && python3 src/backtest.py`.
Public demo on synthetic data: `make demo`, or serve `web/` with
`python3 -m http.server 8000 --bind 127.0.0.1` and open 127.0.0.1:8000.
Formal checks: `python3 src/evaluate.py`.

See DATA_PROVENANCE.md for how restricted data is handled.

## Model v2 notes

Adding opponent player-pool comfort improves shortlist coverage on the
weight-selection half (Top-3 42.6% -> 43.8%) with a smaller gain on the
held-out half; series-reaction features hurt and are kept only as a reported
negative ablation. Later patches are harder to predict than early ones
(Top-1 drops for every method), which is reported rather than hidden.
