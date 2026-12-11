# Comprehensive Instructions for Coding Agent: Python Poker Game Development

You are an expert Python software engineer tasked with building a complete, production-grade, terminal-based Poker game in Python 3.10+. The architecture must be modular, highly extensible, and follow clean Object-Oriented Programming (OOP) principles.

---

## 1. Project Overview & Features

### Core Capabilities:
- **Game Variants:** Support for **Texas Hold'em** and **Omaha Hold'em**.
- **Bot AI System:** Dynamic bot opponents across three distinct difficulty levels (Easy, Medium, Hard).
- **Pot & Chip Management:** Accurate handling of main pots, side pots (for all-ins), small/big blinds, and betting rounds.
- **Hand Evaluation:** Robust evaluation engine for 5-card and 7-card best-hand calculations (strictly adhering to variant rules).
- **User Interface:** Interactive and rich Command-Line Interface (CLI) using the `rich` library for colorful card rendering, clear game states, and intuitive player controls.
- **Test Suite:** Unit test coverage using `pytest` for hand evaluation, pot splits, and game logic.

---

## 2. Directory & File Structure

Create the project with the following file hierarchy:

```
poker_game/
│
├── core/
│   ├── __init__.py
│   ├── card.py          # Card, Suit, Rank, and Deck classes
│   ├── hand_eval.py     # Hand evaluation logic and ranking scoring
│   ├── player.py        # Player and Bot base models
│   └── pot.py           # Pot, side pot management, and payout logic
│
├── variants/
│   ├── __init__.py
│   ├── base_game.py     # Abstract Base Class defining poker flow
│   ├── texas_holdem.py  # Texas Hold'em rules & execution
│   └── omaha.py         # Omaha Hold'em (must use 2 hole + 3 board cards)
│
├── ai/
│   ├── __init__.py
│   ├── profiles.py      # Difficulty definitions (Easy, Medium, Hard)
│   └── strategy.py      # Bot decision heuristics (pot odds, Monte Carlo, ranges)
│
├── ui/
│   ├── __init__.py
│   └── terminal.py      # CLI graphics using `rich` for tables & actions
│
├── tests/
│   ├── test_hand_eval.py
│   ├── test_pot.py
│   └── test_omaha.py
│
├── requirements.txt     # Dependencies: rich, pytest
└── main.py              # Main menu and entry point
```

---

## 3. Component & Technical Specifications

### Module 1: `core/card.py`
- `Suit`: Enum (`HEARTS`, `DIAMONDS`, `CLUBS`, `SPADES`).
- `Rank`: Enum with values 2 through 14 (11=Jack, 12=Queen, 13=King, 14=Ace).
- `Card`:
  - Properties: `rank`, `suit`.
  - Methods: Comparison operators (`__lt__`, `__eq__`, etc.), string/repr representation, color formatting indicators.
- `Deck`:
  - Holds 52 unique `Card` instances.
  - Methods: `shuffle()`, `deal(num_cards)`, `reset()`.

---

### Module 2: `core/hand_eval.py`
Implement a reliable hand ranking algorithm returning a score tuple: `(HandCategory, TieBreakerRanks)`.

#### Hand Categories (Lowest to Highest):
1. High Card (0)
2. One Pair (1)
3. Two Pair (2)
4. Three of a Kind (3)
5. Straight (4)
6. Flush (5)
7. Full House (6)
8. Four of a Kind (7)
9. Straight Flush (8)
10. Royal Flush (9)

#### Functions:
- `evaluate_5card_hand(cards: list[Card]) -> tuple`: Evaluates exactly 5 cards.
- `evaluate_best_hand(cards: list[Card]) -> tuple`: Selects the highest combination out of 5+ cards.
- **Special Rule for Omaha (`evaluate_omaha_hand`):** Must strictly evaluate all combinations of **exactly 2 hole cards** and **exactly 3 community cards**.

---

### Module 3: `core/pot.py`
- Track player contributions for the current hand.
- `SidePot`: Data structure storing `amount` and `eligible_players`.
- `PotManager`:
  - Method `add_bet(player, amount)`.
  - Method `calculate_side_pots()`: Correctly splits the pot into main and side pots whenever a player goes all-in with a lower stack than others.
  - Method `distribute_pot(winners_by_hand)`: Pays out main and side pots to the highest remaining hand among eligible players.

---

### Module 4: `core/player.py`
- `Player`:
  - Attributes: `name`, `chips`, `hole_cards`, `current_bet`, `is_folded`, `is_all_in`, `is_human`.
  - Methods: `bet(amount)`, `fold()`, `reset_for_hand()`.
- `BotPlayer(Player)`:
  - Extends `Player` with a `difficulty` level (`EASY`, `MEDIUM`, `HARD`).
  - Implements `make_decision(game_state) -> action, amount`.

---

### Module 5: `ai/` (Bot Logic)

Implement distinct decision models based on difficulty:

#### 1. Easy Bot ("The Fish")
- **Behavior:** Mostly random actions, high call frequency ("calling station"), rarely folds pre-flop, rarely raises.
- **Implementation:** Random choice weighted toward Call/Check (70%), Raise (15%), Fold (15%).

#### 2. Medium Bot ("The Regular")
- **Behavior:** Plays mathematically sensible basic poker.
- **Heuristics:**
  - Evaluates immediate hand strength post-flop.
  - Calculates basic **Pot Odds** = `Call Amount / (Total Pot + Call Amount)`.
  - Folds weak hands when facing bets greater than pot odds justify.
  - Value bets with strong made hands (Two Pair+).

#### 3. Hard Bot ("The Shark")
- **Behavior:** Aggressive, positional, and uses simulation-based estimations.
- **Heuristics:**
  - Runs quick Monte Carlo equity simulations (100–300 random rollouts against random opponent hands) to calculate exact hand winning percentage.
  - Adjusts aggression based on position (Late position = wider raising range).
  - Calculates **Expected Value (EV)** = `(Win Probability * Pot Size) - (Loss Probability * Call Amount)`.
  - Includes calculated bluff frequency (15–20% rate on scare cards or when checked to in late position).

---

### Module 6: `variants/` (Game Engines)

#### `base_game.py` (Abstract Base Class)
Defines standard flow:
1. `post_blinds()`
2. `deal_hole_cards()`
3. `betting_round(round_name)`
4. `deal_community_cards(count)`
5. `showdown()`
6. `cleanup()`

#### `texas_holdem.py`
- Deal 2 cards to each player.
- Flop (3), Turn (1), River (1).
- Best 5-card hand out of 7 total cards.

#### `omaha.py`
- Deal 4 cards to each player.
- Flop (3), Turn (1), River (1).
- Enforce: Hand **must** consist of 2 cards from hand + 3 cards from community board.

---

### Module 7: `ui/terminal.py`
- Use `rich.console.Console`, `rich.table.Table`, and `rich.panel.Panel`.
- Display colorful ASCII representations of cards:
  - Red text for ♥ and ♦.
  - Cyan/White text for ♠ and ♣.
- Render player stats, current bets, total pot size, and active stage of the hand.
- Input menu for human actions:
  - `[C] Call / Check`
  - `[R] Raise [Amount]`
  - `[F] Fold`
  - `[A] All-in`

---

## 4. Execution Step-by-Step Plan

Execute the development in this exact sequence:

1. **Step 1:** Create `requirements.txt` (`rich`, `pytest`) and set up directory folders.
2. **Step 2:** Build `core/card.py` and `core/hand_eval.py`. Write `tests/test_hand_eval.py` to verify hand evaluation order and tie-breakers.
3. **Step 3:** Implement `core/pot.py` and write unit tests for edge-case side pots with multiple all-in players.
4. **Step 4:** Build `core/player.py` and `ai/strategy.py` with the three bot profiles.
5. **Step 5:** Implement `variants/base_game.py` and `variants/texas_holdem.py`. Verify full game flow via CLI.
6. **Step 6:** Implement `variants/omaha.py` and test hand evaluation constraints strictly.
7. **Step 7:** Build `ui/terminal.py` with full visual enhancements using `rich`.
8. **Step 8:** Assemble `main.py` allowing users to configure initial stack sizes, choose game modes (Hold'em / Omaha), select bot counts, and pick bot difficulty levels.

Ensure all unit tests pass with `pytest` upon completion.