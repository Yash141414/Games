import Foundation

struct SidePot {
    let amount: Int
    let eligiblePlayers: [Player]
}

struct Payout {
    let potIndex: Int
    let potAmount: Int
    let winners: [Player]
    let amounts: [Player: Int]
}

/// Tracks every player's total contribution for one hand.
final class PotManager {
    private var order: [Player] = []
    private var contributions: [Player: Int] = [:]

    var total: Int { contributions.values.reduce(0, +) }

    func reset() {
        order.removeAll()
        contributions.removeAll()
    }

    func contribution(of player: Player) -> Int { contributions[player] ?? 0 }

    func addBet(_ player: Player, _ amount: Int) {
        precondition(amount >= 0, "Bet amount cannot be negative")
        if contributions[player] == nil { order.append(player) }
        contributions[player, default: 0] += amount
    }

    /// Takes back the part of the biggest bet that nobody matched. The caller
    /// adds the refund to the player's stack.
    func returnUncalled() -> (player: Player, amount: Int)? {
        let sorted = order.sorted { contribution(of: $0) > contribution(of: $1) }
        guard let top = sorted.first else { return nil }
        let topAmount = contribution(of: top)
        let second = sorted.count > 1 ? contribution(of: sorted[1]) : 0
        guard topAmount > second else { return nil }
        contributions[top] = second
        return (top, topAmount - second)
    }

    /// Splits contributions into the main pot followed by side pots. Each layer
    /// is capped by the smallest remaining contribution of a player still in the
    /// hand. Folded players' chips count but they cannot win.
    func calculateSidePots() -> [SidePot] {
        var remaining: [(Player, Int)] = order.compactMap { p in
            let amt = contribution(of: p)
            return amt > 0 ? (p, amt) : nil
        }
        var pots: [SidePot] = []
        while !remaining.isEmpty {
            let live = remaining.map { $0.0 }.filter { !$0.isFolded }
            if live.isEmpty {
                // Only dead money left: it belongs to the last pot
                let leftover = remaining.reduce(0) { $0 + $1.1 }
                if let last = pots.popLast() {
                    pots.append(SidePot(amount: last.amount + leftover, eligiblePlayers: last.eligiblePlayers))
                } else {
                    pots.append(SidePot(amount: leftover, eligiblePlayers: []))
                }
                break
            }
            let level = remaining.filter { !$0.0.isFolded }.map { $0.1 }.min()!
            var amount = 0
            var next: [(Player, Int)] = []
            for entry in remaining {
                let take = min(entry.1, level)
                amount += take
                if entry.1 - take > 0 { next.append((entry.0, entry.1 - take)) }
            }
            remaining = next
            if let last = pots.last, Set(last.eligiblePlayers) == Set(live) {
                pots[pots.count - 1] = SidePot(amount: last.amount + amount, eligiblePlayers: last.eligiblePlayers)
            } else {
                pots.append(SidePot(amount: amount, eligiblePlayers: live))
            }
        }
        return pots
    }

    /// Pays each pot to the best hand among its eligible players and adds the
    /// chips to their stacks. Odd chips from a split go to the earliest winner in
    /// `seatOrder` (players starting left of the button).
    /// Side pots as shown to the players: the same as `calculateSidePots` but without the part of the
    /// biggest bet that nobody has matched. That money is refunded, not won.
    func contestedPots() -> [SidePot] {
        var pots = calculateSidePots()
        let amounts = contributions.values.sorted(by: >)
        let uncalled = amounts.isEmpty ? 0 : amounts[0] - (amounts.count > 1 ? amounts[1] : 0)
        if uncalled > 0, let last = pots.popLast(), last.amount - uncalled > 0 {
            pots.append(SidePot(amount: last.amount - uncalled, eligiblePlayers: last.eligiblePlayers))
        }
        return pots
    }

    func distribute(scores: [Player: HandScore], seatOrder: [Player]) -> [Payout] {
        var position: [Player: Int] = [:]
        for (i, p) in seatOrder.enumerated() { position[p] = i }
        var payouts: [Payout] = []
        for (index, pot) in calculateSidePots().enumerated() {
            let contenders = pot.eligiblePlayers.filter { scores[$0] != nil }
            guard let best = contenders.map({ scores[$0]! }).max() else { continue }
            let winners = contenders.filter { scores[$0]! == best }
                .sorted { (position[$0] ?? .max) < (position[$1] ?? .max) }
            let share = pot.amount / winners.count
            let odd = pot.amount % winners.count
            var amounts: [Player: Int] = [:]
            for (i, w) in winners.enumerated() {
                let won = share + (i < odd ? 1 : 0)
                w.chips += won
                amounts[w] = won
            }
            payouts.append(Payout(potIndex: index, potAmount: pot.amount, winners: winners, amounts: amounts))
        }
        reset()
        return payouts
    }

    /// Everyone else folded: the remaining player takes everything.
    func awardAll(to player: Player) -> Int {
        let won = total
        player.chips += won
        reset()
        return won
    }
}
