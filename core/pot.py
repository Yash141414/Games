"""Pot, side pot and payout management."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from core.player import Player


@dataclass
class SidePot:
    amount: int
    eligible_players: list["Player"] = field(default_factory=list)


@dataclass
class Payout:
    pot_index: int
    pot_amount: int
    winners: list["Player"]
    amounts: dict  # Player -> chips won from this pot


class PotManager:
    """Tracks every player's total contribution for one hand."""

    def __init__(self) -> None:
        self.contributions: dict["Player", int] = {}

    def reset(self) -> None:
        self.contributions.clear()

    def add_bet(self, player: "Player", amount: int) -> None:
        if amount < 0:
            raise ValueError("Bet amount cannot be negative")
        self.contributions[player] = self.contributions.get(player, 0) + amount

    @property
    def total(self) -> int:
        return sum(self.contributions.values())

    def contribution(self, player: "Player") -> int:
        return self.contributions.get(player, 0)

    def return_uncalled(self) -> tuple["Player", int] | None:
        """Refund the part of the biggest bet that nobody matched.

        Returns ``(player, refund)`` or None. The caller is responsible for
        adding the refund back to the player's stack.
        """
        if not self.contributions:
            return None
        ordered = sorted(self.contributions.items(), key=lambda kv: kv[1], reverse=True)
        top_player, top = ordered[0]
        second = ordered[1][1] if len(ordered) > 1 else 0
        if top > second:
            refund = top - second
            self.contributions[top_player] = second
            return top_player, refund
        return None

    def calculate_side_pots(self) -> list[SidePot]:
        """Split contributions into the main pot followed by side pots.

        Each layer is capped at the smallest remaining contribution of a
        player who has not folded. Folded players' chips go into the pots
        but those players are never eligible to win.
        """
        remaining = {p: amt for p, amt in self.contributions.items() if amt > 0}
        pots: list[SidePot] = []
        while remaining:
            live = [p for p in remaining if not p.is_folded]
            if not live:
                # Only dead (folded) money left: it belongs to the last pot.
                leftover = sum(remaining.values())
                if pots:
                    pots[-1].amount += leftover
                else:
                    pots.append(SidePot(leftover, []))
                break
            level = min(remaining[p] for p in live)
            amount = 0
            for p in list(remaining):
                take = min(remaining[p], level)
                amount += take
                remaining[p] -= take
                if remaining[p] == 0:
                    del remaining[p]
            eligible = live
            if pots and set(pots[-1].eligible_players) == set(eligible):
                pots[-1].amount += amount
            else:
                pots.append(SidePot(amount, eligible))
        return pots

    def contested_pots(self) -> list[SidePot]:
        """Side pots as shown to the players.

        Same as ``calculate_side_pots`` but without the part of the biggest
        bet that nobody has matched: that money is refunded, not won.
        """
        pots = self.calculate_side_pots()
        amounts = sorted(self.contributions.values(), reverse=True)
        uncalled = amounts[0] - (amounts[1] if len(amounts) > 1 else 0) if amounts else 0
        if uncalled > 0 and pots:
            pots[-1].amount -= uncalled
            if pots[-1].amount <= 0:
                pots.pop()
        return pots

    def distribute_pot(
        self,
        hand_scores: dict,
        seat_order: Sequence["Player"] | None = None,
    ) -> list[Payout]:
        """Pay every pot to the best hand among its eligible players.

        ``hand_scores`` maps each player still in the hand to a comparable
        score (higher is better). ``seat_order`` lists players starting
        left of the button; odd chips from split pots go to the earliest
        winner in that order. Chips are added to the winners' stacks.
        """
        order = list(seat_order) if seat_order else list(hand_scores)
        position = {p: i for i, p in enumerate(order)}
        payouts: list[Payout] = []
        for index, pot in enumerate(self.calculate_side_pots()):
            contenders = [p for p in pot.eligible_players if p in hand_scores]
            if not contenders:
                continue
            best = max(hand_scores[p] for p in contenders)
            winners = sorted(
                (p for p in contenders if hand_scores[p] == best),
                key=lambda p: position.get(p, len(order)),
            )
            share, odd = divmod(pot.amount, len(winners))
            amounts = {}
            for i, w in enumerate(winners):
                won = share + (1 if i < odd else 0)
                w.chips += won
                amounts[w] = won
            payouts.append(Payout(index, pot.amount, winners, amounts))
        self.reset()
        return payouts

    def award_all(self, player: "Player") -> int:
        """Everyone else folded: the remaining player takes everything."""
        won = self.total
        player.chips += won
        self.reset()
        return won
