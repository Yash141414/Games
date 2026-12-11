"""Graphical poker table in its own window, built with tkinter.

The game engine runs on a worker thread. It never touches tkinter: the
``GuiUI`` bridge sends read-only snapshots of the table to the window through
a queue, and waits on a second queue whenever it needs the human's decision.
The window compares each new snapshot with the one on screen and animates
the difference (cards dealt, chips moved, cards flipped) before showing it.
"""

from __future__ import annotations

import math
import queue
import random
import threading
import time
import tkinter as tk
import traceback
from dataclasses import dataclass, field
from tkinter import messagebox, ttk
from typing import Optional

from ai.coach import Advice, advise
from ai.profiles import Difficulty
from ai.strategy import GameState
from core.card import Card, Rank
from core.hand_eval import evaluate_best_hand, evaluate_omaha_hand, hand_name, short_hand_name
from core.player import Action, BotPlayer, Player
from core.stats import SessionStats
from session import BOT_NAMES, MAX_BOTS, Settings, build_game, standings
from ui.animation import Animator, Tween, ease_in_out, lerp
from variants.base_game import ActionRecord, BaseGame, GameUI, HandResult

FONT = "Segoe UI"
COLORS = {
    "bg": "#14181d",
    "panel": "#1d232a",
    "panel_light": "#2b333d",
    "text": "#e8eaed",
    "muted": "#8b949e",
    "felt": "#1d6e3f",
    "felt_line": "#2a8a52",
    "rail": "#5b3a1f",
    "rail_dark": "#3a2410",
    "gold": "#f5c542",
    "orange": "#ff9f43",
    "red": "#d64545",
    "green": "#3fb768",
    "blue": "#3d7be0",
    "purple": "#8e5bd6",
    "card_red": "#d32f2f",
    "card_black": "#1b1b1b",
    "card_back": "#27489a",
}
STREET_LABELS = {"preflop": "PRE-FLOP", "flop": "FLOP", "turn": "TURN", "river": "RIVER"}
STREET_NAMES = {"preflop": "before the flop", "flop": "on the flop", "turn": "on the turn", "river": "on the river"}
DIFFICULTY_NAMES = {d.value.title(): d for d in Difficulty}
# name -> (pause after each bot action in seconds, animation speed multiplier; 0 = no animation)
BOT_SPEEDS = {"Relaxed": (1.1, 1.3), "Normal": (0.7, 1.0), "Fast": (0.3, 0.6), "Instant": (0.0, 0.0)}
PLATE_W, PLATE_H = 160, 62


class SessionClosed(Exception):
    """Raised on the engine thread when the window has been closed."""


# --------------------------------------------------------------------------- snapshots


@dataclass
class SeatView:
    name: str
    nickname: str
    chips: int
    bet: int
    status: str  # "active", "folded", "all-in", "out"
    is_human: bool
    cards: list[Card]
    show_cards: bool
    is_button: bool
    is_sb: bool
    is_bb: bool
    hand_label: str = ""
    won: int = 0


@dataclass
class TableView:
    title: str
    hand_number: int
    blinds: tuple[int, int]
    street: str
    board: list[Card]
    pot: int
    side_pots: list[str]
    seats: list[SeatView]
    your_hand: str
    acting: Optional[str]
    hole_count: int
    showdown: bool = False
    pot_total: int = 0  # the pot being paid out at showdown


@dataclass
class Prompt:
    to_call: int
    pot: int
    current_bet: int
    stack: int
    min_raise_to: int
    max_raise_to: int
    can_raise: bool
    all_in_total: int
    pot_odds: float
    is_omaha: bool
    big_blind: int
    advice: Optional[Advice] = None


@dataclass
class ShowdownSummary:
    lines: list[str] = field(default_factory=list)
    you_won: int = 0


# --------------------------------------------------------------------------- engine bridge


class GuiUI(GameUI):
    """Lives on the engine thread and talks to the window through queues."""

    def __init__(self, bot_delay: float = 0.7, coach: bool = True):
        self.to_gui: queue.Queue = queue.Queue()
        self.from_gui: queue.Queue = queue.Queue()
        self.closed = threading.Event()
        self.bot_delay = bot_delay
        self.coach_enabled = coach  # flipped by the window's Coach toggle
        self.acting: Optional[str] = None
        self._board_seen = 0
        self._hand_seen = 0

    # ------------------------------------------------------------ plumbing

    def send(self, *message) -> None:
        if self.closed.is_set():
            raise SessionClosed
        self.to_gui.put(message)

    def wait_reply(self):
        while True:
            if self.closed.is_set():
                raise SessionClosed
            try:
                return self.from_gui.get(timeout=0.1)
            except queue.Empty:
                continue

    def pause(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.closed.is_set():
                raise SessionClosed
            time.sleep(0.03)

    # ------------------------------------------------------------ snapshots

    def snapshot(self, game: BaseGame, result: Optional[HandResult] = None) -> TableView:
        revealed = {e.player: e for e in result.showdown} if result else {}
        winnings = result.winnings if result else {}
        seats = []
        for p in game.players:
            if p not in game.hand_players:
                status = "out"
            elif p.is_folded:
                status = "folded"
            elif p.is_all_in:
                status = "all-in"
            else:
                status = "active"
            entry = revealed.get(p)
            seats.append(SeatView(
                name=p.name,
                nickname=p.strategy.profile.nickname if isinstance(p, BotPlayer) else "",
                chips=p.chips,
                bet=0 if result else p.current_bet,  # at showdown every bet is in the pot
                status=status,
                is_human=p.is_human,
                cards=list(p.hole_cards) if p in game.hand_players else [],
                show_cards=p.is_human or entry is not None,
                is_button=p is game.button_player,
                is_sb=p is game.sb_player,
                is_bb=p is game.bb_player,
                hand_label=short_hand_name(entry.score) if entry else "",
                won=winnings.get(p, 0),
            ))
        side_pots = []
        # Side pots only exist once someone is all-in; before that, uneven bets are just this round's calls
        anyone_all_in = any(p.is_all_in and not p.is_folded for p in game.hand_players)
        pots = game.pot.contested_pots() if anyone_all_in else []
        if len(pots) > 1:
            side_pots = [f"{'Main' if i == 0 else f'Side {i}'} {p.amount:,}" for i, p in enumerate(pots)]
        your_hand = ""
        human = next((p for p in game.hand_players if p.is_human), None)
        if human and human.hole_cards and len(game.board) >= 3 and not human.is_folded:
            your_hand = hand_name(game.evaluate(human))
        return TableView(
            title=f"{game.name} · {game.betting_label}",
            hand_number=game.hand_number,
            blinds=(game.small_blind, game.big_blind),
            street=game.street,
            board=list(game.board),
            pot=game.pot.total,
            side_pots=side_pots,
            seats=seats,
            your_hand=your_hand,
            acting=self.acting,
            hole_count=game.hole_card_count,
            showdown=result is not None,
            pot_total=result.pot_total if result else 0,
        )

    # ------------------------------------------------------------ GameUI hooks

    def show_state(self, game: BaseGame, message: str = "") -> None:
        if game.hand_number != self._hand_seen:
            self._hand_seen, self._board_seen = game.hand_number, 0
        self.send("state", self.snapshot(game))
        if len(game.board) > self._board_seen:
            self._board_seen = len(game.board)
            self.send("log", f"— {STREET_LABELS.get(game.street, game.street).title()}: "
                             f"{' '.join(str(c) for c in game.board)} —", "street")
            self.pause(self.bot_delay * 0.8)

    def show_action(self, game: BaseGame, player: Player, text: str) -> None:
        if "fold" in text:
            kind = "fold"
        elif any(w in text for w in ("raise", "bets", "all-in")):
            kind = "raise"
        else:
            kind = "action"
        if player.name == self.acting:
            self.acting = None
        self.send("log", f"{player.name} {second_person(player.name, text)}", kind)
        self.send("state", self.snapshot(game))
        if not player.is_human and "blind" not in text and "uncalled" not in text:
            self.pause(self.bot_delay)

    def show_message(self, text: str) -> None:
        self.send("log", text, "info")

    def bot_thinking(self, game: BaseGame, player: Player) -> None:
        self.acting = player.name
        self.send("state", self.snapshot(game))

    def get_human_action(self, game: BaseGame, player: Player, state: GameState) -> tuple[Action, int]:
        self.acting = player.name
        advice = advise(state, random.Random()) if self.coach_enabled else None
        prompt = Prompt(
            to_call=state.to_call, pot=state.pot, current_bet=state.current_bet, stack=state.stack,
            min_raise_to=state.min_raise_to, max_raise_to=state.max_raise_to,
            can_raise=state.can_raise, all_in_total=state.all_in_total,
            pot_odds=state.pot_odds, is_omaha=state.is_omaha, big_blind=state.big_blind,
            advice=advice,
        )
        self.send("prompt", self.snapshot(game), prompt)
        action = self.wait_reply()
        self.acting = None
        return action

    def show_showdown(self, game: BaseGame, result: HandResult) -> None:
        summary = ShowdownSummary()
        if result.went_to_showdown:
            by_player = {e.player: e for e in result.showdown}
            for payout in result.payouts:
                label = "Main pot" if payout.pot_index == 0 else f"Side pot {payout.pot_index}"
                winners = payout.winners
                hand = by_player[winners[0]].description if winners[0] in by_player else ""
                names = " & ".join(w.name for w in winners)
                verb = "split" if len(winners) > 1 else second_person(names, "wins")
                summary.lines.append(f"{names} {verb} the {label.lower()} ({payout.pot_amount:,}) with {hand}")
        else:
            for p, amount in result.winnings.items():
                summary.lines.append(f"{p.name} {second_person(p.name, 'wins')} {amount:,} — everyone else folded")
        summary.you_won = sum(a for p, a in result.winnings.items() if p.is_human)
        for line in summary.lines:
            self.send("log", line, "win")
        self.send("showdown", self.snapshot(game, result), summary)
        self.send("hand_record", result, game.is_omaha)

    def ask_continue(self, final: bool = False) -> str:
        self.send("between", final)
        return self.wait_reply()


def session_worker(settings: Settings, ui: GuiUI) -> None:
    """The game loop, run on its own thread."""
    try:
        game, human = build_game(settings, ui, random.Random())
        ui.send("log", f"Welcome to {game.name} ({game.betting_label}). Good luck!", "info")
        while True:
            result = game.play_hand()
            if result is None:
                break
            final = False
            if human.chips == 0:
                ui.send("log", "You are out of chips. Game over!", "bad")
                final = True
            elif not any(p.chips > 0 for p in game.players if p is not human):
                ui.send("log", "You won every chip at the table!", "good")
                final = True
            elif settings.tournament and game.hand_number % settings.blind_interval == 0:
                game.set_blinds(game.small_blind * 2, game.big_blind * 2)
                ui.send("log", f"Blinds go up to {game.small_blind}/{game.big_blind}", "info")
            if ui.ask_continue(final) == "quit" or final:
                break
        ui.send("game_over", standings(game, settings.starting_stack), game.hand_number)
    except SessionClosed:
        pass
    except Exception:  # surface engine bugs in the window instead of dying silently
        if not ui.closed.is_set():
            ui.to_gui.put(("error", traceback.format_exc()))


# --------------------------------------------------------------------------- drawing helpers


def rounded_rect(cv: tk.Canvas, x1, y1, x2, y2, r, **kw):
    r = max(1, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def draw_card(cv: tk.Canvas, cx: float, cy: float, w: float, h: float, card: Optional[Card],
              tags=("scene",)) -> None:
    """Draw a card centred on (cx, cy). ``None`` draws the back. Narrow widths are
    used mid-flip, so details are dropped when the card is too thin to show them."""
    if w < 2:
        return
    x1, y1, x2, y2 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    r = max(3, w * 0.12)
    rounded_rect(cv, x1 + 2, y1 + 3, x2 + 2, y2 + 3, r, fill="#0b0f12", outline="", tags=tags)
    if card is None:
        rounded_rect(cv, x1, y1, x2, y2, r, fill=COLORS["card_back"], outline="#ffffff", width=2, tags=tags)
        inset = min(w, h) * 0.12
        if w > inset * 3:
            rounded_rect(cv, x1 + inset, y1 + inset, x2 - inset, y2 - inset, r * 0.6,
                         fill="#2f58b8", outline="#9bb3e8", tags=tags)
        if w > h * 0.4:
            cv.create_text(cx, cy, text="♠", fill="#9bb3e8", font=(FONT, int(h * 0.28), "bold"), tags=tags)
        return
    color = COLORS["card_red"] if card.is_red else COLORS["card_black"]
    rounded_rect(cv, x1, y1, x2, y2, r, fill="#fbfbf8", outline="#b9b9b2", width=1, tags=tags)
    corners = w > h * 0.45
    if corners:
        rank = "10" if card.rank == Rank.TEN else card.rank.symbol
        small = max(8, int(h * 0.17))
        cv.create_text(x1 + w * 0.08, y1 + h * 0.04, text=rank, anchor="nw", fill=color,
                       font=(FONT, small, "bold"), tags=tags)
        cv.create_text(x1 + w * 0.1, y1 + h * 0.04 + small * 1.45, text=card.suit.symbol, anchor="nw",
                       fill=color, font=(FONT, int(small * 0.8)), tags=tags)
    if w > h * 0.25:
        cv.create_text(cx + (w * 0.08 if corners else 0), cy + h * 0.1, text=card.suit.symbol, fill=color,
                       font=(FONT, int(h * 0.36)), tags=tags)


def draw_chip(cv: tk.Canvas, x: float, y: float, r: float, color: str, tags=("scene",)) -> None:
    cv.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="#ffffff", width=2, tags=tags)
    cv.create_oval(x - r * 0.6, y - r * 0.6, x + r * 0.6, y + r * 0.6, outline="#ffffff", dash=(2, 2), tags=tags)


def lighten(hex_color: str, amount: float = 0.18) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    r, g, b = (int(c + (255 - c) * amount) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def _edge(ux: float, uy: float, half_w: float, half_h: float) -> float:
    """Distance from a box's centre to its edge in direction (ux, uy)."""
    ax, ay = abs(ux), abs(uy)
    return min(half_w / ax if ax > 1e-6 else math.inf, half_h / ay if ay > 1e-6 else math.inf)


def second_person(name: str, text: str) -> str:
    """'You raises to 30' -> 'You raise to 30' (only for a player named You)."""
    if name != "You":
        return text
    verb, _, rest = text.partition(" ")
    verb = {"is": "are", "wins": "win"}.get(verb, verb[:-1] if verb.endswith("s") else verb)
    return f"{verb} {rest}".strip().replace(" and is all-in", " and are all-in")


def describe_record(r: ActionRecord) -> str:
    suffix = " (all-in)" if r.all_in and r.kind in ("call", "bet", "raise") else ""
    text = {
        "post_sb": f"posts the small blind {r.amount:,}",
        "post_bb": f"posts the big blind {r.amount:,}",
        "fold": "folds",
        "check": "checks",
        "call": f"calls {r.amount:,}",
        "bet": f"bets {r.total:,}",
        "raise": f"raises to {r.total:,}",
        "refund": f"gets {r.amount:,} back (uncalled)",
    }.get(r.kind, r.kind)
    return text + suffix


# --------------------------------------------------------------------------- geometry


@dataclass
class SeatGeom:
    sx: float
    sy: float
    cw: float
    ch: float
    cards: list[tuple[float, float]]
    bet_with_cards: tuple[float, float]
    bet_without_cards: tuple[float, float]
    dealer: tuple[float, float]

    def bet_pos(self, has_cards: bool) -> tuple[float, float]:
        return self.bet_with_cards if has_cards else self.bet_without_cards


class Layout:
    """Where everything sits on a canvas of a given size."""

    def __init__(self, W: int, H: int, n_seats: int, hole_count: int):
        self.W, self.H, self.n, self.k = W, H, max(1, n_seats), hole_count
        self.cx, self.cy = W / 2, H * 0.46
        self.rx, self.ry = W * 0.36, H * 0.30
        self.cw = max(44, min(78, W * 0.056))
        self.ch = self.cw * 1.4
        self.gap = self.cw * 0.14
        self.board_total = 5 * self.cw + 4 * self.gap
        self.board_y = self.cy - self.ch * 0.15
        self.pot = (self.cx, self.board_y + self.ch / 2 + 22)
        self.pot_chip = (self.pot[0] - 52, self.pot[1])
        self.deck = (self.cx - self.board_total / 2 - self.gap * 2 - self.cw * 0.4, self.board_y)

    def slot(self, i: int) -> tuple[float, float]:
        return (self.cx - self.board_total / 2 + self.cw / 2 + i * (self.cw + self.gap), self.board_y)

    def seat(self, i: int, human: bool) -> SeatGeom:
        angle = math.radians(90 + i * 360 / self.n)
        sx = self.cx + (self.rx + 40) * math.cos(angle)
        sy = self.cy + (self.ry + 34) * math.sin(angle)
        dx, dy = self.cx - sx, self.cy - sy
        dist = math.hypot(dx, dy) or 1
        ux, uy = dx / dist, dy / dist  # towards the table centre
        tx, ty = -uy, ux
        cw = max(40, min(64, self.W * (0.048 if human else 0.036)))
        ch = cw * 1.4
        step = cw * (0.58 if self.k > 2 else 1.06)
        span = step * max(0, self.k - 1)
        plate_reach = _edge(ux, uy, PLATE_W / 2, PLATE_H / 2)
        cards_reach = _edge(ux, uy, (span + cw) / 2, ch / 2)
        card_dist = plate_reach + cards_reach + 6
        ccx, ccy = sx + ux * card_dist, sy + uy * card_dist
        side = _edge(tx, ty, PLATE_W / 2, PLATE_H / 2) + 16
        with_cards = card_dist + cards_reach + 20
        without = plate_reach + 22
        return SeatGeom(
            sx=sx, sy=sy, cw=cw, ch=ch,
            cards=[(ccx - span / 2 + j * step, ccy) for j in range(self.k)],
            bet_with_cards=(sx + ux * with_cards, sy + uy * with_cards),
            bet_without_cards=(sx + ux * without, sy + uy * without),
            dealer=(sx + ux * plate_reach * 0.6 + tx * side, sy + uy * plate_reach * 0.6 + ty * side),
        )


@dataclass
class Hide:
    """Things the static scene leaves out because an animation is drawing them."""

    board_from: int = 99
    seat_cards: set = field(default_factory=set)
    bets: set = field(default_factory=set)
    backs: set = field(default_factory=set)  # face-up cards still drawn face-down
    winners: bool = False  # hold back the winners' "+chips" until the pot arrives


# --------------------------------------------------------------------------- the window


class PokerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.ui: Optional[GuiUI] = None
        self.view: Optional[TableView] = None
        self.prompt: Optional[Prompt] = None
        self.hide = Hide()
        self.last_hand_logged = 0
        self.stats = SessionStats()
        self.last_result: Optional[tuple[HandResult, bool]] = None
        self.stats_win: Optional[tk.Toplevel] = None
        self.review_win: Optional[tk.Toplevel] = None
        self.leaving = False
        self.anim_scale = 1.0
        self.pulse_on = False
        self._lifted: set[int] = set()

        root.title("Poker")
        root.configure(bg=COLORS["bg"])
        width = min(1240, root.winfo_screenwidth() - 40)
        height = min(900, root.winfo_screenheight() - 90)  # leave room for the taskbar
        root.geometry(f"{width}x{height}+{(root.winfo_screenwidth() - width) // 2}+10")
        root.minsize(min(1040, width), min(700, height))
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._style()

        self.var_coach = tk.BooleanVar(value=True)
        self.var_anim = tk.BooleanVar(value=True)
        self.setup_frame = tk.Frame(root, bg=COLORS["bg"])
        self.table_frame = tk.Frame(root, bg=COLORS["bg"])
        self._build_setup()
        self._build_table()
        self.animator = Animator(self.canvas)
        self.show_setup()

        root.bind_all("<Key>", self.on_key)
        root.bind_all("<MouseWheel>", self.on_wheel)
        self.root.after(30, self.poll)
        self.root.after(500, self._pulse)

    # ------------------------------------------------------------ styling

    def _style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=COLORS["panel"], foreground=COLORS["text"], font=(FONT, 10))
        style.configure("TFrame", background=COLORS["panel"])
        style.configure("TLabel", background=COLORS["panel"], foreground=COLORS["text"])
        style.configure("Muted.TLabel", foreground=COLORS["muted"])
        for widget in ("TRadiobutton", "TCheckbutton"):
            style.configure(widget, background=COLORS["panel"], foreground=COLORS["text"],
                            indicatorbackground=COLORS["panel_light"], indicatorsize=14)
            style.map(widget, background=[("active", COLORS["panel"])],
                      indicatorbackground=[("selected", COLORS["gold"]), ("!selected", COLORS["panel_light"])])
        style.configure("TCombobox", fieldbackground=COLORS["panel_light"], background=COLORS["panel_light"],
                        foreground=COLORS["text"], arrowcolor=COLORS["text"])
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["panel_light"])],
                  foreground=[("readonly", COLORS["text"])])
        style.configure("TSpinbox", fieldbackground=COLORS["panel_light"], foreground=COLORS["text"],
                        arrowcolor=COLORS["text"], background=COLORS["panel_light"])
        style.configure("TEntry", fieldbackground=COLORS["panel_light"], foreground=COLORS["text"])
        style.configure("Treeview", background=COLORS["panel_light"], fieldbackground=COLORS["panel_light"],
                        foreground=COLORS["text"], rowheight=26)
        style.configure("Treeview.Heading", background=COLORS["panel"], foreground=COLORS["text"],
                        font=(FONT, 10, "bold"))
        self.root.option_add("*TCombobox*Listbox.background", COLORS["panel_light"])
        self.root.option_add("*TCombobox*Listbox.foreground", COLORS["text"])

    def button(self, parent, text, color, command, width=12, font_size=11) -> tk.Button:
        b = tk.Button(
            parent, text=text, command=command, bg=color, fg="white", activebackground=lighten(color, 0.3),
            activeforeground="white", disabledforeground="#6b7280", relief="flat", bd=0,
            font=(FONT, font_size, "bold"), width=width, pady=6, cursor="hand2",
        )
        b.base_color = color
        b.bind("<Enter>", lambda e: b.configure(bg=lighten(b.base_color)) if str(b["state"]) == "normal" else None)
        b.bind("<Leave>", lambda e: b.configure(bg=b.base_color))
        return b

    # ------------------------------------------------------------ setup screen

    def _build_setup(self) -> None:
        f = self.setup_frame
        tk.Label(f, text="♠ ♥  POKER  ♦ ♣", bg=COLORS["bg"], fg=COLORS["gold"],
                 font=(FONT, 30, "bold")).pack(pady=(24, 2))
        tk.Label(f, text="Texas Hold'em · Omaha · bots from Fish to Shark", bg=COLORS["bg"],
                 fg=COLORS["muted"], font=(FONT, 11)).pack(pady=(0, 14))

        card = ttk.Frame(f, padding=22)
        card.pack()
        self.var_variant = tk.StringVar(value="holdem")
        self.var_name = tk.StringVar(value="You")
        self.var_stack = tk.StringVar(value="1000")
        self.var_sb = tk.StringVar(value="5")
        self.var_bb = tk.StringVar(value="10")
        self.var_bots = tk.StringVar(value="3")
        self.var_mode = tk.StringVar(value="cash")
        self.var_interval = tk.StringVar(value="10")
        self.var_speed = tk.StringVar(value="Normal")

        def row(r, label, widget):
            ttk.Label(card, text=label, font=(FONT, 10, "bold")).grid(row=r, column=0, sticky="w", pady=5, padx=(0, 18))
            widget.grid(row=r, column=1, sticky="w", pady=5)

        variants = ttk.Frame(card)
        ttk.Radiobutton(variants, text="Texas Hold'em  (No-Limit)", value="holdem", variable=self.var_variant,
                        command=self._variant_changed).pack(side="left", padx=(0, 16))
        ttk.Radiobutton(variants, text="Omaha  (Pot-Limit)", value="omaha", variable=self.var_variant,
                        command=self._variant_changed).pack(side="left")
        row(0, "Game", variants)
        row(1, "Your name", ttk.Entry(card, textvariable=self.var_name, width=22))
        row(2, "Starting stack", ttk.Spinbox(card, from_=100, to=1_000_000, increment=100,
                                             textvariable=self.var_stack, width=10))
        blinds = ttk.Frame(card)
        ttk.Spinbox(blinds, from_=1, to=100_000, textvariable=self.var_sb, width=7).pack(side="left")
        ttk.Label(blinds, text="  /  ").pack(side="left")
        ttk.Spinbox(blinds, from_=1, to=200_000, textvariable=self.var_bb, width=7).pack(side="left")
        ttk.Label(blinds, text="   small / big", style="Muted.TLabel").pack(side="left")
        row(3, "Blinds", blinds)
        self.spin_bots = ttk.Spinbox(card, from_=1, to=MAX_BOTS["holdem"], textvariable=self.var_bots,
                                     width=5, command=self._rebuild_bot_rows)
        self.spin_bots.bind("<KeyRelease>", lambda e: self._rebuild_bot_rows())
        row(4, "Bots", self.spin_bots)

        set_all = ttk.Frame(card)
        ttk.Label(set_all, text="Set all:", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        for name, color in (("Easy", COLORS["green"]), ("Medium", COLORS["blue"]), ("Hard", COLORS["red"])):
            self.button(set_all, name, color, lambda n=name: self._set_all(n), width=8, font_size=9
                        ).pack(side="left", padx=3)
        row(5, "Difficulty", set_all)
        self.bot_rows = ttk.Frame(card)
        self.bot_rows.grid(row=6, column=1, sticky="w")
        self.bot_vars: list[tk.StringVar] = []

        mode = ttk.Frame(card)
        ttk.Radiobutton(mode, text="Cash game (fixed blinds)", value="cash", variable=self.var_mode,
                        command=self._mode_changed).pack(side="left", padx=(0, 16))
        ttk.Radiobutton(mode, text="Tournament (rising blinds)", value="tournament", variable=self.var_mode,
                        command=self._mode_changed).pack(side="left")
        row(7, "Mode", mode)
        interval = ttk.Frame(card)
        self.spin_interval = ttk.Spinbox(interval, from_=1, to=100, textvariable=self.var_interval, width=5)
        self.spin_interval.pack(side="left")
        ttk.Label(interval, text="  hands between blind doubling", style="Muted.TLabel").pack(side="left")
        row(8, "Blind level", interval)
        row(9, "Bot speed", ttk.Combobox(card, values=list(BOT_SPEEDS), textvariable=self.var_speed,
                                         state="readonly", width=10))
        extras = ttk.Frame(card)
        ttk.Checkbutton(extras, text="Coach tips (win chance, pot odds, hints)",
                        variable=self.var_coach).pack(anchor="w")
        ttk.Checkbutton(extras, text="Animations", variable=self.var_anim).pack(anchor="w", pady=(4, 0))
        row(10, "Extras", extras)

        self.button(f, "Deal me in  ▶", COLORS["green"], self.start_game, width=18, font_size=13).pack(pady=18)
        self._rebuild_bot_rows()
        self._mode_changed()

    def _variant_changed(self) -> None:
        limit = MAX_BOTS[self.var_variant.get()]
        self.spin_bots.configure(to=limit)
        if self._bot_count() > limit:
            self.var_bots.set(str(limit))
        self._rebuild_bot_rows()

    def _mode_changed(self) -> None:
        self.spin_interval.configure(state="normal" if self.var_mode.get() == "tournament" else "disabled")

    def _bot_count(self) -> int:
        try:
            return max(1, min(MAX_BOTS[self.var_variant.get()], int(self.var_bots.get())))
        except ValueError:
            return 1

    def _rebuild_bot_rows(self) -> None:
        count = self._bot_count()
        old = [v.get() for v in self.bot_vars]
        for child in self.bot_rows.winfo_children():
            child.destroy()
        self.bot_vars = []
        for i in range(count):
            var = tk.StringVar(value=old[i] if i < len(old) else "Medium")
            self.bot_vars.append(var)
            ttk.Label(self.bot_rows, text=BOT_NAMES[i], width=7).grid(row=i // 2, column=(i % 2) * 3, sticky="w")
            ttk.Combobox(self.bot_rows, values=list(DIFFICULTY_NAMES), textvariable=var, state="readonly",
                         width=8).grid(row=i // 2, column=(i % 2) * 3 + 1, sticky="w", pady=2)
            ttk.Label(self.bot_rows, text="", width=3).grid(row=i // 2, column=(i % 2) * 3 + 2)

    def _set_all(self, name: str) -> None:
        for var in self.bot_vars:
            var.set(name)

    def start_game(self) -> None:
        try:
            stack = int(self.var_stack.get().replace(",", ""))
            sb = int(self.var_sb.get().replace(",", ""))
            bb = int(self.var_bb.get().replace(",", ""))
            interval = int(self.var_interval.get() or 10)
        except ValueError:
            messagebox.showerror("Poker", "Stack, blinds and blind level must be whole numbers.")
            return
        name = self.var_name.get().strip()[:14] or "You"
        problems = []
        if stack < 100:
            problems.append("Starting stack must be at least 100.")
        if sb < 1 or bb < sb:
            problems.append("Blinds must be positive, and the big blind at least the small blind.")
        elif bb * 4 > stack:
            problems.append("The big blind can be at most a quarter of the starting stack.")
        if self.var_mode.get() == "tournament" and interval < 1:
            problems.append("Blind level must be at least 1 hand.")
        if name.lower() in (n.lower() for n in BOT_NAMES):
            problems.append(f"'{name}' is one of the bots' names — please pick another.")
        if problems:
            messagebox.showerror("Poker", "\n".join(problems))
            return
        self._rebuild_bot_rows()
        settings = Settings(
            variant=self.var_variant.get(),
            player_name=name,
            starting_stack=stack,
            small_blind=sb,
            big_blind=bb,
            difficulties=[DIFFICULTY_NAMES[v.get()] for v in self.bot_vars],
            tournament=self.var_mode.get() == "tournament",
            blind_interval=interval,
        )
        delay, self.anim_scale = BOT_SPEEDS.get(self.var_speed.get(), (0.7, 1.0))
        self.ui = GuiUI(bot_delay=delay, coach=self.var_coach.get())
        self.view, self.prompt, self.last_hand_logged = None, None, 0
        self.stats, self.last_result, self.leaving = SessionStats(), None, False
        self.hide = Hide()
        self.animator.cancel()
        self.clear_log()
        self._refresh_toggles()
        self.update_coach(None)
        self.set_controls("waiting")
        self.show_table()
        threading.Thread(target=session_worker, args=(settings, self.ui), daemon=True).start()

    def show_setup(self) -> None:
        self.table_frame.pack_forget()
        self.setup_frame.pack(fill="both", expand=True)

    def show_table(self) -> None:
        self.setup_frame.pack_forget()
        self.table_frame.pack(fill="both", expand=True)

    # ------------------------------------------------------------ table screen

    def _build_table(self) -> None:
        f = self.table_frame

        toolbar = tk.Frame(f, bg=COLORS["bg"])
        toolbar.pack(fill="x", padx=10, pady=(8, 0))
        small = dict(width=0, font_size=9)
        self.button(toolbar, "  Stats (S)  ", COLORS["panel_light"], self.open_stats, **small).pack(side="left", padx=3)
        self.button(toolbar, "  Last hand (L)  ", COLORS["panel_light"], self.open_review, **small
                    ).pack(side="left", padx=3)
        self.btn_coach_toggle = self.button(toolbar, "", COLORS["panel_light"], self.toggle_coach, **small)
        self.btn_coach_toggle.pack(side="left", padx=3)
        self.btn_anim_toggle = self.button(toolbar, "", COLORS["panel_light"], self.toggle_anim, **small)
        self.btn_anim_toggle.pack(side="left", padx=3)
        self.button(toolbar, "  Leave table  ", COLORS["panel_light"], self.on_leave, **small).pack(side="right", padx=3)

        self.canvas = tk.Canvas(f, bg=COLORS["bg"], highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        for j in range(4):
            self.canvas.tag_bind(f"hc{j}", "<Enter>", lambda e, j=j: self._lift(j, True))
            self.canvas.tag_bind(f"hc{j}", "<Leave>", lambda e, j=j: self._lift(j, False))

        bottom = tk.Frame(f, bg=COLORS["panel"], height=214)
        bottom.pack(fill="x")
        bottom.grid_propagate(False)
        bottom.columnconfigure(0, weight=1)
        bottom.rowconfigure(0, weight=1)

        # Column 0: controls
        controls = tk.Frame(bottom, bg=COLORS["panel"])
        controls.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=10)
        self.info = tk.Label(controls, text="", bg=COLORS["panel"], fg=COLORS["text"],
                             font=(FONT, 10), anchor="w", justify="left", wraplength=560)
        self.info.pack(fill="x")

        self.action_row = tk.Frame(controls, bg=COLORS["panel"])
        self.btn_fold = self.button(self.action_row, "Fold  (F)", COLORS["red"], self.on_fold, width=10)
        self.btn_call = self.button(self.action_row, "Check  (C)", COLORS["green"], self.on_call, width=15)
        self.btn_allin = self.button(self.action_row, "All-in  (A)", COLORS["purple"], self.on_allin, width=15)
        for b in (self.btn_fold, self.btn_call, self.btn_allin):
            b.pack(side="left", padx=(0, 8))

        self.raise_row = tk.Frame(controls, bg=COLORS["panel"])
        self.quick_buttons = []
        for label, fn in (("Min", self.quick_min), ("½ Pot", self.quick_half), ("Pot", self.quick_pot)):
            b = self.button(self.raise_row, label, COLORS["panel_light"], fn, width=5, font_size=9)
            b.pack(side="left", padx=(0, 5))
            self.quick_buttons.append(b)
        self.raise_var = tk.IntVar(value=0)
        self.raise_scale = tk.Scale(
            self.raise_row, from_=0, to=100, orient="horizontal", variable=self.raise_var, showvalue=False,
            length=170, width=14, sliderlength=26, bg=COLORS["gold"], fg=COLORS["text"],
            troughcolor="#3a4350", highlightthickness=0, bd=0, sliderrelief="flat",
            activebackground="#ffd966", command=lambda v: self._sync_raise_entry(),
        )
        self.raise_scale.pack(side="left", padx=6)
        self.raise_entry = tk.Entry(self.raise_row, width=8, bg=COLORS["panel_light"], fg=COLORS["text"],
                                    insertbackground=COLORS["text"], relief="flat", font=(FONT, 11),
                                    justify="center")
        self.raise_entry.pack(side="left", padx=6, ipady=4)
        self.raise_entry.bind("<Return>", lambda e: self.on_raise())
        self.btn_raise = self.button(self.raise_row, "Raise  (R)", COLORS["gold"], self.on_raise, width=13)
        self.btn_raise.configure(fg="#1b1b1b", activeforeground="#1b1b1b")
        self.btn_raise.pack(side="left", padx=6)
        tk.Label(controls, text="Tip: mouse wheel or ↑/↓ changes the raise by one big blind",
                 bg=COLORS["panel"], fg="#5d6670", font=(FONT, 8)).pack(side="bottom", anchor="w")

        self.between_row = tk.Frame(controls, bg=COLORS["panel"])
        self.result_label = tk.Label(self.between_row, text="", bg=COLORS["panel"], fg=COLORS["gold"],
                                     font=(FONT, 10, "bold"), anchor="w", justify="left", wraplength=560)
        self.result_label.pack(fill="x", pady=(0, 8))
        btns = tk.Frame(self.between_row, bg=COLORS["panel"])
        btns.pack(fill="x")
        self.btn_next = self.button(btns, "Next hand  ▶  (Enter)", COLORS["green"], self.on_next, width=19)
        self.btn_next.pack(side="left", padx=(0, 8))
        self.btn_review = self.button(btns, "Review hand (L)", COLORS["blue"], self.open_review, width=14)
        self.btn_review.pack(side="left", padx=(0, 8))
        self.btn_quit = self.button(btns, "Leave table", COLORS["panel_light"], self.on_quit, width=11)
        self.btn_quit.pack(side="left")

        # Column 1: coach
        coach = tk.Frame(bottom, bg=COLORS["panel"], width=300)
        coach.grid(row=0, column=1, sticky="ns", padx=8, pady=10)
        coach.pack_propagate(False)
        tk.Label(coach, text="COACH", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(FONT, 9, "bold")).pack(anchor="w")
        self.meter = tk.Canvas(coach, width=290, height=40, bg=COLORS["panel"], highlightthickness=0)
        self.meter.pack(anchor="w", pady=(2, 2))
        self.coach_text = tk.Label(coach, text="", bg=COLORS["panel"], fg=COLORS["text"], font=(FONT, 9),
                                   wraplength=290, justify="left", anchor="w")
        self.coach_text.pack(anchor="w", fill="x")
        self.coach_start = tk.Label(coach, text="", bg=COLORS["panel"], fg=COLORS["muted"], font=(FONT, 9),
                                    wraplength=290, justify="left", anchor="w")
        self.coach_start.pack(anchor="w", fill="x")
        hint_row = tk.Frame(coach, bg=COLORS["panel"])
        hint_row.pack(anchor="w", fill="x", pady=(4, 0))
        self.btn_hint = self.button(hint_row, "Hint (H)", COLORS["blue"], self.show_hint, width=8, font_size=9)
        self.btn_hint.pack(side="left")
        self.hint_label = tk.Label(hint_row, text="", bg=COLORS["panel"], fg=COLORS["gold"],
                                   font=(FONT, 9, "bold"), wraplength=200, justify="left")
        self.hint_label.pack(side="left", padx=8)

        # Column 2: hand history
        log_frame = tk.Frame(bottom, bg=COLORS["panel"])
        log_frame.grid(row=0, column=2, sticky="ns", padx=(8, 12), pady=10)
        tk.Label(log_frame, text="HAND HISTORY", bg=COLORS["panel"], fg=COLORS["muted"],
                 font=(FONT, 9, "bold")).pack(anchor="w")
        self.log = tk.Text(log_frame, width=36, bg=COLORS["bg"], fg=COLORS["text"], relief="flat",
                           font=(FONT, 9), wrap="word", state="disabled", padx=8, pady=6)
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="y")
        for tag, color in (("fold", COLORS["muted"]), ("raise", COLORS["gold"]), ("win", COLORS["green"]),
                           ("info", "#7fb3ff"), ("bad", COLORS["red"]), ("good", COLORS["green"]),
                           ("street", "#c9a0ff"), ("hand", COLORS["gold"]), ("action", COLORS["text"])):
            self.log.tag_configure(tag, foreground=color)
        self.log.tag_configure("hand", font=(FONT, 9, "bold"))
        self.log.tag_configure("win", font=(FONT, 9, "bold"))

    # ------------------------------------------------------------ toggles

    def _refresh_toggles(self) -> None:
        self.btn_coach_toggle.configure(text=f"  Coach: {'on' if self.var_coach.get() else 'off'}  ")
        self.btn_anim_toggle.configure(text=f"  Animations: {'on' if self.var_anim.get() else 'off'}  ")

    def toggle_coach(self) -> None:
        self.var_coach.set(not self.var_coach.get())
        if self.ui is not None:
            self.ui.coach_enabled = self.var_coach.get()
        self._refresh_toggles()
        self.update_coach(self.prompt.advice if self.prompt else None)

    def toggle_anim(self) -> None:
        self.var_anim.set(not self.var_anim.get())
        self._refresh_toggles()
        if not self.var_anim.get() and self.animator.busy:
            self.animator.cancel()
            self._animation_done()

    def animations_enabled(self) -> bool:
        return self.var_anim.get() and self.anim_scale > 0

    # ------------------------------------------------------------ log

    def clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def add_log(self, text: str, tag: str = "action") -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.configure(state="disabled")
        self.log.see("end")

    # ------------------------------------------------------------ controls

    def set_controls(self, mode: str) -> None:
        """mode: 'waiting' (bots acting), 'prompt' (your turn) or 'between' (hand over)."""
        for row in (self.action_row, self.raise_row, self.between_row):
            row.pack_forget()
        if mode == "between":
            self.between_row.pack(fill="x", pady=(8, 0))
            self.btn_review.configure(state="normal" if self.last_result else "disabled")
            self.btn_hint.configure(state="disabled")
            self.btn_next.focus_set()
            return
        self.action_row.pack(fill="x", pady=(10, 6))
        self.raise_row.pack(fill="x")
        enabled = mode == "prompt"
        state = "normal" if enabled else "disabled"
        for b in (self.btn_fold, self.btn_call):
            b.configure(state=state, bg=b.base_color)
        can_raise = enabled and self.prompt is not None and self.prompt.can_raise
        for b in [self.btn_raise, self.btn_allin, *self.quick_buttons]:
            b.configure(state="normal" if can_raise else "disabled", bg=b.base_color)
        self.raise_scale.configure(state="normal" if can_raise else "disabled")
        self.raise_entry.configure(state="normal" if can_raise else "disabled")
        has_advice = enabled and self.prompt is not None and self.prompt.advice is not None
        self.btn_hint.configure(state="normal" if has_advice else "disabled")
        if not enabled:
            self.info.configure(text="Waiting for the other players…", fg=COLORS["muted"])

    def show_prompt(self, p: Prompt) -> None:
        self.prompt = p
        if self.leaving:  # the player asked to leave: give up this hand and go
            self.reply(Action.CHECK if p.to_call == 0 else Action.FOLD)
            return
        self.btn_call.configure(text="Check  (C)" if p.to_call == 0 else
                                (f"Call {p.to_call:,}  (C)" if p.to_call < p.stack else f"Call all-in {p.to_call:,}"))
        low = min(p.min_raise_to, p.max_raise_to)
        if p.can_raise:
            self.raise_scale.configure(from_=low, to=p.max_raise_to, resolution=1)
            self._set_raise(low)
            word = "Bet" if p.current_bet == 0 else "Raise to"
            self.btn_raise.configure(text=f"{word}  (R)")
            if p.is_omaha and p.max_raise_to < p.all_in_total:
                self.btn_allin.configure(text=f"Pot  {p.max_raise_to:,}  (A)")
            else:
                self.btn_allin.configure(text=f"All-in  {p.all_in_total:,}  (A)")
        parts = [f"Your turn  ·  Pot {p.pot:,}", f"Stack {p.stack:,}"]
        if p.to_call:
            parts.insert(1, f"To call {p.to_call:,}")
        if self.view and self.view.your_hand:
            parts.append(f"You have: {self.view.your_hand}")
        self.info.configure(text="   ·   ".join(parts), fg=COLORS["text"])
        self.update_coach(p.advice)
        self.set_controls("prompt")

    def _set_raise(self, value: int) -> None:
        self.raise_var.set(value)
        self._sync_raise_entry()

    def _sync_raise_entry(self) -> None:
        self.raise_entry.configure(state="normal")
        self.raise_entry.delete(0, "end")
        self.raise_entry.insert(0, f"{self.raise_var.get():,}")

    def _clamp(self, value: float) -> int:
        p = self.prompt
        return int(max(min(p.min_raise_to, p.max_raise_to), min(p.max_raise_to, value)))

    def quick_min(self) -> None:
        self._set_raise(self._clamp(self.prompt.min_raise_to))

    def quick_half(self) -> None:
        p = self.prompt
        self._set_raise(self._clamp(p.current_bet + (p.pot + p.to_call) / 2))

    def quick_pot(self) -> None:
        p = self.prompt
        self._set_raise(self._clamp(p.current_bet + p.pot + p.to_call))

    def nudge_raise(self, steps: int) -> None:
        p = self.prompt
        if p is None or not p.can_raise:
            return
        self._set_raise(self._clamp(self.raise_var.get() + steps * p.big_blind))

    def reply(self, action: Action, amount: int = 0) -> None:
        if self.ui is None or self.prompt is None:
            return
        self.prompt = None
        self.hint_label.configure(text="")
        self.set_controls("waiting")
        self.ui.from_gui.put((action, amount))

    def on_fold(self) -> None:
        if self.prompt is None:
            return
        if self.prompt.to_call == 0 and not messagebox.askyesno(
                "Fold?", "You can check for free. Fold anyway?", parent=self.root):
            return
        self.reply(Action.FOLD)

    def on_call(self) -> None:
        if self.prompt is not None:
            self.reply(Action.CALL if self.prompt.to_call else Action.CHECK)

    def on_allin(self) -> None:
        if self.prompt is not None and self.prompt.can_raise:
            self.reply(Action.ALL_IN)

    def on_raise(self) -> None:
        p = self.prompt
        if p is None or not p.can_raise:
            return
        try:
            amount = int(self.raise_entry.get().replace(",", "").strip())
        except ValueError:
            messagebox.showerror("Raise", "Enter a whole number.", parent=self.root)
            return
        low = min(p.min_raise_to, p.max_raise_to)
        if not low <= amount <= p.max_raise_to:
            messagebox.showerror("Raise", f"Raise must be between {low:,} and {p.max_raise_to:,}.",
                                 parent=self.root)
            return
        self.reply(Action.ALL_IN if amount >= p.all_in_total else Action.RAISE, amount)

    def on_next(self) -> None:
        if self.ui is not None:
            self.set_controls("waiting")
            self.ui.from_gui.put("next")

    def on_quit(self) -> None:
        if self.ui is not None:
            self.set_controls("waiting")
            self.ui.from_gui.put("quit")

    def on_leave(self) -> None:
        if self.ui is None or self.leaving:
            return
        if not messagebox.askyesno("Leave table", "Leave the table? Your current hand will be folded.",
                                   parent=self.root):
            return
        self.leaving = True
        if self.prompt is not None:
            self.reply(Action.CHECK if self.prompt.to_call == 0 else Action.FOLD)
        elif self.between_row.winfo_ismapped():
            self.on_quit()

    def on_key(self, event) -> None:
        if not self.table_frame.winfo_ismapped() or isinstance(event.widget, (tk.Entry, ttk.Entry)):
            return
        try:
            if event.widget.winfo_toplevel() is not self.root:
                return
        except (AttributeError, tk.TclError):
            return
        key = event.keysym.lower()
        if key == "s":
            self.open_stats()
        elif key == "l":
            self.open_review()
        elif self.prompt is not None:
            if key == "f":
                self.on_fold()
            elif key in ("c", "k", "space"):
                self.on_call()
            elif key == "a":
                self.on_allin()
            elif key == "r":
                self.on_raise()
            elif key == "h":
                self.show_hint()
            elif key == "up":
                self.nudge_raise(1)
            elif key == "down":
                self.nudge_raise(-1)
        elif key in ("return", "space") and self.between_row.winfo_ismapped():
            self.on_next()

    def on_wheel(self, event) -> None:
        if self.prompt is not None and self.table_frame.winfo_ismapped():
            self.nudge_raise(1 if event.delta > 0 else -1)

    # ------------------------------------------------------------ coach panel

    def update_coach(self, advice: Optional[Advice]) -> None:
        m = self.meter
        m.delete("all")
        self.hint_label.configure(text="")
        width = 288
        if not self.var_coach.get():
            self.coach_text.configure(text="The coach is switched off. Turn it on from the toolbar.",
                                      fg=COLORS["muted"])
            self.coach_start.configure(text="")
            return
        if advice is None:
            text = ("The coach will weigh in on your turn." if self.prompt is None
                    else "The coach joins in from your next decision.")
            self.coach_text.configure(text=text, fg=COLORS["muted"])
            self.coach_start.configure(text="")
            m.create_text(0, 10, anchor="w", text="Win chance  —", fill=COLORS["muted"], font=(FONT, 9, "bold"))
            m.create_rectangle(0, 22, width, 34, fill=COLORS["panel_light"], outline="")
            return
        good = advice.equity >= advice.needed if advice.needed else advice.equity >= 0.35
        color = COLORS["green"] if good else COLORS["red"]
        m.create_text(0, 10, anchor="w", text=f"Win chance  ~{advice.equity:.0%}", fill=color,
                      font=(FONT, 10, "bold"))
        m.create_rectangle(0, 22, width, 34, fill=COLORS["panel_light"], outline="")
        m.create_rectangle(0, 22, max(2, width * advice.equity), 34, fill=color, outline="")
        if advice.needed:
            x = width * advice.needed
            m.create_line(x, 18, x, 38, fill="white", width=2)
            m.create_text(width, 10, anchor="e", text=f"need {advice.needed:.0%} to call",
                          fill=COLORS["muted"], font=(FONT, 8, "bold"))
        self.coach_text.configure(text=advice.verdict, fg=COLORS["text"])
        self.coach_start.configure(text=advice.starting_hand)

    def show_hint(self) -> None:
        p = self.prompt
        if p is None or p.advice is None:
            return
        self.hint_label.configure(text=p.advice.hint)
        if p.advice.hint_action == Action.RAISE and p.can_raise:
            self._set_raise(self._clamp(p.advice.hint_amount))
        target = {Action.FOLD: self.btn_fold, Action.CHECK: self.btn_call, Action.CALL: self.btn_call,
                  Action.RAISE: self.btn_raise, Action.ALL_IN: self.btn_allin}.get(p.advice.hint_action)
        if target is not None:
            self._flash(target, 6)

    def _flash(self, button: tk.Button, times: int) -> None:
        if times <= 0 or self.prompt is None:
            button.configure(bg=button.base_color)
            return
        button.configure(bg=lighten(button.base_color, 0.45) if times % 2 == 0 else button.base_color)
        self.root.after(160, lambda: self._flash(button, times - 1))

    # ------------------------------------------------------------ queue polling

    def poll(self) -> None:
        try:
            while self.ui is not None and not self.animator.busy:
                message = self.ui.to_gui.get_nowait()
                self.handle(message)
        except queue.Empty:
            pass
        self.root.after(30, self.poll)

    def handle(self, message) -> None:
        kind = message[0]
        if kind == "state":
            self.present(message[1])
        elif kind == "log":
            self.add_log(message[1], message[2])
        elif kind == "prompt":
            self.present(message[1])
            self.show_prompt(message[2])
        elif kind == "showdown":
            view, summary = message[1], message[2]
            self.present(view)
            self.prompt = None
            self.update_coach(None)
            self.result_label.configure(text="\n".join(summary.lines))
            self.info.configure(text="You won {:,} this hand!".format(summary.you_won) if summary.you_won
                                else "Hand complete.", fg=COLORS["green"] if summary.you_won else COLORS["muted"])
        elif kind == "hand_record":
            result, is_omaha = message[1], message[2]
            self.stats.record_hand(result)
            self.last_result = (result, is_omaha)
            self.refresh_stats()
            if self.review_win is not None and self.review_win.winfo_exists():
                self.open_review()
        elif kind == "between":
            final = message[1]
            if self.leaving and not final:
                self.on_quit()
                return
            self.btn_next.configure(text="See results  ▶" if final else "Next hand  ▶  (Enter)")
            self.btn_quit.configure(state="disabled" if final else "normal")
            self.set_controls("between")
        elif kind == "game_over":
            self.show_game_over(message[1], message[2])
        elif kind == "error":
            messagebox.showerror("Poker crashed", message[1], parent=self.root)
            self.show_setup()

    # ------------------------------------------------------------ animation planning

    def present(self, view: TableView) -> None:
        if view.hand_number != self.last_hand_logged and view.hand_number:
            self.last_hand_logged = view.hand_number
            self.add_log(f"━━ Hand #{view.hand_number} · blinds {view.blinds[0]}/{view.blinds[1]} ━━", "hand")
        old, self.view = self.view, view
        if old is None or old.hand_number != view.hand_number:
            self._lifted.clear()
        steps: list[list[Tween]] = []
        if old is not None and self.animations_enabled() and len(old.seats) == len(view.seats) \
                and self.canvas.winfo_width() > 50:
            steps = self.plan_animation(old, view)
        if not steps:
            self.hide = Hide()
            self.redraw()
            return
        self.redraw()
        self.animator.play(steps, on_done=self._animation_done)

    def _animation_done(self) -> None:
        self.hide = Hide()
        self.redraw()

    def plan_animation(self, old: TableView, new: TableView) -> list[list[Tween]]:
        """Compare two snapshots, set ``self.hide`` and return the animation steps."""
        L = Layout(self.canvas.winfo_width(), self.canvas.winfo_height(), len(new.seats), new.hole_count)
        s = 1 / self.anim_scale  # bigger = slower
        same = old.hand_number == new.hand_number
        hide = Hide()
        chips_step: list[Tween] = []
        deal_seats: list[int] = []

        for i, (o, n) in enumerate(zip(old.seats, new.seats)):
            if n.status == "out":
                continue
            g = L.seat(i, n.is_human)
            o_bet = o.bet if same else 0
            o_cards = o.cards if same else []
            if n.bet > o_bet:
                end = g.bet_pos(bool(n.cards) and n.status != "folded")
                color = COLORS["red"] if n.status == "all-in" else COLORS["blue"]
                chips_step.append(self._chip_tween((g.sx, g.sy), (end[0] - 18, end[1]), color, 260 * s, hold=True))
                hide.bets.add(i)
            elif same and o.bet > 0 and n.bet == 0:
                start = g.bet_pos(bool(o.cards) and o.status != "folded")
                chips_step.append(self._chip_tween((start[0] - 18, start[1]), L.pot_chip, COLORS["blue"],
                                                   320 * s, hold=False))
            if n.cards and not o_cards:
                deal_seats.append(i)
                hide.seat_cards.add(i)
            if same and o.status in ("active", "all-in") and n.status == "folded" and o.cards:
                chips_step.extend(self._fold_tweens(g, o, L, 300 * s))

        steps: list[list[Tween]] = []
        if chips_step:
            steps.append(chips_step)

        # Dealing hole cards: one card per player per pass, starting left of the button
        if deal_seats:
            button = next((i for i, seat in enumerate(new.seats) if seat.is_button), 0)
            n_seats = len(new.seats)
            order = sorted(deal_seats, key=lambda i: (i - button - 1) % n_seats)
            tweens = []
            for r in range(new.hole_count):
                for j, i in enumerate(order):
                    g = L.seat(i, new.seats[i].is_human)
                    delay = (r * len(order) + j) * 70 * s
                    tweens.append(self._fly_tween(L.deck, g.cards[r], g.cw, g.ch, 230 * s, delay))
            steps.append(tweens)

        # Board cards: slide out of the deck, then flip face up
        first_new = len(old.board) if same else 0
        if len(new.board) > first_new:
            hide.board_from = first_new
            flies, flips = [], []
            for k, idx in enumerate(range(first_new, len(new.board))):
                slot = L.slot(idx)
                flies.append(self._fly_tween(L.deck, slot, L.cw, L.ch, 260 * s, k * 90 * s))
                flips.append(self._flip_tween(slot, L.cw, L.ch, new.board[idx], 240 * s, k * 90 * s))
            steps.extend([flies, flips])

        # Showdown: reveal the bots' cards, then push the pot to the winners
        if new.showdown and not (same and old.showdown):
            reveal = [i for i, seat in enumerate(new.seats)
                      if seat.show_cards and not seat.is_human and seat.cards and seat.status != "folded"]
            if reveal:
                hide.backs = set(reveal)
                flips = []
                for k, i in enumerate(reveal):
                    g = L.seat(i, False)
                    for j, card in enumerate(new.seats[i].cards):
                        flips.append(self._flip_tween(g.cards[j], g.cw, g.ch, card, 300 * s, k * 120 * s))
                steps.append(flips)
            winners = [i for i, seat in enumerate(new.seats) if seat.won > 0]
            if winners:
                hide.winners = True
                pay = []
                for i in winners:
                    g = L.seat(i, new.seats[i].is_human)
                    for c in range(3):
                        pay.append(self._chip_tween(L.pot_chip, (g.sx, g.sy), COLORS["gold"], 520 * s,
                                                    hold=False, delay=c * 90 * s))
                steps.append(pay)

        self.hide = hide if steps else Hide()
        return steps

    def _chip_tween(self, start, end, color, duration, hold, delay=0.0) -> Tween:
        cv = self.canvas

        def draw(t):
            if t >= 1 and not hold:
                return
            draw_chip(cv, lerp(start[0], end[0], t), lerp(start[1], end[1], t), 9, color, tags=("anim",))
        return Tween(duration, draw, delay_ms=delay, hold=hold)

    def _fly_tween(self, start, end, w, h, duration, delay) -> Tween:
        cv = self.canvas

        def draw(t):
            scale = lerp(0.75, 1.0, t)
            draw_card(cv, lerp(start[0], end[0], t), lerp(start[1], end[1], t), w * scale, h * scale, None,
                      tags=("anim",))
        return Tween(duration, draw, delay_ms=delay)

    def _flip_tween(self, pos, w, h, card, duration, delay) -> Tween:
        cv = self.canvas

        def draw(t):
            if t < 0.5:
                draw_card(cv, pos[0], pos[1], w * (1 - 2 * t), h, None, tags=("anim",))
            else:
                draw_card(cv, pos[0], pos[1], w * (2 * t - 1), h, card, tags=("anim",))
        return Tween(duration, draw, delay_ms=delay, ease=ease_in_out)

    def _fold_tweens(self, g: SeatGeom, seat: SeatView, L: Layout, duration) -> list[Tween]:
        cv = self.canvas
        tweens = []
        for j, (x, y) in enumerate(g.cards[:len(seat.cards)]):
            card = seat.cards[j] if seat.show_cards else None

            def draw(t, x=x, y=y, card=card):
                if t >= 1:
                    return
                scale = lerp(1.0, 0.4, t)
                draw_card(cv, lerp(x, L.cx, t * 0.7), lerp(y, L.cy, t * 0.7), g.cw * scale, g.ch * scale, card,
                          tags=("anim",))
            tweens.append(Tween(duration, draw, delay_ms=j * 40, hold=False))
        return tweens

    # ------------------------------------------------------------ table drawing

    def _pulse(self) -> None:
        self.pulse_on = not self.pulse_on
        if self.view is not None and self.view.acting and not self.animator.busy \
                and self.table_frame.winfo_ismapped():
            self.redraw()
        self.root.after(450, self._pulse)

    def _lift(self, j: int, up: bool) -> None:
        if up and j not in self._lifted:
            self._lifted.add(j)
            self.canvas.move(f"hc{j}", 0, -12)
        elif not up and j in self._lifted:
            self._lifted.discard(j)
            self.canvas.move(f"hc{j}", 0, 12)

    def redraw(self) -> None:
        cv = self.canvas
        cv.delete("scene")
        W, H = cv.winfo_width(), cv.winfo_height()
        if W < 50 or H < 50:
            return
        view = self.view
        L = Layout(W, H, len(view.seats) if view else 1, view.hole_count if view else 2)
        cx, cy, rx, ry = L.cx, L.cy, L.rx, L.ry
        tags = ("scene",)

        cv.create_oval(cx - rx - 26, cy - ry - 26, cx + rx + 26, cy + ry + 26,
                       fill=COLORS["rail"], outline=COLORS["rail_dark"], width=4, tags=tags)
        cv.create_oval(cx - rx, cy - ry, cx + rx, cy + ry, fill=COLORS["felt"], outline="#134d2b", width=4,
                       tags=tags)
        cv.create_oval(cx - rx * 0.86, cy - ry * 0.80, cx + rx * 0.86, cy + ry * 0.80,
                       outline=COLORS["felt_line"], width=2, tags=tags)

        if view is None:
            cv.create_text(cx, cy, text="Shuffling up and dealing…", fill=COLORS["text"],
                           font=(FONT, 16, "bold"), tags=tags)
            return

        cv.create_text(18, 12, anchor="nw", text=view.title, fill=COLORS["gold"], font=(FONT, 14, "bold"),
                       tags=tags)
        cv.create_text(18, 38, anchor="nw", fill=COLORS["muted"], font=(FONT, 10), tags=tags,
                       text=f"Hand #{view.hand_number}   ·   Blinds {view.blinds[0]:,}/{view.blinds[1]:,}")

        # Deck
        dx, dy = L.deck
        for k in range(3):
            draw_card(cv, dx - k * 2, dy - k * 2, L.cw * 0.75, L.ch * 0.75, None, tags=tags)

        # Board
        stage = "SHOWDOWN" if view.showdown else STREET_LABELS.get(view.street, "")
        cv.create_text(cx, L.board_y - L.ch / 2 - 16, text=stage, fill="#bfe8cf", font=(FONT, 11, "bold"),
                       tags=tags)
        for i in range(5):
            x, y = L.slot(i)
            if i < len(view.board) and i < self.hide.board_from:
                draw_card(cv, x, y, L.cw, L.ch, view.board[i], tags=tags)
            else:
                rounded_rect(cv, x - L.cw / 2, y - L.ch / 2, x + L.cw / 2, y + L.ch / 2, 6,
                             fill="", outline="#3a9a62", dash=(4, 3), tags=tags)

        # Pot (at showdown, the amount being paid out while the chips travel)
        px, py = L.pot
        pot = view.pot_total if (view.showdown and self.hide.winners) else view.pot
        if pot:
            draw_chip(cv, *L.pot_chip, 10, COLORS["gold"], tags=tags)
            cv.create_text(px - 36, py, anchor="w", text=f"Pot  {pot:,}", fill="white",
                           font=(FONT, 13, "bold"), tags=tags)
        if view.side_pots:
            cv.create_text(px, py + 22, text="   ·   ".join(view.side_pots), fill="#d7f0df",
                           font=(FONT, 9), tags=tags)

        for i, seat in enumerate(view.seats):
            self._draw_seat(cv, i, seat, L.seat(i, seat.is_human))
        for j in self._lifted:  # keep a hovered card raised across redraws
            cv.move(f"hc{j}", 0, -12)
        cv.tag_raise("anim")

    def _draw_seat(self, cv: tk.Canvas, i: int, seat: SeatView, g: SeatGeom) -> None:
        sx, sy = g.sx, g.sy
        out = seat.status == "out"
        acting = self.view.acting == seat.name and not self.view.showdown
        winner = seat.won > 0 and not self.hide.winners

        has_cards = bool(seat.cards) and seat.status != "folded" and not out
        if has_cards and i not in self.hide.seat_cards:
            for j, card in enumerate(seat.cards):
                face = seat.show_cards and i not in self.hide.backs
                tags = ("scene", f"hc{j}") if seat.is_human else ("scene",)
                x, y = g.cards[j]
                draw_card(cv, x, y, g.cw, g.ch, card if face else None, tags=tags)

        if acting:
            outline = COLORS["gold"] if self.pulse_on else COLORS["orange"]
        else:
            outline = COLORS["gold"] if winner else "#3a4048"
        fill = "#2a2f36" if not out else "#1a1d21"
        rounded_rect(cv, sx - PLATE_W / 2, sy - PLATE_H / 2, sx + PLATE_W / 2, sy + PLATE_H / 2, 14,
                     fill=fill, outline=outline, width=3 if (acting or winner) else 1, tags=("scene",))
        name_color = COLORS["green"] if seat.is_human else COLORS["text"]
        if out or seat.status == "folded":
            name_color = "#6b7280"
        title = seat.name if not seat.nickname else f"{seat.name}  ·  {seat.nickname.replace('The ', '')}"
        cv.create_text(sx, sy - 18, text=title, fill=name_color, font=(FONT, 10, "bold"), tags=("scene",))
        cv.create_text(sx, sy + 1, text=f"{seat.chips:,}" if not out else "busted",
                       fill=COLORS["gold"] if not out else "#6b7280", font=(FONT, 11, "bold"), tags=("scene",))

        status, color = "", COLORS["muted"]
        if seat.hand_label and i not in self.hide.backs:
            status, color = seat.hand_label, COLORS["gold"] if winner else COLORS["text"]
        elif acting:
            status, color = ("Your turn" if seat.is_human else "thinking…"), COLORS["gold"]
        elif seat.status == "all-in":
            status, color = "ALL-IN", COLORS["red"]
        elif seat.status == "folded":
            status = "folded"
        if winner and not status:
            status, color = "winner", COLORS["gold"]
        if status:
            cv.create_text(sx, sy + 19, text=status, fill=color, font=(FONT, 8, "bold"), tags=("scene",),
                           width=PLATE_W - 10, justify="center")
        if winner:  # winnings badge on the plate's top-right corner
            label = f"+{seat.won:,}"
            bw = 12 + 7 * len(label)
            rounded_rect(cv, sx + PLATE_W / 2 - bw + 6, sy - PLATE_H / 2 - 10, sx + PLATE_W / 2 + 6,
                         sy - PLATE_H / 2 + 10, 9, fill=COLORS["gold"], outline="", tags=("scene",))
            cv.create_text(sx + PLATE_W / 2 - bw / 2 + 6, sy - PLATE_H / 2, text=label, fill="#1b1b1b",
                           font=(FONT, 9, "bold"), tags=("scene",))

        tag = "SB" if seat.is_sb else "BB" if seat.is_bb else ""
        if tag and not out:
            rounded_rect(cv, sx - PLATE_W / 2 - 4, sy - PLATE_H / 2 - 9, sx - PLATE_W / 2 + 26,
                         sy - PLATE_H / 2 + 9, 8, fill=COLORS["blue"], outline="", tags=("scene",))
            cv.create_text(sx - PLATE_W / 2 + 11, sy - PLATE_H / 2, text=tag, fill="white",
                           font=(FONT, 8, "bold"), tags=("scene",))

        if seat.is_button:
            bx, by = g.dealer
            cv.create_oval(bx - 12, by - 12, bx + 12, by + 12, fill="white", outline="#999", width=2,
                           tags=("scene",))
            cv.create_text(bx, by, text="D", fill="#1b1b1b", font=(FONT, 10, "bold"), tags=("scene",))

        if seat.bet and not out and i not in self.hide.bets:
            bx, by = g.bet_pos(has_cards)
            draw_chip(cv, bx - 18, by, 8, COLORS["red"] if seat.status == "all-in" else COLORS["blue"])
            cv.create_text(bx - 6, by, anchor="w", text=f"{seat.bet:,}", fill="white", font=(FONT, 10, "bold"),
                           tags=("scene",))

    # ------------------------------------------------------------ stats window

    def open_stats(self) -> None:
        if self.stats_win is not None and self.stats_win.winfo_exists():
            self.stats_win.lift()
            self.refresh_stats()
            return
        win = tk.Toplevel(self.root, bg=COLORS["panel"])
        win.title("Session stats")
        win.transient(self.root)
        self.stats_win = win
        tk.Label(win, text="Session stats", bg=COLORS["panel"], fg=COLORS["gold"],
                 font=(FONT, 15, "bold")).pack(anchor="w", padx=18, pady=(14, 0))
        self.stats_summary = tk.Label(win, text="", bg=COLORS["panel"], fg=COLORS["muted"], font=(FONT, 9))
        self.stats_summary.pack(anchor="w", padx=18)
        columns = ("style", "hands", "won", "winpct", "vpip", "pfr", "af", "sd", "biggest", "net")
        headings = ("Style", "Hands", "Won", "Win %", "VPIP", "PFR", "AF", "Showdowns", "Biggest pot", "Net")
        widths = (150, 70, 60, 70, 65, 65, 55, 110, 110, 90)
        tree = ttk.Treeview(win, columns=columns, height=10)
        tree.heading("#0", text="Player")
        tree.column("#0", width=120)
        for col, head, w in zip(columns, headings, widths):
            tree.heading(col, text=head)
            tree.column(col, width=w, anchor="center" if col == "style" else "e")
        tree.tag_configure("up", foreground=COLORS["green"])
        tree.tag_configure("down", foreground=COLORS["red"])
        tree.tag_configure("you", font=(FONT, 10, "bold"))
        tree.pack(padx=18, pady=10, fill="both", expand=True)
        self.stats_tree = tree
        tk.Label(win, bg=COLORS["panel"], fg=COLORS["muted"], font=(FONT, 8), justify="left",
                 text="VPIP = how often a player puts chips in before the flop by choice.   "
                      "PFR = how often they raise before the flop.\n"
                      "AF (aggression) = bets and raises per call. Above 1.5 is aggressive.   "
                      "Showdowns = won / reached."
                 ).pack(anchor="w", padx=18, pady=(0, 14))
        self.refresh_stats()

    def refresh_stats(self) -> None:
        if self.stats_win is None or not self.stats_win.winfo_exists():
            return
        tree = self.stats_tree
        tree.delete(*tree.get_children())
        human = next((s.name for s in self.view.seats if s.is_human), "") if self.view else ""
        for st in self.stats.ranked():
            af = "∞" if st.aggression == float("inf") else f"{st.aggression:.1f}"
            tags = ["up" if st.net > 0 else "down" if st.net < 0 else ""]
            if st.name == human:
                tags.append("you")
            tree.insert("", "end", text=st.name, tags=tags, values=(
                st.style, st.hands, st.hands_won, f"{st.win_rate:.0f}%", f"{st.vpip:.0f}%", f"{st.pfr:.0f}%",
                af, f"{st.showdowns_won}/{st.showdowns}", f"{st.biggest_pot:,}", f"{st.net:+,}",
            ))
        self.stats_summary.configure(
            text=f"{self.stats.hands_played} hands played   ·   biggest pot {self.stats.biggest_pot:,}")

    # ------------------------------------------------------------ hand review

    def open_review(self) -> None:
        if self.last_result is None:
            if self.table_frame.winfo_ismapped():
                messagebox.showinfo("Hand review", "Finish a hand first — then you can review it here.",
                                    parent=self.root)
            return
        result, is_omaha = self.last_result
        if self.review_win is not None and self.review_win.winfo_exists():
            self.review_win.destroy()
        win = tk.Toplevel(self.root, bg=COLORS["panel"])
        win.title(f"Hand #{result.hand_number} review")
        win.transient(self.root)
        self.review_win = win

        winnings = result.winnings_by_name
        descriptions = {e.player.name: e.description for e in result.showdown}
        folded_on = {a.player: a.street for a in result.actions if a.kind == "fold"}
        human = next((s.name for s in self.view.seats if s.is_human), "") if self.view else ""

        cw, ch = 40, 56
        row_h = 66
        width = 760
        height = 96 + row_h * len(result.players)
        cv = tk.Canvas(win, width=width, height=height, bg=COLORS["felt"], highlightthickness=0)
        cv.pack(padx=14, pady=(14, 6))
        cv.create_text(16, 10, anchor="nw", text=f"Hand #{result.hand_number}", fill=COLORS["gold"],
                       font=(FONT, 13, "bold"))
        cv.create_text(16, 48, anchor="nw", text="Board", fill="#d7f0df", font=(FONT, 10, "bold"))
        for k in range(5):
            x = 150 + k * (cw + 6)
            if k < len(result.board):
                draw_card(cv, x, 50, cw, ch, result.board[k], tags=())
            else:
                rounded_rect(cv, x - cw / 2, 50 - ch / 2, x + cw / 2, 50 + ch / 2, 5, fill="",
                             outline="#3a9a62", dash=(3, 3))

        for r, name in enumerate(result.players):
            would = ""
            y = 96 + r * row_h + row_h / 2 - 6
            cv.create_line(10, y - row_h / 2 + 4, width - 10, y - row_h / 2 + 4, fill="#2a8a52")
            cv.create_text(16, y, anchor="w", text=name, font=(FONT, 11, "bold"),
                           fill=COLORS["gold"] if name in winnings else
                           (COLORS["green"] if name == human else "white"))
            hole = result.hole_cards.get(name, [])
            step = cw * (0.62 if len(hole) > 2 else 1.08)
            for j, card in enumerate(hole):
                draw_card(cv, 150 + j * step, y, cw, ch, card, tags=())
            mine = [a for a in result.actions if a.player == name]
            net = winnings.get(name, 0) - (sum(a.amount for a in mine if a.kind != "refund")
                                           - sum(a.amount for a in mine if a.kind == "refund"))
            if name in winnings:
                outcome = f"won {winnings[name]:,}" + (f" with {descriptions[name]}" if name in descriptions else "")
                color = COLORS["gold"]
            elif name in folded_on:
                outcome = f"folded {STREET_NAMES.get(folded_on[name], '')}"
                would = self._would_have(hole, result.board, is_omaha)
                color = "#cfd8d3"
            else:
                outcome = f"lost with {descriptions.get(name, '—')}"
                color = "#ffb4b4"
            cv.create_text(330, y - 9, anchor="w", text=outcome, fill=color, font=(FONT, 10, "bold"))
            cv.create_text(330, y + 11, anchor="w", text=f"net {net:+,}",
                           fill=COLORS["green"] if net > 0 else "#ff8a8a" if net < 0 else "#cfd8d3",
                           font=(FONT, 9))
            if would:
                cv.create_text(410, y + 11, anchor="w", text=f"would have had {would}", fill="#a7c4b1",
                               font=(FONT, 9, "italic"))

        timeline = tk.Text(win, width=86, height=12, bg=COLORS["bg"], fg=COLORS["text"], relief="flat",
                           font=(FONT, 9), wrap="word", padx=10, pady=8)
        timeline.pack(padx=14, pady=(0, 14), fill="both", expand=True)
        timeline.tag_configure("street", foreground="#c9a0ff", font=(FONT, 9, "bold"))
        timeline.tag_configure("raise", foreground=COLORS["gold"])
        timeline.tag_configure("fold", foreground=COLORS["muted"])
        timeline.tag_configure("you", foreground=COLORS["green"])
        board_at = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}
        street = None
        for a in result.actions:
            if a.street != street:
                street = a.street
                cards = " ".join(str(c) for c in result.board[:board_at[street]])
                timeline.insert("end", f"{STREET_LABELS[street]}  {cards}\n", "street")
            tag = "fold" if a.kind == "fold" else "raise" if a.kind in ("bet", "raise") else ""
            timeline.insert("end", "   ")
            timeline.insert("end", a.player, "you" if a.player == human else tag)
            timeline.insert("end", f" {second_person(a.player, describe_record(a))}\n", tag)
        timeline.configure(state="disabled")

    @staticmethod
    def _would_have(hole: list[Card], board: list[Card], is_omaha: bool) -> str:
        if len(board) < 3 or not hole:
            return ""
        score = evaluate_omaha_hand(hole, board) if is_omaha else evaluate_best_hand(hole + board)
        return hand_name(score)

    # ------------------------------------------------------------ game over

    def show_game_over(self, rows: list[tuple[str, int, int]], hands: int) -> None:
        win = tk.Toplevel(self.root, bg=COLORS["panel"])
        win.title("Final standings")
        win.transient(self.root)
        win.resizable(False, False)
        tk.Label(win, text="Final standings", bg=COLORS["panel"], fg=COLORS["gold"],
                 font=(FONT, 16, "bold")).pack(padx=24, pady=(18, 4))
        tk.Label(win, text=f"{hands} hands played", bg=COLORS["panel"], fg=COLORS["muted"]).pack()
        tree = ttk.Treeview(win, columns=("chips", "result"), height=len(rows))
        tree.heading("#0", text="Player")
        tree.heading("chips", text="Chips")
        tree.heading("result", text="Result")
        tree.column("#0", width=160)
        tree.column("chips", width=100, anchor="e")
        tree.column("result", width=100, anchor="e")
        tree.tag_configure("up", foreground=COLORS["green"])
        tree.tag_configure("down", foreground=COLORS["red"])
        for name, chips, diff in rows:
            tag = "up" if diff > 0 else "down" if diff < 0 else ""
            tree.insert("", "end", text=name, values=(f"{chips:,}", f"{diff:+,}"), tags=(tag,))
        tree.pack(padx=24, pady=12)
        btns = tk.Frame(win, bg=COLORS["panel"])
        btns.pack(pady=(0, 18))

        def again():
            win.destroy()
            for extra in (self.stats_win, self.review_win):
                if extra is not None and extra.winfo_exists():
                    extra.destroy()
            self.animator.cancel()
            self.ui = None
            self.show_setup()

        self.button(btns, "Session stats", COLORS["blue"], self.open_stats).pack(side="left", padx=6)
        self.button(btns, "Play again", COLORS["green"], again).pack(side="left", padx=6)
        self.button(btns, "Exit", COLORS["red"], self.on_close).pack(side="left", padx=6)
        win.protocol("WM_DELETE_WINDOW", again)

    def on_close(self) -> None:
        if self.ui is not None:
            self.ui.closed.set()
        self.animator.cancel()
        self.root.destroy()


def run_gui() -> None:
    try:  # crisper text on high-DPI Windows displays (must happen before Tk starts)
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    PokerApp(root)
    root.mainloop()


if __name__ == "__main__":
    run_gui()
