package com.collegegames.poker.engine

private val VOLUNTARY = setOf("call", "bet", "raise")
private val AGGRESSIVE = setOf("bet", "raise")

data class PlayerStats(
    val name: String,
    var hands: Int = 0,
    var handsWon: Int = 0,
    var net: Int = 0,
    var biggestPot: Int = 0,
    var vpipHands: Int = 0, // voluntarily put chips in before the flop
    var pfrHands: Int = 0, // raised before the flop
    var betsRaises: Int = 0,
    var calls: Int = 0,
    var showdowns: Int = 0,
    var showdownsWon: Int = 0,
) {
    private fun pct(part: Int, whole: Int) = if (whole == 0) 0.0 else 100.0 * part / whole

    val winRate: Double get() = pct(handsWon, hands)
    val vpip: Double get() = pct(vpipHands, hands)
    val pfr: Double get() = pct(pfrHands, hands)

    /** (bets + raises) / calls; infinite when the player never called. */
    val aggression: Double
        get() = if (calls == 0) (if (betsRaises > 0) Double.POSITIVE_INFINITY else 0.0)
        else betsRaises.toDouble() / calls

    /** A short read on how the player has been playing. */
    val style: String
        get() {
            if (hands < 10) return "—" // too few hands for a read
            val loose = vpip >= 35
            val aggressive = aggression >= 1.5
            return when {
                loose && aggressive -> "Loose-aggressive"
                loose -> "Calling station"
                aggressive -> "Tight-aggressive"
                else -> "Tight-passive"
            }
        }
}

class SessionStats {
    val players = LinkedHashMap<String, PlayerStats>()
    var handsPlayed = 0
        private set
    var biggestPot = 0
        private set

    fun get(name: String): PlayerStats = players.getOrPut(name) { PlayerStats(name) }

    fun recordHand(result: HandResult) {
        handsPlayed++
        biggestPot = maxOf(biggestPot, result.potTotal)
        val winnings = result.winningsByName
        val showdownNames = result.showdown.map { it.player.name }.toSet()

        for (name in result.players) {
            val stats = get(name)
            val mine = result.actions.filter { it.player == name }
            val putIn = mine.filter { it.kind != "refund" }.sumOf { it.amount }
            val returned = mine.filter { it.kind == "refund" }.sumOf { it.amount }
            val won = winnings[name] ?: 0

            stats.hands++
            stats.net += won - (putIn - returned)
            if (won > 0) {
                stats.handsWon++
                stats.biggestPot = maxOf(stats.biggestPot, won)
            }
            val preflop = mine.filter { it.street == Street.PREFLOP }.map { it.kind }
            if (preflop.any { it in VOLUNTARY }) stats.vpipHands++
            if (preflop.any { it in AGGRESSIVE }) stats.pfrHands++
            stats.betsRaises += mine.count { it.kind in AGGRESSIVE }
            stats.calls += mine.count { it.kind == "call" }
            if (name in showdownNames) {
                stats.showdowns++
                if (won > 0) stats.showdownsWon++
            }
        }
    }

    /** Snapshots sorted by net winnings, best first. */
    fun ranked(): List<PlayerStats> = players.values.map { it.copy() }.sortedByDescending { it.net }
}
