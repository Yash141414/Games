"""Rich-based terminal interface."""

from __future__ import annotations

import time
from collections import deque
from typing import TYPE_CHECKING, Optional, Sequence

from rich import box
from rich.align import Align
from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ai.strategy import GameState
from core.card import Card, Rank
from core.hand_eval import hand_name
from core.player import Action, BotPlayer, Player
from variants.base_game import GameUI, HandResult

if TYPE_CHECKING:
    from variants.base_game import BaseGame

STREET_LABELS = {"preflop": "Pre-Flop", "flop": "Flop", "turn": "Turn", "river": "River"}


# --------------------------------------------------------------------------- card art


def _rank_text(card: Card) -> str:
    return "10" if card.rank == Rank.TEN else card.rank.symbol


def card_lines(card: Optional[Card]) -> list[Text]:
    """Five lines of ASCII art for one card. ``None`` draws a face-down card."""
    if card is None:
        style = "bold blue"
        return [
            Text("┌─────┐", style=style),
            Text("│░░░░░│", style=style),
            Text("│░░░░░│", style=style),
            Text("│░░░░░│", style=style),
            Text("└─────┘", style=style),
        ]
    style = f"bold {card.color}"
    rank = _rank_text(card)
    suit = card.suit.symbol
    top = Text("│", style="white") + Text(f"{rank:<5}", style=style) + Text("│", style="white")
    mid = Text("│", style="white") + Text(f"  {suit}  ", style=style) + Text("│", style="white")
    bot = Text("│", style="white") + Text(f"{rank:>5}", style=style) + Text("│", style="white")
    return [
        Text("┌─────┐", style="white"),
        top,
        mid,
        bot,
        Text("└─────┘", style="white"),
    ]


def render_cards(cards: Sequence[Optional[Card]], placeholders: int = 0) -> Text:
    """Draw several cards side by side. ``placeholders`` adds empty slots."""
    blocks = [card_lines(c) for c in cards]
    for _ in range(placeholders):
        blocks.append([Text(line, style="grey37") for line in
                       ("┌ ─ ─ ┐", "       ", "│     │", "       ", "└ ─ ─ ┘")])
    if not blocks:
        return Text("")
    out = Text()
    for row in range(5):
        for i, block in enumerate(blocks):
            if i:
                out.append(" ")
            out.append_text(block[row])
        if row < 4:
            out.append("\n")
    return out


def short_cards(cards: Sequence[Card]) -> Text:
    """Compact coloured card list, e.g. A♠ K♥."""
    out = Text()
    for i, c in enumerate(cards):
        if i:
            out.append(" ")
        out.append(f"{_rank_text(c)}{c.suit.symbol}", style=f"bold {c.color}")
    return out


# --------------------------------------------------------------------------- UI


class TerminalUI(GameUI):
    def __init__(self, console: Optional[Console] = None, bot_delay: float = 0.6, reveal_all: bool = False):
        self.console = console or Console()
        self.bot_delay = bot_delay
        self.reveal_all = reveal_all
        self.log: deque[Text] = deque(maxlen=10)

    # ------------------------------------------------------------ layout pieces

    def _header(self, game: "BaseGame") -> Panel:
        title = Text()
        title.append(f"♠ ♥ {game.name} ♦ ♣", style="bold yellow")
        title.append(f"   {game.betting_label}", style="magenta")
        info = Text()
        info.append(f"Hand #{game.hand_number}", style="bold")
        info.append(f"   Blinds {game.small_blind}/{game.big_blind}", style="cyan")
        info.append(f"   Stage: {STREET_LABELS.get(game.street, game.street)}", style="bold green")
        return Panel(Group(Align.center(title), Align.center(info)), box=box.DOUBLE, border_style="yellow")

    def _board(self, game: "BaseGame") -> Panel:
        art = render_cards(game.board, placeholders=5 - len(game.board))
        pot_text = Text()
        pot_text.append("POT ", style="bold")
        pot_text.append(f"{game.pot.total:,}", style="bold yellow")
        anyone_all_in = any(p.is_all_in and not p.is_folded for p in game.hand_players)
        pots = game.pot.contested_pots() if anyone_all_in else []
        if len(pots) > 1:
            for i, p in enumerate(pots):
                label = "Main" if i == 0 else f"Side {i}"
                names = ", ".join(pl.name for pl in p.eligible_players)
                pot_text.append(f"\n{label}: {p.amount:,} ", style="yellow")
                pot_text.append(f"({names})", style="dim")
        body = Table.grid(padding=(0, 3))
        body.add_column()
        body.add_column(vertical="middle")
        body.add_row(art, pot_text)
        return Panel(body, title="[bold]Board[/]", border_style="green", box=box.ROUNDED)

    def _players(self, game: "BaseGame", reveal: Sequence[Player] = ()) -> Table:
        table = Table(box=box.SIMPLE_HEAVY, expand=True, header_style="bold white")
        table.add_column("", width=6)
        table.add_column("Player")
        table.add_column("Chips", justify="right")
        table.add_column("Bet", justify="right")
        table.add_column("Status")
        table.add_column("Cards")
        for p in game.players:
            markers = []
            if p is game.button_player:
                markers.append("[bold white on blue] D [/]")
            if p is game.sb_player:
                markers.append("[cyan]SB[/]")
            if p is game.bb_player:
                markers.append("[cyan]BB[/]")
            name = Text(p.name, style="bold green" if p.is_human else "white")
            if isinstance(p, BotPlayer):
                name.append(f" ({p.strategy.profile.nickname})", style="dim")
            in_this_hand = p in game.hand_players
            if not in_this_hand:
                status = Text("out", style="dim red")
            elif p.is_folded:
                status = Text("folded", style="dim")
            elif p.is_all_in:
                status = Text("ALL-IN", style="bold red")
            else:
                status = Text("active", style="green")
            if not in_this_hand or not p.hole_cards:
                cards = Text("")
            elif p.is_human or p in reveal or self.reveal_all:
                cards = short_cards(p.hole_cards)
            elif p.is_folded:
                cards = Text("")
            else:
                cards = Text("▒▒ " * len(p.hole_cards), style="blue")
            bet = f"{p.current_bet:,}" if p.current_bet else ""
            table.add_row(" ".join(markers), name, f"{p.chips:,}", bet, status, cards)
        return table

    def _log_panel(self) -> Panel:
        text = Text("\n").join(self.log) if self.log else Text("—", style="dim")
        return Panel(text, title="[bold]Action[/]", border_style="blue", box=box.ROUNDED)

    def _human_hand(self, game: "BaseGame") -> Optional[Panel]:
        human = next((p for p in game.hand_players if p.is_human and p.hole_cards), None)
        if human is None:
            return None
        body = [render_cards(human.hole_cards)]
        if len(game.board) >= 3 and not human.is_folded:
            score = game.evaluate(human)
            body.append(Text(f"\nYou have: {hand_name(score)}", style="bold green"))
        return Panel(Group(*body), title=f"[bold green]Your hand — {human.name}[/]",
                     border_style="green", box=box.ROUNDED)

    # ------------------------------------------------------------ GameUI hooks

    def show_state(self, game: "BaseGame", message: str = "") -> None:
        self.console.clear()
        self.console.print(self._header(game))
        self.console.print(self._board(game))
        self.console.print(self._players(game))
        self.console.print(self._log_panel())
        hand = self._human_hand(game)
        if hand is not None:
            self.console.print(hand)
        if message:
            self.console.print(message)

    def show_action(self, game: "BaseGame", player: Player, text: str) -> None:
        line = Text()
        line.append(player.name, style="bold green" if player.is_human else "bold")
        style = "red" if "fold" in text else "yellow" if ("raise" in text or "bets" in text or "all-in" in text) else ""
        line.append(f" {text}", style=style)
        self.log.append(line)
        if not player.is_human and "blind" not in text:
            self.console.print(Text("  » ") + line)
            time.sleep(self.bot_delay)

    def show_message(self, text: str) -> None:
        self.console.print(text)

    def bot_thinking(self, game: "BaseGame", player: Player) -> None:
        self.console.print(Text(f"  {player.name} is thinking...", style="dim italic"))

    def get_human_action(self, game: "BaseGame", player: Player, state: GameState) -> tuple[Action, int]:
        to_call = state.to_call
        options = Text()
        if to_call == 0:
            options.append("[C] Check", style="bold green")
        else:
            options.append(f"[C] Call {to_call:,}", style="bold green")
        if state.can_raise:
            low = min(state.min_raise_to, state.max_raise_to)
            word = "Bet" if state.current_bet == 0 else "Raise to"
            options.append(f"   [R] {word} <{low:,}-{state.max_raise_to:,}>", style="bold yellow")
        options.append("   [F] Fold", style="bold red")
        options.append("   [A] All-in", style="bold magenta")
        pot_odds = f"   (pot odds {state.pot_odds:.0%})" if to_call else ""
        self.console.print(Panel(options, title=f"Your move — stack {state.stack:,}{pot_odds}",
                                 border_style="green"))

        while True:
            raw = self.console.input("[bold green]> [/]").strip().lower()
            if not raw:
                continue
            cmd, _, arg = raw.partition(" ")
            if cmd in ("c", "call", "check", "k"):
                return (Action.CALL if to_call else Action.CHECK, 0)
            if cmd in ("f", "fold"):
                if to_call == 0:
                    confirm = self.console.input("You can check for free. Fold anyway? (y/N) ").strip().lower()
                    if confirm != "y":
                        continue
                return (Action.FOLD, 0)
            if cmd in ("a", "allin", "all-in"):
                if state.is_omaha and state.max_raise_to < state.all_in_total:
                    self.console.print(f"[yellow]Pot-Limit: all-in is capped at {state.max_raise_to:,}.[/]")
                return (Action.ALL_IN, 0)
            if cmd in ("r", "raise", "b", "bet"):
                if not state.can_raise:
                    self.console.print("[red]You cannot raise here — call, fold or all-in.[/]")
                    continue
                if not arg:
                    arg = self.console.input("Raise to how much? ").strip()
                try:
                    amount = int(arg.replace(",", ""))
                except ValueError:
                    self.console.print("[red]Enter a whole number, e.g. 'r 200'.[/]")
                    continue
                low = min(state.min_raise_to, state.max_raise_to)
                if amount < low or amount > state.max_raise_to:
                    self.console.print(f"[red]Raise must be between {low:,} and {state.max_raise_to:,}.[/]")
                    continue
                if amount >= state.all_in_total:
                    return (Action.ALL_IN, 0)
                return (Action.RAISE, amount)
            self.console.print("[red]Unknown command. Use C, R <amount>, F or A.[/]")

    def show_showdown(self, game: "BaseGame", result: HandResult) -> None:
        reveal = [e.player for e in result.showdown]
        self.console.clear()
        self.console.print(self._header(game))
        self.console.print(self._board(game))
        self.console.print(self._players(game, reveal=reveal))
        self.console.print(self._log_panel())

        lines = []
        if result.went_to_showdown:
            table = Table(box=box.SIMPLE, header_style="bold")
            table.add_column("Player")
            table.add_column("Hole cards")
            table.add_column("Best five")
            table.add_column("Hand")
            for entry in result.showdown:
                won = entry.player in result.winnings
                table.add_row(
                    Text(entry.player.name, style="bold yellow" if won else ""),
                    short_cards(entry.player.hole_cards),
                    short_cards(entry.best_cards),
                    Text(entry.description, style="bold" if won else "dim"),
                )
            lines.append(table)
            for payout in result.payouts:
                label = "Main pot" if payout.pot_index == 0 else f"Side pot {payout.pot_index}"
                winners = ", ".join(f"{p.name} (+{amt:,})" for p, amt in payout.amounts.items())
                split = " — split" if len(payout.winners) > 1 else ""
                lines.append(Text(f"{label} {payout.pot_amount:,} → {winners}{split}", style="bold yellow"))
        else:
            for p, amount in result.winnings.items():
                lines.append(Text(f"{p.name} wins {amount:,} — everyone else folded.", style="bold yellow"))
        self.console.print(Panel(Group(*lines), title="[bold]Showdown[/]" if result.went_to_showdown
                                 else "[bold]Hand over[/]", border_style="yellow", box=box.DOUBLE))
        self.log.clear()

    # ------------------------------------------------------------ menus

    def ask_int(self, prompt: str, default: int, low: int, high: int) -> int:
        while True:
            raw = self.console.input(f"{prompt} [dim]({low}-{high}, default {default})[/]: ").strip()
            if not raw:
                return default
            try:
                value = int(raw.replace(",", ""))
            except ValueError:
                self.console.print("[red]Please enter a whole number.[/]")
                continue
            if low <= value <= high:
                return value
            self.console.print(f"[red]Enter a number between {low} and {high}.[/]")

    def ask_choice(self, prompt: str, choices: dict[str, str], default: str) -> str:
        self.console.print(f"\n[bold]{prompt}[/]")
        for key, label in choices.items():
            self.console.print(f"  [cyan][{key}][/] {label}")
        while True:
            raw = self.console.input(f"Choice [dim](default {default})[/]: ").strip().lower() or default
            if raw in choices:
                return raw
            self.console.print("[red]Pick one of the listed options.[/]")
