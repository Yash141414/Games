package com.collegegames.poker.engine

enum class HandCategory(val label: String) {
    HIGH_CARD("High Card"),
    ONE_PAIR("One Pair"),
    TWO_PAIR("Two Pair"),
    THREE_OF_A_KIND("Three of a Kind"),
    STRAIGHT("Straight"),
    FLUSH("Flush"),
    FULL_HOUSE("Full House"),
    FOUR_OF_A_KIND("Four of a Kind"),
    STRAIGHT_FLUSH("Straight Flush"),
    ROYAL_FLUSH("Royal Flush"),
}

/** A hand's strength. Higher compares greater; equal scores tie. */
data class HandScore(val category: HandCategory, val tiebreak: List<Int>) : Comparable<HandScore> {
    override fun compareTo(other: HandScore): Int {
        if (category != other.category) return category.compareTo(other.category)
        for (i in 0 until minOf(tiebreak.size, other.tiebreak.size)) {
            if (tiebreak[i] != other.tiebreak[i]) return tiebreak[i].compareTo(other.tiebreak[i])
        }
        return tiebreak.size.compareTo(other.tiebreak.size)
    }
}

fun <T> combinations(items: List<T>, k: Int): List<List<T>> {
    val result = mutableListOf<List<T>>()
    fun build(start: Int, current: MutableList<T>) {
        if (current.size == k) {
            result.add(current.toList())
            return
        }
        for (i in start until items.size) {
            current.add(items[i])
            build(i + 1, current)
            current.removeAt(current.size - 1)
        }
    }
    build(0, mutableListOf())
    return result
}

object HandEvaluator {

    /** High rank of the best straight in distinct ranks sorted high to low, or 0. */
    fun straightHigh(uniqueRanksDesc: List<Int>): Int {
        val ranks = uniqueRanksDesc.toMutableList()
        if (14 in ranks) ranks.add(1) // the ace also plays low (A-2-3-4-5)
        var run = 1
        for (i in 1 until ranks.size) {
            if (ranks[i] == ranks[i - 1] - 1) {
                run++
                if (run == 5) return ranks[i] + 4
            } else {
                run = 1
            }
        }
        return 0
    }

    /** Best 5-card score from any 5 or more cards, without looping over combinations. */
    fun evaluate(cards: List<Card>): HandScore {
        require(cards.size >= 5) { "Need at least 5 cards, got ${cards.size}" }
        val values = cards.map { it.rank.value }

        val flushRanks = cards.groupBy { it.suit }.values
            .firstOrNull { it.size >= 5 }
            ?.map { it.rank.value }
            ?.sortedDescending()
        if (flushRanks != null) {
            val sf = straightHigh(flushRanks)
            if (sf == 14) return HandScore(HandCategory.ROYAL_FLUSH, listOf(14))
            if (sf > 0) return HandScore(HandCategory.STRAIGHT_FLUSH, listOf(sf))
        }

        val counts = values.groupingBy { it }.eachCount()
        val groups = counts.entries.sortedWith(
            compareByDescending<Map.Entry<Int, Int>> { it.value }.thenByDescending { it.key }
        )
        if (groups[0].value == 4) {
            val quad = groups[0].key
            return HandScore(HandCategory.FOUR_OF_A_KIND, listOf(quad, values.filter { it != quad }.max()))
        }
        val trips = groups.filter { it.value == 3 }.map { it.key }
        val pairs = groups.filter { it.value == 2 }.map { it.key }
        if (trips.isNotEmpty() && (trips.size > 1 || pairs.isNotEmpty())) {
            // A second set of trips can serve as the pair of a full house
            return HandScore(HandCategory.FULL_HOUSE, listOf(trips[0], (trips.drop(1) + pairs).max()))
        }
        if (flushRanks != null) return HandScore(HandCategory.FLUSH, flushRanks.take(5))

        val uniqueDesc = counts.keys.sortedDescending()
        val st = straightHigh(uniqueDesc)
        if (st > 0) return HandScore(HandCategory.STRAIGHT, listOf(st))
        if (trips.isNotEmpty()) {
            return HandScore(HandCategory.THREE_OF_A_KIND, listOf(trips[0]) + uniqueDesc.filter { it != trips[0] }.take(2))
        }
        if (pairs.size >= 2) {
            val (hp, lp) = pairs
            return HandScore(HandCategory.TWO_PAIR, listOf(hp, lp, uniqueDesc.first { it != hp && it != lp }))
        }
        if (pairs.isNotEmpty()) {
            return HandScore(HandCategory.ONE_PAIR, listOf(pairs[0]) + uniqueDesc.filter { it != pairs[0] }.take(3))
        }
        return HandScore(HandCategory.HIGH_CARD, uniqueDesc.take(5))
    }

    fun evaluate5(cards: List<Card>): HandScore {
        require(cards.size == 5) { "evaluate5 needs exactly 5 cards, got ${cards.size}" }
        return evaluate(cards)
    }

    /** Omaha: exactly two hole cards plus exactly three board cards. */
    fun evaluateOmaha(hole: List<Card>, board: List<Card>): HandScore {
        require(hole.size >= 2 && board.size >= 3) { "Omaha needs 2+ hole cards and 3+ board cards" }
        val boardCombos = combinations(board, 3)
        return combinations(hole, 2).maxOf { h -> boardCombos.maxOf { b -> evaluate(h + b) } }
    }

    fun bestFive(cards: List<Card>): List<Card> =
        combinations(cards, 5).maxBy { evaluate(it) }.sortedDescending()

    fun bestOmahaFive(hole: List<Card>, board: List<Card>): List<Card> {
        val boardCombos = combinations(board, 3)
        return combinations(hole, 2).flatMap { h -> boardCombos.map { b -> h + b } }
            .maxBy { evaluate(it) }.sortedDescending()
    }

    private val plural = mapOf(
        2 to "Twos", 3 to "Threes", 4 to "Fours", 5 to "Fives", 6 to "Sixes", 7 to "Sevens", 8 to "Eights",
        9 to "Nines", 10 to "Tens", 11 to "Jacks", 12 to "Queens", 13 to "Kings", 14 to "Aces",
    )
    private val single = mapOf(
        2 to "Two", 3 to "Three", 4 to "Four", 5 to "Five", 6 to "Six", 7 to "Seven", 8 to "Eight",
        9 to "Nine", 10 to "Ten", 11 to "Jack", 12 to "Queen", 13 to "King", 14 to "Ace",
    )

    /** A label short enough for a name plate, e.g. "Two Pair" or "Pair of Nines". */
    fun shortName(score: HandScore): String =
        if (score.category == HandCategory.ONE_PAIR) "Pair of ${plural[score.tiebreak[0]]}" else score.category.label

    /** e.g. "Full House, Kings over Nines". */
    fun handName(score: HandScore): String {
        val tb = score.tiebreak
        return when (score.category) {
            HandCategory.ROYAL_FLUSH -> "Royal Flush"
            HandCategory.STRAIGHT_FLUSH -> "Straight Flush, ${single[tb[0]]} high"
            HandCategory.FOUR_OF_A_KIND -> "Four of a Kind, ${plural[tb[0]]}"
            HandCategory.FULL_HOUSE -> "Full House, ${plural[tb[0]]} over ${plural[tb[1]]}"
            HandCategory.FLUSH -> "Flush, ${single[tb[0]]} high"
            HandCategory.STRAIGHT -> "Straight, ${single[tb[0]]} high"
            HandCategory.THREE_OF_A_KIND -> "Three of a Kind, ${plural[tb[0]]}"
            HandCategory.TWO_PAIR -> "Two Pair, ${plural[tb[0]]} and ${plural[tb[1]]}, ${single[tb[2]]} kicker"
            HandCategory.ONE_PAIR -> "Pair of ${plural[tb[0]]}, ${single[tb[1]]} kicker"
            HandCategory.HIGH_CARD -> "High Card, ${single[tb[0]]}"
        }
    }
}
