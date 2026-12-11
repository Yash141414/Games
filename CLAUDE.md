# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Python 3.10+. Dependencies: `pip install -r requirements.txt` (`rich`, `pytest`; the window UI uses the standard-library `tkinter`). There is no linter or build step.

```
python main.py                 # play in a tkinter window (default)
python main.py --terminal      # play in the terminal (rich)
python -m pytest               # full test suite (run from the repo root)
python -m pytest tests/test_pot.py::test_split_pot_odd_chip_goes_left_of_button   # a single test
```

The root `conftest.py` puts the repo root on `sys.path`, so run tests and scripts from the repo root and import packages absolutely (`from core.card import ...`).

`poker_game_coding_agent_specification.md` is the original requirements document. These decisions go beyond it or override it: Hold'em is No-Limit and Omaha is Pot-Limit, hand categories are numbered 0–9, the Medium bot uses the Chen formula before the flop, and the Easy bot never folds when it could check for free.

## Architecture

**Engine (`variants/base_game.py`).** `BaseGame.play_hand()` runs one whole hand: `start_hand → post_blinds → deal_hole_cards → betting_round("preflop") → (gather bets, deal_community_cards, betting_round)× 3 → showdown → cleanup`.
- Each variant (`texas_holdem.py`, `omaha.py`) only supplies `evaluate`, `best_cards`, `max_raise_to` and `hole_card_count`. Pot-Limit lives entirely in `Omaha.max_raise_to`.
- **Raise reopening:** `_full_raise_count` and `_acted_at` decide whether betting reopens. A short all-in does not reopen raising for players who have already acted.
- **Heads-up:** the button posts the small blind.
- **Before payout,** any uncalled part of the last bet is returned to its owner (`_refund_uncalled`).
- `_apply_action` normalizes illegal input instead of raising errors:
  - a raise below the minimum is bumped up to the minimum
  - `ALL_IN` is capped by the pot limit, and becomes a call when the player can't raise
  - a raise that isn't allowed becomes a call
- Every action is also recorded in `self.history` as an `ActionRecord`. `HandResult` carries `actions`, `hole_cards`, `players` and `pot_total`, all keyed by player **name**, so player names must be unique.

**UI boundary.** The engine only talks to a `GameUI` (`show_state`, `show_action`, `get_human_action`, `show_showdown`, `bot_thinking`). The base class does nothing, which is what tests and bot-only simulations use. `ui/terminal.py` (rich) and `ui/gui.py` (tkinter) are the two implementations. `session.py` holds the `Settings` and `build_game` code both share.

**Bots (`ai/`).** A `BotPlayer` (in `core/player.py`) hands each decision to a `Strategy` object, which receives an immutable `GameState` snapshot and never touches the game.
- A decision is `(Action, amount)`, where `amount` is the total "raise to" figure, not the increment.
- `HardStrategy` estimates equity with Monte Carlo (`estimate_equity`). Its `decide_with_equity` is reused by `ai/coach.py` to produce the human's hint, so changing it changes both the Shark and the coach.
- The tunable numbers (rollout counts, bluff frequency, Easy bot weights) live in `ai/profiles.py`.

**Pots (`core/pot.py`).** `PotManager` only tracks each player's total contribution for the hand. Side pots are worked out from those totals in `calculate_side_pots()`. Folded players' chips count toward pots, but those players can't win. When a split pot doesn't divide evenly, the odd chips go to the winners closest to the left of the button. UIs show pots with `contested_pots()`, which leaves out the uncalled part of the biggest bet (it is refunded, not won).

**Hand evaluation (`core/hand_eval.py`).**
- Scores are tuples `(HandCategory, tiebreak_ranks)` that compare directly with `<` and `>`.
- `_evaluate` finds the best five-card hand from any 5+ cards without looping over combinations. Monte Carlo speed depends on this.
- Omaha must go through `evaluate_omaha_hand`, which tries every combination of exactly 2 hole cards and 3 board cards. Never pass Omaha hands to `evaluate_best_hand`.

**Window UI threading (`ui/gui.py`).** The engine runs on a worker thread (`session_worker`). `GuiUI` sends the window read-only snapshots (`TableView`, `SeatView`, `Prompt`, `HandResult`) through `to_gui`, and blocks on `from_gui` for the human's action or the "next/quit" choice. Rules that follow from this:
- Never call tkinter from the engine thread.
- Never read live `Player` state on the window side. Names are fine, but `hole_cards` is reset when the next hand starts.
- Closing the window sets `closed`, and the engine thread then stops by raising `SessionClosed`.

**Window animations.** `PokerApp.present()` compares each new snapshot with the one on screen. `plan_animation` turns the difference into `ui/animation.py` steps (each step is a list of `Tween`s) and sets a `Hide` spec, so the static scene (canvas tag `scene`) leaves out anything still in motion (tag `anim`).
- `poll()` stops reading the queue while `animator.busy`, which keeps updates in order.
- `Layout` and `SeatGeom` are the single source of positions for both drawing and animation. Change geometry there, not inside the drawing code.

**Stats and coach.** `core/stats.py` (`SessionStats.record_hand`) is pure logic over a `HandResult`. `ai/coach.py` runs on the engine thread before each human prompt, using its own `random.Random`, so the game's deck RNG is never touched.

## Mobile apps (`apps/`)

`apps/android` (Kotlin + Jetpack Compose) and `apps/ios` (Swift + SwiftUI) are native ports of the Python game. Each has its own copy of the engine, bots, coach and stats, written with the same names and structure as the Python modules. **A rules or bot change has to be made in all three languages**, and the ported tests should keep matching.

- **Android:**
  - Build: `cd apps/android && ./gradlew assembleDebug`. Tests: `./gradlew testDebugUnitTest`. Both need JDK 17 and an Android SDK path in `local.properties`.
  - Engine: `app/src/main/java/com/collegegames/poker/engine` and `/ai`. `PokerGame` uses `suspend` functions.
  - `ui/PokerViewModel.kt` runs the engine on `Dispatchers.Default` and publishes immutable snapshots through `StateFlow`. The human's move arrives through a `CompletableDeferred`.
- **iOS:**
  - Open `apps/ios/Poker.xcodeproj`, which needs Xcode 16 or later because it uses a folder-synchronized group. For older Xcode, use `project.yml` with XcodeGen.
  - Engine tests: `cd apps/ios && swift test` on a Mac. `Package.swift` builds only `Poker/Engine` as a `PokerEngine` module.
  - The engine is `async throws`, so leaving the table cancels a hand.
  - `App/GameViewModel.swift` has two parts: an `EngineBridge` that runs on a detached task and builds snapshots, and the `@MainActor` view model. The human's move arrives through a `CheckedContinuation`.
  - Engine code must not import SwiftUI.
- **Animations** on both platforms are declarative: views animate when snapshot values change (cards dealt, chips moved, cards flipped). The view model also pauses the engine for roughly the length of each animation (`pacing`), so play doesn't get ahead of the screen.
  - Looping animations (seat pulse, button glow) must only be composed while they are wanted. An idle screen, such as the showdown, should draw no frames.
- **Table layout:** `TableGeometry` / `SeatGeom` in each platform's `TableView` are the single source of positions (seats, hole cards, bet chips, deck, board, pot). Change geometry there and mirror it on the other platform.
  - The table is resized during play (the coach panel opens and closes, the action controls appear), so anything drawn at rest must read its position from the current geometry, not from a value remembered when it first appeared.
  - A table that is too short for its seats (nine players with the coach panel open) is laid out at `minTableHeight` for that seat count and drawn scaled down, so elements never overlap. Don't fix crowding by nudging individual positions.
  - Bet chips are kept clear of the board and the deck. The winnings badge goes on the plate edge away from the seat's hole cards, and the dealer button on the plate's outer bottom corner.

### Testing Android on the emulator

- The AVD is `PokerTest` (Pixel 6, Android 14, `google_apis` x86_64). The dev PC has 8 GB of RAM, so the emulator only works with other heavy apps closed, and Android shows "isn't responding" dialogs for the first few minutes after boot. Wait for `adb shell cat /proc/loadavg` to drop below about 5 before driving the app.
- Boot: `emulator -avd PokerTest -no-snapshot -no-audio -no-boot-anim -gpu host -memory 1536 -cores 2 -no-window`. Google's background apps are disabled inside this AVD to save memory; the poker app doesn't need them.
- Drive it with `adb`: `uiautomator dump` to find controls by text, `input tap` / `input swipe`, and `exec-out screencap -p` for screenshots. Launch with `am start -n com.collegegames.poker/.MainActivity`. "Deal me in" is below the fold on the setup screen.
- `dumpsys gfxinfo com.collegegames.poker` ("Total frames rendered") shows whether an animation is still running on a screen that should be idle.
- If `./gradlew` fails trying to download Gradle 8.7, run the build with an installed Gradle instead (8.10.2 under `~/.gradle/wrapper/dists` works).

## Testing conventions

- Engine tests drive the game with a scripted human: a `Player` with `is_human=True` and a `script` list, plus a `GameUI` subclass whose `get_human_action` pops from that list. See `tests/test_game_flow.py`.
- Seed every `random.Random`.
- Simulations with Hard bots are slow. Shrink the rollouts with `dataclasses.replace(strategy.profile, simulations_holdem=..., simulations_omaha=...)`.
- The main invariant to check is chip conservation: the total of all stacks never changes.
