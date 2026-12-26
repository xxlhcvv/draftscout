"""One-command scouting card, designed to run from a PyCharm run configuration.

    python src/scout.py --demo                 # synthetic demo card
    python src/scout.py --opponent <team_id>   # local GRID data (never published)

Prints the ban shortlist with evidence counts, or an explicit abstention
when the sample is too thin. Real-data output stays on the local machine.
"""
from __future__ import annotations

import argparse
import json
import os

from profile import opponent_profile, synthetic_demo


def demo_card() -> str:
    team = synthetic_demo()["teams"][0]
    lines = [f"Opponent: {team['name']} (SYNTHETIC DEMO DATA)",
             f"Tier {team['tier']} - {team['games']} games on record",
             "Ban shortlist - handle these 3 first:"]
    for s in team["shortlist"]:
        lines.append(f"  {s['champion']}: banned in {s['bans']} of "
                     f"{s['evidence_games']} games")
    return "\n".join(lines)


def real_card(team_id: str) -> str:
    db = os.environ.get("DRAFTSCOUT_DB", "data/draftscout.db")
    p = opponent_profile(db, team_id)
    if p["abstain"]:
        return (f"Insufficient evidence - {p['games']} games on record. "
                "No number given.")
    lines = [f"Team {team_id}: {p['games']} games on record",
             "Most-banned champions (local data, do not publish):"]
    for b in p["top_bans"][:5]:
        lines.append(f"  {b['champion']}: banned in {b['count']} of "
                     f"{p['games']} games")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--demo", action="store_true", help="synthetic demo card")
    ap.add_argument("--opponent", metavar="TEAM_ID",
                    help="team id in the local GRID database")
    args = ap.parse_args()
    print(demo_card() if args.demo or not args.opponent
          else real_card(args.opponent))
