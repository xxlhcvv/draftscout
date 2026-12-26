"""Parsing and demo-coherence tests (no GRID data needed)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from backtest import rank
from profile import synthetic_demo


def test_rank_excludes_and_orders():
    scores = {"A": 0.5, "B": 0.9, "C": 0.1}
    assert rank(scores, {"B"}) == ["A", "C"]


def test_rank_order_invariant():
    scores = {"A": 0.5, "B": 0.9, "C": 0.1, "D": 0.9}
    shuffled = dict(reversed(list(scores.items())))
    assert rank(scores, set()) == rank(shuffled, set())


def test_synthetic_demo_coherent():
    for team in synthetic_demo()["teams"]:
        if team["abstain"]:
            assert team["games"] < 5 and not team["shortlist"]
            continue
        hist = {b["champion"]: b["count"] for b in team["top_bans"]}
        assert [b["count"] for b in team["top_bans"]] == sorted(
            hist.values(), reverse=True)
        for s in team["shortlist"]:
            assert hist[s["champion"]] == s["bans"]
            assert s["evidence_games"] == team["games"]


def test_synthetic_shortlist_is_top3():
    for team in synthetic_demo()["teams"]:
        if team["abstain"]:
            continue
        assert [s["champion"] for s in team["shortlist"]] == [
            b["champion"] for b in team["top_bans"][:3]]
