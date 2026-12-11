from core.player import Player
from core.pot import PotManager


def setup(stacks):
    players = [Player(name, chips) for name, chips in stacks]
    return players, PotManager()


def put_in(pot, player, amount):
    pot.add_bet(player, player.bet(amount))


def test_single_pot_no_all_in():
    (a, b, c), pot = setup([("A", 100), ("B", 100), ("C", 100)])
    for p in (a, b, c):
        put_in(pot, p, 20)
    pots = pot.calculate_side_pots()
    assert len(pots) == 1
    assert pots[0].amount == 60
    assert set(pots[0].eligible_players) == {a, b, c}


def test_one_short_all_in_creates_side_pot():
    (a, b, c), pot = setup([("A", 50), ("B", 200), ("C", 200)])
    put_in(pot, a, 50)
    put_in(pot, b, 150)
    put_in(pot, c, 150)
    pots = pot.calculate_side_pots()
    assert [p.amount for p in pots] == [150, 200]
    assert set(pots[0].eligible_players) == {a, b, c}
    assert set(pots[1].eligible_players) == {b, c}


def test_multiple_all_ins_at_different_levels():
    (a, b, c, d), pot = setup([("A", 30), ("B", 80), ("C", 150), ("D", 300)])
    put_in(pot, a, 30)
    put_in(pot, b, 80)
    put_in(pot, c, 150)
    put_in(pot, d, 150)
    pots = pot.calculate_side_pots()
    assert [p.amount for p in pots] == [120, 150, 140]
    assert set(pots[0].eligible_players) == {a, b, c, d}
    assert set(pots[1].eligible_players) == {b, c, d}
    assert set(pots[2].eligible_players) == {c, d}
    assert sum(p.amount for p in pots) == pot.total


def test_shortest_stack_wins_main_only():
    (a, b, c), pot = setup([("A", 50), ("B", 200), ("C", 200)])
    put_in(pot, a, 50)
    put_in(pot, b, 200)
    put_in(pot, c, 200)
    payouts = pot.distribute_pot({a: 10, b: 5, c: 1}, [a, b, c])
    assert a.chips == 150  # main pot 50 * 3
    assert b.chips == 300  # side pot 150 * 2
    assert c.chips == 0
    assert len(payouts) == 2


def test_folded_player_money_counts_but_cannot_win():
    (a, b, c), pot = setup([("A", 100), ("B", 100), ("C", 100)])
    put_in(pot, a, 40)
    put_in(pot, b, 40)
    put_in(pot, c, 20)
    c.fold()
    pots = pot.calculate_side_pots()
    assert len(pots) == 1
    assert pots[0].amount == 100
    assert c not in pots[0].eligible_players
    pot.distribute_pot({a: 3, b: 7}, [a, b, c])
    assert b.chips == 160


def test_folded_player_bigger_than_all_in():
    # A all-in for 20, B bets 60, C calls 60 then folds later.
    (a, b, c), pot = setup([("A", 20), ("B", 100), ("C", 100)])
    put_in(pot, a, 20)
    put_in(pot, b, 60)
    put_in(pot, c, 60)
    c.fold()
    pots = pot.calculate_side_pots()
    assert [p.amount for p in pots] == [60, 80]
    assert set(pots[1].eligible_players) == {b}


def test_split_pot_odd_chip_goes_left_of_button():
    (a, b, c), pot = setup([("A", 100), ("B", 100), ("C", 100)])
    put_in(pot, a, 33)
    put_in(pot, b, 33)
    put_in(pot, c, 35)
    c.fold()
    seat_order = [b, a, c]  # B sits first left of the button
    pot.distribute_pot({a: 5, b: 5}, seat_order)  # 101 chips split two ways
    assert b.chips == 67 + 51
    assert a.chips == 67 + 50


def test_three_way_split():
    (a, b, c), pot = setup([("A", 100), ("B", 100), ("C", 100)])
    for p in (a, b, c):
        put_in(pot, p, 100)
    pot.distribute_pot({a: 1, b: 1, c: 1}, [a, b, c])
    assert (a.chips, b.chips, c.chips) == (100, 100, 100)


def test_all_in_tie_with_side_pot():
    (a, b, c), pot = setup([("A", 50), ("B", 100), ("C", 100)])
    put_in(pot, a, 50)
    put_in(pot, b, 100)
    put_in(pot, c, 100)
    pot.distribute_pot({a: 9, b: 9, c: 1}, [a, b, c])
    assert a.chips == 75   # half of the 150 main pot
    assert b.chips == 175  # other half plus the 100 side pot
    assert c.chips == 0


def test_return_uncalled_bet():
    (a, b), pot = setup([("A", 100), ("B", 30)])
    put_in(pot, a, 100)
    put_in(pot, b, 30)
    player, refund = pot.return_uncalled()
    assert player is a and refund == 70
    assert pot.total == 60


def test_chip_conservation():
    (a, b, c, d), pot = setup([("A", 17), ("B", 59), ("C", 111), ("D", 113)])
    for p in (a, b, c, d):
        put_in(pot, p, p.chips)
    pot.return_uncalled()
    total_before = 300
    pot.distribute_pot({a: 4, b: 3, c: 3, d: 1}, [a, b, c, d])
    # D's uncalled 2 chips were refunded outside the pot manager
    assert a.chips + b.chips + c.chips + d.chips + 2 == total_before


def test_award_all():
    (a, b), pot = setup([("A", 100), ("B", 100)])
    put_in(pot, a, 10)
    put_in(pot, b, 20)
    a.fold()
    assert pot.award_all(b) == 30
    assert b.chips == 110
    assert pot.total == 0


def test_contested_pots_leave_out_the_uncalled_bet():
    # A shoves 1,045 into B's 990: the extra 55 is refunded, so there is no side pot to show
    (a, b, c), pot = setup([("A", 1045), ("B", 990), ("C", 1000)])
    put_in(pot, c, 10)
    c.fold()
    put_in(pot, a, 1045)
    put_in(pot, b, 990)
    assert [p.amount for p in pot.calculate_side_pots()] == [1990, 55]
    assert [p.amount for p in pot.contested_pots()] == [1990]

    # A real side pot stays, minus only the uncalled part
    (x, y, z), pot2 = setup([("X", 50), ("Y", 200), ("Z", 300)])
    put_in(pot2, x, 50)
    put_in(pot2, y, 200)
    put_in(pot2, z, 300)
    assert [p.amount for p in pot2.contested_pots()] == [150, 300]
