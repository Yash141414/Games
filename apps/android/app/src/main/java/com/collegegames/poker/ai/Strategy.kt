package com.collegegames.poker.ai

import com.collegegames.poker.engine.Action
import com.collegegames.poker.engine.Card
import com.collegegames.poker.engine.Decision
import com.collegegames.poker.engine.GameState
import com.collegegames.poker.engine.HandCategory
import com.collegegames.poker.engine.HandEvaluator
import com.collegegames.poker.engine.Rank
import com.collegegames.poker.engine.Street
import kotlin.math.ceil
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.random.Random

// --------------------------------------------------------------------------- helpers

/** Check if free, otherwise call. */
fun passive(state: GameState): Decision = Decision(if (state.canCheck) Action.CHECK else Action.CALL)

fun foldOrCheck(state: GameState): Decision = Decision(if (state.canCheck) Action.CHECK else Action.FOLD)

/** A legal raise as close as possible to [target] (a total bet). */
fun raiseTo(state: GameState, target: Double): Decision {
    if (!state.canRaise || state.stack <= state.toCall) return passive(state) // a big call is an all-in call
    val total = target.roundToInt().coerceAtLeast(state.minRaiseTo).coerceAtMost(state.maxRaiseTo)
    if (total >= state.allInTotal) return Decision(Action.ALL_IN)
    if (total <= state.currentBet) return passive(state)
    return Decision(Action.RAISE, total)
}

/** Bill Chen's starting hand formula for Hold'em (about -1 to 20). */
fun chenScore(hole: List<Card>): Double {
    val (a, b) = hole.sortedByDescending { it.rank.value }
    val hi = a.rank.value
    var score = when (hi) {
        14 -> 10.0
        13 -> 8.0
        12 -> 7.0
        11 -> 6.0
        else -> hi / 2.0
    }
    if (a.rank == b.rank) return maxOf(score * 2, 5.0)
    if (a.suit == b.suit) score += 2
    val gap = hi - b.rank.value - 1
    score -= when (gap) {
        0 -> 0.0
        1 -> 1.0
        2 -> 2.0
        3 -> 4.0
        else -> 5.0
    }
    if (gap <= 1 && hi < 12) score += 1
    return ceil(score)
}

/** Rough starting hand score for Omaha on a Chen-like 0-20 scale. */
fun omahaPreflopScore(hole: List<Card>): Double {
    val ranks = hole.map { it.rank.value }.sortedDescending()
    val rankCounts = ranks.groupingBy { it }.eachCount()
    val suitCounts = hole.groupingBy { it.suit }.eachCount()
    var score = 0.0
    for (r in ranks) {
        if (r >= 10) score += 1.5
        if (r == 14) score += 1
    }
    for ((r, n) in rankCounts) {
        if (n == 2) score += if (r >= 10) 4 else 2
        else if (n >= 3) score -= 4 // trips or quads in hand block each other
    }
    for ((suit, n) in suitCounts) {
        if (n == 2) {
            score += 2
            if (hole.any { it.rank == Rank.ACE && it.suit == suit }) score += 1
        } else if (n >= 3) {
            score += 0.5
        }
    }
    val unique = rankCounts.keys.sortedDescending()
    if (unique.size == 4 && unique.first() - unique.last() <= 4) score += 4
    score += (0 until unique.size - 1).count { unique[it] - unique[it + 1] <= 2 }
    return score
}

fun preflopScore(state: GameState): Double =
    if (state.isOmaha) omahaPreflopScore(state.holeCards) else chenScore(state.holeCards)

/** Did the latest board card make the board scarier (overcard, flush or straight)? */
fun isScareCard(board: List<Card>): Boolean {
    if (board.size < 4) return false
    val last = board.last()
    val earlier = board.dropLast(1)
    if (last.rank.value >= 13 && earlier.all { it.rank.value < last.rank.value }) return true
    if (board.count { it.suit == last.suit } == 3) return true
    val ranks = board.map { it.rank.value }.distinct().sorted()
    for (i in 0..ranks.size - 3) {
        val window = ranks.subList(i, i + 3)
        if (window.last() - window.first() <= 4 && last.rank.value in window) return true
    }
    return false
}

/**
 * Monte Carlo estimate of the chance to win against random opponent hands.
 * Ties count as a fractional win. Returns 0..1.
 */
fun estimateEquity(
    hole: List<Card>,
    board: List<Card>,
    numOpponents: Int,
    iterations: Int,
    isOmaha: Boolean,
    random: Random,
): Double {
    val opponents = maxOf(1, numOpponents)
    val known = (hole + board).toSet()
    val remaining = Card.FULL_DECK.filter { it !in known }.toMutableList()
    val holeSize = hole.size
    val needBoard = 5 - board.size
    val draw = opponents * holeSize + needBoard
    fun score(h: List<Card>, b: List<Card>) =
        if (isOmaha) HandEvaluator.evaluateOmaha(h, b) else HandEvaluator.evaluate(h + b)

    var total = 0.0
    repeat(iterations) {
        // Partial Fisher-Yates: the first `draw` cards become a random sample
        for (i in 0 until draw) {
            val j = i + random.nextInt(remaining.size - i)
            val tmp = remaining[i]
            remaining[i] = remaining[j]
            remaining[j] = tmp
        }
        val fullBoard = board + remaining.subList(0, needBoard)
        val mine = score(hole, fullBoard)
        var ties = 0
        var lost = false
        for (o in 0 until opponents) {
            val start = needBoard + o * holeSize
            val theirs = score(remaining.subList(start, start + holeSize).toList(), fullBoard)
            val cmp = theirs.compareTo(mine)
            if (cmp > 0) {
                lost = true
                break
            }
            if (cmp == 0) ties++
        }
        if (!lost) total += 1.0 / (ties + 1)
    }
    return total / iterations
}

/** Approximate outs for flush and open-ended straight draws. */
private fun drawOuts(state: GameState): Int {
    if (state.street != Street.FLOP && state.street != Street.TURN) return 0
    val hole = state.holeCards
    val board = state.board
    var outs = 0
    for ((suit, nBoard) in board.groupingBy { it.suit }.eachCount()) {
        val nHole = hole.count { it.suit == suit }
        if (state.isOmaha) {
            if (nHole >= 2 && nBoard == 2) outs = maxOf(outs, 9)
        } else if (nHole >= 1 && nHole + nBoard == 4) {
            outs = maxOf(outs, 9)
        }
    }
    val ranks = (hole + board).map { it.rank.value }.toMutableSet()
    if (14 in ranks) ranks.add(1)
    val holeRanks = hole.map { it.rank.value }.toMutableSet()
    if (14 in holeRanks) holeRanks.add(1)
    for (low in 2..10) {
        val window = (low until low + 4).toSet()
        if (ranks.containsAll(window) && window.any { it in holeRanks } && low + 3 < 14) {
            outs += if (outs == 0) 8 else 6
            break
        }
    }
    return outs
}

/** Rough chance (0..1) that the current hand is best, used by the Medium bot. */
fun madeHandStrength(state: GameState): Double {
    val hole = state.holeCards
    val board = state.board
    val score = if (state.isOmaha) HandEvaluator.evaluateOmaha(hole, board) else HandEvaluator.evaluate(hole + board)
    var base = when (score.category) {
        HandCategory.HIGH_CARD -> 0.12
        HandCategory.ONE_PAIR -> {
            val pairRank = score.tiebreak[0]
            val topBoard = board.maxOf { it.rank.value }
            when {
                hole.none { it.rank.value == pairRank } -> 0.15 // the pair is on the board
                pairRank >= topBoard -> 0.60 // top pair or overpair
                else -> 0.42
            }
        }
        HandCategory.TWO_PAIR -> 0.75
        HandCategory.THREE_OF_A_KIND -> 0.82
        HandCategory.STRAIGHT -> 0.86
        HandCategory.FLUSH -> 0.90
        HandCategory.FULL_HOUSE -> 0.95
        HandCategory.FOUR_OF_A_KIND -> 0.99
        HandCategory.STRAIGHT_FLUSH, HandCategory.ROYAL_FLUSH -> 1.0
    }
    if (state.isOmaha) base *= 0.85 // Omaha hands run much closer together
    val drawEquity = drawOuts(state) * if (state.street == Street.FLOP) 0.04 else 0.02
    val strength = maxOf(base, drawEquity)
    // More opponents means a lower chance this hand holds up
    return strength.pow(1 + 0.3 * (maxOf(1, state.numOpponents) - 1))
}

// --------------------------------------------------------------------------- strategies

abstract class Strategy(val profile: BotProfile, protected val random: Random) {
    abstract fun decide(state: GameState): Decision
}

/** The Fish: mostly random, loves to call, never folds a free check. */
class EasyStrategy(profile: BotProfile, random: Random) : Strategy(profile, random) {
    override fun decide(state: GameState): Decision {
        val roll = random.nextDouble() * (profile.callWeight + profile.raiseWeight + profile.foldWeight)
        return when {
            roll < profile.callWeight -> passive(state)
            roll < profile.callWeight + profile.raiseWeight && state.canRaise -> {
                val bump = listOf(1, 1, 2, 3).random(random) * state.bigBlind
                raiseTo(state, maxOf(state.minRaiseTo, state.currentBet + bump).toDouble())
            }
            roll < profile.callWeight + profile.raiseWeight -> passive(state)
            else -> foldOrCheck(state)
        }
    }
}

/** The Regular: starting hand strength, made-hand strength and pot odds. */
class MediumStrategy(profile: BotProfile, random: Random) : Strategy(profile, random) {
    override fun decide(state: GameState): Decision =
        if (state.street == Street.PREFLOP) preflop(state) else postflop(state)

    private fun preflop(state: GameState): Decision {
        var score = preflopScore(state)
        if (state.isLatePosition) score += 1
        val bb = state.bigBlind
        return when {
            score >= 10 -> raiseTo(state, maxOf(state.currentBet * 3, bb * 3).toDouble())
            score >= 7 -> if (state.toCall <= bb * 4 || score >= 9) passive(state) else foldOrCheck(state)
            score >= 5 && state.toCall <= bb -> passive(state)
            else -> foldOrCheck(state)
        }
    }

    private fun postflop(state: GameState): Decision {
        val strength = madeHandStrength(state)
        val pot = state.pot.toDouble()
        if (state.canCheck) {
            return when {
                strength >= 0.70 -> raiseTo(state, pot * 0.66)
                strength >= 0.5 && random.nextDouble() < 0.5 -> raiseTo(state, pot * 0.5)
                random.nextDouble() < profile.bluffFrequency -> raiseTo(state, pot * 0.5)
                else -> Decision(Action.CHECK)
            }
        }
        return when {
            strength >= 0.70 ->
                if (strength >= 0.82 || random.nextDouble() < 0.6) raiseTo(state, state.currentBet + pot * 0.75)
                else Decision(Action.CALL)
            strength >= state.potOdds + 0.05 -> Decision(Action.CALL)
            else -> Decision(Action.FOLD)
        }
    }
}

/** The Shark: Monte Carlo equity, expected value, position and calculated bluffs. */
class HardStrategy(profile: BotProfile, random: Random) : Strategy(profile, random) {
    fun equity(state: GameState): Double {
        val sims = if (state.isOmaha) profile.simulationsOmaha else profile.simulationsHoldem
        return estimateEquity(state.holeCards, state.board, state.numOpponents, sims, state.isOmaha, random)
    }

    override fun decide(state: GameState): Decision = decideWithEquity(state, equity(state))

    /** The Shark's decision given an equity that was already estimated. */
    fun decideWithEquity(state: GameState, eq: Double): Decision {
        val fairShare = 1.0 / (state.numOpponents + 1)
        var raiseThreshold = (fairShare * 1.6).coerceIn(0.3, 0.75)
        if (state.isLatePosition) raiseThreshold -= profile.latePositionBonus
        val pot = state.pot.toDouble()
        val evCall = eq * pot - (1 - eq) * state.toCall

        if (state.canCheck) {
            if (eq >= raiseThreshold) {
                var size = 0.5 + minOf(0.5, eq - raiseThreshold) // 50%-100% of the pot
                if (state.street == Street.RIVER && eq >= 0.9) size = 1.25
                return raiseTo(state, maxOf(pot * size, state.bigBlind.toDouble()))
            }
            val bluffSpot = state.street != Street.PREFLOP && (state.isLatePosition || isScareCard(state.board))
            if (bluffSpot && random.nextDouble() < profile.bluffFrequency) {
                return raiseTo(state, pot * (0.5 + random.nextDouble() * 0.25))
            }
            return Decision(Action.CHECK)
        }
        if (evCall < 0) {
            if (state.isLatePosition && state.street != Street.PREFLOP &&
                random.nextDouble() < profile.bluffFrequency / 3
            ) {
                return raiseTo(state, state.currentBet * 2.5 + pot * 0.25)
            }
            return Decision(Action.FOLD)
        }
        if (eq >= raiseThreshold + 0.1) {
            if (state.street == Street.PREFLOP) {
                return raiseTo(state, maxOf(state.currentBet * 3, state.bigBlind * 3).toDouble())
            }
            return raiseTo(state, state.currentBet + pot * (0.6 + random.nextDouble() * 0.4))
        }
        return Decision(Action.CALL)
    }
}

fun makeStrategy(difficulty: Difficulty, random: Random = Random.Default, profile: BotProfile = difficulty.profile): Strategy =
    when (difficulty) {
        Difficulty.EASY -> EasyStrategy(profile, random)
        Difficulty.MEDIUM -> MediumStrategy(profile, random)
        Difficulty.HARD -> HardStrategy(profile, random)
    }
