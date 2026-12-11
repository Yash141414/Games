import Foundation

// MARK: - Profiles

enum Difficulty: String, CaseIterable, Identifiable {
    case easy, medium, hard

    var id: String { rawValue }
    var label: String { rawValue.capitalized }
    var profile: BotProfile { BotProfile.all[self]! }
}

struct BotProfile {
    let difficulty: Difficulty
    let nickname: String
    let description: String
    // Easy bot action weights (call/check, raise, fold)
    var callWeight = 0.70
    var raiseWeight = 0.15
    var foldWeight = 0.15
    // Monte Carlo rollouts per decision (Hard bot)
    var simulationsHoldem = 0
    var simulationsOmaha = 0
    // Chance to bluff when the spot allows it
    var bluffFrequency = 0.0
    // How much late position lowers the equity needed to raise
    var latePositionBonus = 0.0

    static let all: [Difficulty: BotProfile] = [
        .easy: BotProfile(difficulty: .easy, nickname: "The Fish",
                          description: "Calls almost everything, rarely raises, plays at random."),
        .medium: BotProfile(difficulty: .medium, nickname: "The Regular",
                            description: "Solid basic poker: starting-hand strength and pot odds.",
                            bluffFrequency: 0.05),
        .hard: BotProfile(difficulty: .hard, nickname: "The Shark",
                          description: "Aggressive, positional, uses Monte Carlo equity and EV.",
                          simulationsHoldem: 300, simulationsOmaha: 150, bluffFrequency: 0.18,
                          latePositionBonus: 0.08),
    ]
}

// MARK: - Helpers

/// Check if free, otherwise call.
func passive(_ s: GameState) -> Decision { Decision(action: s.canCheck ? .check : .call) }

func foldOrCheck(_ s: GameState) -> Decision { Decision(action: s.canCheck ? .check : .fold) }

/// A legal raise as close as possible to `target` (a total bet).
func raiseTo(_ s: GameState, _ target: Double) -> Decision {
    if !s.canRaise || s.stack <= s.toCall { return passive(s) } // a big call is an all-in call
    let total = min(max(Int(target.rounded()), s.minRaiseTo), s.maxRaiseTo)
    if total >= s.allInTotal { return Decision(action: .allIn) }
    if total <= s.currentBet { return passive(s) }
    return Decision(action: .raise, amount: total)
}

/// Bill Chen's starting hand formula for Hold'em (about -1 to 20).
func chenScore(_ hole: [Card]) -> Double {
    let sorted = hole.sorted { $0.rank > $1.rank }
    let a = sorted[0], b = sorted[1]
    let hi = a.rank.rawValue
    var score: Double
    switch hi {
    case 14: score = 10
    case 13: score = 8
    case 12: score = 7
    case 11: score = 6
    default: score = Double(hi) / 2
    }
    if a.rank == b.rank { return max(score * 2, 5) }
    if a.suit == b.suit { score += 2 }
    let gap = hi - b.rank.rawValue - 1
    switch gap {
    case 0: break
    case 1: score -= 1
    case 2: score -= 2
    case 3: score -= 4
    default: score -= 5
    }
    if gap <= 1 && hi < 12 { score += 1 }
    return score.rounded(.up)
}

/// Rough starting hand score for Omaha on a Chen-like 0-20 scale.
func omahaPreflopScore(_ hole: [Card]) -> Double {
    let ranks = hole.map { $0.rank.rawValue }.sorted(by: >)
    var rankCounts: [Int: Int] = [:]
    for r in ranks { rankCounts[r, default: 0] += 1 }
    var suitCounts: [Suit: Int] = [:]
    for c in hole { suitCounts[c.suit, default: 0] += 1 }
    var score = 0.0
    for r in ranks {
        if r >= 10 { score += 1.5 }
        if r == 14 { score += 1 }
    }
    for (r, n) in rankCounts {
        if n == 2 { score += r >= 10 ? 4 : 2 } else if n >= 3 { score -= 4 } // trips/quads block each other
    }
    for (suit, n) in suitCounts {
        if n == 2 {
            score += 2
            if hole.contains(where: { $0.rank == .ace && $0.suit == suit }) { score += 1 }
        } else if n >= 3 {
            score += 0.5
        }
    }
    let unique = rankCounts.keys.sorted(by: >)
    if unique.count == 4 && unique[0] - unique[3] <= 4 { score += 4 }
    for i in 0..<(unique.count - 1) where unique[i] - unique[i + 1] <= 2 { score += 1 }
    return score
}

func preflopScore(_ s: GameState) -> Double { s.isOmaha ? omahaPreflopScore(s.holeCards) : chenScore(s.holeCards) }

/// Did the latest board card make the board scarier (overcard, flush or straight)?
func isScareCard(_ board: [Card]) -> Bool {
    guard board.count >= 4, let last = board.last else { return false }
    let earlier = board.dropLast()
    if last.rank.rawValue >= 13 && earlier.allSatisfy({ $0.rank < last.rank }) { return true }
    if board.filter({ $0.suit == last.suit }).count == 3 { return true }
    let ranks = Array(Set(board.map { $0.rank.rawValue })).sorted()
    if ranks.count >= 3 {
        for i in 0...(ranks.count - 3) {
            let window = ranks[i..<(i + 3)]
            if window.last! - window.first! <= 4 && window.contains(last.rank.rawValue) { return true }
        }
    }
    return false
}

/// Monte Carlo estimate of the chance to win against random opponent hands.
/// Ties count as a fractional win. Returns 0...1.
func estimateEquity(hole: [Card], board: [Card], opponents: Int, iterations: Int, isOmaha: Bool,
                    rng: inout SplitMix64) -> Double {
    let opponents = max(1, opponents)
    let known = Set(hole + board)
    var remaining = Card.fullDeck.filter { !known.contains($0) }
    let holeSize = hole.count
    let needBoard = 5 - board.count
    let draw = opponents * holeSize + needBoard
    func score(_ h: [Card], _ b: [Card]) -> HandScore {
        isOmaha ? HandEvaluator.evaluateOmaha(hole: h, board: b) : HandEvaluator.evaluate(h + b)
    }
    var total = 0.0
    for _ in 0..<max(1, iterations) {
        // Partial Fisher-Yates: the first `draw` cards become a random sample
        for i in 0..<draw {
            let j = Int.random(in: i..<remaining.count, using: &rng)
            remaining.swapAt(i, j)
        }
        let fullBoard = board + remaining[0..<needBoard]
        let mine = score(hole, fullBoard)
        var ties = 0
        var lost = false
        for o in 0..<opponents {
            let start = needBoard + o * holeSize
            let theirs = score(Array(remaining[start..<(start + holeSize)]), fullBoard)
            if theirs > mine {
                lost = true
                break
            }
            if theirs == mine { ties += 1 }
        }
        if !lost { total += 1 / Double(ties + 1) }
    }
    return total / Double(max(1, iterations))
}

/// Approximate outs for flush and open-ended straight draws.
private func drawOuts(_ s: GameState) -> Int {
    guard s.street == .flop || s.street == .turn else { return 0 }
    var outs = 0
    var boardSuits: [Suit: Int] = [:]
    for c in s.board { boardSuits[c.suit, default: 0] += 1 }
    for (suit, nBoard) in boardSuits {
        let nHole = s.holeCards.filter { $0.suit == suit }.count
        if s.isOmaha {
            if nHole >= 2 && nBoard == 2 { outs = max(outs, 9) }
        } else if nHole >= 1 && nHole + nBoard == 4 {
            outs = max(outs, 9)
        }
    }
    var ranks = Set((s.holeCards + s.board).map { $0.rank.rawValue })
    if ranks.contains(14) { ranks.insert(1) }
    var holeRanks = Set(s.holeCards.map { $0.rank.rawValue })
    if holeRanks.contains(14) { holeRanks.insert(1) }
    for low in 2...10 {
        let window = Set(low..<(low + 4))
        if window.isSubset(of: ranks) && !window.isDisjoint(with: holeRanks) && low + 3 < 14 {
            outs += outs == 0 ? 8 : 6
            break
        }
    }
    return outs
}

/// Rough chance (0...1) that the current hand is best, used by the Medium bot.
func madeHandStrength(_ s: GameState) -> Double {
    let score = s.isOmaha ? HandEvaluator.evaluateOmaha(hole: s.holeCards, board: s.board)
        : HandEvaluator.evaluate(s.holeCards + s.board)
    var base: Double
    switch score.category {
    case .highCard: base = 0.12
    case .onePair:
        let pairRank = score.tiebreak[0]
        let topBoard = s.board.map { $0.rank.rawValue }.max() ?? 0
        if !s.holeCards.contains(where: { $0.rank.rawValue == pairRank }) {
            base = 0.15 // the pair is on the board
        } else if pairRank >= topBoard {
            base = 0.60 // top pair or overpair
        } else {
            base = 0.42
        }
    case .twoPair: base = 0.75
    case .threeOfAKind: base = 0.82
    case .straight: base = 0.86
    case .flush: base = 0.90
    case .fullHouse: base = 0.95
    case .fourOfAKind: base = 0.99
    case .straightFlush, .royalFlush: base = 1.0
    }
    if s.isOmaha { base *= 0.85 } // Omaha hands run much closer together
    let drawEquity = Double(drawOuts(s)) * (s.street == .flop ? 0.04 : 0.02)
    let strength = max(base, drawEquity)
    // More opponents means a lower chance this hand holds up
    return pow(strength, 1 + 0.3 * Double(max(1, s.numOpponents) - 1))
}

// MARK: - Strategies

class Strategy {
    var profile: BotProfile
    var rng: SplitMix64

    init(profile: BotProfile, rng: SplitMix64) {
        self.profile = profile
        self.rng = rng
    }

    func decide(_ s: GameState) -> Decision { passive(s) }

    func roll() -> Double { Double.random(in: 0..<1, using: &rng) }
}

/// The Fish: mostly random, loves to call, never folds a free check.
final class EasyStrategy: Strategy {
    override func decide(_ s: GameState) -> Decision {
        let p = profile
        let r = roll() * (p.callWeight + p.raiseWeight + p.foldWeight)
        if r < p.callWeight { return passive(s) }
        if r < p.callWeight + p.raiseWeight {
            guard s.canRaise else { return passive(s) }
            let bump = [1, 1, 2, 3].randomElement(using: &rng)! * s.bigBlind
            return raiseTo(s, Double(max(s.minRaiseTo, s.currentBet + bump)))
        }
        return foldOrCheck(s)
    }
}

/// The Regular: starting hand strength, made-hand strength and pot odds.
final class MediumStrategy: Strategy {
    override func decide(_ s: GameState) -> Decision { s.street == .preflop ? preflop(s) : postflop(s) }

    private func preflop(_ s: GameState) -> Decision {
        var score = preflopScore(s)
        if s.isLatePosition { score += 1 }
        let bb = s.bigBlind
        if score >= 10 { return raiseTo(s, Double(max(s.currentBet * 3, bb * 3))) }
        if score >= 7 { return s.toCall <= bb * 4 || score >= 9 ? passive(s) : foldOrCheck(s) }
        if score >= 5 && s.toCall <= bb { return passive(s) }
        return foldOrCheck(s)
    }

    private func postflop(_ s: GameState) -> Decision {
        let strength = madeHandStrength(s)
        let pot = Double(s.pot)
        if s.canCheck {
            if strength >= 0.70 { return raiseTo(s, pot * 0.66) }
            if strength >= 0.5 && roll() < 0.5 { return raiseTo(s, pot * 0.5) }
            if roll() < profile.bluffFrequency { return raiseTo(s, pot * 0.5) }
            return Decision(action: .check)
        }
        if strength >= 0.70 {
            return strength >= 0.82 || roll() < 0.6 ? raiseTo(s, Double(s.currentBet) + pot * 0.75) : Decision(action: .call)
        }
        if strength >= s.potOdds + 0.05 { return Decision(action: .call) }
        return Decision(action: .fold)
    }
}

/// The Shark: Monte Carlo equity, expected value, position and calculated bluffs.
final class HardStrategy: Strategy {
    func equity(_ s: GameState) -> Double {
        let sims = s.isOmaha ? profile.simulationsOmaha : profile.simulationsHoldem
        return estimateEquity(hole: s.holeCards, board: s.board, opponents: s.numOpponents, iterations: sims,
                              isOmaha: s.isOmaha, rng: &rng)
    }

    override func decide(_ s: GameState) -> Decision { decide(s, equity: equity(s)) }

    /// The Shark's decision given an equity that was already estimated.
    func decide(_ s: GameState, equity eq: Double) -> Decision {
        let fairShare = 1 / Double(s.numOpponents + 1)
        var raiseThreshold = min(0.75, max(0.3, fairShare * 1.6))
        if s.isLatePosition { raiseThreshold -= profile.latePositionBonus }
        let pot = Double(s.pot)
        let evCall = eq * pot - (1 - eq) * Double(s.toCall)

        if s.canCheck {
            if eq >= raiseThreshold {
                var size = 0.5 + min(0.5, eq - raiseThreshold) // 50%-100% of the pot
                if s.street == .river && eq >= 0.9 { size = 1.25 }
                return raiseTo(s, max(pot * size, Double(s.bigBlind)))
            }
            let bluffSpot = s.street != .preflop && (s.isLatePosition || isScareCard(s.board))
            if bluffSpot && roll() < profile.bluffFrequency { return raiseTo(s, pot * (0.5 + roll() * 0.25)) }
            return Decision(action: .check)
        }
        if evCall < 0 {
            if s.isLatePosition && s.street != .preflop && roll() < profile.bluffFrequency / 3 {
                return raiseTo(s, Double(s.currentBet) * 2.5 + pot * 0.25)
            }
            return Decision(action: .fold)
        }
        if eq >= raiseThreshold + 0.1 {
            if s.street == .preflop { return raiseTo(s, Double(max(s.currentBet * 3, s.bigBlind * 3))) }
            return raiseTo(s, Double(s.currentBet) + pot * (0.6 + roll() * 0.4))
        }
        return Decision(action: .call)
    }
}

func makeStrategy(_ difficulty: Difficulty, rng: SplitMix64 = SplitMix64(), profile: BotProfile? = nil) -> Strategy {
    let p = profile ?? difficulty.profile
    switch difficulty {
    case .easy: return EasyStrategy(profile: p, rng: rng)
    case .medium: return MediumStrategy(profile: p, rng: rng)
    case .hard: return HardStrategy(profile: p, rng: rng)
    }
}
