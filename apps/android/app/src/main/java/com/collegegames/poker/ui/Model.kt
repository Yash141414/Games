package com.collegegames.poker.ui

import com.collegegames.poker.ai.Advice
import com.collegegames.poker.ai.Difficulty
import com.collegegames.poker.engine.ActionRecord
import com.collegegames.poker.engine.Card
import com.collegegames.poker.engine.GameState
import com.collegegames.poker.engine.Street
import com.collegegames.poker.engine.Variant
import java.util.Locale

val BOT_NAMES = listOf("Ava", "Blake", "Cruz", "Dana", "Eli", "Faye", "Gus", "Hana")
val MAX_BOTS = mapOf(Variant.HOLDEM to 8, Variant.OMAHA to 5) // 4 hole cards each limits Omaha tables

/** Pause after each bot action, and an animation speed multiplier (0 = no animation). */
enum class BotSpeed(val label: String, val delayMs: Long, val animScale: Float) {
    RELAXED("Relaxed", 1100, 1.3f),
    NORMAL("Normal", 700, 1.0f),
    FAST("Fast", 300, 0.6f),
    INSTANT("Instant", 0, 0f),
}

data class Settings(
    val variant: Variant = Variant.HOLDEM,
    val playerName: String = "You",
    val startingStack: Int = 1000,
    val smallBlind: Int = 5,
    val bigBlind: Int = 10,
    val difficulties: List<Difficulty> = List(3) { Difficulty.MEDIUM },
    val tournament: Boolean = false,
    val blindInterval: Int = 10,
    val speed: BotSpeed = BotSpeed.NORMAL,
    val coach: Boolean = true,
    val animations: Boolean = true,
) {
    /** Problems that stop the game from starting; empty when the settings are fine. */
    fun problems(): List<String> = buildList {
        if (startingStack < 100) add("Starting stack must be at least 100.")
        if (smallBlind < 1 || bigBlind < smallBlind) add("Blinds must be positive, and the big blind at least the small blind.")
        else if (bigBlind * 4 > startingStack) add("The big blind can be at most a quarter of the starting stack.")
        if (tournament && blindInterval < 1) add("Blind level must be at least 1 hand.")
        if (playerName.isBlank()) add("Please enter your name.")
        if (BOT_NAMES.any { it.equals(playerName.trim(), ignoreCase = true) }) {
            add("'${playerName.trim()}' is one of the bots' names — please pick another.")
        }
        if (difficulties.isEmpty() || difficulties.size > MAX_BOTS.getValue(variant)) add("Choose 1-${MAX_BOTS[variant]} bots.")
    }
}

enum class SeatStatus { ACTIVE, FOLDED, ALL_IN, OUT }

data class SeatUi(
    val name: String,
    val nickname: String,
    val chips: Int,
    val bet: Int,
    val status: SeatStatus,
    val isHuman: Boolean,
    val cards: List<Card>,
    val showCards: Boolean,
    val isButton: Boolean,
    val isSb: Boolean,
    val isBb: Boolean,
    val handLabel: String = "",
    val won: Int = 0,
)

data class TableUi(
    val title: String,
    val handNumber: Int,
    val smallBlind: Int,
    val bigBlind: Int,
    val street: Street,
    val board: List<Card>,
    val pot: Int,
    val sidePots: List<String>,
    val seats: List<SeatUi>,
    val yourHand: String,
    val acting: String?,
    val holeCount: Int,
    val showdown: Boolean = false,
    val potTotal: Int = 0,
)

data class PromptUi(val state: GameState, val advice: Advice?)

sealed interface Phase {
    data object Waiting : Phase
    data object YourTurn : Phase
    data class Between(val final: Boolean, val lines: List<String>, val youWon: Int) : Phase
    data class GameOver(val standings: List<Standing>, val hands: Int) : Phase
}

data class Standing(val name: String, val chips: Int, val profit: Int)

enum class LogKind { ACTION, RAISE, FOLD, STREET, WIN, INFO, BAD, GOOD, HAND }

data class LogLine(val text: String, val kind: LogKind)

/** Everything the hand review needs, copied out of the engine's HandResult. */
data class HandReview(
    val handNumber: Int,
    val isOmaha: Boolean,
    val board: List<Card>,
    val players: List<String>,
    val holeCards: Map<String, List<Card>>,
    val winnings: Map<String, Int>,
    val descriptions: Map<String, String>,
    val actions: List<ActionRecord>,
)

fun fmt(n: Int): String = String.format(Locale.US, "%,d", n)

fun signed(n: Int): String = (if (n > 0) "+" else "") + fmt(n)

/** "You raises to 30" -> "You raise to 30" (only for a player named You). */
fun secondPerson(name: String, text: String): String {
    if (name != "You") return text
    val verb = text.substringBefore(" ")
    val rest = text.substringAfter(" ", "")
    val fixed = when {
        verb == "is" -> "are"
        verb.endsWith("s") -> verb.dropLast(1)
        else -> verb
    }
    return "$fixed $rest".trim().replace(" and is all-in", " and are all-in")
}

fun describeRecord(r: ActionRecord): String {
    val suffix = if (r.allIn && r.kind in setOf("call", "bet", "raise")) " (all-in)" else ""
    val text = when (r.kind) {
        "post_sb" -> "posts the small blind ${fmt(r.amount)}"
        "post_bb" -> "posts the big blind ${fmt(r.amount)}"
        "fold" -> "folds"
        "check" -> "checks"
        "call" -> "calls ${fmt(r.amount)}"
        "bet" -> "bets ${fmt(r.total)}"
        "raise" -> "raises to ${fmt(r.total)}"
        "refund" -> "gets ${fmt(r.amount)} back (uncalled)"
        else -> r.kind
    }
    return secondPerson(r.player, text + suffix)
}
