import random
from dataclasses import replace

from ai.profiles import Difficulty
from ai.strategy import make_strategy
from core.player import Action, BotPlayer, Player
from core.stats import SessionStats
from variants import GameUI, Omaha, TexasHoldem


class ScriptedPlayer(Player):
    def __init__(self, name, chips, script=()):
        super().__init__(name, chips, is_human=True)
        self.script = list(script)


class ScriptedUI(GameUI):
    def get_human_action(self, game, player, state):
        return player.script.pop(0) if player.script else (Action.CHECK, 0)


def play(players, seed=1):
    game = TexasHoldem(players, 5, 10, ui=ScriptedUI(), rng=random.Random(seed))
    return game, game.play_hand()


def test_history_records_blinds_and_actions_in_order():
    a = ScriptedPlayer("A", 1000, [(Action.RAISE, 30)])  # button acts first
    b = ScriptedPlayer("B", 1000, [(Action.FOLD, 0)])  # small blind
    c = ScriptedPlayer("C", 1000, [(Action.FOLD, 0)])  # big blind
    _, result = play([a, b, c])
    kinds = [(r.player, r.kind, r.amount) for r in result.actions]
    assert kinds == [
        ("B", "post_sb", 5),
        ("C", "post_bb", 10),
        ("A", "raise", 30),
        ("B", "fold", 0),
        ("C", "fold", 0),
        ("A", "refund", 20),
    ]
    assert result.pot_total == 25
    assert result.players == ["A", "B", "C"]
    assert set(result.hole_cards) == {"A", "B", "C"}
    assert all(len(cards) == 2 for cards in result.hole_cards.values())


def test_vpip_pfr_and_net_for_one_hand():
    a = ScriptedPlayer("A", 1000, [(Action.RAISE, 30)])
    b = ScriptedPlayer("B", 1000, [(Action.CALL, 0), (Action.FOLD, 0)])
    c = ScriptedPlayer("C", 1000, [(Action.FOLD, 0)])
    _, result = play([a, b, c])
    stats = SessionStats()
    stats.record_hand(result)
    sa, sb, sc = stats.get("A"), stats.get("B"), stats.get("C")
    assert (sa.vpip_hands, sa.pfr_hands, sa.bets_raises) == (1, 1, 1)
    assert (sb.vpip_hands, sb.pfr_hands, sb.calls) == (1, 0, 1)
    assert (sc.vpip_hands, sc.pfr_hands) == (0, 0)  # posting the big blind is not voluntary
    assert sa.hands_won == 1 and sa.net == 40 and sa.biggest_pot == 70
    assert sb.net == -30 and sc.net == -10
    assert stats.biggest_pot == 70


def test_aggression_factor():
    stats = SessionStats()
    s = stats.get("X")
    assert s.aggression == 0.0
    s.bets_raises = 3
    assert s.aggression == float("inf")
    s.calls = 2
    assert s.aggression == 1.5


def test_stats_stay_consistent_over_many_hands():
    rng = random.Random(9)
    levels = [Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD]
    for variant in (TexasHoldem, Omaha):
        bots = []
        for i in range(5):
            strategy = make_strategy(levels[i % 3], random.Random(rng.random()))
            strategy.profile = replace(strategy.profile, simulations_holdem=20, simulations_omaha=8)
            bots.append(BotPlayer(f"Bot{i}", 500, levels[i % 3], strategy))
        game = variant(bots, 5, 10, rng=rng)
        stats = SessionStats()
        for _ in range(30):
            result = game.play_hand()
            if result is None:
                break
            stats.record_hand(result)
        assert sum(s.net for s in stats.players.values()) == 0
        for s in stats.players.values():
            assert s.hands_won <= s.hands
            assert s.pfr_hands <= s.vpip_hands <= s.hands
            assert s.showdowns_won <= s.showdowns
            assert s.net == next(b.chips for b in bots if b.name == s.name) - 500
