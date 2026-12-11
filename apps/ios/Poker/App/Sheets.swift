import SwiftUI

private struct SheetTitle: View {
    let title: String
    var subtitle = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.system(size: 20, weight: .bold)).foregroundStyle(Palette.gold)
            if !subtitle.isEmpty { Text(subtitle).font(.system(size: 12)).foregroundStyle(Palette.muted) }
        }
        .padding(.bottom, 8)
    }
}

struct LogSheet: View {
    let lines: [LogLine]

    var body: some View {
        VStack(alignment: .leading) {
            SheetTitle(title: "Hand history")
            ScrollViewReader { reader in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 4) {
                        ForEach(lines) { line in
                            Text(line.text)
                                .font(.system(size: 13, weight: line.kind == .hand || line.kind == .win ? .bold : .regular))
                                .foregroundStyle(logColor(line.kind))
                                .id(line.id)
                        }
                    }
                }
                .onAppear { if let last = lines.last { reader.scrollTo(last.id, anchor: .bottom) } }
            }
        }
        .padding(16)
    }
}

struct StatsSheet: View {
    let stats: [PlayerStats]
    let handsPlayed: Int
    let biggestPot: Int
    let humanName: String

    private let columns: [(String, CGFloat)] = [("Player", 76), ("Style", 118), ("Hands", 50), ("Won", 44), ("Win %", 52),
                                                ("VPIP", 48), ("PFR", 46), ("AF", 40), ("Showdowns", 78),
                                                ("Biggest", 64), ("Net", 64)]

    var body: some View {
        VStack(alignment: .leading) {
            SheetTitle(title: "Session stats", subtitle: "\(handsPlayed) hands played  ·  biggest pot \(formatChips(biggestPot))")
            if stats.isEmpty {
                Text("Stats appear after the first hand.").foregroundStyle(Palette.muted)
            } else {
                ScrollView(.horizontal) {
                    VStack(alignment: .leading, spacing: 0) {
                        row(columns.map { $0.0 }, color: Palette.muted, bold: true)
                        Divider().background(Palette.panelLight)
                        ForEach(stats) { st in
                            let af = st.aggression.isInfinite ? "∞" : String(format: "%.1f", st.aggression)
                            row([st.name, st.style, "\(st.hands)", "\(st.handsWon)", "\(Int(st.winRate))%",
                                 "\(Int(st.vpip))%", "\(Int(st.pfr))%", af, "\(st.showdownsWon)/\(st.showdowns)",
                                 formatChips(st.biggestPot), signedChips(st.net)],
                                color: st.net > 0 ? Palette.green : st.net < 0 ? Color(hex: 0xFF8A8A) : Palette.text,
                                bold: st.name == humanName)
                        }
                    }
                }
            }
            Text("VPIP = how often a player puts chips in before the flop by choice. PFR = how often they raise before the flop. AF (aggression) = bets and raises per call; above 1.5 is aggressive. Showdowns = won / reached.")
                .font(.system(size: 11)).foregroundStyle(Palette.muted).padding(.top, 10)
            Spacer()
        }
        .padding(16)
    }

    private func row(_ cells: [String], color: Color, bold: Bool) -> some View {
        HStack(spacing: 0) {
            ForEach(Array(cells.enumerated()), id: \.offset) { i, cell in
                Text(cell)
                    .font(.system(size: 12, weight: bold ? .bold : .regular))
                    .foregroundStyle(color)
                    .lineLimit(1)
                    .frame(width: columns[i].1, alignment: i <= 1 ? .leading : .trailing)
                    .padding(.horizontal, 3)
            }
        }
        .padding(.vertical, 5)
    }
}

struct ReviewSheet: View {
    let review: HandReview?
    let humanName: String

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                if let review {
                    SheetTitle(title: "Hand #\(review.handNumber) review")
                    playersPanel(review)
                    timeline(review)
                } else {
                    SheetTitle(title: "Hand review")
                    Text("Finish a hand first — then you can review it here.").foregroundStyle(Palette.muted)
                }
            }
            .padding(16)
        }
    }

    private func playersPanel(_ review: HandReview) -> some View {
        let foldedOn = Dictionary(review.actions.filter { $0.kind == "fold" }.map { ($0.player, $0.street) },
                                  uniquingKeysWith: { first, _ in first })
        return VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 4) {
                Text("Board").font(.system(size: 14, weight: .bold)).foregroundStyle(Color(hex: 0xD7F0DF))
                    .frame(width: 64, alignment: .leading)
                ForEach(0..<5, id: \.self) { i in
                    if i < review.board.count { CardFaceView(card: review.board[i], width: 34) } else { EmptySlotView(width: 34) }
                }
            }
            ForEach(review.players, id: \.self) { name in
                Divider().background(Palette.feltLine).padding(.vertical, 8)
                playerRow(name, review: review, foldedOn: foldedOn)
            }
        }
        .padding(12)
        .background(Palette.felt, in: RoundedRectangle(cornerRadius: 12))
    }

    private func playerRow(_ name: String, review: HandReview, foldedOn: [String: Street]) -> some View {
        let hole = review.holeCards[name] ?? []
        let mine = review.actions.filter { $0.player == name }
        let won = review.winnings[name] ?? 0
        let putIn = mine.filter { $0.kind != "refund" }.reduce(0) { $0 + $1.amount }
        let returned = mine.filter { $0.kind == "refund" }.reduce(0) { $0 + $1.amount }
        let net = won - (putIn - returned)
        let outcome: String
        let outcomeColor: Color
        var would = ""
        if won > 0 {
            outcome = "won \(formatChips(won))" + (review.descriptions[name].map { " with \($0)" } ?? "")
            outcomeColor = Palette.gold
        } else if let street = foldedOn[name] {
            outcome = "folded \(streetPhrase(street))"
            outcomeColor = Color(hex: 0xCFD8D3)
            if review.board.count >= 3 && !hole.isEmpty {
                let score = review.isOmaha ? HandEvaluator.evaluateOmaha(hole: hole, board: review.board)
                    : HandEvaluator.evaluate(hole + review.board)
                would = HandEvaluator.handName(score)
            }
        } else {
            outcome = "lost with \(review.descriptions[name] ?? "—")"
            outcomeColor = Color(hex: 0xFFB4B4)
        }
        return HStack(spacing: 8) {
            Text(name).font(.system(size: 14, weight: .bold))
                .foregroundStyle(won > 0 ? Palette.gold : name == humanName ? Palette.green : .white)
                .lineLimit(1).frame(width: 64, alignment: .leading)
            HStack(spacing: -8) {
                ForEach(Array(hole.enumerated()), id: \.offset) { _, card in
                    CardFaceView(card: card, width: hole.count > 2 ? 26 : 32)
                }
            }
            .frame(width: 96, alignment: .leading)
            VStack(alignment: .leading, spacing: 2) {
                Text(outcome).font(.system(size: 12, weight: .bold)).foregroundStyle(outcomeColor)
                HStack(spacing: 8) {
                    Text("net \(signedChips(net))").font(.system(size: 11))
                        .foregroundStyle(net > 0 ? Palette.green : net < 0 ? Color(hex: 0xFF8A8A) : Color(hex: 0xCFD8D3))
                    if !would.isEmpty {
                        Text("would have had \(would)").font(.system(size: 11)).italic()
                            .foregroundStyle(Color(hex: 0xA7C4B1))
                    }
                }
            }
        }
    }

    private func timeline(_ review: HandReview) -> some View {
        let boardAt: [Street: Int] = [.preflop: 0, .flop: 3, .turn: 4, .river: 5]
        let groups = Street.allCases.compactMap { street -> StreetGroup? in
            let actions = review.actions.filter { $0.street == street }
            return actions.isEmpty ? nil : StreetGroup(street: street, actions: actions)
        }
        return VStack(alignment: .leading, spacing: 2) {
            ForEach(groups) { group in
                Text("\(group.street.label.uppercased())  \(review.board.prefix(boardAt[group.street] ?? 0).map { $0.description }.joined(separator: " "))")
                    .font(.system(size: 13, weight: .bold)).foregroundStyle(Palette.lilac).padding(.top, 6)
                ForEach(Array(group.actions.enumerated()), id: \.offset) { _, a in
                    let color: Color = a.kind == "fold" ? Palette.muted : ["bet", "raise"].contains(a.kind) ? Palette.gold : Palette.text
                    (Text(a.player).foregroundColor(a.player == humanName ? Palette.green : color)
                        + Text(" \(describeRecord(a))").foregroundColor(color))
                        .font(.system(size: 13))
                        .padding(.leading, 12)
                }
            }
        }
    }

    private func streetPhrase(_ street: Street) -> String {
        switch street {
        case .preflop: return "before the flop"
        case .flop: return "on the flop"
        case .turn: return "on the turn"
        case .river: return "on the river"
        }
    }
}

private struct StreetGroup: Identifiable {
    let street: Street
    let actions: [ActionRecord]
    var id: Int { street.rawValue }
}

struct GameOverSheet: View {
    let standings: [Standing]
    let hands: Int
    let onStats: () -> Void
    let onPlayAgain: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            SheetTitle(title: "Final standings", subtitle: "\(hands) hands played")
            ForEach(standings) { s in
                HStack {
                    Text(s.name).foregroundStyle(Palette.text)
                    Spacer()
                    Text(formatChips(s.chips)).foregroundStyle(Palette.text).frame(width: 80, alignment: .trailing)
                    Text(signedChips(s.profit))
                        .foregroundStyle(s.profit > 0 ? Palette.green : s.profit < 0 ? Palette.red : Palette.text)
                        .frame(width: 80, alignment: .trailing)
                }
                .font(.system(size: 15))
            }
            HStack(spacing: 8) {
                ActionButton(label: "Session stats", color: Palette.blue, action: onStats)
                ActionButton(label: "Play again", color: Palette.green, action: onPlayAgain)
            }
            .padding(.top, 12)
            Spacer()
        }
        .padding(20)
    }
}
