"""Opponent profile card data (local real data) and synthetic demo data.

Synthetic generator uses only coarse marginals: global champion frequency
buckets and team tiers. It encodes no team-level or player-level real
marginals, per DATA_PROVENANCE.md.
"""
from __future__ import annotations

import json
import random
import sqlite3
from collections import Counter, defaultdict

CHAMPION_BUCKETS = {  # coarse global frequency tiers, not real per-team data
    "S": ["Azir", "Varus", "Rumble", "Sejuani", "Orianna", "Kalista"],
    "A": ["Ashe", "Vi", "Renekton", "Yone", "Kai'Sa", "Nautilus", "Corki", "Ambessa"],
    "B": ["Ahri", "Jax", "Leona", "Rakan", "Skarner", "Viktor", "Ezreal", "Poppy"],
}


def synthetic_demo(seed: int = 7) -> dict:
    rng = random.Random(seed)
    teams = []
    for idx, tier in enumerate(["S", "A", "A", "B", "B", "C"]):
        pool = CHAMPION_BUCKETS["S"] + CHAMPION_BUCKETS["A"] + CHAMPION_BUCKETS["B"]
        bans = rng.sample(pool, 8)
        teams.append({
            "name": f"Synthetic Team {chr(65 + idx)}",
            "tier": tier,
            "games": rng.randint(18, 64),
            "top_bans": [{"champion": c, "count": rng.randint(2, 14)} for c in bans[:5]],
            "shortlist": [
                {"champion": c, "evidence_games": rng.randint(6, 30),
                 "note": "synthetic evidence"} for c in bans[:3]
            ],
            "abstain": False,
        })
    teams.append({"name": "Synthetic Team G", "tier": "C", "games": 3,
                  "top_bans": [], "shortlist": [], "abstain": True})
    return {"synthetic": True, "teams": teams}


def opponent_profile(db_path: str, team_id: str, limit: int = 10) -> dict:
    conn = sqlite3.connect(db_path)
    games = conn.execute(
        "SELECT COUNT(DISTINCT series_id || '-' || game_number) FROM draft_actions WHERE team_id=?",
        (team_id,),
    ).fetchone()[0]
    bans = conn.execute(
        "SELECT champion, COUNT(*) n FROM draft_actions WHERE team_id=? AND action='ban' "
        "GROUP BY champion ORDER BY n DESC LIMIT ?", (team_id, limit),
    ).fetchall()
    picks = conn.execute(
        "SELECT champion, COUNT(*) n FROM draft_actions WHERE team_id=? AND action='pick' "
        "GROUP BY champion ORDER BY n DESC LIMIT ?", (team_id, limit),
    ).fetchall()
    return {
        "team_id": team_id, "games": games, "abstain": games < 5,
        "top_bans": [{"champion": c, "count": n} for c, n in bans],
        "top_picks": [{"champion": c, "count": n} for c, n in picks],
    }


if __name__ == "__main__":
    print(json.dumps(synthetic_demo(), indent=2))
