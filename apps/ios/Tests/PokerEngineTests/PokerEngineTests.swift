import XCTest
@testable import PokerEngine

final class HandEvalTests: XCTestCase {
    private func score(_ text: String) -> HandScore { HandEvaluator.evaluate5(cards(text)) }

    func testCategories() {
        let expected: [(String, HandCategory)] = [
            ("As Ks Qs Js Ts", .royalFlush), ("9h 8h 7h 6h 5h", .straightFlush), ("7c 7d 7h 7s 2c", .fourOfAKind),
            ("Kc Kd Kh 9s 9c", .fullHouse), ("Ad 9d 7d 4d 2d", .flush), ("Tc 9d 8h 7s 6c", .straight),
            ("Qc Qd Qh 7s 2c", .threeOfAKind), ("Jc Jd 4h 4s Ac", .twoPair), ("8c 8d Ah Ks 2c", .onePair),
            ("Ac Jd 8h 5s 3c", .highCard),
        ]
        for (hand, category) in expected { XCTAssertEqual(score(hand).category, category, hand) }
        let ordered = expected.reversed().map { score($0.0) }
        XCTAssertEqual(ordered, ordered.sorted())
    }

    func testWheelAndTieBreakers() {
        XCTAssertEqual(score("Ac 2d 3h 4s 5c"), HandScore(category: .straight, tiebreak: [5]))
        XCTAssertEqual(score("Ah 2h 3h 4h 5h"), HandScore(category: .straightFlush, tiebreak: [5]))
        XCTAssertEqual(score("Qc Kd Ah 2s 3c").category, .highCard)
        XCTAssertGreaterThan(score("8c 8d Ah Ks 3c"), score("8h 8s Ad Kc 2c"))
        XCTAssertGreaterThan(score("Qc Qd 2h 2s 3c"), score("Jc Jd Th Ts Ac"))
        XCTAssertGreaterThan(score("3c 3d 3h 2s 2c"), score("2h 2d 2s Ac Ad"))
        XCTAssertEqual(score("Ac Kd Qh Js 9c"), score("Ad Kh Qs Jc 9d"))
        XCTAssertEqual(HandEvaluator.handName(score("9c 9d 6h 6s Ac")), "Two Pair, Nines and Sixes, Ace kicker")
        XCTAssertEqual(HandEvaluator.handName(score("9c 9d Kh 6s 2c")), "Pair of Nines, King kicker")
        XCTAssertEqual(HandEvaluator.shortName(score("9c 9d 6h 6s Ac")), "Two Pair")
    }

    func testBestOfSeven() {
        XCTAssertEqual(HandEvaluator.evaluate(cards("2h 5h 9h Th 3c 4d Kh")),
                       HandScore(category: .flush, tiebreak: [13, 10, 9, 5, 2]))
        XCTAssertEqual(HandEvaluator.evaluate(cards("9c 9d 9h 4s 4c 4d Ah")),
                       HandScore(category: .fullHouse, tiebreak: [9, 4]))
        XCTAssertEqual(HandEvaluator.evaluate(cards("Kc Kd 7h 7s 3c 3d 2h")),
                       HandScore(category: .twoPair, tiebreak: [13, 7, 3]))
        XCTAssertEqual(HandEvaluator.evaluate(cards("5c 5d 5h 5s Ac 2d 3h")),
                       HandScore(category: .fourOfAKind, tiebreak: [5, 14]))
    }

    func testFastEvaluatorMatchesBruteForce() {
        var rng = SplitMix64(seed: 1)
        var deck = Deck()
        for _ in 0..<300 {
            deck.reset()
            deck.shuffle(using: &rng)
            let seven = deck.deal(7)
            let brute = combinations(seven, 5).map { HandEvaluator.evaluate5($0) }.max()!
            XCTAssertEqual(HandEvaluator.evaluate(seven), brute)
        }
    }

    func testOmahaUsesExactlyTwoHoleCards() {
        let hole = cards("Ah Kc Qd 2s"), board = cards("3h 7h 9h Jh 5c")
        XCTAssertEqual(HandEvaluator.evaluate(hole + board).category, .flush)
        XCTAssertNotEqual(HandEvaluator.evaluateOmaha(hole: hole, board: board).category, .flush)
        XCTAssertEqual(HandEvaluator.evaluateOmaha(hole: cards("As Ad Kc Kh"), board: cards("5c 6d 7h 8s 9c")),
                       HandScore(category: .onePair, tiebreak: [14, 9, 8, 7]))
        XCTAssertEqual(HandEvaluator.evaluateOmaha(hole: cards("2c 3d 4h 5s"), board: cards("Ks Kd Kh 9s 9c")),
                       HandScore(category: .threeOfAKind, tiebreak: [13, 5, 4]))
    }
}

final class PotTests: XCTestCase {
    private func putIn(_ pot: PotManager, _ p: Player, _ amount: Int) { pot.addBet(p, p.bet(amount)) }
    private func s(_ v: Int) -> HandScore { HandScore(category: .highCard, tiebreak: [v]) }

    func testSidePots() {
        let a = Player(name: "A", chips: 30), b = Player(name: "B", chips: 80)
        let c = Player(name: "C", chips: 150), d = Player(name: "D", chips: 300)
        let pot = PotManager()
        putIn(pot, a, 30); putIn(pot, b, 80); putIn(pot, c, 150); putIn(pot, d, 150)
        XCTAssertEqual(pot.calculateSidePots().map(\.amount), [120, 150, 140])
    }

    func testShortStackWinsMainOnlyAndOddChip() {
        let a = Player(name: "A", chips: 50), b = Player(name: "B", chips: 200), c = Player(name: "C", chips: 200)
        let pot = PotManager()
        putIn(pot, a, 50); putIn(pot, b, 200); putIn(pot, c, 200)
        _ = pot.distribute(scores: [a: s(10), b: s(5), c: s(1)], seatOrder: [a, b, c])
        XCTAssertEqual([a.chips, b.chips, c.chips], [150, 300, 0])

        let x = Player(name: "X", chips: 100), y = Player(name: "Y", chips: 100), z = Player(name: "Z", chips: 100)
        let pot2 = PotManager()
        putIn(pot2, x, 33); putIn(pot2, y, 33); putIn(pot2, z, 35)
        z.fold()
        _ = pot2.distribute(scores: [x: s(5), y: s(5)], seatOrder: [y, x, z])
        XCTAssertEqual(y.chips, 67 + 51)
        XCTAssertEqual(x.chips, 67 + 50)
    }

    func testContestedPotsLeaveOutTheUncalledBet() {
        // A shoves 1,045 into B's 990: the extra 55 is refunded, so there is no side pot to show
        let a = Player(name: "A", chips: 1045), b = Player(name: "B", chips: 990), c = Player(name: "C", chips: 1000)
        let pot = PotManager()
        putIn(pot, c, 10); c.fold()
        putIn(pot, a, 1045); putIn(pot, b, 990)
        XCTAssertEqual(pot.calculateSidePots().map(\.amount), [1990, 55])
        XCTAssertEqual(pot.contestedPots().map(\.amount), [1990])

        // A real side pot stays, minus only the uncalled part
        let x = Player(name: "X", chips: 50), y = Player(name: "Y", chips: 200), z = Player(name: "Z", chips: 300)
        let pot2 = PotManager()
        putIn(pot2, x, 50); putIn(pot2, y, 200); putIn(pot2, z, 300)
        XCTAssertEqual(pot2.contestedPots().map(\.amount), [150, 300])
    }

    func testReturnUncalled() {
        let a = Player(name: "A", chips: 100), b = Player(name: "B", chips: 30)
        let pot = PotManager()
        putIn(pot, a, 100); putIn(pot, b, 30)
        let refund = pot.returnUncalled()
        XCTAssertTrue(refund?.player === a)
        XCTAssertEqual(refund?.amount, 70)
        XCTAssertEqual(pot.total, 60)
    }
}

/// A "human" that follows a fixed script, and records what it was told.
private final class ScriptedListener: GameListener {
    var scripts: [String: [Decision]]
    var log: [String] = []
    var states: [(String, GameState)] = []

    init(_ scripts: [String: [Decision]]) { self.scripts = scripts }

    func onAction(_ game: PokerGame, player: Player, text: String) async throws { log.append("\(player.name) \(text)") }

    func humanAction(_ game: PokerGame, player: Player, state: GameState) async throws -> Decision {
        states.append((player.name, state))
        guard var script = scripts[player.name], !script.isEmpty else { return Decision(action: .check) }
        let next = script.removeFirst()
        scripts[player.name] = script
        return next
    }
}

final class GameFlowTests: XCTestCase {
    private func human(_ name: String, _ chips: Int) -> Player { Player(name: name, chips: chips, isHuman: true) }

    func testChipsAreConservedAndStatsAddUp() async throws {
        for variant in Variant.allCases {
            var rng = SplitMix64(seed: 42)
            let stacks = [500, 300, 1000, 150, 800]
            let players = stacks.enumerated().map { i, chips -> Player in
                let d = Difficulty.allCases[i % 3]
                var fast = d.profile
                fast.simulationsHoldem = 25
                fast.simulationsOmaha = 8
                return Player(name: "Bot\(i)", chips: chips, difficulty: d,
                              strategy: makeStrategy(d, rng: SplitMix64(seed: rng.next()), profile: fast))
            }
            let game = PokerGame(players: players, variant: variant, smallBlind: 5, bigBlind: 10,
                                 rng: SplitMix64(seed: rng.next()))
            let stats = SessionStats()
            var hands = 0
            while hands < 40, let result = try await game.playHand() {
                stats.recordHand(result)
                hands += 1
                XCTAssertEqual(players.map(\.chips).reduce(0, +), stacks.reduce(0, +))
            }
            XCTAssertGreaterThan(hands, 0)
            XCTAssertEqual(stats.ranked().map(\.net).reduce(0, +), 0)
            for (i, p) in players.enumerated() { XCTAssertEqual(stats.get(p.name).net, p.chips - stacks[i]) }
        }
    }

    func testHeadsUpButtonPostsSmallBlindAndActsFirst() async throws {
        let a = human("A", 100), b = human("B", 100)
        let listener = ScriptedListener(["A": [Decision(action: .fold)]])
        let game = PokerGame(players: [a, b], variant: .holdem, smallBlind: 1, bigBlind: 2, listener: listener,
                             rng: SplitMix64(seed: 1))
        let result = try await game.playHand()
        XCTAssertEqual(listener.log[0], "A posts small blind 1")
        XCTAssertEqual(listener.log[2], "A folds")
        XCTAssertEqual(result?.winningsByName, ["B": 2]) // B's unmatched chip is refunded first
        XCTAssertEqual([a.chips, b.chips], [99, 101])
    }

    func testShortAllInDoesNotReopenRaising() async throws {
        let listener = ScriptedListener([
            "C": [Decision(action: .call), Decision(action: .call)], // button, acts first
            "A": [Decision(action: .raise, amount: 100), Decision(action: .call)], // small blind
            "B": [Decision(action: .allIn)], // big blind: +30 is not a full raise
        ])
        let game = PokerGame(players: [human("C", 1000), human("A", 1000), human("B", 130)], variant: .holdem,
                             smallBlind: 5, bigBlind: 10, listener: listener, rng: SplitMix64(seed: 3))
        game.startHand()
        try await game.postBlinds()
        game.dealHoleCards()
        try await game.bettingRound(.preflop)
        XCTAssertEqual(game.currentBet, 130)
        XCTAssertTrue(listener.states.last { $0.0 == "C" }!.1.canRaise)
        XCTAssertFalse(listener.states.last { $0.0 == "A" }!.1.canRaise)
    }

    func testPotLimitMaximum() async throws {
        let a = Player(name: "A", chips: 1000), b = Player(name: "B", chips: 1000), c = Player(name: "C", chips: 1000)
        let game = PokerGame(players: [a, b, c], variant: .omaha, smallBlind: 5, bigBlind: 10, rng: SplitMix64(seed: 0))
        game.startHand()
        try await game.postBlinds()
        XCTAssertEqual(game.maxRaiseTo(a), 35) // pot 15, call 10 makes 25, raise 25 more
    }

    func testCoachAdvice() {
        var rng = SplitMix64(seed: 1)
        let aces = GameState(holeCards: cards("As Ah"), board: [], street: .preflop, pot: 15, toCall: 5, currentBet: 10,
                             playerBet: 5, stack: 995, minRaiseTo: 20, maxRaiseTo: 1000, canRaise: true, bigBlind: 10,
                             numOpponents: 1, position: 1)
        let good = Coach.advise(aces, rng: &rng)
        XCTAssertGreaterThan(good.equity, 0.75)
        XCTAssertTrue(good.startingHand.contains("premium"))

        var river = aces
        river.holeCards = cards("4c 3d")
        river.board = cards("Ah Kd 7s 2c 9h")
        river.street = .river
        river.pot = 100
        river.currentBet = 300
        river.playerBet = 0
        river.toCall = 300
        river.minRaiseTo = 600
        river.stack = 1000
        river.position = 0
        let bad = Coach.advise(river, rng: &rng)
        XCTAssertLessThan(bad.equity, bad.needed)
        XCTAssertTrue(bad.verdict.contains("Folding"))
    }
}
