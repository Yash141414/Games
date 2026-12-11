import Foundation
import SwiftUI

/// Owns the session on the main actor. The engine itself runs on a detached
/// task; `EngineBridge` builds immutable snapshots there and hands them over.
@MainActor
final class GameViewModel: ObservableObject {
    @Published var inGame = false
    @Published var settings = GameSettings()
    @Published private(set) var table: TableUI?
    @Published private(set) var prompt: PromptUI?
    @Published private(set) var phase: Phase = .waiting
    @Published private(set) var log: [LogLine] = []
    @Published private(set) var stats: [PlayerStats] = []
    @Published private(set) var handsPlayed = 0
    @Published private(set) var biggestPot = 0
    @Published private(set) var lastHand: HandReview?
    @Published var coachOn = true
    @Published var animationsOn = true

    private var task: Task<Void, Never>?
    private var pendingDecision: CheckedContinuation<Decision, Error>?
    private var pendingContinue: CheckedContinuation<Bool, Error>?
    private(set) var leaving = false

    /// Animation speed multiplier; 0 means animations are off.
    var animScale: Double { animationsOn ? settings.speed.animScale : 0 }

    // MARK: session control

    func start() {
        guard settings.problems.isEmpty else { return }
        cancelSession()
        table = nil
        prompt = nil
        phase = .waiting
        log = []
        stats = []
        handsPlayed = 0
        biggestPot = 0
        lastHand = nil
        coachOn = settings.coach
        animationsOn = settings.animations
        leaving = false
        inGame = true
        let bridge = EngineBridge(vm: self)
        let s = settings
        task = Task.detached(priority: .userInitiated) {
            await bridge.runSession(s)
        }
    }

    /// The human's move.
    func act(_ decision: Decision) {
        guard let cont = pendingDecision else { return }
        pendingDecision = nil
        prompt = nil
        phase = .waiting
        cont.resume(returning: decision)
    }

    func nextHand() { resumeContinue(true) }

    func quit() { resumeContinue(false) }

    private func resumeContinue(_ value: Bool) {
        guard let cont = pendingContinue else { return }
        pendingContinue = nil
        cont.resume(returning: value)
    }

    /// Folds (or checks) the current hand and ends the session after it.
    func leaveTable() {
        leaving = true
        if let p = prompt { act(Decision(action: p.state.toCall == 0 ? .check : .fold)) }
        if case .between = phase { quit() }
    }

    func backToSetup() {
        cancelSession()
        inGame = false
    }

    private func cancelSession() {
        task?.cancel()
        task = nil
        pendingDecision?.resume(throwing: CancellationError())
        pendingDecision = nil
        pendingContinue?.resume(throwing: CancellationError())
        pendingContinue = nil
    }

    // MARK: called by the bridge

    func setTable(_ t: TableUI) { table = t }

    func addLog(_ text: String, _ kind: LogKind) {
        log.append(LogLine(text: text, kind: kind))
        if log.count > 300 { log.removeFirst(log.count - 300) }
    }

    func setPhase(_ p: Phase) { phase = p }

    func setStats(_ s: [PlayerStats], hands: Int, biggest: Int) {
        stats = s
        handsPlayed = hands
        biggestPot = biggest
    }

    func setLastHand(_ r: HandReview) { lastHand = r }

    func clearPrompt() { prompt = nil }

    func presentPrompt(_ p: PromptUI, _ cont: CheckedContinuation<Decision, Error>) {
        pendingDecision = cont
        prompt = p
        phase = .yourTurn
        if leaving { act(Decision(action: p.state.toCall == 0 ? .check : .fold)) }
    }

    func askContinue(final: Bool, lines: [String], youWon: Int, _ cont: CheckedContinuation<Bool, Error>) {
        pendingContinue = cont
        phase = .between(final: final, lines: lines, youWon: youWon)
        if leaving && !final { quit() }
    }
}

/// The engine's listener. Runs on the engine task, never on the main actor.
final class EngineBridge: GameListener {
    private weak var vm: GameViewModel?
    private var acting: String?
    private var lastSummary: [String] = []
    private let sessionStats = SessionStats()
    private var handSeen = 0
    private var boardSeen = 0
    private var dealtSeen = false
    private var speed: BotSpeed = .normal

    init(vm: GameViewModel) { self.vm = vm }

    private func model() throws -> GameViewModel {
        guard let vm else { throw CancellationError() }
        return vm
    }

    private func pause(_ seconds: Double) async throws {
        try Task.checkCancellation()
        if seconds > 0 { try await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000)) }
    }

    private func pacing(_ seconds: Double) async throws -> Double {
        let scale = try await model().animScale
        return scale > 0 ? seconds / scale : 0
    }

    // MARK: session loop

    func runSession(_ s: GameSettings) async {
        speed = s.speed
        var rng = SplitMix64()
        let human = Player(name: s.playerName.trimmingCharacters(in: .whitespaces), chips: s.startingStack, isHuman: true)
        let bots = s.difficulties.enumerated().map { i, d in
            Player(name: botNames[i], chips: s.startingStack, difficulty: d,
                   strategy: makeStrategy(d, rng: SplitMix64(seed: rng.next())))
        }
        let game = PokerGame(players: [human] + bots, variant: s.variant, smallBlind: s.smallBlind,
                             bigBlind: s.bigBlind, listener: self, rng: SplitMix64(seed: rng.next()))
        do {
            try await log("Welcome to \(s.variant.title) (\(s.variant.bettingLabel)). Good luck!", .info)
            while true {
                guard let result = try await game.playHand() else { break }
                var final = false
                if human.chips == 0 {
                    try await log("You are out of chips. Game over!", .bad)
                    final = true
                } else if !game.players.contains(where: { $0 !== human && $0.chips > 0 }) {
                    try await log("You won every chip at the table!", .good)
                    final = true
                } else if s.tournament && game.handNumber % s.blindInterval == 0 {
                    game.setBlinds(small: game.smallBlind * 2, big: game.bigBlind * 2)
                    try await log("Blinds go up to \(game.smallBlind)/\(game.bigBlind)", .info)
                }
                let youWon = result.winnings.filter { $0.key.isHuman }.values.reduce(0, +)
                let lines = lastSummary
                let vm = try model()
                let keepGoing = try await withCheckedThrowingContinuation { (cont: CheckedContinuation<Bool, Error>) in
                    Task { @MainActor in vm.askContinue(final: final, lines: lines, youWon: youWon, cont) }
                }
                if !keepGoing || final { break }
                await vm.setPhase(.waiting)
            }
            let standings = game.players.sorted { $0.chips > $1.chips }
                .map { Standing(name: $0.name, chips: $0.chips, profit: $0.chips - s.startingStack) }
            let hands = game.handNumber
            try await model().setPhase(.gameOver(standings: standings, hands: hands))
        } catch {
            // Cancelled: the player went back to the setup screen
        }
    }

    private func log(_ text: String, _ kind: LogKind) async throws {
        let vm = try model()
        await vm.addLog(text, kind)
    }

    // MARK: snapshots

    private func snapshot(_ game: PokerGame, result: HandResult? = nil) -> TableUI {
        var revealed: [Player: ShowdownEntry] = [:]
        for e in result?.showdown ?? [] { revealed[e.player] = e }
        let seats = game.players.map { p -> SeatUI in
            let inHand = game.handPlayers.contains(p)
            let status: SeatStatus = !inHand ? .out : p.isFolded ? .folded : p.isAllIn ? .allIn : .active
            return SeatUI(
                name: p.name, nickname: p.strategy?.profile.nickname ?? "", chips: p.chips,
                bet: result == nil ? p.currentBet : 0, // at showdown every bet is in the pot
                status: status, isHuman: p.isHuman, cards: inHand ? p.holeCards : [],
                showCards: p.isHuman || revealed[p] != nil, isButton: p === game.buttonPlayer,
                isSB: p === game.sbPlayer, isBB: p === game.bbPlayer,
                handLabel: revealed[p].map { HandEvaluator.shortName($0.score) } ?? "", won: result?.winnings[p] ?? 0
            )
        }
        // Side pots only exist once someone is all-in; before that, uneven bets are just this round's calls
        let anyoneAllIn = game.handPlayers.contains { $0.isAllIn && !$0.isFolded }
        let pots = anyoneAllIn ? game.pot.contestedPots() : []
        let sidePots = pots.count > 1
            ? pots.enumerated().map { i, p in "\(i == 0 ? "Main" : "Side \(i)") \(formatChips(p.amount))" } : []
        var yourHand = ""
        if let human = game.handPlayers.first(where: \.isHuman), !human.holeCards.isEmpty, game.board.count >= 3,
           !human.isFolded {
            yourHand = HandEvaluator.handName(game.evaluate(human))
        }
        return TableUI(
            title: "\(game.variant.title) · \(game.variant.bettingLabel)", handNumber: game.handNumber,
            smallBlind: game.smallBlind, bigBlind: game.bigBlind, street: game.street, board: game.board,
            pot: game.pot.total, sidePots: sidePots, seats: seats, yourHand: yourHand, acting: acting,
            holeCount: game.variant.holeCards, showdown: result != nil, potTotal: result?.potTotal ?? 0
        )
    }

    private func publish(_ game: PokerGame) async throws {
        let vm = try model()
        if game.handNumber != handSeen {
            handSeen = game.handNumber
            boardSeen = 0
            dealtSeen = false
            await vm.addLog("━━ Hand #\(game.handNumber) · blinds \(game.smallBlind)/\(game.bigBlind) ━━", .hand)
        }
        let snap = snapshot(game)
        await vm.setTable(snap)
        if !dealtSeen && game.handPlayers.contains(where: { !$0.holeCards.isEmpty }) {
            dealtSeen = true
            // Let the deal animation finish: one card per player per pass
            try await pause(try await pacing(Double(game.handPlayers.count * game.variant.holeCards) * 0.07 + 0.3))
        }
        if game.board.count > boardSeen {
            boardSeen = game.board.count
            await vm.addLog("— \(game.street.label): \(game.board.map(\.description).joined(separator: " ")) —", .street)
            try await pause(try await pacing(0.65) + speed.delay * 0.8)
        }
    }

    // MARK: GameListener

    func onState(_ game: PokerGame) async throws { try await publish(game) }

    func onAction(_ game: PokerGame, player: Player, text: String) async throws {
        if player.name == acting { acting = nil }
        let kind: LogKind = text.contains("fold") ? .fold
            : ["raise", "bets", "all-in"].contains(where: { text.contains($0) }) ? .raise : .action
        try await log("\(player.name) \(secondPerson(player.name, text))", kind)
        try await publish(game)
        if !player.isHuman && !text.contains("blind") && !text.contains("uncalled") { try await pause(speed.delay) }
    }

    func onBotThinking(_ game: PokerGame, player: Player) async throws {
        acting = player.name
        try await publish(game)
    }

    func humanAction(_ game: PokerGame, player: Player, state: GameState) async throws -> Decision {
        acting = player.name
        try await publish(game)
        let vm = try model()
        var advice: Advice?
        if await vm.coachOn {
            var rng = SplitMix64()
            advice = Coach.advise(state, rng: &rng)
        }
        let prompt = PromptUI(state: state, advice: advice)
        let decision = try await withCheckedThrowingContinuation { (cont: CheckedContinuation<Decision, Error>) in
            Task { @MainActor in vm.presentPrompt(prompt, cont) }
        }
        acting = nil
        return decision
    }

    func onShowdown(_ game: PokerGame, result: HandResult) async throws {
        var lines: [String] = []
        if result.wentToShowdown {
            var byPlayer: [Player: ShowdownEntry] = [:]
            for e in result.showdown { byPlayer[e.player] = e }
            for payout in result.payouts {
                let label = payout.potIndex == 0 ? "main pot" : "side pot \(payout.potIndex)"
                let names = payout.winners.map(\.name).joined(separator: " & ")
                let verb = payout.winners.count > 1 ? "split" : secondPerson(names, "wins")
                let hand = byPlayer[payout.winners[0]]?.description ?? ""
                lines.append("\(names) \(verb) the \(label) (\(formatChips(payout.potAmount))) with \(hand)")
            }
        } else {
            for (p, amount) in result.winnings {
                lines.append("\(p.name) \(secondPerson(p.name, "wins")) \(formatChips(amount)) — everyone else folded")
            }
        }
        lastSummary = lines
        for line in lines { try await log(line, .win) }

        sessionStats.recordHand(result)
        let vm = try model()
        let ranked = sessionStats.ranked()
        let hands = sessionStats.handsPlayed
        let biggest = sessionStats.biggestPot
        var descriptions: [String: String] = [:]
        for e in result.showdown { descriptions[e.player.name] = e.description }
        let review = HandReview(handNumber: result.handNumber, isOmaha: game.variant.isOmaha, board: result.board,
                                players: result.players, holeCards: result.holeCards,
                                winnings: result.winningsByName, descriptions: descriptions, actions: result.actions)
        await vm.setStats(ranked, hands: hands, biggest: biggest)
        await vm.setLastHand(review)
        acting = nil
        await vm.clearPrompt()
        await vm.setTable(snapshot(game, result: result))
        // Time for the reveal flips and the chips sliding to the winners
        let reveals = result.showdown.filter { !$0.player.isHuman }.count
        try await pause(try await pacing(Double(reveals) * 0.12 + 0.9))
    }
}
