"""Poker — entry point. Opens the game window, or the terminal UI with --terminal."""

from __future__ import annotations

import argparse
import random
import sys

from rich import box
from rich.panel import Panel
from rich.table import Table

from ai.profiles import PROFILES, Difficulty
from session import BOT_NAMES, MAX_BOTS, Settings, build_game, standings
from ui.terminal import TerminalUI

DIFFICULTY_KEYS = {"e": Difficulty.EASY, "m": Difficulty.MEDIUM, "h": Difficulty.HARD}


def configure(ui: TerminalUI) -> Settings:
    console = ui.console
    console.clear()
    console.print(Panel.fit(
        "[bold yellow]♠ ♥  TERMINAL POKER  ♦ ♣[/]\n[dim]Texas Hold'em · Omaha · three bot difficulties[/]",
        border_style="yellow", box=box.DOUBLE,
    ))

    variant = ui.ask_choice("Game variant", {
        "1": "Texas Hold'em (No-Limit)",
        "2": "Omaha Hold'em (Pot-Limit)",
    }, default="1")
    name = console.input("\nYour name [dim](default You)[/]: ").strip() or "You"
    stack = ui.ask_int("Starting stack", 1000, 100, 1_000_000)
    small_blind = ui.ask_int("Small blind", max(1, stack // 200), 1, stack // 4)
    big_blind = ui.ask_int("Big blind", small_blind * 2, small_blind, stack // 2)
    max_bots = MAX_BOTS["omaha" if variant == "2" else "holdem"]
    num_bots = ui.ask_int("Number of bots", min(3, max_bots), 1, max_bots)

    choices = {k: f"{d.value.title()} — {PROFILES[d].nickname}: {PROFILES[d].description}"
               for k, d in DIFFICULTY_KEYS.items()}
    choices["x"] = "Mixed — choose for each bot"
    level = ui.ask_choice("Bot difficulty", choices, default="m")
    if level == "x":
        difficulties = []
        for i in range(num_bots):
            key = ui.ask_choice(f"Difficulty for {BOT_NAMES[i]}",
                                {k: d.value.title() for k, d in DIFFICULTY_KEYS.items()}, default="m")
            difficulties.append(DIFFICULTY_KEYS[key])
    else:
        difficulties = [DIFFICULTY_KEYS[level]] * num_bots

    mode = ui.ask_choice("Session mode", {
        "c": "Cash game — fixed blinds, leave whenever you like",
        "t": "Tournament — blinds go up, last player standing wins",
    }, default="c")
    interval = ui.ask_int("Blinds double every N hands", 10, 1, 100) if mode == "t" else 0

    return Settings(
        variant="omaha" if variant == "2" else "holdem",
        player_name=name,
        starting_stack=stack,
        small_blind=small_blind,
        big_blind=big_blind,
        difficulties=difficulties,
        tournament=mode == "t",
        blind_interval=interval,
    )


def show_summary(ui: TerminalUI, game, settings: Settings) -> None:
    table = Table(title="Final standings", box=box.ROUNDED, header_style="bold")
    table.add_column("Player")
    table.add_column("Chips", justify="right")
    table.add_column("Result", justify="right")
    for name, chips, diff in standings(game, settings.starting_stack):
        style = "green" if diff > 0 else "red" if diff < 0 else ""
        table.add_row(name, f"{chips:,}", f"[{style}]{diff:+,}[/]" if style else "0")
    ui.console.print(table)
    ui.console.print(f"[dim]{game.hand_number} hands played.[/]")


def run_session(settings: Settings, ui: TerminalUI, rng: random.Random) -> None:
    game, human = build_game(settings, ui, rng)
    console = ui.console
    while True:
        result = game.play_hand()
        if result is None:
            break

        if human.chips == 0:
            console.print("\n[bold red]You are out of chips. Game over![/]")
            break
        others = [p for p in game.players if p is not human and p.chips > 0]
        if not others:
            console.print("\n[bold green]🏆 You won every chip at the table![/]")
            break

        if settings.tournament and game.hand_number % settings.blind_interval == 0:
            game.set_blinds(game.small_blind * 2, game.big_blind * 2)
            console.print(f"\n[bold magenta]Blinds go up: {game.small_blind}/{game.big_blind}[/]")

        prompt = "\n[dim]Enter = next hand, Q = quit[/] "
        if console.input(prompt).strip().lower() in ("q", "quit"):
            break
    show_summary(ui, game, settings)


def run_terminal() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # card suit symbols on Windows
    except (AttributeError, ValueError):
        pass
    ui = TerminalUI()
    rng = random.Random()
    try:
        settings = configure(ui)
        run_session(settings, ui, rng)
    except (KeyboardInterrupt, EOFError):
        ui.console.print("\n[dim]Goodbye![/]")


def main() -> None:
    parser = argparse.ArgumentParser(description="Texas Hold'em and Omaha poker against bots.")
    parser.add_argument("--terminal", action="store_true", help="play in the terminal instead of a window")
    args = parser.parse_args()
    if args.terminal:
        run_terminal()
    else:
        from ui.gui import run_gui
        run_gui()


if __name__ == "__main__":
    main()
