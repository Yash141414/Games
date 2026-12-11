import random

from ai.coach import advise
from ai.strategy import GameState
from core.card import cards
from core.player import Action


def state(**overrides):
    base = dict(
        hole_cards=cards("As Ah"), board=[], street="preflop", pot=15, to_call=5,
        current_bet=10, player_bet=5, stack=995, min_raise_to=20, max_raise_to=1000,
        can_raise=True, big_blind=10, num_opponents=1, position=1.0,
    )
    base.update(overrides)
    return GameState(**base)


def test_aces_have_high_equity_and_a_starting_hand_label():
    advice = advise(state(), random.Random(1))
    assert advice.equity > 0.75
    assert "premium" in advice.starting_hand
    assert "profitable" in advice.verdict


def test_verdict_says_fold_when_odds_are_bad():
    river = state(hole_cards=cards("4c 3d"), board=cards("Ah Kd 7s 2c 9h"), street="river",
                  pot=100, current_bet=300, player_bet=0, to_call=300, min_raise_to=600,
                  stack=1000, position=0.0)
    advice = advise(river, random.Random(2))
    assert advice.equity < advice.needed
    assert "Folding" in advice.verdict
    assert advice.starting_hand == ""


def test_free_check_verdict():
    advice = advise(state(hole_cards=cards("7c 2d"), board=cards("Ah Kd Qs"), street="flop",
                          to_call=0, current_bet=0, player_bet=0, pot=40), random.Random(3))
    assert "free" in advice.verdict or "fine" in advice.verdict


def test_hint_is_always_a_legal_action():
    rng = random.Random(4)
    for _ in range(25):
        s = state(hole_cards=cards(rng.choice(["As Kd", "7c 2d", "Qh Qd", "9s 8s"])),
                  to_call=rng.choice([0, 5, 50]), can_raise=rng.random() < 0.7)
        advice = advise(s, rng)
        assert advice.hint.startswith("The Shark would:")
        if advice.hint_action == Action.RAISE:
            assert s.can_raise
            assert s.min_raise_to <= advice.hint_amount <= s.max_raise_to
        if s.to_call == 0:
            assert advice.hint_action != Action.FOLD


def test_omaha_advice_runs():
    advice = advise(state(hole_cards=cards("As Ah Ks Kh"), is_omaha=True, num_opponents=3),
                    random.Random(5))
    assert 0.0 <= advice.equity <= 1.0
    assert "Starting hand" in advice.starting_hand


def test_verdict_is_break_even_when_odds_match_the_win_chance():
    hand = dict(hole_cards=cards("9s 8h"), num_opponents=3, current_bet=100, player_bet=0, to_call=100,
                min_raise_to=200)
    equity = advise(state(**hand), random.Random(5)).equity
    pot = round(100 * (1 - equity) / equity)  # makes the pot odds equal the win chance
    advice = advise(state(pot=pot, **hand), random.Random(5))
    assert abs(advice.equity - advice.needed) < 0.01
    assert "break-even" in advice.verdict
    assert "only" not in advice.verdict
