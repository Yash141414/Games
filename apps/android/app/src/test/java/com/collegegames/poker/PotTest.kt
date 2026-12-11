package com.collegegames.poker

import com.collegegames.poker.engine.HandCategory
import com.collegegames.poker.engine.HandScore
import com.collegegames.poker.engine.Player
import com.collegegames.poker.engine.PotManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertSame
import org.junit.Test

class PotTest {
    private fun s(v: Int) = HandScore(HandCategory.HIGH_CARD, listOf(v))

    private fun putIn(pot: PotManager, p: Player, amount: Int) = pot.addBet(p, p.bet(amount))

    @Test
    fun oneShortAllInCreatesSidePot() {
        val (a, b, c) = listOf(Player("A", 50), Player("B", 200), Player("C", 200))
        val pot = PotManager()
        putIn(pot, a, 50); putIn(pot, b, 150); putIn(pot, c, 150)
        val pots = pot.calculateSidePots()
        assertEquals(listOf(150, 200), pots.map { it.amount })
        assertEquals(setOf(a, b, c), pots[0].eligiblePlayers.toSet())
        assertEquals(setOf(b, c), pots[1].eligiblePlayers.toSet())
    }

    @Test
    fun multipleAllInsAtDifferentLevels() {
        val ps = listOf(Player("A", 30), Player("B", 80), Player("C", 150), Player("D", 300))
        val pot = PotManager()
        listOf(30, 80, 150, 150).forEachIndexed { i, amt -> putIn(pot, ps[i], amt) }
        val pots = pot.calculateSidePots()
        assertEquals(listOf(120, 150, 140), pots.map { it.amount })
        assertEquals(pot.total, pots.sumOf { it.amount })
    }

    @Test
    fun shortestStackWinsMainOnly() {
        val (a, b, c) = listOf(Player("A", 50), Player("B", 200), Player("C", 200))
        val pot = PotManager()
        putIn(pot, a, 50); putIn(pot, b, 200); putIn(pot, c, 200)
        pot.distribute(mapOf(a to s(10), b to s(5), c to s(1)), listOf(a, b, c))
        assertEquals(listOf(150, 300, 0), listOf(a.chips, b.chips, c.chips))
    }

    @Test
    fun foldedMoneyCountsButCannotWin() {
        val (a, b, c) = listOf(Player("A", 100), Player("B", 100), Player("C", 100))
        val pot = PotManager()
        putIn(pot, a, 40); putIn(pot, b, 40); putIn(pot, c, 20)
        c.fold()
        val pots = pot.calculateSidePots()
        assertEquals(1, pots.size)
        assertEquals(100, pots[0].amount)
        assertFalse(c in pots[0].eligiblePlayers)
    }

    @Test
    fun oddChipGoesLeftOfButton() {
        val (a, b, c) = listOf(Player("A", 100), Player("B", 100), Player("C", 100))
        val pot = PotManager()
        putIn(pot, a, 33); putIn(pot, b, 33); putIn(pot, c, 35)
        c.fold()
        pot.distribute(mapOf(a to s(5), b to s(5)), listOf(b, a, c))
        assertEquals(67 + 51, b.chips)
        assertEquals(67 + 50, a.chips)
    }

    @Test
    fun contestedPotsLeaveOutTheUncalledBet() {
        // A shoves 1,045 into B's 990: the extra 55 is refunded, so there is no side pot to show
        val (a, b, c) = listOf(Player("A", 1045), Player("B", 990), Player("C", 1000))
        val pot = PotManager()
        putIn(pot, c, 10); c.fold()
        putIn(pot, a, 1045); putIn(pot, b, 990)
        assertEquals(listOf(1990, 55), pot.calculateSidePots().map { it.amount })
        assertEquals(listOf(1990), pot.contestedPots().map { it.amount })

        // A real side pot stays, minus only the uncalled part
        val (x, y, z) = listOf(Player("X", 50), Player("Y", 200), Player("Z", 300))
        val pot2 = PotManager()
        putIn(pot2, x, 50); putIn(pot2, y, 200); putIn(pot2, z, 300)
        assertEquals(listOf(150, 300), pot2.contestedPots().map { it.amount })
    }

    @Test
    fun returnUncalledBet() {
        val (a, b) = listOf(Player("A", 100), Player("B", 30))
        val pot = PotManager()
        putIn(pot, a, 100); putIn(pot, b, 30)
        val (player, refund) = pot.returnUncalled()!!
        assertSame(a, player)
        assertEquals(70, refund)
        assertEquals(60, pot.total)
    }
}
