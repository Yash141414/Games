import random

import pytest

from core.card import cards
from core.hand_eval import (
    HandCategory,
    best_omaha_five,
    evaluate_best_hand,
    evaluate_omaha_hand,
)
from core.player import Player
from variants import Omaha


def test_one_suited_hole_card_with_four_flush_board_is_not_a_flush():
    hole = cards("Ah Kc Qd 2s")
    board = cards("3h 7h 9h Jh 5c")
    assert evaluate_best_hand(hole + board)[0] == HandCategory.FLUSH  # Hold'em would allow it
    assert evaluate_omaha_hand(hole, board)[0] != HandCategory.FLUSH


def test_two_suited_hole_cards_make_flush():
    hole = cards("Ah 2h Kc Kd")
    board = cards("3h 7h 9h Jc 5c")
    assert evaluate_omaha_hand(hole, board) == (HandCategory.FLUSH, (14, 9, 7, 3, 2))


def test_board_straight_cannot_be_played_alone():
    hole = cards("As Ad Kc Kh")
    board = cards("5c 6d 7h 8s 9c")
    # Must use two hole cards: best is a pair of aces with 9-8-7 from the board
    assert evaluate_omaha_hand(hole, board) == (HandCategory.ONE_PAIR, (14, 9, 8, 7))


def test_cannot_use_three_hole_cards():
    hole = cards("Qs Qd Qh 2c")
    board = cards("Ac Kd 7s 4h 3c")
    # Trips would need three hole cards; only a pair of queens counts
    assert evaluate_omaha_hand(hole, board)[0] == HandCategory.ONE_PAIR


def test_board_full_house_needs_hole_cards():
    hole = cards("2c 3d 4h 5s")
    board = cards("Ks Kd Kh 9s 9c")
    # Hold'em would play the full house on the board. Omaha must take exactly
    # three board cards (K-K-K) plus two hole cards (5-4): only trips.
    assert evaluate_omaha_hand(hole, board) == (HandCategory.THREE_OF_A_KIND, (13, 5, 4))


def test_omaha_straight_with_two_hole_cards():
    hole = cards("Tc Jd 2h 2s")
    board = cards("Qs Kd Ah 3c 4c")
    assert evaluate_omaha_hand(hole, board) == (HandCategory.STRAIGHT, (14,))


def test_best_omaha_five_uses_two_hole_and_three_board():
    hole = cards("Ah 2h Kc Kd")
    board = cards("3h 7h 9h Jc 5c")
    five = best_omaha_five(hole, board)
    assert len([c for c in five if c in hole]) == 2
    assert len([c for c in five if c in board]) == 3


def test_omaha_requires_enough_cards():
    with pytest.raises(ValueError):
        evaluate_omaha_hand(cards("Ah"), cards("3h 7h 9h"))


def test_omaha_deals_four_hole_cards():
    players = [Player(f"P{i}", 500) for i in range(4)]
    game = Omaha(players, 5, 10, rng=random.Random(5))
    game.start_hand()
    game.deal_hole_cards()
    assert all(len(p.hole_cards) == 4 for p in players)
    dealt = [c for p in players for c in p.hole_cards]
    assert len(set(dealt)) == 16


def test_pot_limit_after_raise():
    a, b, c = Player("A", 1000), Player("B", 1000), Player("C", 1000)
    game = Omaha([a, b, c], 5, 10, rng=random.Random(0))
    game.start_hand()
    game.post_blinds()
    # Simulate A raising to 35 (pot)
    game._put_in(a, 35)
    game.current_bet = 35
    # B (SB, 5 in): to call 30, pot after call 50+30=80, max raise to 35+80=115
    assert game.max_raise_to(b) == 115


def test_pot_limit_capped_by_stack():
    a, b = Player("A", 1000), Player("B", 20)
    game = Omaha([a, b], 5, 10, rng=random.Random(0))
    game.start_hand()
    game.post_blinds()
    assert game.max_raise_to(b) == 20  # B's whole stack
