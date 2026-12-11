"""No-Limit Texas Hold'em."""

from __future__ import annotations

from core.card import Card
from core.hand_eval import HandScore, best_five_cards, evaluate_best_hand
from core.player import Player
from variants.base_game import BaseGame


class TexasHoldem(BaseGame):
    name = "Texas Hold'em"
    betting_label = "No-Limit"
    hole_card_count = 2
    is_omaha = False

    def evaluate(self, player: Player) -> HandScore:
        # Best five of the seven available cards
        return evaluate_best_hand(player.hole_cards + self.board)

    def best_cards(self, player: Player) -> list[Card]:
        return best_five_cards(player.hole_cards + self.board)

    def max_raise_to(self, player: Player) -> int:
        # No-Limit: a player may bet everything they have
        return player.current_bet + player.chips
