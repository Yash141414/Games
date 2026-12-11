import Foundation

enum Suit: Int, CaseIterable {
    case clubs, diamonds, hearts, spades

    var symbol: String {
        switch self {
        case .clubs: return "♣"
        case .diamonds: return "♦"
        case .hearts: return "♥"
        case .spades: return "♠"
        }
    }

    var isRed: Bool { self == .diamonds || self == .hearts }
}

enum Rank: Int, CaseIterable, Comparable {
    case two = 2, three, four, five, six, seven, eight, nine, ten, jack, queen, king, ace

    static func < (lhs: Rank, rhs: Rank) -> Bool { lhs.rawValue < rhs.rawValue }

    var symbol: String {
        switch self {
        case .ten: return "T"
        case .jack: return "J"
        case .queen: return "Q"
        case .king: return "K"
        case .ace: return "A"
        default: return String(rawValue)
        }
    }
}

struct Card: Hashable, Comparable, CustomStringConvertible {
    let rank: Rank
    let suit: Suit

    static func < (lhs: Card, rhs: Card) -> Bool {
        lhs.rank != rhs.rank ? lhs.rank < rhs.rank : lhs.suit.rawValue < rhs.suit.rawValue
    }

    /// Rank as printed on a card face ("10" rather than "T").
    var faceLabel: String { rank == .ten ? "10" : rank.symbol }

    var description: String { rank.symbol + suit.symbol }

    /// Parses short notation such as "As", "Td", "9h".
    static func parse(_ text: String) -> Card {
        let t = text.trimmingCharacters(in: .whitespaces)
        let suit: Suit
        switch t.last?.lowercased() {
        case "h": suit = .hearts
        case "d": suit = .diamonds
        case "c": suit = .clubs
        default: suit = .spades
        }
        var rankText = String(t.dropLast()).uppercased()
        if rankText == "10" { rankText = "T" }
        let rank = Rank.allCases.first { $0.symbol == rankText }!
        return Card(rank: rank, suit: suit)
    }

    static let fullDeck: [Card] = Suit.allCases.flatMap { s in Rank.allCases.map { Card(rank: $0, suit: s) } }
}

/// cards("As Kd 7h") -> [Card]
func cards(_ text: String) -> [Card] {
    text.split(separator: " ").map { Card.parse(String($0)) }
}

/// A small, fast, seedable random number generator (SplitMix64), so games
/// and tests can be replayed exactly.
struct SplitMix64: RandomNumberGenerator {
    private var state: UInt64

    init(seed: UInt64) { state = seed }

    init() { state = UInt64.random(in: .min ... .max) }

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}

struct Deck {
    private(set) var cards: [Card] = Card.fullDeck

    var count: Int { cards.count }

    mutating func reset() { cards = Card.fullDeck }

    mutating func shuffle(using rng: inout SplitMix64) { cards.shuffle(using: &rng) }

    mutating func deal(_ n: Int = 1) -> [Card] {
        precondition(n <= cards.count, "Cannot deal \(n) cards; only \(cards.count) left")
        let dealt = Array(cards.prefix(n))
        cards.removeFirst(n)
        return dealt
    }
}
