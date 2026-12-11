import SwiftUI

// MARK: - Geometry

/// Distance from a box's centre to its edge in direction (ux, uy).
private func edge(_ ux: CGFloat, _ uy: CGFloat, _ halfW: CGFloat, _ halfH: CGFloat) -> CGFloat {
    let ax = abs(ux), ay = abs(uy)
    return min(ax > 1e-4 ? halfW / ax : .greatestFiniteMagnitude, ay > 1e-4 ? halfH / ay : .greatestFiniteMagnitude)
}

private func lerp(_ a: CGPoint, _ b: CGPoint, _ t: CGFloat) -> CGPoint {
    CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)
}

struct SeatGeom {
    let center: CGPoint
    let cards: [CGPoint]
    let cardWidth: CGFloat
    let bet: CGPoint
    let dealer: CGPoint
}

/// Where everything sits on a portrait table area.
struct TableGeometry {
    let size: CGSize
    let n: Int
    let holeCount: Int
    let plateW: CGFloat = 86
    let plateH: CGFloat = 50
    let cx: CGFloat, cy: CGFloat
    let feltRx: CGFloat, feltRy: CGFloat
    let boardCw: CGFloat, boardCh: CGFloat, boardGap: CGFloat, boardTotal: CGFloat, boardY: CGFloat
    let boardRect: CGRect
    let pot: CGPoint, potChip: CGPoint, deck: CGPoint
    let stageY: CGFloat
    let deckW: CGFloat = 26

    init(size: CGSize, n: Int, holeCount: Int) {
        self.size = size
        self.n = max(1, n)
        self.holeCount = holeCount
        cx = size.width / 2
        cy = size.height * 0.47
        feltRx = size.width * 0.44
        feltRy = size.height * 0.43
        // The board must fit between the side seats
        boardCw = min((size.width - 2 * (86 + 12)) / 5.4, 58, size.width * 0.15)
        boardCh = boardCw * 1.4
        boardGap = boardCw * 0.1
        boardTotal = 5 * boardCw + 4 * boardGap
        boardY = cy - boardCh * 0.15
        boardRect = CGRect(x: cx - boardTotal / 2, y: boardY - boardCh / 2, width: boardTotal, height: boardCh)
        pot = CGPoint(x: cx, y: boardRect.maxY + 17)
        potChip = CGPoint(x: cx - 44, y: boardRect.maxY + 17)
        stageY = boardRect.minY - 13
        deck = CGPoint(x: boardRect.minX + 13, y: boardRect.minY - 32)
    }

    func slot(_ i: Int) -> CGPoint {
        CGPoint(x: cx - boardTotal / 2 + boardCw / 2 + CGFloat(i) * (boardCw + boardGap), y: boardY)
    }

    func seat(_ i: Int, human: Bool) -> SeatGeom {
        let angle = Double.pi / 2 + Double(i) * 2 * Double.pi / Double(n)
        let rxS = size.width / 2 - plateW / 2 - 4
        let ryS = min(cy, size.height - cy) - plateH / 2 - 4
        let sx = cx + rxS * CGFloat(cos(angle))
        let sy = cy + ryS * CGFloat(sin(angle))
        let dist = max(1, hypot(cx - sx, cy - sy))
        let ux = (cx - sx) / dist, uy = (cy - sy) / dist
        let plateReach = edge(ux, uy, plateW / 2, plateH / 2)
        // On the plate's outer bottom corner, so a neighbour's button can't sit on the human's cards
        let dealerSide: CGFloat = sx < cx - 1 ? -1 : 1
        let dealer = CGPoint(x: sx + dealerSide * (plateW / 2 - 4), y: sy + plateH / 2 - 4)

        if human {
            let cw = min(56, size.width * 0.14)
            let ch = cw * 1.4
            let step = cw * (holeCount > 2 ? 0.62 : 1.06)
            let span = step * CGFloat(holeCount - 1)
            let cardsY = sy - plateH / 2 - ch / 2 - 4
            return SeatGeom(center: CGPoint(x: sx, y: sy),
                            cards: (0..<holeCount).map { CGPoint(x: sx - span / 2 + CGFloat($0) * step, y: cardsY) },
                            cardWidth: cw, bet: CGPoint(x: sx, y: cardsY - ch / 2 - 14), dealer: dealer)
        }
        // Bots: a small fan of cards tucked against the plate's table side
        let cw: CGFloat = 22
        let ch = cw * 1.4
        let step = cw * (holeCount > 2 ? 0.48 : 0.72)
        let span = step * CGFloat(holeCount - 1)
        let below = sy < cy // seats in the top half keep their cards under the plate
        let cardsY = below ? sy + plateH / 2 + ch / 2 + 2 : sy - plateH / 2 - ch / 2 - 2
        var bet = CGPoint(x: sx + ux * (plateReach + 16), y: cardsY + (below ? ch / 2 + 14 : -ch / 2 - 14))
        let guardRect = boardRect.insetBy(dx: -10, dy: -10)
        if guardRect.contains(bet) {
            bet.y = sy < boardRect.midY ? guardRect.minY - 4 : guardRect.maxY + 18
        }
        // Keep the chip (centred on the point, about 44pt wide) clear of the deck
        let deckGuard = CGRect(x: deck.x - deckW / 2 - 26, y: deck.y - deckW, width: deckW + 52, height: deckW * 2)
        if deckGuard.contains(bet) {
            bet.x = deckGuard.maxX
        }
        return SeatGeom(center: CGPoint(x: sx, y: sy),
                        cards: (0..<holeCount).map { CGPoint(x: sx - span / 2 + CGFloat($0) * step, y: cardsY) },
                        cardWidth: cw, bet: bet, dealer: dealer)
    }
}

// MARK: - Table

struct TableView: View {
    let table: TableUI?
    let animScale: Double

    var body: some View {
        GeometryReader { proxy in
            // A table that is too short for its seats (say, nine players with the coach panel open) is laid
            // out at the height it needs and drawn smaller, so nothing ever has to overlap.
            let n = table?.seats.count ?? 1
            let scale = min(1, max(0.6, proxy.size.height / minTableHeight(seats: n)))
            let virtual = CGSize(width: proxy.size.width / scale, height: proxy.size.height / scale)
            let g = TableGeometry(size: virtual, n: n, holeCount: table?.holeCount ?? 2)
            ZStack {
                FeltView(g: g)
                if let table {
                    BoardLayer(table: table, g: g, animScale: animScale)
                    ForEach(Array(table.seats.enumerated()), id: \.offset) { i, seat in
                        SeatLayer(table: table, index: i, seat: seat, sg: g.seat(i, human: seat.isHuman), g: g,
                                  animScale: animScale)
                    }
                    if table.showdown && animScale > 0 {
                        ShowdownChips(table: table, g: g, animScale: animScale).id("showdown-\(table.handNumber)")
                    }
                } else {
                    Text("Shuffling up and dealing…").font(.headline).foregroundStyle(Palette.text)
                        .position(x: g.cx, y: g.cy)
                }
            }
            .frame(width: virtual.width, height: virtual.height)
            .scaleEffect(scale)
            .frame(width: proxy.size.width, height: proxy.size.height)
        }
    }

    /// The shortest table (points) that fits `seats` players without crowding.
    private func minTableHeight(seats: Int) -> CGFloat { 300 + 28 * CGFloat(seats) }
}

private struct FeltView: View {
    let g: TableGeometry

    var body: some View {
        ZStack {
            Ellipse().fill(Palette.rail)
                .overlay(Ellipse().stroke(Palette.railDark, lineWidth: 3))
                .frame(width: (g.feltRx + 14) * 2, height: (g.feltRy + 14) * 2)
            Ellipse().fill(Palette.felt)
                .overlay(Ellipse().stroke(Palette.feltDark, lineWidth: 3))
                .frame(width: g.feltRx * 2, height: g.feltRy * 2)
            Ellipse().stroke(Palette.feltLine, lineWidth: 1.5)
                .frame(width: g.feltRx * 1.68, height: g.feltRy * 1.68)
        }
        .position(x: g.cx, y: g.cy)
    }
}

// MARK: - Board

private struct BoardLayer: View {
    let table: TableUI
    let g: TableGeometry
    let animScale: Double

    var body: some View {
        ZStack {
            ForEach(0..<3, id: \.self) { k in
                CardBackView(width: g.deckW).position(x: g.deck.x - CGFloat(k) * 2, y: g.deck.y - CGFloat(k) * 2)
            }
            Text(table.showdown ? "SHOWDOWN" : table.street.label.uppercased())
                .font(.system(size: 11, weight: .bold))
                .foregroundStyle(Color(hex: 0xBFE8CF))
                .position(x: g.cx, y: g.stageY)
            ForEach(0..<5, id: \.self) { i in
                if i < table.board.count {
                    BoardCardView(card: table.board[i], from: g.deck, to: g.slot(i),
                                  delay: Double(i < 3 ? i : 0) * 0.09, width: g.boardCw, animScale: animScale)
                        .id("board-\(table.handNumber)-\(i)")
                } else {
                    EmptySlotView(width: g.boardCw).position(g.slot(i))
                }
            }
            if !table.showdown && table.pot > 0 {
                HStack(spacing: 6) {
                    ChipView(color: Palette.gold, size: 16)
                    Text("Pot \(formatChips(table.pot))").font(.system(size: 15, weight: .bold)).foregroundStyle(.white)
                }
                .position(g.pot)
            }
            if !table.showdown && !table.sidePots.isEmpty {
                Text(table.sidePots.joined(separator: "  ·  "))
                    .font(.system(size: 10)).foregroundStyle(Color(hex: 0xD7F0DF))
                    .position(x: g.cx, y: g.pot.y + 18)
            }
        }
    }
}

/// Slides out of the deck, then flips face up once it lands.
private struct BoardCardView: View {
    let card: Card
    let from: CGPoint
    let to: CGPoint
    let delay: Double
    let width: CGFloat
    let animScale: Double
    @State private var arrived: Bool
    @State private var landed: Bool

    init(card: Card, from: CGPoint, to: CGPoint, delay: Double, width: CGFloat, animScale: Double) {
        self.card = card
        self.from = from
        self.to = to
        self.delay = delay
        self.width = width
        self.animScale = animScale
        _arrived = State(initialValue: animScale <= 0)
        _landed = State(initialValue: animScale <= 0)
    }

    var body: some View {
        PlayingCardView(card: card, faceUp: landed, width: width, animScale: animScale)
            .scaleEffect(arrived ? 1 : 0.75)
            .opacity(arrived ? 1 : 0)
            .position(arrived ? to : from)
            .task {
                guard animScale > 0, !arrived else { return }
                let slide = 0.26 / animScale
                withAnimation(.easeOut(duration: slide).delay(delay / animScale)) { arrived = true }
                try? await Task.sleep(nanoseconds: UInt64((delay / animScale + slide) * 1_000_000_000))
                landed = true
            }
    }
}

// MARK: - Seats

private struct SeatLayer: View {
    let table: TableUI
    let index: Int
    let seat: SeatUI
    let sg: SeatGeom
    let g: TableGeometry
    let animScale: Double

    private var out: Bool { seat.status == .out }
    private var acting: Bool { table.acting == seat.name && !table.showdown }
    private var winner: Bool { seat.won > 0 && table.showdown }

    var body: some View {
        ZStack {
            if !seat.cards.isEmpty && !out {
                ZStack {
                    ForEach(Array(seat.cards.enumerated()), id: \.offset) { j, card in
                        HoleCardView(card: card, faceUp: seat.showCards, isHuman: seat.isHuman,
                                     folded: seat.status == .folded, from: g.deck,
                                     to: sg.cards[min(j, sg.cards.count - 1)], sweepTo: CGPoint(x: g.cx, y: g.cy),
                                     delay: Double(j * activeCount + dealOrder) * 0.07, width: sg.cardWidth,
                                     animScale: animScale)
                    }
                }
                .id("cards-\(table.handNumber)")
            }
            NamePlate(seat: seat, acting: acting, winner: winner, width: g.plateW, height: g.plateH)
                .position(sg.center)
            if !out, let blind = seat.isSB ? "SB" : seat.isBB ? "BB" : nil {
                Text(blind)
                    .font(.system(size: 9, weight: .bold)).foregroundStyle(.white)
                    .frame(width: 24, height: 16)
                    .background(Palette.blue, in: RoundedRectangle(cornerRadius: 8))
                    .position(x: sg.center.x - g.plateW / 2 + 10, y: sg.center.y - g.plateH / 2)
            }
            if seat.isButton {
                Text("D")
                    .font(.system(size: 9, weight: .bold)).foregroundStyle(Palette.cardBlack)
                    .frame(width: 18, height: 18)
                    .background(Circle().fill(.white))
                    .overlay(Circle().stroke(.gray, lineWidth: 1))
                    .position(sg.dealer)
            }
            if winner {
                // Centred on the plate edge away from the hole cards, so it covers neither them nor the name
                let cardsAbove = (sg.cards.first?.y ?? sg.center.y) < sg.center.y
                // Above the plate it keeps to the right, clear of the blind tag on the top-left corner
                WinnerBadge(amount: seat.won, animScale: animScale)
                    .frame(width: g.plateW + 4, alignment: cardsAbove ? .center : .trailing)
                    .position(x: sg.center.x, y: sg.center.y + (cardsAbove ? g.plateH / 2 + 6 : -g.plateH / 2 - 6))
                    .id("badge-\(table.handNumber)")
            }
            BetChipView(amount: out ? 0 : seat.bet, from: sg.center, at: sg.bet, pot: g.potChip,
                        allIn: seat.status == .allIn, animScale: animScale)
                .id("bet-\(table.handNumber)-\(index)")
        }
    }

    private var activeCount: Int { table.seats.filter { $0.status != .out }.count }

    private var dealOrder: Int {
        let n = table.seats.count
        let button = table.seats.firstIndex(where: \.isButton) ?? 0
        return ((index - button - 1) % n + n) % n
    }
}

/// A hole card: dealt from the deck, swept away on a fold, lifted with a tap (yours).
private struct HoleCardView: View {
    let card: Card
    let faceUp: Bool
    let isHuman: Bool
    let folded: Bool
    let from: CGPoint
    let to: CGPoint
    let sweepTo: CGPoint
    let delay: Double
    let width: CGFloat
    let animScale: Double
    @State private var arrived: Bool
    @State private var lifted = false

    init(card: Card, faceUp: Bool, isHuman: Bool, folded: Bool, from: CGPoint, to: CGPoint, sweepTo: CGPoint,
         delay: Double, width: CGFloat, animScale: Double) {
        self.card = card
        self.faceUp = faceUp
        self.isHuman = isHuman
        self.folded = folded
        self.from = from
        self.to = to
        self.sweepTo = sweepTo
        self.delay = delay
        self.width = width
        self.animScale = animScale
        _arrived = State(initialValue: animScale <= 0)
    }

    private var swept: Bool { folded && !isHuman }

    var body: some View {
        let target = swept ? lerp(to, sweepTo, 0.6) : to
        PlayingCardView(card: card, faceUp: faceUp, width: width, animScale: animScale)
            .scaleEffect(arrived ? (swept ? 0.5 : 1) : 0.75)
            .opacity(!arrived || swept ? 0 : (isHuman && folded ? 0.35 : 1))
            .position(arrived ? CGPoint(x: target.x, y: target.y - (lifted ? 10 : 0)) : from)
            .animation(animScale > 0 ? .easeIn(duration: 0.32 / animScale) : nil, value: folded)
            .animation(.spring(duration: 0.25), value: lifted)
            .onTapGesture { if isHuman { lifted.toggle() } }
            .task {
                guard animScale > 0, !arrived else { return }
                withAnimation(.easeOut(duration: 0.23 / animScale).delay(delay / animScale)) { arrived = true }
            }
    }
}

private struct NamePlate: View {
    let seat: SeatUI
    let acting: Bool
    let winner: Bool
    let width: CGFloat
    let height: CGFloat

    var body: some View {
        let out = seat.status == .out
        let folded = seat.status == .folded
        VStack(spacing: 0) {
            Text(seat.name)
                .font(.system(size: 11, weight: .bold))
                .foregroundStyle(out || folded ? Palette.dimText : seat.isHuman ? Palette.green : Palette.text)
                .lineLimit(1)
            Text(out ? "busted" : formatChips(seat.chips))
                .font(.system(size: 12, weight: .bold))
                .foregroundStyle(out ? Palette.dimText : Palette.gold)
            if let line = statusLine {
                Text(line.text).font(.system(size: 8, weight: .bold)).foregroundStyle(line.color).lineLimit(1)
                    .padding(.horizontal, 4)
            }
        }
        .frame(width: width, height: height)
        .background(out ? Palette.plateOut : Palette.plate, in: RoundedRectangle(cornerRadius: 12))
        .overlay {
            if acting {
                PulsingBorder()
            } else {
                RoundedRectangle(cornerRadius: 12)
                    .stroke(winner ? Palette.gold : Palette.plateBorder, lineWidth: winner ? 2.5 : 1)
            }
        }
    }

    private var statusLine: (text: String, color: Color)? {
        if !seat.handLabel.isEmpty { return (seat.handLabel, winner ? Palette.gold : Palette.text) }
        if acting { return (seat.isHuman ? "Your turn" : "thinking…", Palette.gold) }
        if seat.status == .allIn { return ("ALL-IN", Palette.red) }
        if seat.status == .folded { return ("folded", Palette.muted) }
        if !seat.nickname.isEmpty { return (seat.nickname.replacingOccurrences(of: "The ", with: ""), Palette.muted) }
        return nil
    }
}

private struct PulsingBorder: View {
    @State private var on = false

    var body: some View {
        RoundedRectangle(cornerRadius: 12)
            .stroke(on ? Palette.gold : Palette.orange, lineWidth: 2.5)
            .onAppear {
                withAnimation(.easeInOut(duration: 0.45).repeatForever(autoreverses: true)) { on = true }
            }
    }
}

private struct WinnerBadge: View {
    let amount: Int
    let animScale: Double
    @State private var shown: Bool

    init(amount: Int, animScale: Double) {
        self.amount = amount
        self.animScale = animScale
        _shown = State(initialValue: animScale <= 0)
    }

    var body: some View {
        Text("+\(formatChips(amount))")
            .font(.system(size: 10, weight: .bold))
            .foregroundStyle(Palette.cardBlack)
            .padding(.horizontal, 6)
            .padding(.vertical, 1)
            .background(Palette.gold, in: RoundedRectangle(cornerRadius: 8))
            .scaleEffect(shown ? 1 : 0.01)
            .opacity(shown ? 1 : 0)
            .task {
                guard !shown else { return }
                try? await Task.sleep(nanoseconds: UInt64(0.9 / animScale * 1_000_000_000))
                withAnimation(.spring(duration: 0.3, bounce: 0.4)) { shown = true }
            }
    }
}

/// Slides out from the plate when a bet is made, and into the pot when the street ends.
private struct BetChipView: View {
    let amount: Int
    let from: CGPoint
    let at: CGPoint
    let pot: CGPoint
    let allIn: Bool
    let animScale: Double
    @State private var pos: CGPoint = .zero
    @State private var visible = false
    @State private var shown = 0
    @State private var moving = false

    var body: some View {
        ZStack {
            if visible {
                HStack(spacing: 2) {
                    ChipView(color: allIn ? Palette.red : Palette.blue, size: 16)
                    if !moving {
                        Text(formatChips(shown))
                            .font(.system(size: 11, weight: .bold)).foregroundStyle(.white)
                            .padding(.horizontal, 3)
                            .background(.black.opacity(0.4), in: RoundedRectangle(cornerRadius: 6))
                    }
                }
                .position(pos)
            }
        }
        .onAppear { update(to: amount) }
        .onChange(of: amount) { _, newValue in update(to: newValue) }
        // At rest the chip follows the layout, so it stays with its seat when the table is resized
        .onChange(of: at) { _, newValue in if visible && !moving { pos = newValue } }
    }

    private func update(to newAmount: Int) {
        if newAmount > 0 {
            shown = newAmount
            guard !visible else {
                pos = at
                return
            }
            pos = from
            visible = true
            guard animScale > 0 else {
                pos = at
                return
            }
            moving = true
            DispatchQueue.main.async {
                withAnimation(.easeOut(duration: 0.26 / animScale)) { pos = at } completion: { moving = false }
            }
        } else if visible {
            guard animScale > 0 else {
                visible = false
                return
            }
            moving = true
            withAnimation(.easeIn(duration: 0.32 / animScale)) { pos = pot } completion: {
                visible = false
                moving = false
            }
        }
    }
}

/// At showdown, chips fly from the pot to each winner.
private struct ShowdownChips: View {
    let table: TableUI
    let g: TableGeometry
    let animScale: Double
    @State private var potVisible = true
    @State private var flown = false
    @State private var done = false

    var body: some View {
        let winners = table.seats.indices.filter { table.seats[$0].won > 0 }
        ZStack {
            if potVisible {
                HStack(spacing: 6) {
                    ChipView(color: Palette.gold, size: 16)
                    Text("Pot \(formatChips(table.potTotal))").font(.system(size: 15, weight: .bold)).foregroundStyle(.white)
                }
                .position(g.pot)
            } else if !done {
                ForEach(winners, id: \.self) { i in
                    let target = g.seat(i, human: table.seats[i].isHuman).center
                    ForEach(0..<3, id: \.self) { c in
                        ChipView(color: Palette.gold, size: 14)
                            .position(flown ? target : g.potChip)
                            .animation(.easeInOut(duration: 0.5 / animScale).delay(Double(c) * 0.09 / animScale), value: flown)
                    }
                }
            }
        }
        .task {
            guard !winners.isEmpty else { return }
            let reveals = table.seats.filter { $0.showCards && !$0.isHuman && $0.status != .folded }.count
            try? await Task.sleep(nanoseconds: UInt64((Double(reveals) * 0.12 + 0.3) / animScale * 1_000_000_000))
            potVisible = false
            try? await Task.sleep(nanoseconds: 20_000_000) // let the chips appear at the pot first
            flown = true
            try? await Task.sleep(nanoseconds: UInt64((0.5 + 0.2) / animScale * 1_000_000_000))
            done = true
        }
    }
}
