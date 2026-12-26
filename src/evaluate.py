"""Formal evaluation checks beyond the headline backtest.

Everything here reuses the rolling-origin history from backtest.py, so no
prediction ever sees its own game. Checks:

- time folds (5 chronological quintiles) for model vs B3
- abstention subset (team_games < 5) with baselines recomputed on the
  same retained subset, not the full set
- pick prediction as a pre-registered negative control: the ban model
  applied to first picks should show no comparable edge
- OP-strip sensitivity: drop predictions whose actual ban is one of the
  current top-5 presence champions (the "obvious" bans)
- order invariance: rankings must not depend on champion iteration order
- power: minimum detectable Top-1 delta at n predictions (paired, approx)
"""
from __future__ import annotations

import json
import math
import random
import sqlite3
from collections import Counter, defaultdict

from backtest import DB, History, load_games, predict_all, rank


def collect(min_history=200):
    conn = sqlite3.connect(DB)
    games, actions = load_games(conn)
    hist = History()
    records = []
    for gi, (series_id, game_number, patch, started_at, blue, red) in enumerate(games):
        game_actions = actions.get((series_id, game_number), [])
        if hist.games_seen >= min_history and len(game_actions) >= 6:
            top_presence = {c for c, _ in hist.presence.most_common(5)}
            counts = Counter()
            excluded = set()
            for step, action, team_id, side, champion in game_actions:
                counts[(team_id, action)] += 1
                if counts[(team_id, action)] <= 2 and step < 12:
                    preds = predict_all(hist, patch, team_id, side, excluded)
                    records.append({
                        "series": series_id, "game_idx": gi, "action": action,
                        "team_games": hist.team_games[team_id],
                        "op_ban": champion in top_presence,
                        **{name: (r[0] == champion, champion in r[:3])
                           for name, r in preds.items()},
                    })
                excluded.add(champion)
        hist.add_game(patch, game_actions)
    return records


def rate(records, name, idx=0):
    if not records:
        return None
    return round(sum(r[name][idx] for r in records) / len(records), 4)


def main():
    records = collect()
    bans = [r for r in records if r["action"] == "ban"]
    picks = [r for r in records if r["action"] == "pick"]
    out = {"ban_n": len(bans), "pick_n": len(picks)}

    # Chronological quintile folds (ban Top-1, model vs B3)
    folds = []
    for i in range(5):
        part = bans[i * len(bans) // 5:(i + 1) * len(bans) // 5]
        folds.append({"fold": i + 1, "n": len(part),
                      "model_top1": rate(part, "model"),
                      "b3_top1": rate(part, "B3"),
                      "model_top3": rate(part, "model", 1),
                      "b3_top3": rate(part, "B3", 1)})
    out["folds"] = folds

    # Abstention: retained subset, every method recomputed on that subset
    kept = [r for r in bans if r["team_games"] >= 5]
    out["abstention"] = {
        "threshold_team_games": 5,
        "abstain_rate": round(1 - len(kept) / len(bans), 4),
        "kept_n": len(kept),
        **{f"{m}_top1_kept": rate(kept, m) for m in ["B0", "B1", "B3", "model"]},
        **{f"{m}_top1_all": rate(bans, m) for m in ["B3", "model"]},
    }

    # Negative control: same rankings scored against first picks
    out["pick_negative_control"] = {
        "n": len(picks),
        **{f"{m}_top1": rate(picks, m) for m in ["B3", "model"]},
        **{f"{m}_top3": rate(picks, m, 1) for m in ["B3", "model"]},
    }

    # OP-strip sensitivity
    stripped = [r for r in bans if not r["op_ban"]]
    out["op_strip"] = {
        "removed_share": round(1 - len(stripped) / len(bans), 4),
        "kept_n": len(stripped),
        **{f"{m}_top1": rate(stripped, m) for m in ["B3", "model"]},
        **{f"{m}_top3": rate(stripped, m, 1) for m in ["B3", "model"]},
    }

    # Order invariance of ranking under shuffled score insertion order
    rng = random.Random(0)
    scores = {f"champ{i}": rng.random() for i in range(50)}
    base = rank(scores, set())
    ok = all(rank(dict(rng.sample(list(scores.items()), len(scores))), set()) == base
             for _ in range(20))
    out["order_invariance"] = ok

    # Power: paired Top-1 delta, discordant-pair approximation.
    # Var(delta) ~= (p10 + p01) / n for paired binary outcomes.
    p10 = sum(r["model"][0] and not r["B3"][0] for r in bans) / len(bans)
    p01 = sum(r["B3"][0] and not r["model"][0] for r in bans) / len(bans)
    se = math.sqrt((p10 + p01) / len(bans))
    out["power"] = {
        "discordant_model_only": round(p10, 4),
        "discordant_b3_only": round(p01, 4),
        "delta_se_pp": round(100 * se, 3),
        "min_detectable_delta_pp_80pct_power": round(100 * 2.8 * se, 3),
        "observed_delta_pp": round(100 * (p10 - p01), 3),
    }
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    main()
