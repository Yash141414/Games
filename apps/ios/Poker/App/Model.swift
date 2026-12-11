import Foundation

let botNames = ["Ava", "Blake", "Cruz", "Dana", "Eli", "Faye", "Gus", "Hana"]

func maxBots(_ variant: Variant) -> Int { variant == .holdem ? 8 : 5 } // 4 hole cards each limits Omaha

/// Pause after each bot action, and an animation speed multiplier (0 = no animation).
enum BotSpeed: String, CaseIterable, Identifiable {
    case relaxed, normal, fast, instant

    var id: String { rawValue }
    var label: String { rawValue.capitalized }

    var delay: Double {
        switch self {
        case .relaxed: return 1.1
        case .normal: return 0.7
        case .fast: return 0.3
        case .instant: return 0
        }
    }

    var animScale: Double {
        switch self {
        case .relaxed: return 1.3
        case .normal: return 1.0
        case .fast: return 0.6
        case .instant: return 0
        }
    }
}

struct GameSettings {
    var variant: Variant = .holdem
    var playerName = "You"
    var startingStack = 1000
    var smallBlind = 5
    var bigBlind = 10
    var difficulties: [Difficulty] = [.medium, .medium, .medium]
    var tournament = false
    var blindInterval = 10
    var speed: BotSpeed = .normal
    var coach = true
    var animations = true

    /// Problems that stop the game from starting; empty when the settings are fine.
    var problems: [String] {
        var out: [String] = []
        let name = playerName.trimmingCharacters(in: .whitespaces)
        if startingStack < 100 { out.append("Starting stack must be at least 100.") }
        if smallBlind < 1 || bigBlind < smallBlind {
            out.append("Blinds must be positive, and the big blind at least the small blind.")
        } else if bigBlind * 4 > startingStack {
            out.append("The big blind can be at most a quarter of the starting stack.")
        }
        if tournament && blindInterval < 1 { out.append("Blind level must be at least 1 hand.") }
        if name.isEmpty { out.append("Please enter your name.") }
        if botNames.contains(where: { $0.caseInsensitiveCompare(name) == .orderedSame }) {
            out.append("'\(name)' is one of the bots' names — please pick another.")
        }
        if difficulties.isEmpty || difficulties.count > maxBots(variant) {
            out.append("Choose 1-\(maxBots(variant)) bots.")
        }
        return out
    }
}

enum SeatStatus { case active, folded, allIn, out }

struct SeatUI: Equatable {
    let name: String
    let nickname: String
    let chips: Int
    let bet: Int
    let status: SeatStatus
    let isHuman: Bool
    let cards: [Card]
    let showCards: Bool
    let isButton: Bool
    let isSB: Bool
    let isBB: Bool
    var handLabel = ""
    var won = 0
}

struct TableUI: Equatable {
    let title: String
    let handNumber: Int
    let smallBlind: Int
    let bigBlind: Int
    let street: Street
    let board: [Card]
    let pot: Int
    let sidePots: [String]
    let seats: [SeatUI]
    let yourHand: String
    let acting: String?
    let holeCount: Int
    var showdown = false
    var potTotal = 0
}

struct PromptUI: Identifiable {
    let id = UUID()
    let state: GameState
    let advice: Advice?
}

enum Phase: Equatable {
    case waiting
    case yourTurn
    case between(final: Bool, lines: [String], youWon: Int)
    case gameOver(standings: [Standing], hands: Int)
}

struct Standing: Equatable, Identifiable {
    let name: String
    let chips: Int
    let profit: Int
    var id: String { name }
}

enum LogKind { case action, raise, fold, street, win, info, bad, good, hand }

struct LogLine: Identifiable {
    let id = UUID()
    let text: String
    let kind: LogKind
}

/// Everything the hand review needs, copied out of the engine's HandResult.
struct HandReview {
    let handNumber: Int
    let isOmaha: Bool
    let board: [Card]
    let players: [String]
    let holeCards: [String: [Card]]
    let winnings: [String: Int]
    let descriptions: [String: String]
    let actions: [ActionRecord]
}

func signedChips(_ n: Int) -> String { (n > 0 ? "+" : "") + formatChips(n) }

/// "You raises to 30" -> "You raise to 30" (only for a player named You).
func secondPerson(_ name: String, _ text: String) -> String {
    guard name == "You" else { return text }
    let parts = text.split(separator: " ", maxSplits: 1).map(String.init)
    guard let verb = parts.first else { return text }
    let fixed = verb == "is" ? "are" : (verb.hasSuffix("s") ? String(verb.dropLast()) : verb)
    let rest = parts.count > 1 ? " " + parts[1] : ""
    return (fixed + rest).replacingOccurrences(of: " and is all-in", with: " and are all-in")
}

func describeRecord(_ r: ActionRecord) -> String {
    let suffix = r.allIn && ["call", "bet", "raise"].contains(r.kind) ? " (all-in)" : ""
    let text: String
    switch r.kind {
    case "post_sb": text = "posts the small blind \(formatChips(r.amount))"
    case "post_bb": text = "posts the big blind \(formatChips(r.amount))"
    case "fold": text = "folds"
    case "check": text = "checks"
    case "call": text = "calls \(formatChips(r.amount))"
    case "bet": text = "bets \(formatChips(r.total))"
    case "raise": text = "raises to \(formatChips(r.total))"
    case "refund": text = "gets \(formatChips(r.amount)) back (uncalled)"
    default: text = r.kind
    }
    return secondPerson(r.player, text + suffix)
}
