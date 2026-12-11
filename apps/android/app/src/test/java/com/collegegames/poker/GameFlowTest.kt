package com.collegegames.poker

import com.collegegames.poker.ai.Coach
import com.collegegames.poker.ai.Difficulty
import com.collegegames.poker.ai.makeStrategy
import com.collegegames.poker.engine.Action
import com.collegegames.poker.engine.Decision
import com.collegegames.poker.engine.GameListener
import com.collegegames.poker.engine.GameState
import com.collegegames.poker.engine.HandCategory
import com.collegegames.poker.engine.HandEvaluator
import com.collegegames.poker.engine.HandScore
import com.collegegames.poker.engine.Player
import com.collegegames.poker.engine.PokerGame
import com.collegegames.poker.engine.SessionStats
import com.collegegames.poker.engine.Street
import com.collegegames.poker.engine.Variant
import com.collegegames.poker.engine.cards
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

/** A "human" that follows a fixed script, and records what it was told. */
private class ScriptedListener(private val scripts: Map<String, MutableList<Decision>>) : GameListener {
    val log = mutableListOf<String>()
    val states = mutableListOf<Pair<String, GameState>>()

    override suspend fun onAction(game: PokerGame, player: Player, text: String) {
        log.add("${player.name} $text")
    }

    override suspend fun humanAction(game: PokerGame, player: Player, state: GameState): Decision {
        states.add(player.name to state)
        return scripts[player.name]?.removeFirstOrNull() ?: Decision(Action.CHECK)
    }
}

class GameFlowTest {
    private fun bots(random: Random, stacks: List<Int>): List<Player> {
        val levels = Difficulty.entries
        return stacks.mapIndexed { i, chips ->
            val d = levels[i % 3]
            val fast = d.profile.copy(simulationsHoldem = 25, simulationsOmaha = 10)
            Player("Bot$i", chips, difficulty = d, strategy = makeStrategy(d, Random(random.nextLong()), fast))
        }
    }

    @Test
    fun chipsAreConservedInBothVariants() = runBlocking {
        for (variant in Variant.entries) {
            val random = Random(42)
            val players = bots(random, listOf(500, 300, 1000, 150, 800))
            val total = players.sumOf { it.chips }
            val game = PokerGame(players, variant, 5, 10, random = random)
            val stats = SessionStats()
            var hands = 0
            while (hands < 60) {
                val result = game.playHand() ?: break
                stats.recordHand(result)
                hands++
                assertEquals(total, players.sumOf { it.chips })
                assertTrue(players.all { it.chips >= 0 })
            }
            assertTrue(hands > 0)
            assertEquals(0, stats.players.values.sumOf { it.net })
            for (s in stats.players.values) {
                assertTrue(s.pfrHands <= s.vpipHands && s.vpipHands <= s.hands)
                assertEquals(players.first { it.name == s.name }.chips - starting.getValue(s.name), s.net)
            }
        }
    }

    private val starting = mapOf("Bot0" to 500, "Bot1" to 300, "Bot2" to 1000, "Bot3" to 150, "Bot4" to 800)

    private fun human(name: String, chips: Int) = Player(name, chips, isHuman = true)

    @Test
    fun headsUpButtonPostsSmallBlindAndActsFirst() = runBlocking {
        val a = human("A", 100)
        val b = human("B", 100)
        val listener = ScriptedListener(mapOf("A" to mutableListOf(Decision(Action.FOLD))))
        val game = PokerGame(listOf(a, b), Variant.HOLDEM, 1, 2, listener, Random(1))
        val result = game.playHand()!!
        assertEquals("A posts small blind 1", listener.log[0])
        assertEquals("A folds", listener.log[2])
        assertEquals(mapOf("B" to 2), result.winningsByName) // B's unmatched chip is refunded first
        assertEquals(99 to 101, a.chips to b.chips)
    }

    @Test
    fun minimumRaiseIsEnforced() = runBlocking {
        val scripts = mapOf(
            "A" to mutableListOf(Decision(Action.CALL), Decision(Action.FOLD)),
            "B" to mutableListOf(Decision(Action.CALL), Decision(Action.FOLD)),
            "C" to mutableListOf(Decision(Action.RAISE, 3)),
        )
        val listener = ScriptedListener(scripts)
        PokerGame(listOf(human("A", 100), human("B", 100), human("C", 100)), Variant.HOLDEM, 1, 2, listener, Random(1))
            .playHand()
        assertTrue(listener.log.toString(), "C raises to 4" in listener.log)
    }

    @Test
    fun shortAllInDoesNotReopenRaising() = runBlocking {
        val scripts = mapOf(
            "C" to mutableListOf(Decision(Action.CALL), Decision(Action.CALL)), // button, acts first
            "A" to mutableListOf(Decision(Action.RAISE, 100), Decision(Action.CALL)), // small blind
            "B" to mutableListOf(Decision(Action.ALL_IN)), // big blind: +30 is not a full raise
        )
        val listener = ScriptedListener(scripts)
        val game = PokerGame(listOf(human("C", 1000), human("A", 1000), human("B", 130)), Variant.HOLDEM, 5, 10,
            listener, Random(3))
        game.startHand()
        game.postBlinds()
        game.dealHoleCards()
        game.bettingRound(Street.PREFLOP)
        assertEquals(130, game.currentBet)
        assertTrue(listener.states.last { it.first == "C" }.second.canRaise)
        assertFalse(listener.states.last { it.first == "A" }.second.canRaise)
    }

    @Test
    fun potLimitAndNoLimitMaximums() {
        val (a, b, c) = listOf(Player("A", 1000), Player("B", 1000), Player("C", 1000))
        val omaha = PokerGame(listOf(a, b, c), Variant.OMAHA, 5, 10, random = Random(0))
        omaha.startHand()
        runBlocking { omaha.postBlinds() }
        assertEquals(35, omaha.maxRaiseTo(a)) // pot 15, call 10 makes 25, raise 25 more
        val (d, e) = listOf(Player("D", 1000), Player("E", 1000))
        val holdem = PokerGame(listOf(d, e), Variant.HOLDEM, 5, 10, random = Random(0))
        holdem.startHand()
        runBlocking { holdem.postBlinds() }
        assertEquals(1000, holdem.maxRaiseTo(d))
    }

    @Test
    fun omahaUsesExactlyTwoHoleCards() {
        val hole = cards("Ah Kc Qd 2s")
        val board = cards("3h 7h 9h Jh 5c")
        assertEquals(HandCategory.FLUSH, HandEvaluator.evaluate(hole + board).category)
        assertNotEquals(HandCategory.FLUSH, HandEvaluator.evaluateOmaha(hole, board).category)
        assertEquals(HandScore(HandCategory.ONE_PAIR, listOf(14, 9, 8, 7)),
            HandEvaluator.evaluateOmaha(cards("As Ad Kc Kh"), cards("5c 6d 7h 8s 9c")))
        assertEquals(HandScore(HandCategory.THREE_OF_A_KIND, listOf(13, 5, 4)),
            HandEvaluator.evaluateOmaha(cards("2c 3d 4h 5s"), cards("Ks Kd Kh 9s 9c")))
    }

    @Test
    fun historyAndStatsForOneHand() = runBlocking {
        val scripts = mapOf(
            "A" to mutableListOf(Decision(Action.RAISE, 30)),
            "B" to mutableListOf(Decision(Action.CALL), Decision(Action.FOLD)),
            "C" to mutableListOf(Decision(Action.FOLD)),
        )
        val game = PokerGame(listOf(human("A", 1000), human("B", 1000), human("C", 1000)), Variant.HOLDEM, 5, 10,
            ScriptedListener(scripts), Random(1))
        val result = game.playHand()!!
        val stats = SessionStats().apply { recordHand(result) }
        val (sa, sb, sc) = listOf("A", "B", "C").map(stats::get)
        assertEquals(listOf(1, 1, 1), listOf(sa.vpipHands, sa.pfrHands, sa.betsRaises))
        assertEquals(listOf(1, 0, 1), listOf(sb.vpipHands, sb.pfrHands, sb.calls))
        assertEquals(0, sc.vpipHands) // posting the big blind is not voluntary
        assertEquals(40, sa.net)
        assertEquals(-30, sb.net)
        assertEquals(-10, sc.net)
        assertEquals(70, stats.biggestPot)
    }

    @Test
    fun coachAdvice() {
        val base = GameState(cards("As Ah"), emptyList(), Street.PREFLOP, 15, 5, 10, 5, 995, 20, 1000, true, 10, 1, 1.0)
        val aces = Coach.advise(base, Random(1))
        assertTrue(aces.equity > 0.75)
        assertTrue("premium" in aces.startingHand)
        val river = base.copy(holeCards = cards("4c 3d"), board = cards("Ah Kd 7s 2c 9h"), street = Street.RIVER,
            pot = 100, currentBet = 300, playerBet = 0, toCall = 300, minRaiseTo = 600, stack = 1000, position = 0.0)
        val bad = Coach.advise(river, Random(2))
        assertTrue(bad.equity < bad.needed)
        assertTrue("Folding" in bad.verdict)
        val rng = Random(4)
        repeat(25) {
            val s = base.copy(holeCards = cards(listOf("As Kd", "7c 2d", "Qh Qd", "9s 8s").random(rng)),
                toCall = listOf(0, 5, 50).random(rng), canRaise = rng.nextDouble() < 0.7)
            val advice = Coach.advise(s, rng)
            if (advice.hint.action == Action.RAISE) {
                assertTrue(s.canRaise && advice.hint.amount in s.minRaiseTo..s.maxRaiseTo)
            }
            if (s.toCall == 0) assertNotEquals(Action.FOLD, advice.hint.action)
        }
    }
}
