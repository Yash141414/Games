import Foundation

enum Action { case fold, check, call, raise, allIn }

/// A move. For `.raise`, `amount` is the total bet to raise to, not the increase.
struct Decision: Equatable {
    let action: Action
    var amount: Int = 0
}

/// A seat at the table. Equality is identity, so players can key dictionaries.
/// Bots carry a strategy; the human has none.
final class Player: Hashable, CustomStringConvertible {
    let name: String
    var chips: Int
    let isHuman: Bool
    let difficulty: Difficulty?
    let strategy: Strategy?

    var holeCards: [Card] = []
    var currentBet = 0 // chips put in during the current betting round
    var isFolded = false
    var isAllIn = false

    init(name: String, chips: Int, isHuman: Bool = false, difficulty: Difficulty? = nil, strategy: Strategy? = nil) {
        self.name = name
        self.chips = chips
        self.isHuman = isHuman
        self.difficulty = difficulty
        self.strategy = strategy
    }

    /// Still able to act: not folded and not all-in.
    var isActive: Bool { !isFolded && !isAllIn }

    /// Moves chips from the stack into the current bet, capped at the stack.
    @discardableResult
    func bet(_ amount: Int) -> Int {
        precondition(amount >= 0, "Cannot bet a negative amount")
        let paid = min(amount, chips)
        chips -= paid
        currentBet += paid
        if chips == 0 { isAllIn = true }
        return paid
    }

    func fold() { isFolded = true }

    func resetForRound() { currentBet = 0 }

    func resetForHand() {
        holeCards = []
        currentBet = 0
        isFolded = false
        isAllIn = false
    }

    func makeDecision(_ state: GameState) -> Decision {
        guard let strategy else { fatalError("\(name) has no strategy") }
        return strategy.decide(state)
    }

    static func == (lhs: Player, rhs: Player) -> Bool { lhs === rhs }

    func hash(into hasher: inout Hasher) { hasher.combine(ObjectIdentifier(self)) }

    var description: String { "Player(\(name), chips=\(chips))" }
}

/// Everything a decision maker (bot, coach or human) is allowed to know.
struct GameState {
    var holeCards: [Card]
    var board: [Card]
    var street: Street
    var pot: Int // all chips in the middle, including this round's bets
    var toCall: Int
    var currentBet: Int // highest bet this round
    var playerBet: Int // this player's bet this round
    var stack: Int
    var minRaiseTo: Int
    var maxRaiseTo: Int // all-in in No-Limit, the pot limit in Pot-Limit
    var canRaise: Bool
    var bigBlind: Int
    var numOpponents: Int // opponents who have not folded
    var position: Double // 0 = first to act, 1 = last to act
    var isOmaha = false

    var canCheck: Bool { toCall == 0 }
    var potOdds: Double { toCall <= 0 ? 0 : Double(toCall) / Double(pot + toCall) }
    var isLatePosition: Bool { position >= 0.66 }
    var allInTotal: Int { playerBet + stack }
}
