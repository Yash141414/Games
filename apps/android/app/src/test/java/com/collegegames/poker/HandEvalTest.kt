package com.collegegames.poker

import com.collegegames.poker.engine.Card
import com.collegegames.poker.engine.Deck
import com.collegegames.poker.engine.HandCategory
import com.collegegames.poker.engine.HandEvaluator
import com.collegegames.poker.engine.HandScore
import com.collegegames.poker.engine.Rank
import com.collegegames.poker.engine.Suit
import com.collegegames.poker.engine.cards
import com.collegegames.poker.engine.combinations
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class HandEvalTest {
    private fun score(text: String) = HandEvaluator.evaluate5(cards(text))

    @Test
    fun categoriesAreDetected() {
        val expected = mapOf(
            "As Ks Qs Js Ts" to HandCategory.ROYAL_FLUSH,
            "9h 8h 7h 6h 5h" to HandCategory.STRAIGHT_FLUSH,
            "7c 7d 7h 7s 2c" to HandCategory.FOUR_OF_A_KIND,
            "Kc Kd Kh 9s 9c" to HandCategory.FULL_HOUSE,
            "Ad 9d 7d 4d 2d" to HandCategory.FLUSH,
            "Tc 9d 8h 7s 6c" to HandCategory.STRAIGHT,
            "Qc Qd Qh 7s 2c" to HandCategory.THREE_OF_A_KIND,
            "Jc Jd 4h 4s Ac" to HandCategory.TWO_PAIR,
            "8c 8d Ah Ks 2c" to HandCategory.ONE_PAIR,
            "Ac Jd 8h 5s 3c" to HandCategory.HIGH_CARD,
        )
        for ((hand, category) in expected) assertEquals(hand, category, score(hand).category)
    }

    @Test
    fun categoriesAreOrdered() {
        val ordered = listOf(
            "Ac Jd 8h 5s 3c", "8c 8d Ah Ks 2c", "Jc Jd 4h 4s Ac", "Qc Qd Qh 7s 2c", "Tc 9d 8h 7s 6c",
            "Ad 9d 7d 4d 2d", "Kc Kd Kh 9s 9c", "7c 7d 7h 7s 2c", "9h 8h 7h 6h 5h", "As Ks Qs Js Ts",
        ).map(::score)
        assertEquals(ordered.sorted(), ordered)
    }

    @Test
    fun wheelIsFiveHighStraight() {
        val wheel = score("Ac 2d 3h 4s 5c")
        assertEquals(HandScore(HandCategory.STRAIGHT, listOf(5)), wheel)
        assertTrue(wheel < score("2c 3d 4h 5s 6c"))
        assertEquals(HandScore(HandCategory.STRAIGHT_FLUSH, listOf(5)), score("Ah 2h 3h 4h 5h"))
        assertEquals(HandCategory.HIGH_CARD, score("Qc Kd Ah 2s 3c").category)
    }

    @Test
    fun tieBreakers() {
        assertTrue(score("8c 8d Ah Ks 3c") > score("8h 8s Ad Kc 2c"))
        assertTrue(score("Jc Jd 4h 4s Ac") > score("Jh Js 4c 4d Kc"))
        assertTrue(score("Qc Qd 2h 2s 3c") > score("Jc Jd Th Ts Ac"))
        assertTrue(score("3c 3d 3h 2s 2c") > score("2h 2d 2s Ac Ad"))
        assertTrue(score("Ad Jd 9d 6d 3d") > score("Ac Jc 9c 6c 2c"))
        assertEquals(score("Ac Kd Qh Js 9c"), score("Ad Kh Qs Jc 9d"))
    }

    @Test
    fun bestOfSeven() {
        assertEquals(HandScore(HandCategory.FLUSH, listOf(13, 10, 9, 5, 2)),
            HandEvaluator.evaluate(cards("2h 5h 9h Th 3c 4d Kh")))
        assertEquals(HandScore(HandCategory.FULL_HOUSE, listOf(9, 4)),
            HandEvaluator.evaluate(cards("9c 9d 9h 4s 4c 4d Ah")))
        assertEquals(HandScore(HandCategory.TWO_PAIR, listOf(13, 7, 3)),
            HandEvaluator.evaluate(cards("Kc Kd 7h 7s 3c 3d 2h")))
        assertEquals(HandScore(HandCategory.FOUR_OF_A_KIND, listOf(5, 14)),
            HandEvaluator.evaluate(cards("5c 5d 5h 5s Ac 2d 3h")))
    }

    @Test
    fun fastEvaluatorMatchesBruteForce() {
        val deck = Deck(Random(1))
        repeat(500) {
            deck.reset()
            deck.shuffle()
            val seven = deck.deal(7)
            val brute = combinations(seven, 5).maxOf { HandEvaluator.evaluate5(it) }
            assertEquals(brute, HandEvaluator.evaluate(seven))
        }
    }

    @Test
    fun namesAndBasics() {
        assertEquals("Full House, Kings over Nines", HandEvaluator.handName(score("Kc Kd Kh 9s 9c")))
        assertEquals("Royal Flush", HandEvaluator.handName(score("As Ks Qs Js Ts")))
        assertEquals("Two Pair, Nines and Sixes, Ace kicker", HandEvaluator.handName(score("9c 9d 6h 6s Ac")))
        assertEquals("Pair of Nines, King kicker", HandEvaluator.handName(score("9c 9d Kh 6s 2c")))
        assertEquals("Two Pair", HandEvaluator.shortName(score("9c 9d 6h 6s Ac")))
        assertEquals("Pair of Nines", HandEvaluator.shortName(score("9c 9d Kh 6s 2c")))
        assertEquals(52, Card.FULL_DECK.toSet().size)
        assertTrue(Card(Rank.ACE, Suit.SPADES) > Card(Rank.KING, Suit.SPADES))
        assertEquals("T♣", Card(Rank.TEN, Suit.CLUBS).toString())
        val five = HandEvaluator.bestFive(cards("2h 5h 9h Th 3c 4d Kh"))
        assertEquals(HandEvaluator.evaluate(cards("2h 5h 9h Th 3c 4d Kh")), HandEvaluator.evaluate5(five))
    }
}
