package com.collegegames.poker.engine

import kotlin.random.Random

enum class Suit(val symbol: String, val isRed: Boolean) {
    CLUBS("♣", false),
    DIAMONDS("♦", true),
    HEARTS("♥", true),
    SPADES("♠", false),
}

enum class Rank(val value: Int, val symbol: String) {
    TWO(2, "2"), THREE(3, "3"), FOUR(4, "4"), FIVE(5, "5"), SIX(6, "6"), SEVEN(7, "7"),
    EIGHT(8, "8"), NINE(9, "9"), TEN(10, "T"), JACK(11, "J"), QUEEN(12, "Q"), KING(13, "K"), ACE(14, "A");

    companion object {
        fun fromSymbol(symbol: String): Rank =
            entries.first { it.symbol == symbol.uppercase().let { s -> if (s == "10") "T" else s } }
    }
}

data class Card(val rank: Rank, val suit: Suit) : Comparable<Card> {
    override fun compareTo(other: Card): Int =
        compareValuesBy(this, other, { it.rank.value }, { it.suit.ordinal })

    /** Rank as printed on a card face ("10" rather than "T"). */
    val faceLabel: String get() = if (rank == Rank.TEN) "10" else rank.symbol

    override fun toString(): String = rank.symbol + suit.symbol

    companion object {
        /** Parse short notation such as "As", "Td", "9h". */
        fun parse(text: String): Card {
            val t = text.trim()
            val suit = when (t.last().lowercaseChar()) {
                'h' -> Suit.HEARTS
                'd' -> Suit.DIAMONDS
                'c' -> Suit.CLUBS
                's' -> Suit.SPADES
                else -> throw IllegalArgumentException("Unknown suit in $text")
            }
            return Card(Rank.fromSymbol(t.dropLast(1)), suit)
        }

        val FULL_DECK: List<Card> = Suit.entries.flatMap { s -> Rank.entries.map { r -> Card(r, s) } }
    }
}

/** cards("As Kd 7h") -> list of Card. */
fun cards(text: String): List<Card> = text.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.map(Card::parse)

class Deck(private val random: Random = Random.Default) {
    var cards: MutableList<Card> = Card.FULL_DECK.toMutableList()
        private set

    val size: Int get() = cards.size

    fun reset() {
        cards = Card.FULL_DECK.toMutableList()
    }

    fun shuffle() {
        cards.shuffle(random)
    }

    fun deal(count: Int = 1): List<Card> {
        require(count <= cards.size) { "Cannot deal $count cards; only ${cards.size} left" }
        val dealt = cards.take(count)
        cards = cards.drop(count).toMutableList()
        return dealt
    }
}
