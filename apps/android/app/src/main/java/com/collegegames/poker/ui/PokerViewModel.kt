package com.collegegames.poker.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.collegegames.poker.ai.Coach
import com.collegegames.poker.ai.makeStrategy
import com.collegegames.poker.engine.Action
import com.collegegames.poker.engine.Decision
import com.collegegames.poker.engine.GameListener
import com.collegegames.poker.engine.GameState
import com.collegegames.poker.engine.HandResult
import com.collegegames.poker.engine.Player
import com.collegegames.poker.engine.PlayerStats
import com.collegegames.poker.engine.PokerGame
import com.collegegames.poker.engine.SessionStats
import com.collegegames.poker.engine.Street
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlin.random.Random

/**
 * Runs the poker engine on a background coroutine and publishes immutable
 * snapshots for Compose. The engine suspends in [humanAction] until the
 * player taps a button, and in the other listener calls while bots "think"
 * and animations play.
 */
class PokerViewModel : ViewModel() {
    private val _inGame = MutableStateFlow(false)
    val inGame: StateFlow<Boolean> = _inGame.asStateFlow()

    private val _settings = MutableStateFlow(Settings())
    val settings: StateFlow<Settings> = _settings.asStateFlow()

    private val _table = MutableStateFlow<TableUi?>(null)
    val table: StateFlow<TableUi?> = _table.asStateFlow()

    private val _prompt = MutableStateFlow<PromptUi?>(null)
    val prompt: StateFlow<PromptUi?> = _prompt.asStateFlow()

    private val _phase = MutableStateFlow<Phase>(Phase.Waiting)
    val phase: StateFlow<Phase> = _phase.asStateFlow()

    private val _log = MutableStateFlow<List<LogLine>>(emptyList())
    val log: StateFlow<List<LogLine>> = _log.asStateFlow()

    private val _stats = MutableStateFlow<List<PlayerStats>>(emptyList())
    val stats: StateFlow<List<PlayerStats>> = _stats.asStateFlow()

    private val _statsSummary = MutableStateFlow(0 to 0) // hands played, biggest pot
    val statsSummary: StateFlow<Pair<Int, Int>> = _statsSummary.asStateFlow()

    private val _lastHand = MutableStateFlow<HandReview?>(null)
    val lastHand: StateFlow<HandReview?> = _lastHand.asStateFlow()

    private val _coachOn = MutableStateFlow(true)
    val coachOn: StateFlow<Boolean> = _coachOn.asStateFlow()

    private val _animationsOn = MutableStateFlow(true)
    val animationsOn: StateFlow<Boolean> = _animationsOn.asStateFlow()

    private var job: Job? = null
    private var pendingDecision: CompletableDeferred<Decision>? = null
    private var pendingContinue: CompletableDeferred<Boolean>? = null
    @Volatile private var leaving = false

    val speed: BotSpeed get() = _settings.value.speed

    /** Animation speed multiplier; 0 means animations are off. */
    val animScale: Float get() = if (_animationsOn.value) speed.animScale else 0f

    fun updateSettings(transform: (Settings) -> Settings) = _settings.update(transform)

    fun toggleCoach() {
        _coachOn.update { !it }
    }

    fun toggleAnimations() {
        _animationsOn.update { !it }
    }

    // ------------------------------------------------------------ session control

    fun start() {
        val s = _settings.value
        if (s.problems().isNotEmpty()) return
        job?.cancel()
        _table.value = null
        _prompt.value = null
        _phase.value = Phase.Waiting
        _log.value = emptyList()
        _stats.value = emptyList()
        _statsSummary.value = 0 to 0
        _lastHand.value = null
        _coachOn.value = s.coach
        _animationsOn.value = s.animations
        leaving = false
        _inGame.value = true
        job = viewModelScope.launch(Dispatchers.Default) {
            try {
                runSession(s)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                addLog("Something went wrong: ${e.message}", LogKind.BAD)
            }
        }
    }

    private suspend fun runSession(s: Settings) {
        val random = Random(System.nanoTime())
        val human = Player(s.playerName.trim(), s.startingStack, isHuman = true)
        val bots = s.difficulties.mapIndexed { i, d ->
            Player(BOT_NAMES[i], s.startingStack, difficulty = d, strategy = makeStrategy(d, Random(random.nextLong())))
        }
        val listener = Listener()
        val game = PokerGame(listOf(human) + bots, s.variant, s.smallBlind, s.bigBlind, listener, random)
        val sessionStats = SessionStats()
        listener.sessionStats = sessionStats
        addLog("Welcome to ${s.variant.title} (${s.variant.bettingLabel}). Good luck!", LogKind.INFO)

        while (true) {
            val result = game.playHand() ?: break
            var final = false
            if (human.chips == 0) {
                addLog("You are out of chips. Game over!", LogKind.BAD)
                final = true
            } else if (game.players.none { it !== human && it.chips > 0 }) {
                addLog("You won every chip at the table!", LogKind.GOOD)
                final = true
            } else if (s.tournament && game.handNumber % s.blindInterval == 0) {
                game.setBlinds(game.smallBlind * 2, game.bigBlind * 2)
                addLog("Blinds go up to ${game.smallBlind}/${game.bigBlind}", LogKind.INFO)
            }
            val youWon = result.winnings.entries.filter { it.key.isHuman }.sumOf { it.value }
            val keepGoing = CompletableDeferred<Boolean>()
            pendingContinue = keepGoing
            _phase.value = Phase.Between(final, listener.lastSummary, youWon)
            if (leaving && !final) keepGoing.complete(false)
            if (!keepGoing.await() || final) break
            _phase.value = Phase.Waiting
        }
        val standings = game.players.sortedByDescending { it.chips }
            .map { Standing(it.name, it.chips, it.chips - s.startingStack) }
        _phase.value = Phase.GameOver(standings, game.handNumber)
    }

    /** The human's move. */
    fun act(decision: Decision) {
        val deferred = pendingDecision ?: return
        pendingDecision = null
        _prompt.value = null
        _phase.value = Phase.Waiting
        deferred.complete(decision)
    }

    fun nextHand() {
        pendingContinue?.complete(true)
        pendingContinue = null
    }

    fun quit() {
        pendingContinue?.complete(false)
        pendingContinue = null
    }

    /** Folds (or checks) the current hand and ends the session after it. */
    fun leaveTable() {
        leaving = true
        _prompt.value?.let { act(Decision(if (it.state.toCall == 0) Action.CHECK else Action.FOLD)) }
        if (_phase.value is Phase.Between) quit()
    }

    fun backToSetup() {
        job?.cancel()
        job = null
        _inGame.value = false
    }

    private fun addLog(text: String, kind: LogKind) = _log.update { (it + LogLine(text, kind)).takeLast(300) }

    // ------------------------------------------------------------ engine listener

    private inner class Listener : GameListener {
        var acting: String? = null
        var lastSummary: List<String> = emptyList()
        var sessionStats: SessionStats? = null
        private var handSeen = 0
        private var boardSeen = 0
        private var dealtSeen = false

        private fun snapshot(game: PokerGame, result: HandResult? = null): TableUi {
            val revealed = result?.showdown?.associateBy { it.player }.orEmpty()
            val seats = game.players.map { p ->
                val status = when {
                    p !in game.handPlayers -> SeatStatus.OUT
                    p.isFolded -> SeatStatus.FOLDED
                    p.isAllIn -> SeatStatus.ALL_IN
                    else -> SeatStatus.ACTIVE
                }
                SeatUi(
                    name = p.name,
                    nickname = p.strategy?.profile?.nickname.orEmpty(),
                    chips = p.chips,
                    bet = if (result != null) 0 else p.currentBet, // at showdown every bet is in the pot
                    status = status,
                    isHuman = p.isHuman,
                    cards = if (p in game.handPlayers) p.holeCards else emptyList(),
                    showCards = p.isHuman || p in revealed,
                    isButton = p === game.buttonPlayer,
                    isSb = p === game.sbPlayer,
                    isBb = p === game.bbPlayer,
                    handLabel = revealed[p]?.let { com.collegegames.poker.engine.HandEvaluator.shortName(it.score) }.orEmpty(),
                    won = result?.winnings?.get(p) ?: 0,
                )
            }
            // Side pots only exist once someone is all-in; before that, uneven bets are just this round's calls
            val pots = if (game.handPlayers.any { it.isAllIn && !it.isFolded }) game.pot.contestedPots() else emptyList()
            val sidePots = if (pots.size > 1) {
                pots.mapIndexed { i, p -> "${if (i == 0) "Main" else "Side $i"} ${fmt(p.amount)}" }
            } else emptyList()
            val human = game.handPlayers.firstOrNull { it.isHuman }
            val yourHand = if (human != null && human.holeCards.isNotEmpty() && game.board.size >= 3 && !human.isFolded) {
                com.collegegames.poker.engine.HandEvaluator.handName(game.evaluate(human))
            } else ""
            return TableUi(
                title = "${game.variant.title} · ${game.variant.bettingLabel}",
                handNumber = game.handNumber,
                smallBlind = game.smallBlind,
                bigBlind = game.bigBlind,
                street = game.street,
                board = game.board.toList(),
                pot = game.pot.total,
                sidePots = sidePots,
                seats = seats,
                yourHand = yourHand,
                acting = acting,
                holeCount = game.variant.holeCards,
                showdown = result != null,
                potTotal = result?.potTotal ?: 0,
            )
        }

        private fun pacing(ms: Double): Long = if (animScale > 0) (ms / animScale).toLong() else 0L

        private suspend fun publish(game: PokerGame) {
            if (game.handNumber != handSeen) {
                handSeen = game.handNumber
                boardSeen = 0
                dealtSeen = false
                addLog("━━ Hand #${game.handNumber} · blinds ${game.smallBlind}/${game.bigBlind} ━━", LogKind.HAND)
            }
            _table.value = snapshot(game)
            val anyCards = game.handPlayers.any { it.holeCards.isNotEmpty() }
            if (anyCards && !dealtSeen) {
                dealtSeen = true
                // Let the deal animation finish: one card per player per pass
                delay(pacing(game.handPlayers.size * game.variant.holeCards * 70.0 + 300))
            }
            if (game.board.size > boardSeen) {
                boardSeen = game.board.size
                addLog("— ${game.street.label}: ${game.board.joinToString(" ")} —", LogKind.STREET)
                delay(pacing(650.0) + (speed.delayMs * 0.8).toLong())
            }
        }

        override suspend fun onState(game: PokerGame) = publish(game)

        override suspend fun onAction(game: PokerGame, player: Player, text: String) {
            if (player.name == acting) acting = null
            val kind = when {
                "fold" in text -> LogKind.FOLD
                listOf("raise", "bets", "all-in").any { it in text } -> LogKind.RAISE
                else -> LogKind.ACTION
            }
            addLog("${player.name} ${secondPerson(player.name, text)}", kind)
            publish(game)
            if (!player.isHuman && "blind" !in text && "uncalled" !in text) delay(speed.delayMs)
        }

        override suspend fun onBotThinking(game: PokerGame, player: Player) {
            acting = player.name
            publish(game)
        }

        override suspend fun humanAction(game: PokerGame, player: Player, state: GameState): Decision {
            acting = player.name
            publish(game)
            val advice = if (_coachOn.value) Coach.advise(state, Random(System.nanoTime())) else null
            val deferred = CompletableDeferred<Decision>()
            pendingDecision = deferred
            _prompt.value = PromptUi(state, advice)
            _phase.value = Phase.YourTurn
            if (leaving) act(Decision(if (state.toCall == 0) Action.CHECK else Action.FOLD))
            val decision = deferred.await()
            acting = null
            return decision
        }

        override suspend fun onShowdown(game: PokerGame, result: HandResult) {
            val lines = mutableListOf<String>()
            if (result.wentToShowdown) {
                val byPlayer = result.showdown.associateBy { it.player }
                for (payout in result.payouts) {
                    val label = if (payout.potIndex == 0) "main pot" else "side pot ${payout.potIndex}"
                    val names = payout.winners.joinToString(" & ") { it.name }
                    val verb = if (payout.winners.size > 1) "split" else secondPerson(names, "wins")
                    val hand = byPlayer[payout.winners[0]]?.description.orEmpty()
                    lines.add("$names $verb the $label (${fmt(payout.potAmount)}) with $hand")
                }
            } else {
                for ((p, amount) in result.winnings) {
                    lines.add("${p.name} ${secondPerson(p.name, "wins")} ${fmt(amount)} — everyone else folded")
                }
            }
            lastSummary = lines
            lines.forEach { addLog(it, LogKind.WIN) }

            sessionStats?.let { st ->
                st.recordHand(result)
                _stats.value = st.ranked()
                _statsSummary.value = st.handsPlayed to st.biggestPot
            }
            _lastHand.value = HandReview(
                handNumber = result.handNumber,
                isOmaha = game.variant.isOmaha,
                board = result.board,
                players = result.players,
                holeCards = result.holeCards,
                winnings = result.winningsByName,
                descriptions = result.showdown.associate { it.player.name to it.description },
                actions = result.actions,
            )
            acting = null
            _prompt.value = null
            _table.value = snapshot(game, result)
            // Time for the reveal flips and the chips sliding to the winners
            val reveals = result.showdown.count { !it.player.isHuman }
            delay(pacing(reveals * 120.0 + 900))
        }
    }

    companion object {
        /** Streets in order, for grouping the hand review. */
        val STREET_ORDER = Street.entries
    }
}
