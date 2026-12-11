"""Player and bot models."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Any

from core.card import Card

if TYPE_CHECKING:
    from ai.strategy import GameState, Strategy


class Action(Enum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    RAISE = "raise"  # also used for an opening bet
    ALL_IN = "all-in"


class Player:
    """A seat at the table. Hashable by identity so it can key dicts."""

    def __init__(self, name: str, chips: int, is_human: bool = False):
        self.name = name
        self.chips = chips
        self.is_human = is_human
        self.hole_cards: list[Card] = []
        self.current_bet = 0  # chips put in during the current betting round
        self.is_folded = False
        self.is_all_in = False

    @property
    def is_active(self) -> bool:
        """Still able to act (not folded, not all-in)."""
        return not self.is_folded and not self.is_all_in

    @property
    def in_hand(self) -> bool:
        return not self.is_folded

    def bet(self, amount: int) -> int:
        """Move chips from the stack into the current bet.

        The amount is capped at the stack; going to zero marks the player
        all-in. Returns the chips actually put in.
        """
        if amount < 0:
            raise ValueError("Cannot bet a negative amount")
        amount = min(amount, self.chips)
        self.chips -= amount
        self.current_bet += amount
        if self.chips == 0:
            self.is_all_in = True
        return amount

    def fold(self) -> None:
        self.is_folded = True

    def reset_for_round(self) -> None:
        self.current_bet = 0

    def reset_for_hand(self) -> None:
        self.hole_cards = []
        self.current_bet = 0
        self.is_folded = False
        self.is_all_in = False

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r}, chips={self.chips})"


class BotPlayer(Player):
    """A computer opponent. Decisions are delegated to its strategy."""

    def __init__(self, name: str, chips: int, difficulty: Any, strategy: "Strategy"):
        super().__init__(name, chips, is_human=False)
        self.difficulty = difficulty
        self.strategy = strategy

    def make_decision(self, game_state: "GameState") -> tuple[Action, int]:
        """Return ``(action, amount)`` where amount is the total bet to raise to."""
        return self.strategy.decide(game_state)
