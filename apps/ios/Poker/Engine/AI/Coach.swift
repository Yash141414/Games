import Foundation

/// Advice for the human: win chance, pot odds and what the Shark would do.
struct Advice {
    let equity: Double // estimated chance to win, 0...1
    let needed: Double // equity needed to call profitably (pot odds), 0...1
    let evCall: Double // chips expected from calling
    let verdict: String
    let startingHand: String // before the flop only
    let hint: Decision
    let hintText: String
}

func formatChips(_ n: Int) -> String {
    let f = NumberFormatter()
    f.numberStyle = .decimal
    f.locale = Locale(identifier: "en_US")
    return f.string(from: NSNumber(value: n)) ?? String(n)
}

enum Coach {
    static let rolloutsHoldem = 400
    static let rolloutsOmaha = 150

    private static func pct(_ x: Double) -> String { "\(Int((x * 100).rounded()))%" }

    private static func signedChips(_ x: Double) -> String {
        let r = Int(x.rounded())
        return (r >= 0 ? "+" : "") + formatChips(r)
    }

    static func describeStartingHand(_ s: GameState) -> String {
        if s.isOmaha {
            let score = omahaPreflopScore(s.holeCards)
            let label = score >= 14 ? "premium" : score >= 10 ? "strong" : score >= 6 ? "playable" : "weak"
            return "Starting hand: \(label) (score \(Int(score.rounded())))"
        }
        let score = chenScore(s.holeCards)
        let label = score >= 12 ? "premium" : score >= 9 ? "strong" : score >= 7 ? "playable"
            : score >= 5 ? "marginal" : "weak"
        return "Starting hand: \(label) (Chen score \(Int(score.rounded())))"
    }

    static func describe(_ d: Decision, _ s: GameState) -> String {
        switch d.action {
        case .fold: return "Fold"
        case .check: return "Check"
        case .call: return s.toCall == 0 ? "Check" : "Call \(formatChips(s.toCall))"
        case .allIn: return "Go all-in (\(formatChips(min(s.allInTotal, s.maxRaiseTo))))"
        case .raise: return (s.currentBet == 0 ? "Bet " : "Raise to ") + formatChips(d.amount)
        }
    }

    static func advise(_ s: GameState, rng: inout SplitMix64) -> Advice {
        let equity = estimateEquity(hole: s.holeCards, board: s.board, opponents: s.numOpponents,
                                    iterations: s.isOmaha ? rolloutsOmaha : rolloutsHoldem, isOmaha: s.isOmaha,
                                    rng: &rng)
        let needed = s.potOdds
        let evCall = equity * Double(s.pot) - (1 - equity) * Double(s.toCall)
        let verdict: String
        if s.toCall == 0 && equity >= 0.6 {
            verdict = "You have ~\(pct(equity)) to win. Betting for value is good here."
        } else if s.toCall == 0 && equity >= 1 / Double(s.numOpponents + 1) {
            verdict = "You have ~\(pct(equity)) to win, above your fair share. Checking or a small bet are fine."
        } else if s.toCall == 0 {
            verdict = "You have ~\(pct(equity)) to win. Checking is free, so take the free card."
        } else if abs(equity - needed) < 0.01 {
            // Too close to call either way; don't say "only" about two numbers that read the same
            verdict = "You need \(pct(needed)) to call and have ~\(pct(equity)). It's about break-even (calling is about \(signedChips(evCall)) chips)."
        } else if equity >= needed {
            verdict = "You need \(pct(needed)) to call and have ~\(pct(equity)). Calling is profitable (about \(signedChips(evCall)) chips)."
        } else {
            verdict = "You need \(pct(needed)) to call but have only ~\(pct(equity)). Folding saves chips (calling is about \(signedChips(evCall)))."
        }
        let shark = HardStrategy(profile: Difficulty.hard.profile, rng: SplitMix64(seed: rng.next()))
        let hint = shark.decide(s, equity: equity)
        return Advice(equity: equity, needed: needed, evCall: evCall, verdict: verdict,
                      startingHand: s.street == .preflop ? describeStartingHand(s) : "",
                      hint: hint, hintText: "The Shark would: \(describe(hint, s))")
    }
}
