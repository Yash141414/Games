package com.collegegames.poker.ai

import com.collegegames.poker.engine.Action
import com.collegegames.poker.engine.Decision
import com.collegegames.poker.engine.GameState
import com.collegegames.poker.engine.Street
import java.util.Locale
import kotlin.math.roundToInt
import kotlin.random.Random

/** Advice for the human: win chance, pot odds and what the Shark would do. */
data class Advice(
    val equity: Double, // estimated chance to win, 0..1
    val needed: Double, // equity needed to call profitably (pot odds), 0..1
    val evCall: Double, // chips expected from calling
    val verdict: String,
    val startingHand: String, // before the flop only
    val hint: Decision,
    val hintText: String,
)

object Coach {
    private const val ROLLOUTS_HOLDEM = 400
    private const val ROLLOUTS_OMAHA = 150

    private fun pct(x: Double) = "${(x * 100).roundToInt()}%"

    private fun chips(x: Double): String {
        val r = x.roundToInt()
        return (if (r >= 0) "+" else "") + String.format(Locale.US, "%,d", r)
    }

    fun describeStartingHand(state: GameState): String {
        return if (state.isOmaha) {
            val score = omahaPreflopScore(state.holeCards)
            val label = when {
                score >= 14 -> "premium"
                score >= 10 -> "strong"
                score >= 6 -> "playable"
                else -> "weak"
            }
            "Starting hand: $label (score ${score.roundToInt()})"
        } else {
            val score = chenScore(state.holeCards)
            val label = when {
                score >= 12 -> "premium"
                score >= 9 -> "strong"
                score >= 7 -> "playable"
                score >= 5 -> "marginal"
                else -> "weak"
            }
            "Starting hand: $label (Chen score ${score.roundToInt()})"
        }
    }

    fun describe(decision: Decision, state: GameState): String = when {
        decision.action == Action.FOLD -> "Fold"
        decision.action == Action.CHECK || (decision.action == Action.CALL && state.toCall == 0) -> "Check"
        decision.action == Action.CALL -> "Call ${String.format(Locale.US, "%,d", state.toCall)}"
        decision.action == Action.ALL_IN ->
            "Go all-in (${String.format(Locale.US, "%,d", minOf(state.allInTotal, state.maxRaiseTo))})"
        else -> (if (state.currentBet == 0) "Bet " else "Raise to ") + String.format(Locale.US, "%,d", decision.amount)
    }

    fun advise(state: GameState, random: Random = Random.Default): Advice {
        val equity = estimateEquity(
            state.holeCards, state.board, state.numOpponents,
            if (state.isOmaha) ROLLOUTS_OMAHA else ROLLOUTS_HOLDEM, state.isOmaha, random,
        )
        val needed = state.potOdds
        val evCall = equity * state.pot - (1 - equity) * state.toCall
        val verdict = when {
            state.toCall == 0 && equity >= 0.6 ->
                "You have ~${pct(equity)} to win. Betting for value is good here."
            state.toCall == 0 && equity >= 1.0 / (state.numOpponents + 1) ->
                "You have ~${pct(equity)} to win, above your fair share. Checking or a small bet are fine."
            state.toCall == 0 ->
                "You have ~${pct(equity)} to win. Checking is free, so take the free card."
            kotlin.math.abs(equity - needed) < 0.01 ->
                // Too close to call either way; don't say "only" about two numbers that read the same
                "You need ${pct(needed)} to call and have ~${pct(equity)}. It's about break-even (calling is about ${chips(evCall)} chips)."
            equity >= needed ->
                "You need ${pct(needed)} to call and have ~${pct(equity)}. Calling is profitable (about ${chips(evCall)} chips)."
            else ->
                "You need ${pct(needed)} to call but have only ~${pct(equity)}. Folding saves chips (calling is about ${chips(evCall)})."
        }
        val shark = HardStrategy(Difficulty.HARD.profile, Random(random.nextLong()))
        val hint = shark.decideWithEquity(state, equity)
        return Advice(
            equity = equity,
            needed = needed,
            evCall = evCall,
            verdict = verdict,
            startingHand = if (state.street == Street.PREFLOP) describeStartingHand(state) else "",
            hint = hint,
            hintText = "The Shark would: ${describe(hint, state)}",
        )
    }
}
