import Foundation

enum HandCategory: Int, Comparable, CaseIterable {
    case highCard, onePair, twoPair, threeOfAKind, straight, flush, fullHouse, fourOfAKind, straightFlush, royalFlush

    static func < (lhs: HandCategory, rhs: HandCategory) -> Bool { lhs.rawValue < rhs.rawValue }
}

/// A hand's strength. Higher compares greater; equal scores tie.
struct HandScore: Comparable, Hashable {
    let category: HandCategory
    let tiebreak: [Int]

    static func < (lhs: HandScore, rhs: HandScore) -> Bool {
        if lhs.category != rhs.category { return lhs.category < rhs.category }
        for (a, b) in zip(lhs.tiebreak, rhs.tiebreak) where a != b { return a < b }
        return lhs.tiebreak.count < rhs.tiebreak.count
    }
}

func combinations<T>(_ items: [T], _ k: Int) -> [[T]] {
    var result: [[T]] = []
    var current: [T] = []
    func build(_ start: Int) {
        if current.count == k {
            result.append(current)
            return
        }
        guard start < items.count else { return }
        for i in start..<items.count {
            current.append(items[i])
            build(i + 1)
            current.removeLast()
        }
    }
    build(0)
    return result
}

enum HandEvaluator {
    /// High rank of the best straight in distinct ranks sorted high to low, or 0.
    static func straightHigh(_ uniqueRanksDesc: [Int]) -> Int {
        var ranks = uniqueRanksDesc
        if ranks.contains(14) { ranks.append(1) } // the ace also plays low (A-2-3-4-5)
        var run = 1
        for i in ranks.indices.dropFirst() {
            if ranks[i] == ranks[i - 1] - 1 {
                run += 1
                if run == 5 { return ranks[i] + 4 }
            } else {
                run = 1
            }
        }
        return 0
    }

    /// Best 5-card score from any 5 or more cards, without looping over combinations.
    static func evaluate(_ cards: [Card]) -> HandScore {
        precondition(cards.count >= 5, "Need at least 5 cards")
        var rankCounts = [Int](repeating: 0, count: 15)
        var suitCounts = [Int](repeating: 0, count: 4)
        for c in cards {
            rankCounts[c.rank.rawValue] += 1
            suitCounts[c.suit.rawValue] += 1
        }

        var flushRanks: [Int]?
        if let flushSuit = suitCounts.firstIndex(where: { $0 >= 5 }) {
            let ranks = cards.filter { $0.suit.rawValue == flushSuit }.map { $0.rank.rawValue }.sorted(by: >)
            let sf = straightHigh(ranks)
            if sf == 14 { return HandScore(category: .royalFlush, tiebreak: [14]) }
            if sf > 0 { return HandScore(category: .straightFlush, tiebreak: [sf]) }
            flushRanks = ranks
        }

        var quads: [Int] = [], trips: [Int] = [], pairs: [Int] = [], uniqueDesc: [Int] = []
        for r in stride(from: 14, through: 2, by: -1) where rankCounts[r] > 0 {
            uniqueDesc.append(r)
            switch rankCounts[r] {
            case 4...: quads.append(r)
            case 3: trips.append(r)
            case 2: pairs.append(r)
            default: break
            }
        }
        if let q = quads.first {
            return HandScore(category: .fourOfAKind, tiebreak: [q, uniqueDesc.first { $0 != q }!])
        }
        if let t = trips.first, trips.count > 1 || !pairs.isEmpty {
            // A second set of trips can serve as the pair of a full house
            return HandScore(category: .fullHouse, tiebreak: [t, (Array(trips.dropFirst()) + pairs).max()!])
        }
        if let flush = flushRanks { return HandScore(category: .flush, tiebreak: Array(flush.prefix(5))) }
        let st = straightHigh(uniqueDesc)
        if st > 0 { return HandScore(category: .straight, tiebreak: [st]) }
        if let t = trips.first {
            return HandScore(category: .threeOfAKind, tiebreak: [t] + uniqueDesc.filter { $0 != t }.prefix(2))
        }
        if pairs.count >= 2 {
            let hp = pairs[0], lp = pairs[1]
            return HandScore(category: .twoPair, tiebreak: [hp, lp, uniqueDesc.first { $0 != hp && $0 != lp }!])
        }
        if let p = pairs.first {
            return HandScore(category: .onePair, tiebreak: [p] + uniqueDesc.filter { $0 != p }.prefix(3))
        }
        return HandScore(category: .highCard, tiebreak: Array(uniqueDesc.prefix(5)))
    }

    static func evaluate5(_ cards: [Card]) -> HandScore {
        precondition(cards.count == 5, "evaluate5 needs exactly 5 cards")
        return evaluate(cards)
    }

    /// Omaha: exactly two hole cards plus exactly three board cards.
    static func evaluateOmaha(hole: [Card], board: [Card]) -> HandScore {
        precondition(hole.count >= 2 && board.count >= 3, "Omaha needs 2+ hole and 3+ board cards")
        let boardCombos = combinations(board, 3)
        var best: HandScore?
        for h in combinations(hole, 2) {
            for b in boardCombos {
                let s = evaluate(h + b)
                if best == nil || s > best! { best = s }
            }
        }
        return best!
    }

    static func bestFive(_ cards: [Card]) -> [Card] {
        combinations(cards, 5).max { evaluate($0) < evaluate($1) }!.sorted(by: >)
    }

    static func bestOmahaFive(hole: [Card], board: [Card]) -> [Card] {
        let boardCombos = combinations(board, 3)
        let all = combinations(hole, 2).flatMap { h in boardCombos.map { h + $0 } }
        return all.max { evaluate($0) < evaluate($1) }!.sorted(by: >)
    }

    private static let plural = [2: "Twos", 3: "Threes", 4: "Fours", 5: "Fives", 6: "Sixes", 7: "Sevens", 8: "Eights",
                                 9: "Nines", 10: "Tens", 11: "Jacks", 12: "Queens", 13: "Kings", 14: "Aces"]
    private static let single = [2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight",
                                 9: "Nine", 10: "Ten", 11: "Jack", 12: "Queen", 13: "King", 14: "Ace"]

    /// A label short enough for a name plate, e.g. "Two Pair" or "Pair of Nines".
    static func shortName(_ score: HandScore) -> String {
        switch score.category {
        case .highCard: return "High Card"
        case .onePair: return "Pair of \(plural[score.tiebreak[0]]!)"
        case .twoPair: return "Two Pair"
        case .threeOfAKind: return "Three of a Kind"
        case .straight: return "Straight"
        case .flush: return "Flush"
        case .fullHouse: return "Full House"
        case .fourOfAKind: return "Four of a Kind"
        case .straightFlush: return "Straight Flush"
        case .royalFlush: return "Royal Flush"
        }
    }

    /// e.g. "Full House, Kings over Nines".
    static func handName(_ score: HandScore) -> String {
        let tb = score.tiebreak
        switch score.category {
        case .royalFlush: return "Royal Flush"
        case .straightFlush: return "Straight Flush, \(single[tb[0]]!) high"
        case .fourOfAKind: return "Four of a Kind, \(plural[tb[0]]!)"
        case .fullHouse: return "Full House, \(plural[tb[0]]!) over \(plural[tb[1]]!)"
        case .flush: return "Flush, \(single[tb[0]]!) high"
        case .straight: return "Straight, \(single[tb[0]]!) high"
        case .threeOfAKind: return "Three of a Kind, \(plural[tb[0]]!)"
        case .twoPair: return "Two Pair, \(plural[tb[0]]!) and \(plural[tb[1]]!), \(single[tb[2]]!) kicker"
        case .onePair: return "Pair of \(plural[tb[0]]!), \(single[tb[1]]!) kicker"
        case .highCard: return "High Card, \(single[tb[0]]!)"
        }
    }
}
