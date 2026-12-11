"""Session settings and table construction shared by the terminal and window UIs."""

from __future__ import annotations

import random
from dataclasses import dataclass

from ai.profiles import Difficulty
from ai.strategy import make_strategy
from core.player import BotPlayer, Player
from variants import BaseGame, GameUI, Omaha, TexasHoldem

BOT_NAMES = ["Ava", "Blake", "Cruz", "Dana", "Eli", "Faye", "Gus", "Hana"]
MAX_BOTS = {"holdem": 8, "omaha": 5}  # 4 hole cards each limits Omaha tables


@dataclass
class Settings:
    variant: str  # "holdem" or "omaha"
    player_name: str
    starting_stack: int
    small_blind: int
    big_blind: int
    difficulties: list[Difficulty]
    tournament: bool
    blind_interval: int


def build_game(settings: Settings, ui: GameUI, rng: random.Random) -> tuple[BaseGame, Player]:
    human = Player(settings.player_name, settings.starting_stack, is_human=True)
    bots = [
        BotPlayer(BOT_NAMES[i], settings.starting_stack, d, make_strategy(d, random.Random(rng.random())))
        for i, d in enumerate(settings.difficulties)
    ]
    variant_cls = Omaha if settings.variant == "omaha" else TexasHoldem
    game = variant_cls([human] + bots, settings.small_blind, settings.big_blind, ui=ui, rng=rng)
    return game, human


def standings(game: BaseGame, starting_stack: int) -> list[tuple[str, int, int]]:
    """(name, chips, profit) sorted by chips, biggest stack first."""
    return [
        (p.name, p.chips, p.chips - starting_stack)
        for p in sorted(game.players, key=lambda p: p.chips, reverse=True)
    ]
