package com.collegegames.poker.engine

data class SidePot(val amount: Int, val eligiblePlayers: List<Player>)

data class Payout(
    val potIndex: Int,
    val potAmount: Int,
    val winners: List<Player>,
    val amounts: Map<Player, Int>,
)

/** Tracks every player's total contribution for one hand. */
class PotManager {
    private val contributions = LinkedHashMap<Player, Int>()

    val total: Int get() = contributions.values.sum()

    fun reset() = contributions.clear()

    fun contribution(player: Player): Int = contributions[player] ?: 0

    fun addBet(player: Player, amount: Int) {
        require(amount >= 0) { "Bet amount cannot be negative" }
        contributions[player] = contribution(player) + amount
    }

    /**
     * Takes back the part of the biggest bet that nobody matched and returns
     * (player, refund). The caller adds the refund to the player's stack.
     */
    fun returnUncalled(): Pair<Player, Int>? {
        if (contributions.isEmpty()) return null
        val ordered = contributions.entries.sortedByDescending { it.value }
        val (top, topAmount) = ordered[0].toPair()
        val second = ordered.getOrNull(1)?.value ?: 0
        if (topAmount > second) {
            contributions[top] = second
            return top to (topAmount - second)
        }
        return null
    }

    /**
     * Splits contributions into the main pot followed by side pots. Each layer
     * is capped by the smallest remaining contribution of a player still in
     * the hand. Folded players' chips count but they cannot win.
     */
    fun calculateSidePots(): List<SidePot> {
        val remaining = LinkedHashMap(contributions.filterValues { it > 0 })
        val pots = mutableListOf<SidePot>()
        while (remaining.isNotEmpty()) {
            val live = remaining.keys.filter { !it.isFolded }
            if (live.isEmpty()) {
                // Only dead money left: it belongs to the last pot
                val leftover = remaining.values.sum()
                if (pots.isNotEmpty()) {
                    pots[pots.size - 1] = pots.last().copy(amount = pots.last().amount + leftover)
                } else {
                    pots.add(SidePot(leftover, emptyList()))
                }
                break
            }
            val level = live.minOf { remaining.getValue(it) }
            var amount = 0
            for (p in remaining.keys.toList()) {
                val take = minOf(remaining.getValue(p), level)
                amount += take
                val left = remaining.getValue(p) - take
                if (left == 0) remaining.remove(p) else remaining[p] = left
            }
            if (pots.isNotEmpty() && pots.last().eligiblePlayers.toSet() == live.toSet()) {
                pots[pots.size - 1] = pots.last().copy(amount = pots.last().amount + amount)
            } else {
                pots.add(SidePot(amount, live))
            }
        }
        return pots
    }

    /**
     * Pays each pot to the best hand among its eligible players and adds the
     * chips to their stacks. Odd chips from a split go to the earliest winner
     * in [seatOrder] (players starting left of the button).
     */
    /**
     * Side pots as shown to the players: the same as [calculateSidePots] but without the part of the
     * biggest bet that nobody has matched. That money is refunded, not won.
     */
    fun contestedPots(): List<SidePot> {
        val pots = calculateSidePots().toMutableList()
        val amounts = contributions.values.sortedDescending()
        val uncalled = if (amounts.isEmpty()) 0 else amounts[0] - (amounts.getOrNull(1) ?: 0)
        if (uncalled > 0 && pots.isNotEmpty()) {
            val last = pots.removeAt(pots.lastIndex)
            if (last.amount - uncalled > 0) pots.add(last.copy(amount = last.amount - uncalled))
        }
        return pots
    }

    fun distribute(handScores: Map<Player, HandScore>, seatOrder: List<Player>): List<Payout> {
        val position = seatOrder.withIndex().associate { it.value to it.index }
        val payouts = mutableListOf<Payout>()
        for ((index, pot) in calculateSidePots().withIndex()) {
            val contenders = pot.eligiblePlayers.filter { it in handScores }
            if (contenders.isEmpty()) continue
            val best = contenders.maxOf { handScores.getValue(it) }
            val winners = contenders.filter { handScores.getValue(it) == best }
                .sortedBy { position[it] ?: Int.MAX_VALUE }
            val share = pot.amount / winners.size
            val odd = pot.amount % winners.size
            val amounts = LinkedHashMap<Player, Int>()
            winners.forEachIndexed { i, w ->
                val won = share + if (i < odd) 1 else 0
                w.chips += won
                amounts[w] = won
            }
            payouts.add(Payout(index, pot.amount, winners, amounts))
        }
        reset()
        return payouts
    }

    /** Everyone else folded: the remaining player takes everything. */
    fun awardAll(player: Player): Int {
        val won = total
        player.chips += won
        reset()
        return won
    }
}
