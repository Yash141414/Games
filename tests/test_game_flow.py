import random
from dataclasses import replace

import pytest

from ai.profiles import Difficulty
from ai.strategy import GameState, make_strategy
from core.card import cards
from core.player import Action, BotPlayer, Player
from variants import GameUI, Omaha, TexasHoldem


def make_bots(rng, stacks):
    levels = [Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD]
    bots = []
    for i, chips in enumerate(stacks):
        strategy = make_strategy(levels[i % 3], random.Random(rng.random()))
        # Fewer Monte Carlo rollouts keep the simulation test fast
        strategy.profile = replace(strategy.profile, simulations_holdem=25, simulations_omaha=10)
        bots.append(BotPlayer(f"Bot{i}", chips, levels[i % 3], strategy))
    return bots


@pytest.mark.parametrize("variant", [TexasHoldem, Omaha])
def test_chips_are_conserved(variant):
    rng = random.Random(42)
    bots = make_bots(rng, [500, 300, 1000, 150, 800])
    total = sum(b.chips for b in bots)
    game = variant(bots, 5, 10, rng=rng)
    hands = 0
    while hands < 40 and game.play_hand() is not None:
        hands += 1
        assert sum(b.chips for b in bots) == total
        assert all(b.chips >= 0 for b in bots)
    assert hands > 0


class ScriptedPlayer(Player):
    """A 'human' that follows a fixed list of actions."""

    def __init__(self, name, chips, script=()):
        super().__init__(name, chips, is_human=True)
        self.script = list(script)


class ScriptedUI(GameUI):
    def __init__(self):
        self.log = []
        self.states = []

    def get_human_action(self, game, player, state):
        self.states.append((player.name, state))
        return player.script.pop(0) if player.script else (Action.CHECK, 0)

    def show_action(self, game, player, text):
        self.log.append(f"{player.name} {text}")


def test_heads_up_button_posts_small_blind_and_acts_first():
    ui = ScriptedUI()
    a = ScriptedPlayer("A", 100, [(Action.FOLD, 0)])
    b = ScriptedPlayer("B", 100)
    game = TexasHoldem([a, b], 1, 2, ui=ui, rng=random.Random(1))
    result = game.play_hand()
    assert game.button_player is a
    assert ui.log[0] == "A posts small blind 1"
    assert ui.log[2] == "A folds"
    assert result.winnings == {b: 2}  # B's unmatched 1 chip is refunded first
    assert (a.chips, b.chips) == (99, 101)


def test_big_blind_gets_option_and_min_raise_enforced():
    ui = ScriptedUI()
    a = ScriptedPlayer("A", 100, [(Action.CALL, 0), (Action.FOLD, 0)])  # button
    b = ScriptedPlayer("B", 100, [(Action.CALL, 0), (Action.FOLD, 0)])  # small blind
    c = ScriptedPlayer("C", 100, [(Action.RAISE, 3)])  # big blind raises below the minimum
    game = TexasHoldem([a, b, c], 1, 2, ui=ui, rng=random.Random(1))
    game.play_hand()
    assert "C raises to 4" in ui.log  # minimum raise is BB + BB


def test_short_all_in_does_not_reopen_raising():
    ui = ScriptedUI()
    c = ScriptedPlayer("C", 1000, [(Action.CALL, 0), (Action.CALL, 0)])  # button, acts first
    a = ScriptedPlayer("A", 1000, [(Action.RAISE, 100), (Action.CALL, 0)])  # small blind
    b = ScriptedPlayer("B", 130, [(Action.ALL_IN, 0)])  # big blind: +30 is not a full raise
    game = TexasHoldem([c, a, b], 5, 10, ui=ui, rng=random.Random(3))
    game.start_hand()
    game.post_blinds()
    game.deal_hole_cards()
    game.betting_round("preflop")
    assert game.current_bet == 130
    c_states = [s for name, s in ui.states if name == "C"]
    a_states = [s for name, s in ui.states if name == "A"]
    # C has not acted on A's full raise yet, so may re-raise; A may only call
    assert c_states[-1].can_raise is True
    assert a_states[-1].can_raise is False


def test_pot_limit_max_raise():
    a, b, c = Player("A", 1000), Player("B", 1000), Player("C", 1000)
    game = Omaha([a, b, c], 5, 10, rng=random.Random(0))
    game.start_hand()
    game.post_blinds()
    # Button first to act: pot 15, call 10 makes 25, raise 25 more -> total 35
    assert game.button_player is a
    assert game.max_raise_to(a) == 35


def test_no_limit_max_raise_is_whole_stack():
    a, b = Player("A", 1000), Player("B", 1000)
    game = TexasHoldem([a, b], 5, 10, rng=random.Random(0))
    game.start_hand()
    game.post_blinds()
    assert game.max_raise_to(a) == 1000


def test_all_in_runs_out_board_and_pays_side_pots():
    rng = random.Random(7)
    a = ScriptedPlayer("A", 50, [(Action.ALL_IN, 0)])
    b = ScriptedPlayer("B", 200, [(Action.ALL_IN, 0)])
    c = ScriptedPlayer("C", 400, [(Action.CALL, 0)])
    game = TexasHoldem([a, b, c], 5, 10, ui=ScriptedUI(), rng=rng)
    result = game.play_hand()
    assert len(game.board) == 5
    assert result.went_to_showdown
    assert a.chips + b.chips + c.chips == 650
    assert c.chips >= 200  # C's 200 uncalled chips came back


def state(**overrides):
    base = dict(
        hole_cards=cards("7c 2d"), board=cards("Ah Kd Qs"), street="flop", pot=40,
        to_call=0, current_bet=0, player_bet=0, stack=500, min_raise_to=10,
        max_raise_to=500, can_raise=True, big_blind=10, num_opponents=2, position=0.5,
    )
    base.update(overrides)
    return GameState(**base)


def test_easy_bot_never_folds_when_check_is_free():
    strat = make_strategy(Difficulty.EASY, random.Random(0))
    for _ in range(300):
        assert strat.decide(state())[0] != Action.FOLD


def test_medium_bot_folds_trash_and_raises_monsters():
    strat = make_strategy(Difficulty.MEDIUM, random.Random(0))
    facing = dict(board=cards("Ah Kd 7s"), pot=100, current_bet=100, to_call=100,
                  min_raise_to=200, max_raise_to=1000, stack=1000, num_opponents=1)
    assert strat.decide(state(hole_cards=cards("3c 2d"), **facing))[0] == Action.FOLD
    assert strat.decide(state(hole_cards=cards("Ac Ad"), **facing))[0] in (Action.RAISE, Action.ALL_IN)


def test_hard_bot_uses_equity():
    strat = make_strategy(Difficulty.HARD, random.Random(0))
    river = dict(board=cards("Ah Kd 7s 2c 9h"), street="river", pot=100, current_bet=300,
                 to_call=300, min_raise_to=600, max_raise_to=1000, stack=1000,
                 num_opponents=1, position=0.0)
    assert strat.decide(state(hole_cards=cards("4c 3d"), **river))[0] == Action.FOLD
    assert strat.decide(state(hole_cards=cards("Ac Ad"), **river))[0] in (Action.RAISE, Action.ALL_IN)
