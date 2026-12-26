"""Model v2 features: player-pool comfort + series reaction, abstention.

Evaluated with the same rolling-origin protocol as backtest.py. Weight
selection uses the first half of test instances; reporting uses the second.
"""
from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict

from backtest import History, load_games, rank

DB = "../data/draftscout.db"


def load_rosters(conn):
    rosters = defaultdict(list)
    for series_id, game_number, team_id, player_id in conn.execute(
        "SELECT series_id, game_number, team_id, player_id FROM rosters"
    ):
        rosters[(series_id, game_number, team_id)].append(player_id)
    return rosters


class History2(History):
    def __init__(self):
        super().__init__()
        self.player_picks = defaultdict(Counter)
        self.player_games = Counter()
        self.team_roster = {}  # team_id -> latest known player ids

    def add_game2(self, patch, game_actions, rosters, series_id, game_number):
        self.add_game(patch, game_actions)
        for (sid, gn, team_id), players in rosters.items():
            if sid == series_id and gn == game_number:
                self.team_roster[team_id] = players
        # player picks from roster champion mapping is handled by caller


def collect_instances(min_history=200):
    conn = sqlite3.connect(DB)
    games, actions = load_games(conn)
    rosters = load_rosters(conn)
    roster_champ = {}
    for series_id, game_number, team_id, player_id, champion in conn.execute(
        "SELECT series_id, game_number, team_id, player_id, champion FROM rosters"
    ):
        roster_champ[(series_id, game_number, player_id)] = champion

    hist = History()
    player_picks = defaultdict(Counter)
    player_games = Counter()
    team_roster = {}
    prev_game_picks = {}  # (series_id, team_id) -> champions picked last game
    instances = []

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
                    opponent = red if team_id == blue else blue
                    instances.append({
                        "series_id": series_id, "game_number": game_number,
                        "patch": patch, "team_id": team_id, "side": side,
                        "opponent": opponent, "excluded": set(excluded),
                        "actual": champion,
                        "hist_snapshot": None,  # filled below via feature extraction
                        "features": extract_features(
                            hist, player_picks, player_games, team_roster,
                            prev_game_picks, series_id, patch, team_id, side, opponent),
                        "team_games": hist.team_games[team_id],
                    })
                excluded.add(champion)
        # update history after predictions
        hist.add_game(patch, game_actions)
        for team_id in (blue, red):
            players = rosters.get((series_id, game_number, team_id), [])
            if players:
                team_roster[team_id] = players
            for pid in players:
                champ = roster_champ.get((series_id, game_number, pid))
                if champ:
                    player_picks[pid][champ] += 1
                player_games[pid] += 1
            prev_game_picks[(series_id, team_id)] = [
                c for _, a, t, _, c in game_actions if a == "pick" and t == team_id
            ]
    return instances


def extract_features(hist, player_picks, player_games, team_roster,
                     prev_game_picks, series_id, patch, team_id, side, opponent):
    champs = hist.champions
    patch_counter = hist.patch_presence.get(patch, Counter())
    patch_n = max(hist.patch_games[patch], 1)
    team_counter = hist.team_bans.get(team_id, Counter())
    team_n = hist.team_games[team_id]
    side_counter = hist.side_bans.get(side, Counter())
    opp_players = team_roster.get(opponent, [])
    prev_picks = set(prev_game_picks.get((series_id, opponent), []))

    feats = {}
    for c in champs:
        b3 = (patch_counter[c] + 2.0 * hist.presence[c] / max(hist.games_seen, 1)) \
            / (patch_n + 2.0) + 0.3 * side_counter[c] / max(hist.games_seen, 1)
        k = 8.0
        team_rate = (team_counter[c] + k * b3) / (team_n + k) if team_n else b3
        # opponent player-pool comfort: max shrunk pick rate across roster
        pool = 0.0
        for pid in opp_players:
            n = player_games[pid]
            if n:
                pool = max(pool, (player_picks[pid][c] + 2.0 * b3) / (n + 2.0))
        reaction = 1.0 if c in prev_picks else 0.0
        feats[c] = (b3, team_rate, pool, reaction)
    return feats


def evaluate(instances, weights):
    w_b3, w_team, w_pool, w_react = weights
    n = top1 = top3 = 0
    paired = []
    for inst in instances:
        scores = {c: w_b3 * f[0] + w_team * f[1] + w_pool * f[2] + w_react * f[3] * 0.05
                  for c, f in inst["features"].items()}
        ranking = rank(scores, inst["excluded"])
        b3_ranking = rank({c: f[0] for c, f in inst["features"].items()}, inst["excluded"])
        n += 1
        top1 += ranking[0] == inst["actual"]
        top3 += inst["actual"] in ranking[:3]
        paired.append((inst["series_id"], int(ranking[0] == inst["actual"]),
                       int(b3_ranking[0] == inst["actual"]), inst["game_number"]))
    return {"n": n, "top1": top1 / n, "top3": top3 / n}, paired


if __name__ == "__main__":
    instances = collect_instances()
    half = len(instances) // 2
    train, test = instances[:half], instances[half:]
    best = None
    for w_team in (0.3, 0.45, 0.6):
        for w_pool in (0.0, 0.15, 0.3, 0.45):
            for w_react in (0.0, 0.5, 1.0):
                weights = (1 - w_team - w_pool, w_team, w_pool, w_react)
                res, _ = evaluate(train, weights)
                if best is None or res["top1"] > best[0]["top1"]:
                    best = (res, weights)
    print("train best", best)
    res, paired = evaluate(test, best[1])
    print("test", res)
    # abstention: team history < 5 games
    kept = [i for i in test if i["team_games"] >= 5]
    res_k, _ = evaluate(kept, best[1])
    print(f"abstain rate {1 - len(kept)/len(test):.3f} kept {res_k}")
    import json
    json.dump({"weights": best[1], "test": res}, open("../data/model_v2.json", "w"))
