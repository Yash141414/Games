import Foundation

enum Variant: String, CaseIterable, Identifiable {
    case holdem, omaha

    var id: String { rawValue }
    var title: String { self == .holdem ? "Texas Hold'em" : "Omaha Hold'em" }
    var bettingLabel: String { self == .holdem ? "No-Limit" : "Pot-Limit" }
    var holeCards: Int { self == .holdem ? 2 : 4 }
    var isOmaha: Bool { self == .omaha }
}

enum Street: Int, CaseIterable {
    case preflop, flop, turn, river

    var label: String {
        switch self {
        case .preflop: return "Pre-Flop"
        case .flop: return "Flop"
        case .turn: return "Turn"
        case .river: return "River"
        }
    }

    var dealCount: Int {
        switch self {
        case .preflop: return 0
        case .flop: return 3
        case .turn, .river: return 1
        }
    }
}

/// One entry in a hand's history. `kind` is post_sb, post_bb, fold, check,
/// call, bet, raise or refund; `amount` is the chips put in (or returned) and
/// `total` the player's bet for the street afterwards.
struct ActionRecord: Hashable {
    let street: Street
    let player: String
    let kind: String
    var amount = 0
    var total = 0
    var allIn = false
}

struct ShowdownEntry {
    let player: Player
    let score: HandScore
    let bestCards: [Card]

    var description: String { HandEvaluator.handName(score) }
}

struct HandResult {
    let handNumber: Int
    let board: [Card]
    let winnings: [Player: Int]
    let showdown: [ShowdownEntry]
    let payouts: [Payout]
    let wentToShowdown: Bool
    let actions: [ActionRecord]
    let holeCards: [String: [Card]] // every dealt hand, folded ones included
    let players: [String] // everyone dealt in, in seat order
    let potTotal: Int // chips paid out, after any uncalled bet was returned

    var winningsByName: [String: Int] {
        Dictionary(uniqueKeysWithValues: winnings.map { ($0.key.name, $0.value) })
    }
}

/// How the engine talks to a screen. Every call can suspend (so the UI can pace
/// the game) and can throw (so leaving the table cancels the hand).
protocol GameListener: AnyObject {
    func onState(_ game: PokerGame) async throws
    func onAction(_ game: PokerGame, player: Player, text: String) async throws
    func onBotThinking(_ game: PokerGame, player: Player) async throws
    func humanAction(_ game: PokerGame, player: Player, state: GameState) async throws -> Decision
    func onShowdown(_ game: PokerGame, result: HandResult) async throws
}

extension GameListener {
    func onState(_ game: PokerGame) async throws {}
    func onAction(_ game: PokerGame, player: Player, text: String) async throws {}
    func onBotThinking(_ game: PokerGame, player: Player) async throws {}
    func humanAction(_ game: PokerGame, player: Player, state: GameState) async throws -> Decision {
        fatalError("This listener cannot take human input")
    }
    func onShowdown(_ game: PokerGame, result: HandResult) async throws {}
}

final class SilentListener: GameListener {}

final class PokerGame {
    let players: [Player]
    let variant: Variant
    private(set) var smallBlind: Int
    private(set) var bigBlind: Int
    private let listener: GameListener
    private var rng: SplitMix64
    private var deck = Deck()
    let pot = PotManager()
    private(set) var board: [Card] = []
    private(set) var handPlayers: [Player] = []
    private(set) var buttonIndex = -1
    private(set) var sbPlayer: Player?
    private(set) var bbPlayer: Player?
    private(set) var street: Street = .preflop
    private(set) var handNumber = 0
    private(set) var currentBet = 0
    private var lastRaiseSize: Int
    private var fullRaiseCount = 0
    private var actedAt: [Player: Int] = [:]
    private(set) var history: [ActionRecord] = []

    init(players: [Player], variant: Variant, smallBlind: Int, bigBlind: Int,
         listener: GameListener = SilentListener(), rng: SplitMix64 = SplitMix64()) {
        precondition(smallBlind > 0 && bigBlind >= smallBlind, "Blinds must be positive and BB >= SB")
        self.players = players
        self.variant = variant
        self.smallBlind = smallBlind
        self.bigBlind = bigBlind
        self.listener = listener
        self.rng = rng
        self.lastRaiseSize = bigBlind
    }

    // MARK: table helpers

    var buttonPlayer: Player? { players.indices.contains(buttonIndex) ? players[buttonIndex] : nil }

    func playersInHand() -> [Player] { handPlayers.filter { !$0.isFolded } }

    private func playersAbleToAct() -> [Player] { handPlayers.filter(\.isActive) }

    private func rotate(from player: Player) -> [Player] {
        let i = handPlayers.firstIndex(of: player)!
        return Array(handPlayers[i...] + handPlayers[..<i])
    }

    private func next(after player: Player) -> Player {
        let order = rotate(from: player)
        return order[1 % order.count]
    }

    /// Players in seat order starting with the first seat left of the button.
    func seatOrderFromButton() -> [Player] { rotate(from: next(after: buttonPlayer!)) }

    func setBlinds(small: Int, big: Int) {
        smallBlind = small
        bigBlind = big
    }

    // MARK: variant rules

    func evaluate(_ player: Player) -> HandScore {
        variant.isOmaha ? HandEvaluator.evaluateOmaha(hole: player.holeCards, board: board)
            : HandEvaluator.evaluate(player.holeCards + board)
    }

    func bestCards(_ player: Player) -> [Card] {
        variant.isOmaha ? HandEvaluator.bestOmahaFive(hole: player.holeCards, board: board)
            : HandEvaluator.bestFive(player.holeCards + board)
    }

    /// Largest legal total bet: the whole stack (No-Limit) or the pot (Pot-Limit).
    func maxRaiseTo(_ player: Player) -> Int {
        let allIn = player.currentBet + player.chips
        guard variant.isOmaha else { return allIn }
        let toCall = max(0, currentBet - player.currentBet)
        return min(currentBet + pot.total + toCall, allIn)
    }

    // MARK: hand flow

    @discardableResult
    func startHand() -> Bool {
        handPlayers = players.filter { $0.chips > 0 }
        guard handPlayers.count >= 2 else { return false }
        players.forEach { $0.resetForHand() }
        handNumber += 1
        deck.reset()
        deck.shuffle(using: &rng)
        board = []
        pot.reset()
        street = .preflop
        history = []
        moveButton()
        return true
    }

    private func moveButton() {
        let n = players.count
        for step in 1...n {
            let idx = ((buttonIndex + step) % n + n) % n
            if players[idx].chips > 0 {
                buttonIndex = idx
                return
            }
        }
    }

    func postBlinds() async throws {
        let button = buttonPlayer!
        let sb: Player, bb: Player
        if handPlayers.count == 2 {
            sb = button // heads-up: the button posts the small blind
            bb = next(after: button)
        } else {
            sb = next(after: button)
            bb = next(after: sb)
        }
        sbPlayer = sb
        bbPlayer = bb
        for (player, blind, kind, label) in [(sb, smallBlind, "post_sb", "small"), (bb, bigBlind, "post_bb", "big")] {
            let paid = putIn(player, blind)
            record(player, kind, paid)
            try await listener.onAction(self, player: player, text: "posts \(label) blind \(player.currentBet)")
        }
        currentBet = bigBlind
        lastRaiseSize = bigBlind
    }

    func dealHoleCards() {
        for p in handPlayers { p.holeCards = deck.deal(variant.holeCards) }
    }

    func dealCommunityCards(_ count: Int) {
        _ = deck.deal(1) // burn card
        board += deck.deal(count)
    }

    private func record(_ player: Player, _ kind: String, _ amount: Int = 0) {
        history.append(ActionRecord(street: street, player: player.name, kind: kind, amount: amount,
                                    total: player.currentBet, allIn: player.isAllIn))
    }

    @discardableResult
    private func putIn(_ player: Player, _ amount: Int) -> Int {
        let paid = player.bet(amount)
        pot.addBet(player, paid)
        return paid
    }

    func buildState(for player: Player) -> GameState {
        let toCall = max(0, currentBet - player.currentBet)
        let inHand = playersInHand()
        let othersCanAct = inHand.contains { $0 !== player && $0.isActive }
        let reopened = (actedAt[player] ?? -1) < fullRaiseCount
        let order = seatOrderFromButton().filter { !$0.isFolded }
        let position = order.count > 1 ? Double(order.firstIndex(of: player) ?? 0) / Double(order.count - 1) : 1
        return GameState(
            holeCards: player.holeCards, board: board, street: street, pot: pot.total,
            toCall: min(toCall, player.chips), currentBet: currentBet, playerBet: player.currentBet,
            stack: player.chips, minRaiseTo: currentBet + max(lastRaiseSize, bigBlind),
            maxRaiseTo: maxRaiseTo(player), canRaise: othersCanAct && reopened && player.chips > toCall,
            bigBlind: bigBlind, numOpponents: inHand.count - 1, position: position, isOmaha: variant.isOmaha
        )
    }

    func bettingRound(_ round: Street) async throws {
        street = round
        if round != .preflop {
            handPlayers.forEach { $0.resetForRound() }
            currentBet = 0
            lastRaiseSize = bigBlind
        }
        fullRaiseCount = 0
        actedAt = [:]

        guard playersInHand().count >= 2 else { return }
        let actors = playersAbleToAct()
        guard !actors.isEmpty else { return }
        if actors.count == 1 && actors[0].currentBet >= currentBet { return } // nobody left to bet against

        let first = round == .preflop ? next(after: bbPlayer!) : next(after: buttonPlayer!)
        let order = rotate(from: first)
        var needsAction = Set(actors)
        var i = 0
        while !needsAction.isEmpty && playersInHand().count > 1 {
            try Task.checkCancellation()
            let player = order[i % order.count]
            i += 1
            guard needsAction.contains(player) else { continue }
            needsAction.remove(player)
            guard player.isActive else { continue }

            try await listener.onState(self)
            let state = buildState(for: player)
            let decision: Decision
            if player.isHuman {
                decision = try await listener.humanAction(self, player: player, state: state)
            } else {
                try await listener.onBotThinking(self, player: player)
                decision = player.makeDecision(state)
            }
            let reopened = try await apply(decision, by: player, state: state)
            actedAt[player] = fullRaiseCount
            if reopened {
                for p in handPlayers where p !== player && p.isActive { needsAction.insert(p) }
            }
        }
    }

    /// Carries out a decision, fixing illegal ones. Returns true when the bet went up.
    private func apply(_ decision: Decision, by player: Player, state: GameState) async throws -> Bool {
        let toCall = currentBet - player.currentBet
        var action = decision.action
        var amount = decision.amount

        if action == .fold {
            player.fold()
            record(player, "fold")
            try await listener.onAction(self, player: player, text: "folds")
            return false
        }
        if action == .allIn {
            let target = min(player.currentBet + player.chips, maxRaiseTo(player))
            if target <= currentBet || !state.canRaise {
                action = .call
            } else {
                action = .raise
                amount = target
            }
        }
        if action == .raise && (!state.canRaise || amount <= currentBet) { action = .call }

        if action == .check || action == .call {
            if toCall <= 0 {
                record(player, "check")
                try await listener.onAction(self, player: player, text: "checks")
                return false
            }
            let paid = putIn(player, toCall)
            record(player, "call", paid)
            try await listener.onAction(self, player: player, text: "calls \(paid)" + (player.isAllIn ? " and is all-in" : ""))
            return false
        }

        // Raise (or opening bet) to a total of `amount`
        let allInTotal = player.currentBet + player.chips
        let target = min(max(amount, state.minRaiseTo), maxRaiseTo(player), allInTotal)
        if target <= currentBet { return try await apply(Decision(action: .call), by: player, state: state) }
        let increase = target - currentBet
        let wasOpen = currentBet == 0
        let paid = putIn(player, target - player.currentBet)
        record(player, wasOpen ? "bet" : "raise", paid)
        if increase >= lastRaiseSize {
            lastRaiseSize = increase
            fullRaiseCount += 1
        }
        currentBet = target
        let verb = wasOpen ? "bets" : "raises to"
        try await listener.onAction(self, player: player, text: "\(verb) \(target)" + (player.isAllIn ? " (all-in)" : ""))
        return true
    }

    private func refundUncalled() async throws {
        guard let refund = pot.returnUncalled() else { return }
        refund.player.chips += refund.amount
        refund.player.currentBet -= min(refund.amount, refund.player.currentBet)
        record(refund.player, "refund", refund.amount)
        try await listener.onAction(self, player: refund.player, text: "gets \(refund.amount) uncalled back")
    }

    func showdown() async throws -> HandResult {
        try await refundUncalled()
        let potTotal = pot.total
        let actions = history
        let names = handPlayers.map(\.name)
        var holeCards: [String: [Card]] = [:]
        for p in handPlayers { holeCards[p.name] = p.holeCards }
        let contenders = playersInHand()

        let result: HandResult
        if contenders.count == 1 {
            let winner = contenders[0]
            result = HandResult(handNumber: handNumber, board: board, winnings: [winner: pot.awardAll(to: winner)],
                                showdown: [], payouts: [], wentToShowdown: false, actions: actions,
                                holeCards: holeCards, players: names, potTotal: potTotal)
        } else {
            let seatOrder = seatOrderFromButton()
            let entries = seatOrder.filter { contenders.contains($0) }
                .map { ShowdownEntry(player: $0, score: evaluate($0), bestCards: bestCards($0)) }
            var scores: [Player: HandScore] = [:]
            for e in entries { scores[e.player] = e.score }
            let payouts = pot.distribute(scores: scores, seatOrder: seatOrder)
            var winnings: [Player: Int] = [:]
            for payout in payouts {
                for (p, won) in payout.amounts { winnings[p, default: 0] += won }
            }
            result = HandResult(handNumber: handNumber, board: board, winnings: winnings, showdown: entries,
                                payouts: payouts, wentToShowdown: true, actions: actions, holeCards: holeCards,
                                players: names, potTotal: potTotal)
        }
        try await listener.onShowdown(self, result: result)
        return result
    }

    func cleanup() {
        players.forEach { $0.currentBet = 0 }
        currentBet = 0
    }

    /// Plays one full hand. Returns nil when fewer than two players have chips.
    func playHand() async throws -> HandResult? {
        guard startHand() else { return nil }
        try await postBlinds()
        dealHoleCards()
        for s in Street.allCases {
            if s != .preflop {
                if playersInHand().count < 2 { break }
                handPlayers.forEach { $0.resetForRound() } // bets are gathered before the deal
                street = s
                dealCommunityCards(s.dealCount)
                try await listener.onState(self)
            }
            try await bettingRound(s)
        }
        let result = try await showdown()
        cleanup()
        return result
    }
}
