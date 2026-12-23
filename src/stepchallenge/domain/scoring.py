"""Scoring — the spreadsheet's rules, done in exact arithmetic.

Each person has a daily step goal (the "divisor": Clayton 12,000, Ashley 10,500 in 2025–26).
  score  = weekly steps ÷ divisor        (so 7.0 = averaged their daily goal every day)
  winner = the higher score; equal scores → no winner (a tie, left blank)
  margin = (own score − best other score) × own divisor
           → steps above (won by) or below (needed to tie) the opponent, in the person's own steps.
The sheet's Clayton margin multiplied by 12,500 instead of 12,000 (a formula bug); this uses each person's own
divisor, which is what Ashley's column always did.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

GOAL_SCORE = 7     # a score of 7+ means the week averaged the daily goal


def score(steps: int, divisor: int) -> float:
    return steps / divisor


@dataclass(frozen=True)
class WeekResult:
    steps: dict[str, int]
    scores: dict[str, float]
    winner: str | None              # None = tie
    margins: dict[str, int]         # + won by, − needed to tie

    @property
    def tie(self) -> bool:
        return self.winner is None


def result(steps: dict[str, int], divisors: dict[str, int]) -> WeekResult:
    """Needs every participant's steps (≥ 2 people)."""
    if len(steps) < 2:
        raise ValueError("a result needs at least two people")
    exact = {k: Fraction(v, divisors[k]) for k, v in steps.items()}
    best = max(exact.values())
    leaders = [k for k, s in exact.items() if s == best]
    winner = leaders[0] if len(leaders) == 1 else None
    margins = {}
    for k, s in exact.items():
        other = max(v for j, v in exact.items() if j != k)
        margins[k] = round((s - other) * divisors[k])
    return WeekResult(steps=dict(steps), scores={k: float(v) for k, v in exact.items()}, winner=winner,
                      margins=margins)
