import pytest

from core.card import Card, Deck, Rank, Suit, cards
from core.hand_eval import (
    HandCategory,
    best_five_cards,
    evaluate_5card_hand,
    evaluate_best_hand,
    hand_name,
    short_hand_name,
)


def score(text):
    return evaluate_5card_hand(cards(text))


@pytest.mark.parametrize(
    "text, category",
    [
        ("As Ks Qs Js Ts", HandCategory.ROYAL_FLUSH),
        ("9h 8h 7h 6h 5h", HandCategory.STRAIGHT_FLUSH),
        ("7c 7d 7h 7s 2c", HandCategory.FOUR_OF_A_KIND),
        ("Kc Kd Kh 9s 9c", HandCategory.FULL_HOUSE),
        ("Ad 9d 7d 4d 2d", HandCategory.FLUSH),
        ("Tc 9d 8h 7s 6c", HandCategory.STRAIGHT),
        ("Qc Qd Qh 7s 2c", HandCategory.THREE_OF_A_KIND),
        ("Jc Jd 4h 4s Ac", HandCategory.TWO_PAIR),
        ("8c 8d Ah Ks 2c", HandCategory.ONE_PAIR),
        ("Ac Jd 8h 5s 3c", HandCategory.HIGH_CARD),
    ],
)
def test_categories(text, category):
    assert score(text)[0] == category


def test_category_order():
    ordered = [
        "Ac Jd 8h 5s 3c", "8c 8d Ah Ks 2c", "Jc Jd 4h 4s Ac", "Qc Qd Qh 7s 2c",
        "Tc 9d 8h 7s 6c", "Ad 9d 7d 4d 2d", "Kc Kd Kh 9s 9c", "7c 7d 7h 7s 2c",
        "9h 8h 7h 6h 5h", "As Ks Qs Js Ts",
    ]
    scores = [score(t) for t in ordered]
    assert scores == sorted(scores)
    assert len(set(scores)) == len(scores)


def test_wheel_is_five_high_straight():
    wheel = score("Ac 2d 3h 4s 5c")
    assert wheel == (HandCategory.STRAIGHT, (5,))
    assert wheel < score("2c 3d 4h 5s 6c")


def test_steel_wheel_is_straight_flush_not_royal():
    assert score("Ah 2h 3h 4h 5h") == (HandCategory.STRAIGHT_FLUSH, (5,))


def test_no_wraparound_straight():
    assert score("Qc Kd Ah 2s 3c")[0] == HandCategory.HIGH_CARD


def test_kicker_breaks_pair_tie():
    assert score("8c 8d Ah Ks 3c") > score("8h 8s Ad Kc 2c")


def test_two_pair_kicker():
    assert score("Jc Jd 4h 4s Ac") > score("Jh Js 4c 4d Kc")


def test_two_pair_high_pair_beats_low():
    assert score("Qc Qd 2h 2s 3c") > score("Jc Jd Th Ts Ac")


def test_full_house_compares_trips_first():
    assert score("3c 3d 3h 2s 2c") > score("2h 2d 2s Ac Ad")


def test_flush_compares_all_five_cards():
    assert score("Ad Jd 9d 6d 3d") > score("Ac Jc 9c 6c 2c")


def test_exact_tie():
    assert score("Ac Kd Qh Js 9c") == score("Ad Kh Qs Jc 9d")


def test_5card_requires_five():
    with pytest.raises(ValueError):
        evaluate_5card_hand(cards("Ac Kd Qh Js"))


def test_best_of_seven_picks_flush_over_straight():
    seven = cards("2h 5h 9h Th 3c 4d Kh")
    assert evaluate_best_hand(seven) == (HandCategory.FLUSH, (13, 10, 9, 5, 2))


def test_best_of_seven_two_trips_make_full_house():
    seven = cards("9c 9d 9h 4s 4c 4d Ah")
    assert evaluate_best_hand(seven) == (HandCategory.FULL_HOUSE, (9, 4))


def test_best_of_seven_three_pairs_uses_best_kicker():
    seven = cards("Kc Kd 7h 7s 3c 3d 2h")
    assert evaluate_best_hand(seven) == (HandCategory.TWO_PAIR, (13, 7, 3))


def test_best_of_seven_straight_flush_beats_quads():
    seven = cards("6s 7s 8s 9s Ts Tc Td")
    assert evaluate_best_hand(seven)[0] == HandCategory.STRAIGHT_FLUSH


def test_best_of_seven_quads_kicker_from_board():
    seven = cards("5c 5d 5h 5s Ac 2d 3h")
    assert evaluate_best_hand(seven) == (HandCategory.FOUR_OF_A_KIND, (5, 14))


def test_best_five_cards_matches_score():
    seven = cards("2h 5h 9h Th 3c 4d Kh")
    five = best_five_cards(seven)
    assert len(five) == 5
    assert evaluate_5card_hand(five) == evaluate_best_hand(seven)


def test_fast_evaluator_matches_brute_force():
    from itertools import combinations

    deck = Deck()
    for _ in range(300):
        deck.reset()
        deck.shuffle()
        seven = deck.deal(7)
        brute = max(evaluate_5card_hand(list(c)) for c in combinations(seven, 5))
        assert evaluate_best_hand(seven) == brute


def test_hand_names():
    assert hand_name(score("Kc Kd Kh 9s 9c")) == "Full House, Kings over Nines"
    assert hand_name(score("As Ks Qs Js Ts")) == "Royal Flush"
    assert hand_name(score("9c 9d 6h 6s Ac")) == "Two Pair, Nines and Sixes, Ace kicker"
    assert hand_name(score("9c 9d Kh 6s 2c")) == "Pair of Nines, King kicker"
    assert short_hand_name(score("9c 9d 6h 6s Ac")) == "Two Pair"
    assert short_hand_name(score("9c 9d Kh 6s 2c")) == "Pair of Nines"


def test_card_basics():
    deck = Deck()
    assert len(deck) == 52 and len(set(deck.cards)) == 52
    deck.shuffle()
    hand = deck.deal(5)
    assert len(hand) == 5 and len(deck) == 47
    deck.reset()
    assert len(deck) == 52
    assert Card(Rank.ACE, Suit.SPADES) > Card(Rank.KING, Suit.SPADES)
    assert Card(Rank.ACE, Suit.HEARTS).is_red
    assert str(Card(Rank.TEN, Suit.CLUBS)) == "T♣"
