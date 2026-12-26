"""Stream GRID event files and extract ordered draft actions.

Reads only .jsonl.zst event files under STL_DATA_DIR (or a path argument).
Writes a local SQLite database; derived data must never be committed.
"""
from __future__ import annotations

import csv
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import orjson
import zstandard

DRAFT_TYPES = {"team-banned-character": "ban", "team-picked-character": "pick"}
# Standard LoL draft order: 6 bans, 6 picks, 4 bans, 4 picks.
EXPECTED_PATTERN = ["ban"] * 6 + ["pick"] * 6 + ["ban"] * 4 + ["pick"] * 4


def iter_draft_actions(path: Path):
    """Yield (sequence, occurred_at, action, team_id, side, champion) in file order."""
    decompressor = zstandard.ZstdDecompressor()
    with open(path, "rb") as fh:
        reader = decompressor.stream_reader(fh)
        buffer = b""
        while True:
            chunk = reader.read(1 << 20)
            if not chunk:
                break
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                if not line.strip():
                    continue
                # Cheap pre-filter before full JSON parse of huge state payloads.
                if b"team-banned-character" not in line and b"team-picked-character" not in line:
                    continue
                record = orjson.loads(line)
                for event in record.get("events", []):
                    action = DRAFT_TYPES.get(event.get("type"))
                    if not action:
                        continue
                    actor = event["actor"]
                    games = event.get("seriesState", {}).get("games", [{}])
                    yield (
                        record.get("sequenceNumber", 0),
                        record.get("occurredAt", ""),
                        action,
                        actor["id"],
                        actor.get("state", {}).get("side", ""),
                        event["target"]["state"]["name"],
                        games[-1].get("sequenceNumber", 1) if games else 1,
                    )


def segment_games(actions):
    """Split a series' ordered draft actions into games of 20.

    Returns (games, anomalies). A game whose action pattern deviates from the
    standard draft order is flagged, not silently dropped.
    """
    actions = sorted(actions, key=lambda a: a[0])
    by_game = {}
    for a in actions:
        by_game.setdefault(a[6], []).append(a)
    games, anomalies = [], []
    for game_number in sorted(by_game):
        chunk, seen = [], set()
        for a in by_game[game_number]:
            if a[5] in seen:
                # Duplicate session replaying the same draft: restart.
                chunk, seen = [], set()
            chunk.append(a)
            seen.add(a[5])
        pattern = [a[2] for a in chunk]
        if pattern != EXPECTED_PATTERN:
            anomalies.append((game_number, len(chunk), "".join(p[0] for p in pattern)))
        games.append(chunk)
    return games, anomalies


def load_games_meta(meta_dir: Path):
    rows = {}
    with open(meta_dir / "games.csv", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["title"] != "lol":
                continue
            rows.setdefault(row["series_id"], []).append(row)
    for series_rows in rows.values():
        series_rows.sort(key=lambda r: (r["started_at"], int(r["game_number"])))
    return rows


def build(data_dir: Path, out_db: Path) -> dict:
    meta = load_games_meta(data_dir / "meta")
    if out_db.exists():
        out_db.unlink()
    conn = sqlite3.connect(out_db)
    conn.executescript(
        """
        CREATE TABLE games (
            series_id TEXT, game_number INTEGER, game_id TEXT, patch TEXT,
            started_at TEXT, blue_team_id TEXT, red_team_id TEXT,
            winner_team_id TEXT, session_valid INTEGER,
            PRIMARY KEY (series_id, game_number)
        );
        CREATE TABLE rosters (
            series_id TEXT, game_number INTEGER, team_id TEXT, side TEXT,
            player_id TEXT, player_name TEXT, champion TEXT, role_slot INTEGER
        );
        CREATE TABLE draft_actions (
            series_id TEXT, game_number INTEGER, step INTEGER,
            action TEXT, team_id TEXT, side TEXT, champion TEXT,
            PRIMARY KEY (series_id, game_number, step)
        );
        """
    )
    stats = {"series": 0, "games": 0, "actions": 0, "anomalies": [], "meta_mismatch": 0}
    started = time.time()
    for path in sorted((data_dir / "lol").glob("events_*_grid.jsonl.zst")):
        series_id = path.name.split("_")[1]
        actions = list(iter_draft_actions(path))
        games, anomalies = segment_games(actions)
        stats["series"] += 1
        stats["anomalies"].extend((series_id, *a) for a in anomalies)
        meta_rows = meta.get(series_id, [])
        if len(meta_rows) != len(games):
            stats["meta_mismatch"] += 1
        for idx, game in enumerate(games):
            game_number = idx + 1
            row = meta_rows[idx] if idx < len(meta_rows) else {}
            blue = row["team1_id"] if row.get("team1_side") == "blue" else row.get("team2_id", "")
            red = row["team2_id"] if row.get("team1_side") == "blue" else row.get("team1_id", "")
            conn.execute(
                "INSERT OR REPLACE INTO games VALUES (?,?,?,?,?,?,?,?,?)",
                (series_id, game_number, row.get("game_id", ""), row.get("patch", ""),
                 row.get("started_at", ""), blue, red, row.get("winner_team_id", ""),
                 1 if row.get("session_valid") == "True" else 0),
            )
            conn.executemany(
                "INSERT OR REPLACE INTO draft_actions VALUES (?,?,?,?,?,?,?)",
                [(series_id, game_number, step + 1, a[2], a[3], a[4], a[5])
                 for step, a in enumerate(game)],
            )
            stats["games"] += 1
            stats["actions"] += len(game)
    with open(data_dir / "meta" / "rosters.csv", newline="", encoding="utf-8") as fh:
        slot = {}
        for row in csv.DictReader(fh):
            if row["title"] != "lol" or row["participation_status"] != "active":
                continue
            key = (row["series_id"], row["game_number"], row["team_id"])
            slot[key] = slot.get(key, 0) + 1
            conn.execute(
                "INSERT INTO rosters VALUES (?,?,?,?,?,?,?,?)",
                (row["series_id"], int(row["game_number"]), row["team_id"], row["side"],
                 row["player_id"], row["player_name"], row["character_name"], slot[key]),
            )
    conn.commit()
    conn.close()
    stats["seconds"] = round(time.time() - started, 1)
    return stats


if __name__ == "__main__":
    data_dir = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ["STL_DATA_DIR"])
    out_db = Path(sys.argv[2] if len(sys.argv) > 2 else "data/draftscout.db")
    out_db.parent.mkdir(parents=True, exist_ok=True)
    print(json.dumps(build(data_dir, out_db), indent=2, default=str))
