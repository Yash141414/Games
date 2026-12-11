"""Hand evaluation.

Every evaluator returns a score tuple ``(HandCategory, tiebreak_ranks)``.
Score tuples compare naturally: a higher tuple is a better hand.
"""

from __future__ import annotations

from collections import Counter
from enum import IntEnum
from itertools import combinations
from typing import Sequence

from core.card import Card

HandScore = tuple  # (HandCategory, tuple[int, ...])


class HandCategory(IntEnum):
    HIGH_CARD = 0
    ONE_PAIR = 1
    TWO_PAIR = 2
    THREE_OF_A_KIND = 3
    STRAIGHT = 4
    FLUSH = 5
    FULL_HOUSE = 6
    FOUR_OF_A_KIND = 7
    STRAIGHT_FLUSH = 8
    ROYAL_FLUSH = 9

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


def _straight_high(unique_ranks_desc: Sequence[int]) -> int:
    """Return the high rank of the best straight in the ranks, or 0 if none.

    ``unique_ranks_desc`` must be distinct ranks sorted high to low.
    """
    ranks = list(unique_ranks_desc)
    if 14 in ranks:
        ranks.append(1)  # Ace plays low in the wheel (A-2-3-4-5)
    run = 1
    for i in range(1, len(ranks)):
        if ranks[i] == ranks[i - 1] - 1:
            run += 1
            if run == 5:
                return ranks[i] + 4
        else:
            run = 1
    return 0


def _evaluate(cards: Sequence[Card]) -> HandScore:
    """Best 5-card score from any collection of 5+ cards (no combination loop)."""
    rank_values = [int(c.rank) for c in cards]

    # Flush / straight flush
    by_suit: dict = {}
    for c in cards:
        by_suit.setdefault(c.suit, []).append(int(c.rank))
    flush_ranks = None
    for suited in by_suit.values():
        if len(suited) >= 5:
            flush_ranks = sorted(suited, reverse=True)
            break
    if flush_ranks:
        sf_high = _straight_high(flush_ranks)
        if sf_high == 14:
            return (HandCategory.ROYAL_FLUSH, (14,))
        if sf_high:
            return (HandCategory.STRAIGHT_FLUSH, (sf_high,))

    counts = Counter(rank_values)
    # Groups sorted by (count, rank) descending, e.g. [(3, 13), (2, 9), (1, 4)]
    groups = sorted(((n, r) for r, n in counts.items()), reverse=True)

    if groups[0][0] == 4:
        quad = groups[0][1]
        kicker = max(r for r in rank_values if r != quad)
        return (HandCategory.FOUR_OF_A_KIND, (quad, kicker))

    trips = [r for n, r in groups if n == 3]
    pairs = [r for n, r in groups if n == 2]
    if trips and (len(trips) > 1 or pairs):
        top_trip = trips[0]
        # Second trip set can serve as the pair of a full house
        pair_candidates = trips[1:] + pairs
        return (HandCategory.FULL_HOUSE, (top_trip, max(pair_candidates)))

    if flush_ranks:
        return (HandCategory.FLUSH, tuple(flush_ranks[:5]))

    unique_desc = sorted(counts, reverse=True)
    st_high = _straight_high(unique_desc)
    if st_high:
        return (HandCategory.STRAIGHT, (st_high,))

    if trips:
        kickers = [r for r in unique_desc if r != trips[0]][:2]
        return (HandCategory.THREE_OF_A_KIND, (trips[0], *kickers))

    if len(pairs) >= 2:
        hp, lp = pairs[0], pairs[1]
        kicker = max(r for r in unique_desc if r not in (hp, lp))
        return (HandCategory.TWO_PAIR, (hp, lp, kicker))

    if pairs:
        kickers = [r for r in unique_desc if r != pairs[0]][:3]
        return (HandCategory.ONE_PAIR, (pairs[0], *kickers))

    return (HandCategory.HIGH_CARD, tuple(unique_desc[:5]))


def evaluate_5card_hand(cards: Sequence[Card]) -> HandScore:
    """Evaluate exactly five cards."""
    if len(cards) != 5:
        raise ValueError(f"evaluate_5card_hand needs exactly 5 cards, got {len(cards)}")
    return _evaluate(cards)


def evaluate_best_hand(cards: Sequence[Card]) -> HandScore:
    """Best 5-card hand from 5 or more cards (Texas Hold'em rules)."""
    if len(cards) < 5:
        raise ValueError(f"Need at least 5 cards, got {len(cards)}")
    return _evaluate(cards)


def evaluate_omaha_hand(hole: Sequence[Card], board: Sequence[Card]) -> HandScore:
    """Best Omaha hand: exactly 2 hole cards plus exactly 3 board cards."""
    if len(hole) < 2 or len(board) < 3:
        raise ValueError("Omaha needs at least 2 hole cards and 3 board cards")
    board_combos = list(combinations(board, 3))
    return max(
        _evaluate(h + b)
        for h in combinations(hole, 2)
        for b in board_combos
    )


def best_five_cards(cards: Sequence[Card]) -> list[Card]:
    """The actual five cards that make the best Hold'em hand (for display)."""
    best = max(combinations(cards, 5), key=_evaluate)
    return sorted(best, reverse=True)


def best_omaha_five(hole: Sequence[Card], board: Sequence[Card]) -> list[Card]:
    """The actual five cards that make the best Omaha hand (for display)."""
    best = max(
        (h + b for h in combinations(hole, 2) for b in combinations(board, 3)),
        key=_evaluate,
    )
    return sorted(best, reverse=True)


_RANK_NAMES = {
    2: "Twos", 3: "Threes", 4: "Fours", 5: "Fives", 6: "Sixes", 7: "Sevens",
    8: "Eights", 9: "Nines", 10: "Tens", 11: "Jacks", 12: "Queens", 13: "Kings", 14: "Aces",
}
_RANK_SINGLE = {
    2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight",
    9: "Nine", 10: "Ten", 11: "Jack", 12: "Queen", 13: "King", 14: "Ace",
}


def short_hand_name(score: HandScore) -> str:
    """A label short enough for a name plate, e.g. 'Two Pair' or 'Pair of Nines'."""
    cat, tb = score
    if cat == HandCategory.ONE_PAIR:
        return f"Pair of {_RANK_NAMES[tb[0]]}"
    return cat.label


def hand_name(score: HandScore) -> str:
    """Human readable description, e.g. 'Full House, Kings over Nines'."""
    cat, tb = score
    if cat == HandCategory.ROYAL_FLUSH:
        return "Royal Flush"
    if cat == HandCategory.STRAIGHT_FLUSH:
        return f"Straight Flush, {_RANK_SINGLE[tb[0]]} high"
    if cat == HandCategory.FOUR_OF_A_KIND:
        return f"Four of a Kind, {_RANK_NAMES[tb[0]]}"
    if cat == HandCategory.FULL_HOUSE:
        return f"Full House, {_RANK_NAMES[tb[0]]} over {_RANK_NAMES[tb[1]]}"
    if cat == HandCategory.FLUSH:
        return f"Flush, {_RANK_SINGLE[tb[0]]} high"
    if cat == HandCategory.STRAIGHT:
        return f"Straight, {_RANK_SINGLE[tb[0]]} high"
    if cat == HandCategory.THREE_OF_A_KIND:
        return f"Three of a Kind, {_RANK_NAMES[tb[0]]}"
    if cat == HandCategory.TWO_PAIR:
        return f"Two Pair, {_RANK_NAMES[tb[0]]} and {_RANK_NAMES[tb[1]]}, {_RANK_SINGLE[tb[2]]} kicker"
    if cat == HandCategory.ONE_PAIR:
        return f"Pair of {_RANK_NAMES[tb[0]]}, {_RANK_SINGLE[tb[1]]} kicker"
    return f"High Card, {_RANK_SINGLE[tb[0]]}"
