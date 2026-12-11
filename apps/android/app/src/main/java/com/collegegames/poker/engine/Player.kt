package com.collegegames.poker.engine

import com.collegegames.poker.ai.Difficulty
import com.collegegames.poker.ai.Strategy

enum class Action { FOLD, CHECK, CALL, RAISE, ALL_IN }

/** A move. For RAISE, [amount] is the total bet to raise to, not the increase. */
data class Decision(val action: Action, val amount: Int = 0)

/**
 * A seat at the table. Equality is identity, so players can key maps.
 * Bots carry a [strategy]; the human has none.
 */
class Player(
    val name: String,
    var chips: Int,
    val isHuman: Boolean = false,
    val difficulty: Difficulty? = null,
    val strategy: Strategy? = null,
) {
    var holeCards: List<Card> = emptyList()
    var currentBet = 0 // chips put in during the current betting round
    var isFolded = false
    var isAllIn = false

    /** Still able to act: not folded and not all-in. */
    val isActive: Boolean get() = !isFolded && !isAllIn

    /** Moves chips from the stack into the current bet, capped at the stack. */
    fun bet(amount: Int): Int {
        require(amount >= 0) { "Cannot bet a negative amount" }
        val paid = minOf(amount, chips)
        chips -= paid
        currentBet += paid
        if (chips == 0) isAllIn = true
        return paid
    }

    fun fold() {
        isFolded = true
    }

    fun resetForRound() {
        currentBet = 0
    }

    fun resetForHand() {
        holeCards = emptyList()
        currentBet = 0
        isFolded = false
        isAllIn = false
    }

    fun makeDecision(state: GameState): Decision =
        strategy?.decide(state) ?: error("$name has no strategy")

    override fun toString(): String = "Player($name, chips=$chips)"
}

/** Everything a decision maker (bot, coach or human) is allowed to know. */
data class GameState(
    val holeCards: List<Card>,
    val board: List<Card>,
    val street: Street,
    val pot: Int, // all chips in the middle, including this round's bets
    val toCall: Int,
    val currentBet: Int, // highest bet this round
    val playerBet: Int, // this player's bet this round
    val stack: Int,
    val minRaiseTo: Int,
    val maxRaiseTo: Int, // all-in in No-Limit, the pot limit in Pot-Limit
    val canRaise: Boolean,
    val bigBlind: Int,
    val numOpponents: Int, // opponents who have not folded
    val position: Double, // 0.0 = first to act, 1.0 = last to act
    val isOmaha: Boolean = false,
) {
    val canCheck: Boolean get() = toCall == 0
    val potOdds: Double get() = if (toCall <= 0) 0.0 else toCall.toDouble() / (pot + toCall)
    val isLatePosition: Boolean get() = position >= 0.66
    val allInTotal: Int get() = playerBet + stack
}
