// swift-tools-version: 5.9
// Builds the poker engine (Poker/Engine) on its own so its tests run with `swift test`
// on a Mac, without the iOS app or a simulator.
import PackageDescription

let package = Package(
    name: "PokerEngine",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [.library(name: "PokerEngine", targets: ["PokerEngine"])],
    targets: [
        .target(name: "PokerEngine", path: "Poker/Engine"),
        .testTarget(name: "PokerEngineTests", dependencies: ["PokerEngine"], path: "Tests/PokerEngineTests"),
    ]
)
