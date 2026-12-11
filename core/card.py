"""Card primitives: Suit, Rank, Card and Deck."""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Iterable, Optional


class Suit(Enum):
    HEARTS = "♥"
    DIAMONDS = "♦"
    CLUBS = "♣"
    SPADES = "♠"

    @property
    def symbol(self) -> str:
        return self.value

    @property
    def is_red(self) -> bool:
        return self in (Suit.HEARTS, Suit.DIAMONDS)


class Rank(IntEnum):
    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5
    SIX = 6
    SEVEN = 7
    EIGHT = 8
    NINE = 9
    TEN = 10
    JACK = 11
    QUEEN = 12
    KING = 13
    ACE = 14

    @property
    def symbol(self) -> str:
        return _RANK_SYMBOLS[self]


_RANK_SYMBOLS = {
    Rank.TWO: "2", Rank.THREE: "3", Rank.FOUR: "4", Rank.FIVE: "5",
    Rank.SIX: "6", Rank.SEVEN: "7", Rank.EIGHT: "8", Rank.NINE: "9",
    Rank.TEN: "T", Rank.JACK: "J", Rank.QUEEN: "Q", Rank.KING: "K", Rank.ACE: "A",
}
_SYMBOL_TO_RANK = {v: k for k, v in _RANK_SYMBOLS.items()}
_LETTER_TO_SUIT = {"h": Suit.HEARTS, "d": Suit.DIAMONDS, "c": Suit.CLUBS, "s": Suit.SPADES}
_SUIT_ORDER = {Suit.CLUBS: 0, Suit.DIAMONDS: 1, Suit.HEARTS: 2, Suit.SPADES: 3}


@dataclass(frozen=True)
class Card:
    rank: Rank
    suit: Suit

    @classmethod
    def from_str(cls, text: str) -> "Card":
        """Parse short notation such as 'As', 'Td', '9h'."""
        text = text.strip()
        rank_txt, suit_txt = text[:-1].upper(), text[-1].lower()
        if rank_txt == "10":
            rank_txt = "T"
        return cls(_SYMBOL_TO_RANK[rank_txt], _LETTER_TO_SUIT[suit_txt])

    @property
    def is_red(self) -> bool:
        return self.suit.is_red

    @property
    def color(self) -> str:
        """Rich style name used when rendering this card."""
        return "red" if self.is_red else "cyan"

    def _key(self) -> tuple[int, int]:
        return (int(self.rank), _SUIT_ORDER[self.suit])

    def __lt__(self, other: "Card") -> bool:
        return self._key() < other._key()

    def __le__(self, other: "Card") -> bool:
        return self._key() <= other._key()

    def __gt__(self, other: "Card") -> bool:
        return self._key() > other._key()

    def __ge__(self, other: "Card") -> bool:
        return self._key() >= other._key()

    def __str__(self) -> str:
        return f"{self.rank.symbol}{self.suit.symbol}"

    def __repr__(self) -> str:
        return f"Card({self})"


def cards(text: str) -> list[Card]:
    """Helper: cards('As Kd 7h') -> list of Card."""
    return [Card.from_str(t) for t in text.split()]


FULL_DECK: tuple[Card, ...] = tuple(Card(r, s) for s in Suit for r in Rank)


class Deck:
    def __init__(self, rng: Optional[random.Random] = None):
        self.rng = rng or random.Random()
        self.cards: list[Card] = []
        self.reset()

    def reset(self) -> None:
        self.cards = list(FULL_DECK)

    def shuffle(self) -> None:
        self.rng.shuffle(self.cards)

    def deal(self, num_cards: int = 1) -> list[Card]:
        if num_cards > len(self.cards):
            raise ValueError(f"Cannot deal {num_cards} cards; only {len(self.cards)} left")
        dealt, self.cards = self.cards[:num_cards], self.cards[num_cards:]
        return dealt

    def remove(self, to_remove: Iterable[Card]) -> None:
        gone = set(to_remove)
        self.cards = [c for c in self.cards if c not in gone]

    def __len__(self) -> int:
        return len(self.cards)
