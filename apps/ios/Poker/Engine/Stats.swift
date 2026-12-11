import Foundation

struct PlayerStats: Identifiable {
    let name: String
    var hands = 0
    var handsWon = 0
    var net = 0
    var biggestPot = 0
    var vpipHands = 0 // voluntarily put chips in before the flop
    var pfrHands = 0 // raised before the flop
    var betsRaises = 0
    var calls = 0
    var showdowns = 0
    var showdownsWon = 0

    var id: String { name }

    private func pct(_ part: Int, _ whole: Int) -> Double { whole == 0 ? 0 : 100 * Double(part) / Double(whole) }

    var winRate: Double { pct(handsWon, hands) }
    var vpip: Double { pct(vpipHands, hands) }
    var pfr: Double { pct(pfrHands, hands) }

    /// (bets + raises) / calls; infinite when the player never called.
    var aggression: Double {
        calls == 0 ? (betsRaises > 0 ? .infinity : 0) : Double(betsRaises) / Double(calls)
    }

    /// A short read on how the player has been playing.
    var style: String {
        guard hands >= 10 else { return "—" } // too few hands for a read
        switch (vpip >= 35, aggression >= 1.5) {
        case (true, true): return "Loose-aggressive"
        case (true, false): return "Calling station"
        case (false, true): return "Tight-aggressive"
        case (false, false): return "Tight-passive"
        }
    }
}

final class SessionStats {
    private(set) var players: [String: PlayerStats] = [:]
    private var order: [String] = []
    private(set) var handsPlayed = 0
    private(set) var biggestPot = 0

    private static let voluntary: Set<String> = ["call", "bet", "raise"]
    private static let aggressive: Set<String> = ["bet", "raise"]

    func get(_ name: String) -> PlayerStats { players[name] ?? PlayerStats(name: name) }

    func recordHand(_ result: HandResult) {
        handsPlayed += 1
        biggestPot = max(biggestPot, result.potTotal)
        let winnings = result.winningsByName
        let showdownNames = Set(result.showdown.map { $0.player.name })

        for name in result.players {
            if players[name] == nil { order.append(name) }
            var st = get(name)
            let mine = result.actions.filter { $0.player == name }
            let putIn = mine.filter { $0.kind != "refund" }.reduce(0) { $0 + $1.amount }
            let returned = mine.filter { $0.kind == "refund" }.reduce(0) { $0 + $1.amount }
            let won = winnings[name] ?? 0

            st.hands += 1
            st.net += won - (putIn - returned)
            if won > 0 {
                st.handsWon += 1
                st.biggestPot = max(st.biggestPot, won)
            }
            let preflop = mine.filter { $0.street == .preflop }.map(\.kind)
            if preflop.contains(where: { Self.voluntary.contains($0) }) { st.vpipHands += 1 }
            if preflop.contains(where: { Self.aggressive.contains($0) }) { st.pfrHands += 1 }
            st.betsRaises += mine.filter { Self.aggressive.contains($0.kind) }.count
            st.calls += mine.filter { $0.kind == "call" }.count
            if showdownNames.contains(name) {
                st.showdowns += 1
                if won > 0 { st.showdownsWon += 1 }
            }
            players[name] = st
        }
    }

    /// Players sorted by net winnings, best first.
    func ranked() -> [PlayerStats] { order.compactMap { players[$0] }.sorted { $0.net > $1.net } }
}
