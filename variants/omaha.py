"""Pot-Limit Omaha Hold'em."""

from __future__ import annotations

from core.card import Card
from core.hand_eval import HandScore, best_omaha_five, evaluate_omaha_hand
from core.player import Player
from variants.base_game import BaseGame


class Omaha(BaseGame):
    name = "Omaha Hold'em"
    betting_label = "Pot-Limit"
    hole_card_count = 4
    is_omaha = True

    def evaluate(self, player: Player) -> HandScore:
        # Exactly two hole cards plus exactly three board cards
        return evaluate_omaha_hand(player.hole_cards, self.board)

    def best_cards(self, player: Player) -> list[Card]:
        return best_omaha_five(player.hole_cards, self.board)

    def max_raise_to(self, player: Player) -> int:
        # Pot-Limit: the raise may be as large as the pot after calling.
        to_call = max(0, self.current_bet - player.current_bet)
        pot_after_call = self.pot.total + to_call
        limit = self.current_bet + pot_after_call
        return min(limit, player.current_bet + player.chips)
