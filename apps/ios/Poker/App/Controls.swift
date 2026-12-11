import SwiftUI

struct BottomPanel: View {
    @ObservedObject var vm: GameViewModel
    let onReview: () -> Void
    let onLeave: () -> Void
    @State private var hintShownFor: UUID?
    // Collapsed by default so the table keeps its height; remembered between turns
    @State private var coachExpanded = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            switch vm.phase {
            case let .between(final, lines, youWon):
                BetweenBar(final: final, lines: lines, youWon: youWon, onNext: { vm.nextHand() }, onReview: onReview,
                           onLeave: onLeave)
            default:
                if let prompt = vm.prompt {
                    let hintShown = hintShownFor == prompt.id
                    CoachCard(prompt: prompt, coachOn: vm.coachOn, expanded: $coachExpanded, hintShown: hintShown) { hintShownFor = prompt.id }
                    ActionBar(prompt: prompt, table: vm.table, hint: hintShown && vm.coachOn ? prompt.advice : nil,
                              onAct: { vm.act($0) })
                } else {
                    Text("Waiting for the other players…")
                        .font(.system(size: 13)).foregroundStyle(Palette.muted).padding(.vertical, 4)
                    CoachCard(prompt: nil, coachOn: vm.coachOn, expanded: $coachExpanded, hintShown: false) {}
                }
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Palette.panel)
    }
}

// MARK: - Coach

private struct CoachCard: View {
    let prompt: PromptUI?
    let coachOn: Bool
    @Binding var expanded: Bool
    let hintShown: Bool
    let onHint: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Button {
                withAnimation(.easeInOut(duration: 0.2)) { expanded.toggle() }
            } label: {
                HStack {
                    Text("COACH").font(.system(size: 11, weight: .bold)).foregroundStyle(Palette.muted)
                    Spacer()
                    if let advice = prompt?.advice, coachOn {
                        Text("Win ~\(Int((advice.equity * 100).rounded()))%")
                            .font(.system(size: 12, weight: .bold))
                            .foregroundStyle(isGood(advice) ? Palette.green : Palette.red)
                        if advice.needed > 0 {
                            Text("·  need \(Int((advice.needed * 100).rounded()))%")
                                .font(.system(size: 12)).foregroundStyle(Palette.muted)
                        }
                    }
                    Image(systemName: expanded ? "chevron.down" : "chevron.right")
                        .font(.system(size: 11)).foregroundStyle(Palette.muted)
                }
            }
            .buttonStyle(.plain)
            if expanded {
                if !coachOn {
                    Text("The coach is switched off. Turn it on from the ⋯ menu.")
                        .font(.system(size: 12)).foregroundStyle(Palette.muted)
                } else if let advice = prompt?.advice {
                    AdviceBody(advice: advice, hintShown: hintShown, onHint: onHint)
                } else {
                    Text(prompt == nil ? "The coach will weigh in on your turn." : "The coach joins in from your next decision.")
                        .font(.system(size: 12)).foregroundStyle(Palette.muted)
                }
            }
        }
        .padding(10)
        .background(Palette.bg, in: RoundedRectangle(cornerRadius: 10))
    }
}

private func isGood(_ a: Advice) -> Bool { a.needed > 0 ? a.equity >= a.needed : a.equity >= 0.35 }

private struct AdviceBody: View {
    let advice: Advice
    let hintShown: Bool
    let onHint: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            GeometryReader { proxy in
                let w = proxy.size.width
                ZStack(alignment: .leading) {
                    RoundedRectangle(cornerRadius: 4).fill(Palette.panelLight)
                    RoundedRectangle(cornerRadius: 4).fill(isGood(advice) ? Palette.green : Palette.red)
                        .frame(width: max(4, w * advice.equity))
                    if advice.needed > 0 {
                        Rectangle().fill(.white).frame(width: 2, height: 18).offset(x: w * advice.needed - 1)
                    }
                }
            }
            .frame(height: 14)
            if advice.needed > 0 {
                Text("need \(Int((advice.needed * 100).rounded()))% to call")
                    .font(.system(size: 10)).foregroundStyle(Palette.muted)
                    .frame(maxWidth: .infinity, alignment: .trailing)
            }
            Text(advice.verdict).font(.system(size: 12)).foregroundStyle(Palette.text)
                .fixedSize(horizontal: false, vertical: true)
            if !advice.startingHand.isEmpty {
                Text(advice.startingHand).font(.system(size: 11)).foregroundStyle(Palette.muted)
            }
            HStack(spacing: 8) {
                SmallButton(label: hintShown ? "Hint shown" : "Hint", color: Palette.blue, action: onHint)
                if hintShown {
                    Text(advice.hintText).font(.system(size: 12, weight: .bold)).foregroundStyle(Palette.gold)
                }
            }
            .padding(.top, 2)
        }
    }
}

// MARK: - Actions

private struct ActionBar: View {
    let prompt: PromptUI
    let table: TableUI?
    let hint: Advice?
    let onAct: (Decision) -> Void
    @State private var raise = 0
    @State private var confirmFold = false

    private var s: GameState { prompt.state }
    private var low: Int { min(s.minRaiseTo, s.maxRaiseTo) }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(infoLine).font(.system(size: 12)).foregroundStyle(Palette.text).lineLimit(2)
            HStack(spacing: 6) {
                ActionButton(label: "Fold", color: Palette.red, highlighted: hint?.hint.action == .fold) {
                    if s.toCall == 0 { confirmFold = true } else { onAct(Decision(action: .fold)) }
                }
                ActionButton(label: callLabel, color: Palette.green,
                             highlighted: hint?.hint.action == .call || hint?.hint.action == .check) {
                    onAct(Decision(action: s.toCall == 0 ? .check : .call))
                }
                .layoutPriority(1)
                ActionButton(label: allInLabel, color: Palette.purple, highlighted: hint?.hint.action == .allIn,
                             enabled: s.canRaise) {
                    onAct(Decision(action: .allIn))
                }
                .layoutPriority(1)
            }
            if s.canRaise {
                HStack(spacing: 4) {
                    SmallButton(label: "Min", color: Palette.panelLight) { raise = low }
                    SmallButton(label: "½ Pot", color: Palette.panelLight) { raise = clamp(s.currentBet + (s.pot + s.toCall) / 2) }
                    SmallButton(label: "Pot", color: Palette.panelLight) { raise = clamp(s.currentBet + s.pot + s.toCall) }
                    Spacer()
                    SmallButton(label: "−", color: Palette.panelLight) { raise = clamp(raise - s.bigBlind) }
                    Text(formatChips(raise)).font(.system(size: 14, weight: .bold)).foregroundStyle(Palette.text)
                        .frame(minWidth: 60)
                    SmallButton(label: "+", color: Palette.panelLight) { raise = clamp(raise + s.bigBlind) }
                }
                HStack(spacing: 8) {
                    Slider(value: Binding(get: { Double(raise) }, set: { raise = clamp(Int($0.rounded())) }),
                           in: Double(low)...Double(max(low + 1, s.maxRaiseTo)))
                        .tint(Palette.gold)
                        .disabled(s.maxRaiseTo <= low)
                    ActionButton(label: "\(s.currentBet == 0 ? "Bet" : "Raise to") \(formatChips(raise))",
                                 color: Palette.gold, textColor: Palette.cardBlack, highlighted: hint?.hint.action == .raise) {
                        onAct(raise >= s.allInTotal ? Decision(action: .allIn) : Decision(action: .raise, amount: raise))
                    }
                    .frame(width: 140)
                }
            }
        }
        .onAppear { raise = low }
        .onChange(of: prompt.id) { _, _ in raise = low }
        .onChange(of: hint?.hint.amount) { _, amount in
            if let amount, hint?.hint.action == .raise { raise = clamp(amount) }
        }
        .sensoryFeedback(.impact(weight: .medium), trigger: prompt.id)
        .alert("Fold?", isPresented: $confirmFold) {
            Button("Fold", role: .destructive) { onAct(Decision(action: .fold)) }
            Button("Keep playing", role: .cancel) {}
        } message: {
            Text("You can check for free. Fold anyway?")
        }
    }

    private func clamp(_ v: Int) -> Int { min(max(v, low), s.maxRaiseTo) }

    private var callLabel: String {
        if s.toCall == 0 { return "Check" }
        return s.toCall >= s.stack ? "Call all-in \(formatChips(s.toCall))" : "Call \(formatChips(s.toCall))"
    }

    private var allInLabel: String {
        s.isOmaha && s.maxRaiseTo < s.allInTotal ? "Pot \(formatChips(s.maxRaiseTo))" : "All-in \(formatChips(s.allInTotal))"
    }

    private var infoLine: String {
        var parts = ["Pot \(formatChips(s.pot))"]
        if s.toCall > 0 { parts.append("To call \(formatChips(s.toCall))") }
        parts.append("Stack \(formatChips(s.stack))")
        if let hand = table?.yourHand, !hand.isEmpty { parts.append(hand) }
        return "Your turn  ·  " + parts.joined(separator: "  ·  ")
    }
}

private struct BetweenBar: View {
    let final: Bool
    let lines: [String]
    let youWon: Int
    let onNext: () -> Void
    let onReview: () -> Void
    let onLeave: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            if youWon > 0 {
                Text("You won \(formatChips(youWon)) this hand!").font(.system(size: 14, weight: .bold))
                    .foregroundStyle(Palette.green)
            }
            ForEach(lines, id: \.self) { line in
                Text(line).font(.system(size: 12, weight: .bold)).foregroundStyle(Palette.gold)
            }
            HStack(spacing: 6) {
                ActionButton(label: final ? "See results ▶" : "Next hand ▶", color: Palette.green, action: onNext)
                    .layoutPriority(1)
                ActionButton(label: "Review", color: Palette.blue, action: onReview)
                if !final { ActionButton(label: "Leave", color: Palette.panelLight, action: onLeave) }
            }
            .padding(.top, 6)
        }
    }
}

struct ActionButton: View {
    let label: String
    let color: Color
    var textColor: Color = .white
    var highlighted = false
    var enabled = true
    let action: () -> Void
    @State private var glow = false

    var body: some View {
        Button(action: action) {
            Text(label)
                .font(.system(size: 13, weight: .bold))
                .lineLimit(1)
                .minimumScaleFactor(0.7)
                .foregroundStyle(textColor.opacity(enabled ? 1 : 0.5))
                .frame(maxWidth: .infinity)
                .padding(.vertical, 11)
                .background(color.opacity(enabled ? 1 : 0.35), in: RoundedRectangle(cornerRadius: 8))
                .overlay {
                    if highlighted {
                        RoundedRectangle(cornerRadius: 8).stroke(glow ? Palette.gold : .white, lineWidth: 3)
                            .onAppear {
                                withAnimation(.easeInOut(duration: 0.35).repeatCount(7, autoreverses: true)) { glow = true }
                            }
                    }
                }
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
    }
}

struct SmallButton: View {
    let label: String
    let color: Color
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(label)
                .font(.system(size: 12, weight: .bold))
                .foregroundStyle(.white)
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
                .background(color, in: RoundedRectangle(cornerRadius: 6))
        }
        .buttonStyle(.plain)
    }
}
