package com.collegegames.poker.engine

import kotlin.random.Random

enum class Variant(val title: String, val bettingLabel: String, val holeCards: Int, val isOmaha: Boolean) {
    HOLDEM("Texas Hold'em", "No-Limit", 2, false),
    OMAHA("Omaha Hold'em", "Pot-Limit", 4, true),
}

enum class Street(val label: String, val dealCount: Int) {
    PREFLOP("Pre-Flop", 0),
    FLOP("Flop", 3),
    TURN("Turn", 1),
    RIVER("River", 1),
}

/**
 * One entry in a hand's history. [kind] is post_sb, post_bb, fold, check,
 * call, bet, raise or refund; [amount] is the chips put in (or returned) and
 * [total] the player's bet for the street afterwards.
 */
data class ActionRecord(
    val street: Street,
    val player: String,
    val kind: String,
    val amount: Int = 0,
    val total: Int = 0,
    val allIn: Boolean = false,
)

data class ShowdownEntry(val player: Player, val score: HandScore, val bestCards: List<Card>) {
    val description: String get() = HandEvaluator.handName(score)
}

class HandResult(
    val handNumber: Int,
    val board: List<Card>,
    val winnings: Map<Player, Int>,
    val showdown: List<ShowdownEntry>,
    val payouts: List<Payout>,
    val wentToShowdown: Boolean,
    val actions: List<ActionRecord>,
    val holeCards: Map<String, List<Card>>, // every dealt hand, folded ones included
    val players: List<String>, // everyone dealt in, in seat order
    val potTotal: Int, // chips paid out, after any uncalled bet was returned
) {
    val winningsByName: Map<String, Int> get() = winnings.mapKeys { it.key.name }
}

/** How the engine talks to a screen. Every call suspends, so the UI can pace the game. */
interface GameListener {
    suspend fun onState(game: PokerGame) {}
    suspend fun onAction(game: PokerGame, player: Player, text: String) {}
    suspend fun onBotThinking(game: PokerGame, player: Player) {}
    suspend fun humanAction(game: PokerGame, player: Player, state: GameState): Decision =
        error("This listener cannot take human input")
    suspend fun onShowdown(game: PokerGame, result: HandResult) {}
}

object SilentListener : GameListener

class PokerGame(
    players: List<Player>,
    val variant: Variant,
    smallBlind: Int,
    bigBlind: Int,
    private val listener: GameListener = SilentListener,
    random: Random = Random.Default,
) {
    val players: List<Player> = players.toList()
    var smallBlind = smallBlind
        private set
    var bigBlind = bigBlind
        private set
    private val deck = Deck(random)
    val pot = PotManager()
    val board = mutableListOf<Card>()
    var handPlayers: List<Player> = emptyList()
        private set
    var buttonIndex = -1
        private set
    var sbPlayer: Player? = null
        private set
    var bbPlayer: Player? = null
        private set
    var street = Street.PREFLOP
        private set
    var handNumber = 0
        private set
    var currentBet = 0
        private set
    private var lastRaiseSize = bigBlind
    private var fullRaiseCount = 0
    private val actedAt = mutableMapOf<Player, Int>()
    val history = mutableListOf<ActionRecord>()

    init {
        require(smallBlind > 0 && bigBlind >= smallBlind) { "Blinds must be positive and BB >= SB" }
    }

    // ------------------------------------------------------------------ table helpers

    val buttonPlayer: Player? get() = players.getOrNull(buttonIndex)

    fun playersInHand(): List<Player> = handPlayers.filter { !it.isFolded }

    private fun playersAbleToAct(): List<Player> = handPlayers.filter { it.isActive }

    private fun rotateFrom(player: Player): List<Player> {
        val i = handPlayers.indexOf(player)
        return handPlayers.drop(i) + handPlayers.take(i)
    }

    private fun nextAfter(player: Player): Player = rotateFrom(player).let { it[1 % it.size] }

    /** Players in seat order starting with the first seat left of the button. */
    fun seatOrderFromButton(): List<Player> = rotateFrom(nextAfter(buttonPlayer!!))

    fun setBlinds(small: Int, big: Int) {
        smallBlind = small
        bigBlind = big
    }

    // ------------------------------------------------------------------ variant rules

    fun evaluate(player: Player): HandScore =
        if (variant.isOmaha) HandEvaluator.evaluateOmaha(player.holeCards, board)
        else HandEvaluator.evaluate(player.holeCards + board)

    fun bestCards(player: Player): List<Card> =
        if (variant.isOmaha) HandEvaluator.bestOmahaFive(player.holeCards, board)
        else HandEvaluator.bestFive(player.holeCards + board)

    /** Largest legal total bet: the whole stack (No-Limit) or the pot (Pot-Limit). */
    fun maxRaiseTo(player: Player): Int {
        val allIn = player.currentBet + player.chips
        if (!variant.isOmaha) return allIn
        val toCall = maxOf(0, currentBet - player.currentBet)
        return minOf(currentBet + pot.total + toCall, allIn)
    }

    // ------------------------------------------------------------------ hand flow

    fun startHand(): Boolean {
        handPlayers = players.filter { it.chips > 0 }
        if (handPlayers.size < 2) return false
        players.forEach { it.resetForHand() }
        handNumber++
        deck.reset()
        deck.shuffle()
        board.clear()
        pot.reset()
        street = Street.PREFLOP
        history.clear()
        moveButton()
        return true
    }

    private fun moveButton() {
        val n = players.size
        for (step in 1..n) {
            val idx = ((buttonIndex + step) % n + n) % n
            if (players[idx].chips > 0) {
                buttonIndex = idx
                return
            }
        }
    }

    suspend fun postBlinds() {
        val button = buttonPlayer!!
        val (sb, bb) = if (handPlayers.size == 2) {
            button to nextAfter(button) // heads-up: the button posts the small blind
        } else {
            val sb = nextAfter(button)
            sb to nextAfter(sb)
        }
        sbPlayer = sb
        bbPlayer = bb
        for ((player, blind, kind, label) in listOf(
            Quad(sb, smallBlind, "post_sb", "small"),
            Quad(bb, bigBlind, "post_bb", "big"),
        )) {
            val paid = putIn(player, blind)
            record(player, kind, paid)
            listener.onAction(this, player, "posts $label blind ${player.currentBet}")
        }
        currentBet = bigBlind
        lastRaiseSize = bigBlind
    }

    private data class Quad(val player: Player, val blind: Int, val kind: String, val label: String)

    fun dealHoleCards() {
        for (p in handPlayers) p.holeCards = deck.deal(variant.holeCards)
    }

    fun dealCommunityCards(count: Int) {
        deck.deal(1) // burn card
        board.addAll(deck.deal(count))
    }

    private fun record(player: Player, kind: String, amount: Int = 0) {
        history.add(ActionRecord(street, player.name, kind, amount, player.currentBet, player.isAllIn))
    }

    private fun putIn(player: Player, amount: Int): Int {
        val paid = player.bet(amount)
        pot.addBet(player, paid)
        return paid
    }

    fun buildState(player: Player): GameState {
        val toCall = maxOf(0, currentBet - player.currentBet)
        val inHand = playersInHand()
        val othersCanAct = inHand.any { it !== player && it.isActive }
        val reopened = (actedAt[player] ?: -1) < fullRaiseCount
        val canRaise = othersCanAct && reopened && player.chips > toCall
        val order = seatOrderFromButton().filter { !it.isFolded }
        val position = if (order.size > 1) order.indexOf(player).toDouble() / (order.size - 1) else 1.0
        return GameState(
            holeCards = player.holeCards,
            board = board.toList(),
            street = street,
            pot = pot.total,
            toCall = minOf(toCall, player.chips),
            currentBet = currentBet,
            playerBet = player.currentBet,
            stack = player.chips,
            minRaiseTo = currentBet + maxOf(lastRaiseSize, bigBlind),
            maxRaiseTo = maxRaiseTo(player),
            canRaise = canRaise,
            bigBlind = bigBlind,
            numOpponents = inHand.size - 1,
            position = position,
            isOmaha = variant.isOmaha,
        )
    }

    suspend fun bettingRound(round: Street) {
        street = round
        if (round != Street.PREFLOP) {
            handPlayers.forEach { it.resetForRound() }
            currentBet = 0
            lastRaiseSize = bigBlind
        }
        fullRaiseCount = 0
        actedAt.clear()

        if (playersInHand().size < 2) return
        val actors = playersAbleToAct()
        if (actors.isEmpty()) return
        if (actors.size == 1 && actors[0].currentBet >= currentBet) return // nobody left to bet against

        val first = if (round == Street.PREFLOP) nextAfter(bbPlayer!!) else nextAfter(buttonPlayer!!)
        val order = rotateFrom(first)
        val needsAction = actors.toMutableSet()
        var i = 0
        while (needsAction.isNotEmpty() && playersInHand().size > 1) {
            val player = order[i % order.size]
            i++
            if (player !in needsAction) continue
            needsAction.remove(player)
            if (!player.isActive) continue

            listener.onState(this)
            val state = buildState(player)
            val decision = if (player.isHuman) {
                listener.humanAction(this, player, state)
            } else {
                listener.onBotThinking(this, player)
                player.makeDecision(state)
            }
            val reopened = applyAction(player, decision, state)
            actedAt[player] = fullRaiseCount
            if (reopened) {
                handPlayers.filter { it !== player && it.isActive }.forEach { needsAction.add(it) }
            }
        }
    }

    /** Carries out a decision, fixing illegal ones. Returns true when the bet went up. */
    private suspend fun applyAction(player: Player, decision: Decision, state: GameState): Boolean {
        val toCall = currentBet - player.currentBet
        var action = decision.action
        var amount = decision.amount

        if (action == Action.FOLD) {
            player.fold()
            record(player, "fold")
            listener.onAction(this, player, "folds")
            return false
        }
        if (action == Action.ALL_IN) {
            val target = minOf(player.currentBet + player.chips, maxRaiseTo(player))
            if (target <= currentBet || !state.canRaise) {
                action = Action.CALL
            } else {
                action = Action.RAISE
                amount = target
            }
        }
        if (action == Action.RAISE && (!state.canRaise || amount <= currentBet)) action = Action.CALL

        if (action == Action.CHECK || action == Action.CALL) {
            if (toCall <= 0) {
                record(player, "check")
                listener.onAction(this, player, "checks")
                return false
            }
            val paid = putIn(player, toCall)
            record(player, "call", paid)
            listener.onAction(this, player, "calls $paid" + if (player.isAllIn) " and is all-in" else "")
            return false
        }

        // Raise (or opening bet) to a total of `amount`
        val allInTotal = player.currentBet + player.chips
        val target = minOf(maxOf(amount, state.minRaiseTo), maxRaiseTo(player), allInTotal)
        if (target <= currentBet) return applyAction(player, Decision(Action.CALL), state)
        val increase = target - currentBet
        val wasOpen = currentBet == 0
        val paid = putIn(player, target - player.currentBet)
        record(player, if (wasOpen) "bet" else "raise", paid)
        if (increase >= lastRaiseSize) {
            lastRaiseSize = increase
            fullRaiseCount++
        }
        currentBet = target
        val verb = if (wasOpen) "bets" else "raises to"
        listener.onAction(this, player, "$verb $target" + if (player.isAllIn) " (all-in)" else "")
        return true
    }

    private suspend fun refundUncalled() {
        val (player, amount) = pot.returnUncalled() ?: return
        player.chips += amount
        player.currentBet -= minOf(amount, player.currentBet)
        record(player, "refund", amount)
        listener.onAction(this, player, "gets $amount uncalled back")
    }

    suspend fun showdown(): HandResult {
        refundUncalled()
        val potTotal = pot.total
        val actions = history.toList()
        val playerNames = handPlayers.map { it.name }
        val holeCards = handPlayers.associate { it.name to it.holeCards }
        val contenders = playersInHand()

        val result = if (contenders.size == 1) {
            val winner = contenders[0]
            HandResult(handNumber, board.toList(), mapOf(winner to pot.awardAll(winner)), emptyList(), emptyList(),
                false, actions, holeCards, playerNames, potTotal)
        } else {
            val seatOrder = seatOrderFromButton()
            val entries = seatOrder.filter { it in contenders }.map { ShowdownEntry(it, evaluate(it), bestCards(it)) }
            val payouts = pot.distribute(entries.associate { it.player to it.score }, seatOrder)
            val winnings = LinkedHashMap<Player, Int>()
            for (payout in payouts) {
                for ((p, won) in payout.amounts) winnings[p] = (winnings[p] ?: 0) + won
            }
            HandResult(handNumber, board.toList(), winnings, entries, payouts, true, actions, holeCards,
                playerNames, potTotal)
        }
        listener.onShowdown(this, result)
        return result
    }

    fun cleanup() {
        players.forEach { it.currentBet = 0 }
        currentBet = 0
    }

    /** Plays one full hand. Returns null when fewer than two players have chips. */
    suspend fun playHand(): HandResult? {
        if (!startHand()) return null
        postBlinds()
        dealHoleCards()
        for (s in Street.entries) {
            if (s != Street.PREFLOP) {
                if (playersInHand().size < 2) break
                handPlayers.forEach { it.resetForRound() } // bets are gathered before the deal
                street = s
                dealCommunityCards(s.dealCount)
                listener.onState(this)
            }
            bettingRound(s)
        }
        val result = showdown()
        cleanup()
        return result
    }
}
