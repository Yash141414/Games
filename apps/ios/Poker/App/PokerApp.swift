import SwiftUI

@main
struct PokerApp: App {
    @StateObject private var vm = GameViewModel()

    var body: some Scene {
        WindowGroup {
            RootView(vm: vm)
                .preferredColorScheme(.dark)
        }
    }
}

struct RootView: View {
    @ObservedObject var vm: GameViewModel

    var body: some View {
        ZStack {
            Palette.bg.ignoresSafeArea()
            if vm.inGame { TableScreen(vm: vm) } else { SetupView(vm: vm) }
        }
    }
}

private enum Sheet: String, Identifiable {
    case log, stats, review
    var id: String { rawValue }
}

struct TableScreen: View {
    @ObservedObject var vm: GameViewModel
    @State private var sheet: Sheet?
    @State private var confirmLeave = false

    private var humanName: String { vm.settings.playerName.trimmingCharacters(in: .whitespaces) }

    private var gameOver: (standings: [Standing], hands: Int)? {
        if case let .gameOver(standings, hands) = vm.phase { return (standings, hands) }
        return nil
    }

    var body: some View {
        VStack(spacing: 0) {
            topBar
            TableView(table: vm.table, animScale: vm.animScale)
            BottomPanel(vm: vm, onReview: { sheet = .review }, onLeave: { confirmLeave = true })
        }
        .sheet(item: $sheet) { which in
            Group {
                switch which {
                case .log: LogSheet(lines: vm.log)
                case .stats: StatsSheet(stats: vm.stats, handsPlayed: vm.handsPlayed, biggestPot: vm.biggestPot,
                                        humanName: humanName)
                case .review: ReviewSheet(review: vm.lastHand, humanName: humanName)
                }
            }
            .presentationDetents([.medium, .large])
            .presentationBackground(Palette.panel)
        }
        .sheet(isPresented: Binding(get: { gameOver != nil && sheet == nil }, set: { _ in })) {
            if let over = gameOver {
                GameOverSheet(standings: over.standings, hands: over.hands,
                              onStats: { sheet = .stats },
                              onPlayAgain: { vm.backToSetup() })
                    .presentationDetents([.medium])
                    .presentationBackground(Palette.panel)
                    .interactiveDismissDisabled()
            }
        }
        .alert("Leave table?", isPresented: $confirmLeave) {
            Button("Leave", role: .destructive) { vm.leaveTable() }
            Button("Stay", role: .cancel) {}
        } message: {
            Text("Your current hand will be folded and the session will end.")
        }
    }

    private var topBar: some View {
        HStack(spacing: 4) {
            VStack(alignment: .leading, spacing: 1) {
                Text(vm.table?.title ?? "\(vm.settings.variant.title) · \(vm.settings.variant.bettingLabel)")
                    .font(.system(size: 15, weight: .bold)).foregroundStyle(Palette.gold).lineLimit(1)
                if let t = vm.table {
                    Text("Hand #\(t.handNumber)  ·  Blinds \(formatChips(t.smallBlind))/\(formatChips(t.bigBlind))")
                        .font(.system(size: 11)).foregroundStyle(Palette.muted)
                }
            }
            Spacer()
            SmallButton(label: "Log", color: Palette.panelLight) { sheet = .log }
            SmallButton(label: "Stats", color: Palette.panelLight) { sheet = .stats }
            SmallButton(label: "Review", color: Palette.panelLight) { sheet = .review }
            Menu {
                Toggle("Coach", isOn: $vm.coachOn)
                Toggle("Animations", isOn: $vm.animationsOn)
                Button("Leave table", role: .destructive) { confirmLeave = true }
            } label: {
                Image(systemName: "ellipsis.circle").font(.system(size: 20)).foregroundStyle(Palette.text)
                    .padding(.leading, 4)
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
    }
}
