"""Session statistics built from finished hands."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from variants.base_game import HandResult

VOLUNTARY = ("call", "bet", "raise")
AGGRESSIVE = ("bet", "raise")


@dataclass
class PlayerStats:
    name: str
    hands: int = 0
    hands_won: int = 0
    net: int = 0
    biggest_pot: int = 0
    vpip_hands: int = 0  # voluntarily put chips in before the flop
    pfr_hands: int = 0  # raised before the flop
    bets_raises: int = 0
    calls: int = 0
    showdowns: int = 0
    showdowns_won: int = 0

    @staticmethod
    def _pct(part: int, whole: int) -> float:
        return 100.0 * part / whole if whole else 0.0

    @property
    def win_rate(self) -> float:
        return self._pct(self.hands_won, self.hands)

    @property
    def vpip(self) -> float:
        return self._pct(self.vpip_hands, self.hands)

    @property
    def pfr(self) -> float:
        return self._pct(self.pfr_hands, self.hands)

    @property
    def aggression(self) -> float:
        """(bets + raises) / calls. Infinite when the player never called."""
        if self.calls == 0:
            return float("inf") if self.bets_raises else 0.0
        return self.bets_raises / self.calls

    @property
    def style(self) -> str:
        """A one-word read on how the player has been playing."""
        if self.hands < 10:
            return "—"  # too few hands for a read
        loose = self.vpip >= 35
        aggressive = self.aggression >= 1.5
        return {
            (True, True): "Loose-aggressive",
            (True, False): "Calling station",
            (False, True): "Tight-aggressive",
            (False, False): "Tight-passive",
        }[(loose, aggressive)]


class SessionStats:
    def __init__(self) -> None:
        self.players: dict[str, PlayerStats] = {}
        self.hands_played = 0
        self.biggest_pot = 0

    def get(self, name: str) -> PlayerStats:
        if name not in self.players:
            self.players[name] = PlayerStats(name)
        return self.players[name]

    def record_hand(self, result: "HandResult") -> None:
        self.hands_played += 1
        self.biggest_pot = max(self.biggest_pot, result.pot_total)
        winnings = result.winnings_by_name
        showdown_names = {entry.player.name for entry in result.showdown}

        for name in result.players:
            stats = self.get(name)
            mine = [a for a in result.actions if a.player == name]
            put_in = sum(a.amount for a in mine if a.kind != "refund")
            returned = sum(a.amount for a in mine if a.kind == "refund")
            won = winnings.get(name, 0)

            stats.hands += 1
            stats.net += won - (put_in - returned)
            if won > 0:
                stats.hands_won += 1
                stats.biggest_pot = max(stats.biggest_pot, won)
            preflop = [a.kind for a in mine if a.street == "preflop"]
            if any(k in VOLUNTARY for k in preflop):
                stats.vpip_hands += 1
            if any(k in AGGRESSIVE for k in preflop):
                stats.pfr_hands += 1
            stats.bets_raises += sum(1 for a in mine if a.kind in AGGRESSIVE)
            stats.calls += sum(1 for a in mine if a.kind == "call")
            if name in showdown_names:
                stats.showdowns += 1
                if won > 0:
                    stats.showdowns_won += 1

    def ranked(self) -> list[PlayerStats]:
        """Players sorted by net winnings, best first."""
        return sorted(self.players.values(), key=lambda s: s.net, reverse=True)
