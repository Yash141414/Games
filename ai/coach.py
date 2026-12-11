"""Advice for the human player: win chance, pot odds and the Shark's suggestion."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional

from ai.profiles import Difficulty
from ai.strategy import (
    GameState,
    HardStrategy,
    chen_score,
    estimate_equity,
    make_strategy,
    omaha_preflop_score,
)
from core.player import Action

ROLLOUTS = {False: 400, True: 150}  # Hold'em, Omaha


@dataclass
class Advice:
    equity: float  # estimated chance to win, 0-1
    needed: float  # equity needed to call profitably (pot odds), 0-1
    ev_call: float  # chips expected from calling
    verdict: str
    starting_hand: str  # before the flop only
    hint_action: Action
    hint_amount: int
    hint: str


def describe_starting_hand(state: GameState) -> str:
    if state.is_omaha:
        score = omaha_preflop_score(state.hole_cards)
        label = "premium" if score >= 14 else "strong" if score >= 10 else "playable" if score >= 6 else "weak"
        return f"Starting hand: {label} (score {score:.0f})"
    score = chen_score(state.hole_cards)
    label = ("premium" if score >= 12 else "strong" if score >= 9 else "playable" if score >= 7
             else "marginal" if score >= 5 else "weak")
    return f"Starting hand: {label} (Chen score {score:.0f})"


def describe_action(action: Action, amount: int, state: GameState) -> str:
    if action == Action.FOLD:
        return "Fold"
    if action == Action.CHECK or (action == Action.CALL and state.to_call == 0):
        return "Check"
    if action == Action.CALL:
        return f"Call {state.to_call:,}"
    if action == Action.ALL_IN:
        return f"Go all-in ({min(state.all_in_total, state.max_raise_to):,})"
    word = "Bet" if state.current_bet == 0 else "Raise to"
    return f"{word} {amount:,}"


def advise(state: GameState, rng: Optional[random.Random] = None) -> Advice:
    rng = rng or random.Random()
    equity = estimate_equity(state.hole_cards, state.board, state.num_opponents,
                             ROLLOUTS[state.is_omaha], state.is_omaha, rng)
    needed = state.pot_odds
    ev_call = equity * state.pot - (1 - equity) * state.to_call

    if state.to_call == 0:
        if equity >= 0.6:
            verdict = f"You have ~{equity:.0%} to win. Betting for value is good here."
        elif equity >= 1 / (state.num_opponents + 1):
            verdict = f"You have ~{equity:.0%} to win, above your fair share. Checking or a small bet are fine."
        else:
            verdict = f"You have ~{equity:.0%} to win. Checking is free, so take the free card."
    elif abs(equity - needed) < 0.01:
        # Too close to call either way; don't say "only" about two numbers that read the same
        verdict = (f"You need {needed:.0%} to call and have ~{equity:.0%}. "
                   f"It's about break-even (calling is about {ev_call:+,.0f} chips).")
    elif equity >= needed:
        verdict = (f"You need {needed:.0%} to call and have ~{equity:.0%}. "
                   f"Calling is profitable (about {ev_call:+,.0f} chips).")
    else:
        verdict = (f"You need {needed:.0%} to call but have only ~{equity:.0%}. "
                   f"Folding saves chips (calling is about {ev_call:+,.0f}).")

    shark = make_strategy(Difficulty.HARD, random.Random(rng.random()))
    assert isinstance(shark, HardStrategy)
    action, amount = shark.decide_with_equity(state, equity)
    return Advice(
        equity=equity,
        needed=needed,
        ev_call=ev_call,
        verdict=verdict,
        starting_hand=describe_starting_hand(state) if state.street == "preflop" else "",
        hint_action=action,
        hint_amount=amount,
        hint=f"The Shark would: {describe_action(action, amount, state)}",
    )
