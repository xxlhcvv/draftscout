"""Rolling-origin backtest for first-two-ban prediction.

History expands game by game in chronological order; a game's own draft is
added to history only after all its predictions are made. Series are never
split across the history/test boundary within a game.
"""
from __future__ import annotations

import math
import sqlite3
from collections import Counter, defaultdict

DB = "data/draftscout.db"
HALF_LIFE_GAMES = 300  # decay applied via per-game multiplicative factor


def load_games(conn):
    games = conn.execute(
        "SELECT series_id, game_number, patch, started_at, blue_team_id, red_team_id "
        "FROM games WHERE session_valid=1 AND patch != '' ORDER BY started_at, series_id, game_number"
    ).fetchall()
    actions = defaultdict(list)
    for series_id, game_number, step, action, team_id, side, champion in conn.execute(
        "SELECT series_id, game_number, step, action, team_id, side, champion "
        "FROM draft_actions ORDER BY series_id, game_number, step"
    ):
        actions[(series_id, game_number)].append((step, action, team_id, side, champion))
    return games, actions


class History:
    def __init__(self):
        self.games_seen = 0
        self.presence = Counter()          # champion -> ban+pick count (decayed)
        self.patch_presence = defaultdict(Counter)
        self.patch_games = Counter()
        self.team_bans = defaultdict(Counter)
        self.team_games = Counter()
        self.side_bans = defaultdict(Counter)  # side -> champion ban count
        self.champions = set()
        self.decay = 0.5 ** (1.0 / HALF_LIFE_GAMES)

    def _decay_all(self):
        d = self.decay
        for counter in [self.presence, *self.patch_presence.values(),
                        *self.team_bans.values(), *self.side_bans.values()]:
            for key in list(counter):
                counter[key] *= d
                if counter[key] < 1e-6:
                    del counter[key]

    def add_game(self, patch, game_actions):
        self._decay_all()
        self.games_seen += 1
        self.patch_games[patch] += 1
        teams = set()
        for step, action, team_id, side, champion in game_actions:
            self.champions.add(champion)
            self.presence[champion] += 1
            self.patch_presence[patch][champion] += 1
            if action == "ban":
                self.team_bans[team_id][champion] += 1
                self.side_bans[side][champion] += 1
            teams.add(team_id)
        for team_id in teams:
            self.team_games[team_id] += 1


def rank(scores, excluded):
    return sorted((c for c in scores if c not in excluded),
                  key=lambda c: (-scores[c], c))


def predict_all(hist: History, patch, team_id, side, excluded):
    champs = hist.champions
    patch_counter = hist.patch_presence.get(patch, Counter())
    patch_n = max(hist.patch_games[patch], 1)
    team_counter = hist.team_bans.get(team_id, Counter())
    team_n = hist.team_games[team_id]
    side_counter = hist.side_bans.get(side, Counter())

    b0 = {c: hist.presence[c] for c in champs}
    b1 = {c: patch_counter[c] / patch_n for c in champs}
    # B3: patch presence rate + side interaction (decayed presence as prior)
    b3 = {c: (patch_counter[c] + 2.0 * hist.presence[c] / max(hist.games_seen, 1))
          / (patch_n + 2.0) + 0.3 * side_counter[c] / max(hist.games_seen, 1)
          for c in champs}
    # Model: B3 + shrunk team ban rate (empirical-Bayes style shrinkage, k=8)
    k = 8.0
    model = {}
    for c in champs:
        team_rate = (team_counter[c] + k * b3[c]) / (team_n + k) if team_n else b3[c]
        model[c] = 0.55 * b3[c] + 0.45 * team_rate
    return {name: rank(scores, excluded)
            for name, scores in [("B0", b0), ("B1", b1), ("B3", b3), ("model", model)]}


def run(min_history=200):
    conn = sqlite3.connect(DB)
    games, actions = load_games(conn)
    hist = History()
    results = defaultdict(lambda: {"n": 0, "top1": 0, "top3": 0})
    paired = []  # (series_id, model_top1, b3_top1) for bootstrap later
    for series_id, game_number, patch, started_at, blue, red in games:
        game_actions = actions.get((series_id, game_number), [])
        if hist.games_seen >= min_history and len(game_actions) >= 6:
            ban_count = Counter()
            excluded = set()
            for step, action, team_id, side, champion in game_actions[:6]:
                if action != "ban":
                    excluded.add(champion)
                    continue
                ban_count[team_id] += 1
                if ban_count[team_id] <= 2:
                    preds = predict_all(hist, patch, team_id, side, excluded)
                    for name, ranking in preds.items():
                        r = results[name]
                        r["n"] += 1
                        r["top1"] += ranking[0] == champion
                        r["top3"] += champion in ranking[:3]
                    paired.append((series_id,
                                   int(preds["model"][0] == champion),
                                   int(preds["B3"][0] == champion),
                                   game_number))
                excluded.add(champion)
        hist.add_game(patch, game_actions)
    for name, r in results.items():
        print(f"{name}: n={r['n']} top1={r['top1']/r['n']:.3f} top3={r['top3']/r['n']:.3f}")
    # G1 vs G2+ split for model vs B3
    for label, subset in [("G1", [p for p in paired if p[3] == 1]),
                          ("G2+", [p for p in paired if p[3] > 1])]:
        if subset:
            m = sum(p[1] for p in subset) / len(subset)
            b = sum(p[2] for p in subset) / len(subset)
            print(f"{label}: n={len(subset)} model={m:.3f} B3={b:.3f} delta={m-b:+.3f}")
    return results, paired


if __name__ == "__main__":
    run()
