"""Bot decision making for the three difficulty levels."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional, Sequence

from ai.profiles import BotProfile, Difficulty, get_profile
from core.card import FULL_DECK, Card
from core.hand_eval import HandCategory, evaluate_best_hand, evaluate_omaha_hand
from core.player import Action


@dataclass
class GameState:
    """Everything a bot is allowed to know when it has to act."""

    hole_cards: list[Card]
    board: list[Card]
    street: str  # "preflop", "flop", "turn", "river"
    pot: int  # all chips in the middle, including this round's bets
    to_call: int
    current_bet: int  # highest bet this round
    player_bet: int  # this player's bet this round
    stack: int  # chips behind
    min_raise_to: int
    max_raise_to: int  # player's all-in in No-Limit, pot size in Pot-Limit
    can_raise: bool
    big_blind: int
    num_opponents: int  # opponents who have not folded
    position: float  # 0.0 = first to act, 1.0 = last to act
    is_omaha: bool = False
    rng: random.Random = field(default_factory=random.Random, repr=False)

    @property
    def can_check(self) -> bool:
        return self.to_call == 0

    @property
    def pot_odds(self) -> float:
        if self.to_call <= 0:
            return 0.0
        return self.to_call / (self.pot + self.to_call)

    @property
    def is_late_position(self) -> bool:
        return self.position >= 0.66

    @property
    def all_in_total(self) -> int:
        return self.player_bet + self.stack


Decision = tuple[Action, int]


# --------------------------------------------------------------------------- helpers


def passive(state: GameState) -> Decision:
    """Check if free, otherwise call."""
    return (Action.CHECK, 0) if state.can_check else (Action.CALL, 0)


def fold_or_check(state: GameState) -> Decision:
    return (Action.CHECK, 0) if state.can_check else (Action.FOLD, 0)


def raise_to(state: GameState, target: float) -> Decision:
    """Build a legal raise as close as possible to ``target`` (a total bet)."""
    if not state.can_raise or state.stack <= state.to_call:
        return passive(state)  # a call larger than the stack is an all-in call
    target = int(round(target))
    target = max(target, state.min_raise_to)
    target = min(target, state.max_raise_to)
    if target >= state.all_in_total:
        return (Action.ALL_IN, 0)
    if target <= state.current_bet:
        return passive(state)
    return (Action.RAISE, target)


def chen_score(hole: Sequence[Card]) -> float:
    """Bill Chen's starting hand formula for Hold'em (range about -1 to 20)."""
    a, b = sorted(hole, key=lambda c: c.rank, reverse=True)
    high_points = {14: 10, 13: 8, 12: 7, 11: 6}
    hi = int(a.rank)
    score = high_points.get(hi, hi / 2)
    if a.rank == b.rank:
        return max(score * 2, 5)
    if a.suit == b.suit:
        score += 2
    gap = hi - int(b.rank) - 1
    score -= {0: 0, 1: 1, 2: 2, 3: 4}.get(gap, 5)
    if gap <= 1 and hi < 12:
        score += 1
    return float(-(-score // 1))  # round up


def omaha_preflop_score(hole: Sequence[Card]) -> float:
    """Rough starting hand score for Omaha on a Chen-like 0-20 scale."""
    ranks = sorted((int(c.rank) for c in hole), reverse=True)
    rank_counts = Counter(ranks)
    suit_counts = Counter(c.suit for c in hole)
    score = 0.0
    for r in ranks:
        if r >= 10:
            score += 1.5
        if r == 14:
            score += 1
    for r, n in rank_counts.items():
        if n == 2:
            score += 4 if r >= 10 else 2
        elif n >= 3:
            score -= 4  # trips/quads in hand block each other
    for suit, n in suit_counts.items():
        if n == 2:
            score += 2
            if any(c.rank == 14 and c.suit == suit for c in hole):
                score += 1
        elif n >= 3:
            score += 0.5
    unique = sorted(rank_counts, reverse=True)
    if len(unique) == 4 and unique[0] - unique[-1] <= 4:
        score += 4
    score += sum(1 for i in range(len(unique) - 1) if unique[i] - unique[i + 1] <= 2)
    return score


def preflop_score(state: GameState) -> float:
    return omaha_preflop_score(state.hole_cards) if state.is_omaha else chen_score(state.hole_cards)


def is_scare_card(board: Sequence[Card]) -> bool:
    """Did the latest board card make the board scarier (overcard, flush or straight)?"""
    if len(board) < 4:
        return False
    last, earlier = board[-1], board[:-1]
    if last.rank >= 13 and all(c.rank < last.rank for c in earlier):
        return True
    if Counter(c.suit for c in board)[last.suit] == 3:
        return True
    ranks = sorted({int(c.rank) for c in board})
    for i in range(len(ranks) - 3 + 1):
        window = ranks[i:i + 3]
        if window[-1] - window[0] <= 4 and int(last.rank) in window:
            return True
    return False


def estimate_equity(
    hole: Sequence[Card],
    board: Sequence[Card],
    num_opponents: int,
    iterations: int,
    is_omaha: bool = False,
    rng: Optional[random.Random] = None,
) -> float:
    """Monte Carlo estimate of the chance to win against random opponent hands.

    Ties count as a fractional win. Returns a value between 0 and 1.
    """
    rng = rng or random.Random()
    num_opponents = max(1, num_opponents)
    known = set(hole) | set(board)
    remaining = [c for c in FULL_DECK if c not in known]
    hole_size = len(hole)
    need_board = 5 - len(board)
    draw = num_opponents * hole_size + need_board
    evaluate = (
        (lambda h, b: evaluate_omaha_hand(h, b)) if is_omaha
        else (lambda h, b: evaluate_best_hand(list(h) + list(b)))
    )
    hole = list(hole)
    total = 0.0
    for _ in range(iterations):
        sample = rng.sample(remaining, draw)
        full_board = list(board) + sample[:need_board]
        mine = evaluate(hole, full_board)
        best_other = None
        ties = 0
        lost = False
        for i in range(num_opponents):
            start = need_board + i * hole_size
            theirs = evaluate(sample[start:start + hole_size], full_board)
            if theirs > mine:
                lost = True
                break
            if theirs == mine:
                ties += 1
            if best_other is None or theirs > best_other:
                best_other = theirs
        if not lost:
            total += 1.0 / (ties + 1)
    return total / iterations


def _draw_outs(state: GameState) -> int:
    """Approximate outs for flush and open-ended straight draws."""
    if state.street not in ("flop", "turn"):
        return 0
    hole, board = state.hole_cards, state.board
    outs = 0
    for suit, n_board in Counter(c.suit for c in board).items():
        n_hole = sum(1 for c in hole if c.suit == suit)
        if state.is_omaha:
            if n_hole >= 2 and n_board == 2:
                outs = max(outs, 9)
        elif n_hole >= 1 and n_hole + n_board == 4:
            outs = max(outs, 9)
    ranks = {int(c.rank) for c in list(hole) + list(board)}
    if 14 in ranks:
        ranks.add(1)
    hole_ranks = {int(c.rank) for c in hole} | ({1} if any(c.rank == 14 for c in hole) else set())
    for low in range(1, 11):
        window = set(range(low, low + 4))
        if window <= ranks and window & hole_ranks and low > 1 and low + 3 < 14:
            outs += 8 if outs == 0 else 6
            break
    return outs


def made_hand_strength(state: GameState) -> float:
    """Rough chance (0-1) that the current hand is best, used by the Medium bot."""
    hole, board = state.hole_cards, state.board
    if state.is_omaha:
        category, tiebreak = evaluate_omaha_hand(hole, board)
    else:
        category, tiebreak = evaluate_best_hand(list(hole) + list(board))
    base = {
        HandCategory.HIGH_CARD: 0.12,
        HandCategory.TWO_PAIR: 0.75,
        HandCategory.THREE_OF_A_KIND: 0.82,
        HandCategory.STRAIGHT: 0.86,
        HandCategory.FLUSH: 0.90,
        HandCategory.FULL_HOUSE: 0.95,
        HandCategory.FOUR_OF_A_KIND: 0.99,
        HandCategory.STRAIGHT_FLUSH: 1.0,
        HandCategory.ROYAL_FLUSH: 1.0,
    }.get(category)
    if category == HandCategory.ONE_PAIR:
        pair_rank = tiebreak[0]
        top_board = max(int(c.rank) for c in board)
        hole_ranks = {int(c.rank) for c in hole}
        if pair_rank not in hole_ranks:
            base = 0.15  # the pair is on the board, everyone has it
        elif pair_rank >= top_board:
            base = 0.60  # top pair or overpair
        else:
            base = 0.42
    if state.is_omaha:
        base *= 0.85  # Omaha hands run much closer together
    draw_equity = _draw_outs(state) * (0.04 if state.street == "flop" else 0.02)
    strength = max(base, draw_equity)
    # More opponents means a lower chance that this hand holds up
    return strength ** (1 + 0.3 * (max(1, state.num_opponents) - 1))


# --------------------------------------------------------------------------- strategies


class Strategy(ABC):
    def __init__(self, profile: BotProfile, rng: Optional[random.Random] = None):
        self.profile = profile
        self.rng = rng or random.Random()

    @abstractmethod
    def decide(self, state: GameState) -> Decision:
        ...


class EasyStrategy(Strategy):
    """The Fish: mostly random, loves to call, never folds a free check."""

    def decide(self, state: GameState) -> Decision:
        p = self.profile
        choice = self.rng.choices(
            ["call", "raise", "fold"], weights=[p.call_weight, p.raise_weight, p.fold_weight]
        )[0]
        if choice == "fold":
            return fold_or_check(state)
        if choice == "raise" and state.can_raise:
            bump = self.rng.choice([1, 1, 2, 3]) * state.big_blind
            return raise_to(state, max(state.min_raise_to, state.current_bet + bump))
        return passive(state)


class MediumStrategy(Strategy):
    """The Regular: starting hand charts, made-hand strength and pot odds."""

    def decide(self, state: GameState) -> Decision:
        if state.street == "preflop":
            return self._preflop(state)
        return self._postflop(state)

    def _preflop(self, state: GameState) -> Decision:
        score = preflop_score(state)
        if state.is_late_position:
            score += 1
        bb = state.big_blind
        cheap = state.to_call <= bb
        if score >= 10:
            return raise_to(state, max(state.current_bet * 3, bb * 3))
        if score >= 7:
            if state.to_call <= bb * 4 or score >= 9:
                return passive(state)
            return fold_or_check(state)
        if score >= 5 and cheap:
            return passive(state)
        return fold_or_check(state)

    def _postflop(self, state: GameState) -> Decision:
        strength = made_hand_strength(state)
        pot = state.pot
        if state.can_check:
            if strength >= 0.70:
                return raise_to(state, pot * 0.66)
            if strength >= 0.5 and self.rng.random() < 0.5:
                return raise_to(state, pot * 0.5)
            if self.rng.random() < self.profile.bluff_frequency:
                return raise_to(state, pot * 0.5)
            return (Action.CHECK, 0)
        if strength >= 0.70:
            if strength >= 0.82 or self.rng.random() < 0.6:
                return raise_to(state, state.current_bet + pot * 0.75)
            return (Action.CALL, 0)
        if strength >= state.pot_odds + 0.05:
            return (Action.CALL, 0)
        return (Action.FOLD, 0)


class HardStrategy(Strategy):
    """The Shark: Monte Carlo equity, EV, position and calculated bluffs."""

    def equity(self, state: GameState) -> float:
        sims = self.profile.simulations_omaha if state.is_omaha else self.profile.simulations_holdem
        return estimate_equity(
            state.hole_cards, state.board, state.num_opponents, sims, state.is_omaha, self.rng
        )

    def decide(self, state: GameState) -> Decision:
        return self.decide_with_equity(state, self.equity(state))

    def decide_with_equity(self, state: GameState, eq: float) -> Decision:
        """The Shark's decision given an already estimated equity."""
        fair_share = 1 / (state.num_opponents + 1)
        raise_threshold = min(0.75, max(0.3, fair_share * 1.6))
        if state.is_late_position:
            raise_threshold -= self.profile.late_position_bonus
        pot = state.pot
        ev_call = eq * pot - (1 - eq) * state.to_call

        if state.can_check:
            if eq >= raise_threshold:
                size = 0.5 + min(0.5, eq - raise_threshold)  # 50%-100% of pot
                if state.street == "river" and eq >= 0.9:
                    size = 1.25
                return raise_to(state, max(pot * size, state.big_blind))
            bluff_spot = state.street != "preflop" and (
                state.is_late_position or is_scare_card(state.board)
            )
            if bluff_spot and self.rng.random() < self.profile.bluff_frequency:
                return raise_to(state, pot * self.rng.uniform(0.5, 0.75))
            return (Action.CHECK, 0)

        if ev_call < 0:
            if (
                state.is_late_position
                and state.street != "preflop"
                and self.rng.random() < self.profile.bluff_frequency / 3
            ):
                return raise_to(state, state.current_bet * 2.5 + pot * 0.25)
            return (Action.FOLD, 0)
        if eq >= raise_threshold + 0.1:
            if state.street == "preflop":
                return raise_to(state, max(state.current_bet * 3, state.big_blind * 3))
            return raise_to(state, state.current_bet + pot * self.rng.uniform(0.6, 1.0))
        return (Action.CALL, 0)


_STRATEGIES = {
    Difficulty.EASY: EasyStrategy,
    Difficulty.MEDIUM: MediumStrategy,
    Difficulty.HARD: HardStrategy,
}


def make_strategy(difficulty: Difficulty, rng: Optional[random.Random] = None) -> Strategy:
    return _STRATEGIES[difficulty](get_profile(difficulty), rng)
