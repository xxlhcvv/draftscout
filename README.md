# DraftScout

**We don't predict the game. We predict their next ban — and we show you what happens if you take it away.**

DraftScout is a pre-match scouting tool for League of Legends coaches, built
for the Cloud9 x JetBrains hackathon (Track 2: Automated Scouting and Draft
Preparation). Enter one opponent; patch, side and format are inferred. You
get a 3-champion ban shortlist with evidence, an explicit abstention when the
sample is too thin, and a removal-effect panel showing how the opponent's
ban distribution shifts if you ban a champion first.

## Evaluation (pre-registered)

Primary headline: 3-champion shortlist coverage + abstention rate.
Secondary: first-two-ban Top-1 vs strong baseline B3 (one-sided 95% CI),
rolling-origin evaluation, series-grouped paired bootstrap.
Pick prediction is a pre-registered negative control (expected not significant).

| Method | n | Top-1 | Top-3 (shortlist coverage) |
|---|---|---|---|
| B0 global frequency | 5984 | 0.103 | 0.268 |
| B1 patch presence | 5984 | 0.150 | 0.359 |
| B3 patch + decay + side | 5984 | 0.165 | 0.369 |
| DraftScout model | 5984 | 0.186 | 0.398 |

Model vs B3 delta: +2.1pp, 95% CI [+1.4pp, +2.9pp] (series-cluster bootstrap).

Robustness checks (`python3 src/evaluate.py`, same rolling-origin history):

- **Time folds**: model beats B3 on Top-1 in 4 of 5 chronological quintiles
  (fold 3 is a near tie, 0.179 vs 0.181) and on Top-3 in all 5.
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
