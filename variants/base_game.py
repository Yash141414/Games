"""Abstract poker game engine shared by every variant."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Sequence

from ai.strategy import GameState
from core.card import Card, Deck
from core.hand_eval import HandScore, hand_name
from core.player import Action, Player
from core.pot import Payout, PotManager

STREETS = (("preflop", 0), ("flop", 3), ("turn", 1), ("river", 1))


class GameUI:
    """Interface between the engine and the screen. The default does nothing,
    which is what tests and bot-only simulations use."""

    def show_state(self, game: "BaseGame", message: str = "") -> None:
        pass

    def show_action(self, game: "BaseGame", player: Player, text: str) -> None:
        pass

    def show_message(self, text: str) -> None:
        pass

    def get_human_action(self, game: "BaseGame", player: Player, state: GameState) -> tuple[Action, int]:
        raise NotImplementedError("This UI cannot take human input")

    def show_showdown(self, game: "BaseGame", result: "HandResult") -> None:
        pass

    def bot_thinking(self, game: "BaseGame", player: Player) -> None:
        pass


@dataclass
class ShowdownEntry:
    player: Player
    score: HandScore
    best_cards: list[Card]

    @property
    def description(self) -> str:
        return hand_name(self.score)


@dataclass(frozen=True)
class ActionRecord:
    """One entry in a hand's history.

    ``kind`` is post_sb, post_bb, fold, check, call, bet, raise or refund.
    ``amount`` is the chips put in by this action (returned, for a refund)
    and ``total`` the player's bet for the street afterwards.
    """

    street: str
    player: str
    kind: str
    amount: int = 0
    total: int = 0
    all_in: bool = False


@dataclass
class HandResult:
    hand_number: int
    winnings: dict = field(default_factory=dict)  # Player -> chips won
    showdown: list[ShowdownEntry] = field(default_factory=list)
    payouts: list[Payout] = field(default_factory=list)
    went_to_showdown: bool = False
    board: list[Card] = field(default_factory=list)
    actions: list[ActionRecord] = field(default_factory=list)
    hole_cards: dict = field(default_factory=dict)  # player name -> cards, folded hands included
    players: list[str] = field(default_factory=list)  # everyone dealt in, in seat order
    pot_total: int = 0  # chips paid out, after any uncalled bet was returned

    @property
    def winnings_by_name(self) -> dict[str, int]:
        return {p.name: amount for p, amount in self.winnings.items()}


class BaseGame(ABC):
    name = "Poker"
    betting_label = "No-Limit"
    hole_card_count = 2
    is_omaha = False

    def __init__(
        self,
        players: Sequence[Player],
        small_blind: int,
        big_blind: int,
        ui: Optional[GameUI] = None,
        rng: Optional[random.Random] = None,
    ):
        if big_blind < small_blind or small_blind <= 0:
            raise ValueError("Blinds must be positive and the big blind >= small blind")
        self.players: list[Player] = list(players)
        self.small_blind = small_blind
        self.big_blind = big_blind
        self.ui = ui or GameUI()
        self.rng = rng or random.Random()
        self.deck = Deck(self.rng)
        self.pot = PotManager()
        self.board: list[Card] = []
        self.hand_players: list[Player] = []
        self.button_index = -1  # index into self.players
        self.sb_player: Optional[Player] = None
        self.bb_player: Optional[Player] = None
        self.street = "preflop"
        self.hand_number = 0
        self.current_bet = 0
        self.last_raise_size = big_blind
        self._full_raise_count = 0
        self._acted_at: dict[Player, int] = {}
        self.history: list[ActionRecord] = []

    # ------------------------------------------------------------------ variant hooks

    @abstractmethod
    def evaluate(self, player: Player) -> HandScore:
        """Score of the player's best hand with the current board."""

    @abstractmethod
    def best_cards(self, player: Player) -> list[Card]:
        """The five cards that make the player's best hand."""

    @abstractmethod
    def max_raise_to(self, player: Player) -> int:
        """Largest legal total bet for this player right now."""

    # ------------------------------------------------------------------ table helpers

    @property
    def button_player(self) -> Optional[Player]:
        if 0 <= self.button_index < len(self.players):
            return self.players[self.button_index]
        return None

    def players_in_hand(self) -> list[Player]:
        return [p for p in self.hand_players if not p.is_folded]

    def players_able_to_act(self) -> list[Player]:
        return [p for p in self.hand_players if p.is_active]

    def _rotate_from(self, player: Player) -> list[Player]:
        """Hand players in seat order, starting with ``player``."""
        i = self.hand_players.index(player)
        return self.hand_players[i:] + self.hand_players[:i]

    def _next_after(self, player: Player) -> Player:
        order = self._rotate_from(player)
        return order[1 % len(order)]

    def seat_order_from_button(self) -> list[Player]:
        """Players starting with the first seat left of the button."""
        return self._rotate_from(self._next_after(self.button_player))

    def remaining_players(self) -> list[Player]:
        return [p for p in self.players if p.chips > 0]

    def set_blinds(self, small_blind: int, big_blind: int) -> None:
        self.small_blind, self.big_blind = small_blind, big_blind

    # ------------------------------------------------------------------ hand flow

    def start_hand(self) -> bool:
        self.hand_players = [p for p in self.players if p.chips > 0]
        if len(self.hand_players) < 2:
            return False
        for p in self.players:
            p.reset_for_hand()
        self.hand_number += 1
        self.deck.reset()
        self.deck.shuffle()
        self.board = []
        self.pot.reset()
        self.street = "preflop"
        self.history = []
        self._move_button()
        return True

    def _move_button(self) -> None:
        n = len(self.players)
        for step in range(1, n + 1):
            idx = (self.button_index + step) % n
            if self.players[idx].chips > 0:
                self.button_index = idx
                return

    def post_blinds(self) -> None:
        button = self.button_player
        if len(self.hand_players) == 2:
            sb, bb = button, self._next_after(button)  # heads-up: button posts SB
        else:
            sb = self._next_after(button)
            bb = self._next_after(sb)
        self.sb_player, self.bb_player = sb, bb
        for player, blind, kind, label in ((sb, self.small_blind, "post_sb", "small"),
                                           (bb, self.big_blind, "post_bb", "big")):
            paid = self._put_in(player, blind)
            self._record(player, kind, paid)
            self.ui.show_action(self, player, f"posts {label} blind {player.current_bet}")
        self.current_bet = self.big_blind
        self.last_raise_size = self.big_blind

    def deal_hole_cards(self) -> None:
        for p in self.hand_players:
            p.hole_cards = self.deck.deal(self.hole_card_count)

    def deal_community_cards(self, count: int) -> None:
        self.deck.deal(1)  # burn card
        self.board.extend(self.deck.deal(count))

    def _record(self, player: Player, kind: str, amount: int = 0) -> None:
        self.history.append(ActionRecord(self.street, player.name, kind, amount,
                                         player.current_bet, player.is_all_in))

    def _put_in(self, player: Player, amount: int) -> int:
        paid = player.bet(amount)
        self.pot.add_bet(player, paid)
        return paid

    def build_state(self, player: Player) -> GameState:
        to_call = max(0, self.current_bet - player.current_bet)
        in_hand = self.players_in_hand()
        others_can_act = any(p.is_active for p in in_hand if p is not player)
        reopened = self._acted_at.get(player, -1) < self._full_raise_count
        can_raise = (
            others_can_act
            and reopened
            and player.chips > to_call
        )
        # Position: 0 = acts first after the flop, 1 = acts last (the button)
        order = [p for p in self.seat_order_from_button() if not p.is_folded]
        position = order.index(player) / (len(order) - 1) if len(order) > 1 else 1.0
        min_raise_to = self.current_bet + max(self.last_raise_size, self.big_blind)
        return GameState(
            hole_cards=list(player.hole_cards),
            board=list(self.board),
            street=self.street,
            pot=self.pot.total,
            to_call=min(to_call, player.chips),
            current_bet=self.current_bet,
            player_bet=player.current_bet,
            stack=player.chips,
            min_raise_to=min_raise_to,
            max_raise_to=self.max_raise_to(player),
            can_raise=can_raise,
            big_blind=self.big_blind,
            num_opponents=len(in_hand) - 1,
            position=position,
            is_omaha=self.is_omaha,
            rng=self.rng,
        )

    def betting_round(self, round_name: str) -> None:
        self.street = round_name
        if round_name != "preflop":
            for p in self.hand_players:
                p.reset_for_round()
            self.current_bet = 0
            self.last_raise_size = self.big_blind
        self._full_raise_count = 0
        self._acted_at = {}

        if len(self.players_in_hand()) < 2:
            return
        actors = self.players_able_to_act()
        if not actors:
            return
        if len(actors) == 1 and actors[0].current_bet >= self.current_bet:
            return  # nobody left to bet against

        if round_name == "preflop":
            first = self._next_after(self.bb_player)
        else:
            first = self._next_after(self.button_player)
        order = self._rotate_from(first)

        needs_action = set(actors)
        i = 0
        while needs_action and len(self.players_in_hand()) > 1:
            player = order[i % len(order)]
            i += 1
            if player not in needs_action:
                continue
            needs_action.discard(player)
            if not player.is_active:
                continue

            self.ui.show_state(self)
            state = self.build_state(player)
            if player.is_human:
                action, amount = self.ui.get_human_action(self, player, state)
            else:
                self.ui.bot_thinking(self, player)
                action, amount = player.make_decision(state)
            reopened = self._apply_action(player, action, amount, state)
            self._acted_at[player] = self._full_raise_count

            if reopened:
                for p in self.hand_players:
                    if p is not player and p.is_active:
                        needs_action.add(p)

    def _apply_action(self, player: Player, action: Action, amount: int, state: GameState) -> bool:
        """Carry out an action. Returns True when the bet went up (others must act)."""
        to_call = self.current_bet - player.current_bet

        if action == Action.FOLD:
            player.fold()
            self._record(player, "fold")
            self.ui.show_action(self, player, "folds")
            return False

        if action == Action.ALL_IN:
            target = min(player.current_bet + player.chips, self.max_raise_to(player))
            if target <= self.current_bet or not state.can_raise:
                action = Action.CALL
            else:
                action, amount = Action.RAISE, target

        if action == Action.RAISE and (not state.can_raise or amount <= self.current_bet):
            action = Action.CALL

        if action in (Action.CHECK, Action.CALL):
            if to_call <= 0:
                self._record(player, "check")
                self.ui.show_action(self, player, "checks")
                return False
            paid = self._put_in(player, to_call)
            self._record(player, "call", paid)
            suffix = " and is all-in" if player.is_all_in else ""
            self.ui.show_action(self, player, f"calls {paid}{suffix}")
            return False

        # Raise (or opening bet) to a total of `amount`
        all_in_total = player.current_bet + player.chips
        target = max(amount, state.min_raise_to)
        target = min(target, self.max_raise_to(player), all_in_total)
        if target <= self.current_bet:
            return self._apply_action(player, Action.CALL, 0, state)
        increase = target - self.current_bet
        was_open = self.current_bet == 0
        paid = self._put_in(player, target - player.current_bet)
        self._record(player, "bet" if was_open else "raise", paid)
        if increase >= self.last_raise_size:
            self.last_raise_size = increase
            self._full_raise_count += 1
        self.current_bet = target
        verb = "bets" if was_open else "raises to"
        suffix = " (all-in)" if player.is_all_in else ""
        self.ui.show_action(self, player, f"{verb} {target}{suffix}")
        return True

    def _refund_uncalled(self) -> None:
        refund = self.pot.return_uncalled()
        if refund:
            player, amount = refund
            player.chips += amount
            player.current_bet -= min(amount, player.current_bet)
            self._record(player, "refund", amount)
            self.ui.show_action(self, player, f"gets {amount} uncalled back")

    def showdown(self) -> HandResult:
        result = HandResult(self.hand_number, board=list(self.board))
        self._refund_uncalled()
        result.pot_total = self.pot.total
        result.actions = list(self.history)
        result.players = [p.name for p in self.hand_players]
        result.hole_cards = {p.name: list(p.hole_cards) for p in self.hand_players}
        contenders = self.players_in_hand()
        if len(contenders) == 1:
            winner = contenders[0]
            result.winnings[winner] = self.pot.award_all(winner)
            self.ui.show_showdown(self, result)
            return result

        result.went_to_showdown = True
        scores = {}
        for p in self.seat_order_from_button():
            if p in contenders:
                scores[p] = self.evaluate(p)
                result.showdown.append(ShowdownEntry(p, scores[p], self.best_cards(p)))
        result.payouts = self.pot.distribute_pot(scores, self.seat_order_from_button())
        for payout in result.payouts:
            for p, amount in payout.amounts.items():
                result.winnings[p] = result.winnings.get(p, 0) + amount
        self.ui.show_showdown(self, result)
        return result

    def cleanup(self) -> None:
        for p in self.players:
            p.current_bet = 0
        self.current_bet = 0

    def play_hand(self) -> Optional[HandResult]:
        """Play one full hand. Returns None when fewer than two players have chips."""
        if not self.start_hand():
            return None
        self.post_blinds()
        self.deal_hole_cards()
        for street, count in STREETS:
            if street != "preflop":
                if len(self.players_in_hand()) < 2:
                    break
                for p in self.hand_players:
                    p.reset_for_round()  # bets are gathered into the pot before the deal
                self.street = street
                self.deal_community_cards(count)
                self.ui.show_state(self)
            self.betting_round(street)
        result = self.showdown()
        self.cleanup()
        return result
