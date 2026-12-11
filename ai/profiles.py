"""Bot difficulty definitions and their tunable parameters."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Difficulty(Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


@dataclass(frozen=True)
class BotProfile:
    difficulty: Difficulty
    nickname: str
    description: str
    # Easy bot action weights (call/check, raise, fold)
    call_weight: float = 0.70
    raise_weight: float = 0.15
    fold_weight: float = 0.15
    # Monte Carlo rollouts per decision (Hard bot)
    simulations_holdem: int = 0
    simulations_omaha: int = 0
    # Chance to bluff when the spot allows it
    bluff_frequency: float = 0.0
    # How much late position lowers the equity needed to raise
    late_position_bonus: float = 0.0


PROFILES: dict[Difficulty, BotProfile] = {
    Difficulty.EASY: BotProfile(
        difficulty=Difficulty.EASY,
        nickname="The Fish",
        description="Calls almost everything, rarely raises, plays at random.",
    ),
    Difficulty.MEDIUM: BotProfile(
        difficulty=Difficulty.MEDIUM,
        nickname="The Regular",
        description="Solid basic poker: starting-hand strength and pot odds.",
        bluff_frequency=0.05,
    ),
    Difficulty.HARD: BotProfile(
        difficulty=Difficulty.HARD,
        nickname="The Shark",
        description="Aggressive, positional, uses Monte Carlo equity and EV.",
        simulations_holdem=300,
        simulations_omaha=150,
        bluff_frequency=0.18,
        late_position_bonus=0.08,
    ),
}


def get_profile(difficulty: Difficulty) -> BotProfile:
    return PROFILES[difficulty]
