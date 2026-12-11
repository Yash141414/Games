import SwiftUI

struct SetupView: View {
    @ObservedObject var vm: GameViewModel
    @State private var attempted = false

    var body: some View {
        ScrollView {
            VStack(spacing: 10) {
                VStack(spacing: 4) {
                    Text("♠ ♥  POKER  ♦ ♣").font(.system(size: 30, weight: .bold)).foregroundStyle(Palette.gold)
                    Text("Texas Hold'em · Omaha · bots from Fish to Shark").font(.system(size: 13))
                        .foregroundStyle(Palette.muted)
                }
                .padding(.vertical, 12)

                SetupSection(title: "Game") {
                    Picker("Game", selection: $vm.settings.variant) {
                        ForEach(Variant.allCases) { v in Text(v == .holdem ? "Hold'em · No-Limit" : "Omaha · Pot-Limit").tag(v) }
                    }
                    .pickerStyle(.segmented)
                    .onChange(of: vm.settings.variant) { _, v in
                        vm.settings.difficulties = Array(vm.settings.difficulties.prefix(maxBots(v)))
                    }
                }
                SetupSection(title: "Your name") {
                    TextField("Your name", text: $vm.settings.playerName)
                        .textFieldStyle(.roundedBorder)
                        .autocorrectionDisabled()
                }
                SetupSection(title: "Chips") {
                    HStack(spacing: 8) {
                        NumberField(label: "Starting stack", value: $vm.settings.startingStack)
                        NumberField(label: "Small blind", value: $vm.settings.smallBlind)
                        NumberField(label: "Big blind", value: $vm.settings.bigBlind)
                    }
                }
                SetupSection(title: "Bots") {
                    Stepper(value: Binding(
                        get: { vm.settings.difficulties.count },
                        set: { n in
                            var d = vm.settings.difficulties
                            while d.count < n { d.append(.medium) }
                            vm.settings.difficulties = Array(d.prefix(n))
                        }
                    ), in: 1...maxBots(vm.settings.variant)) {
                        Text("\(vm.settings.difficulties.count) bots").foregroundStyle(Palette.text)
                    }
                    HStack(spacing: 6) {
                        Text("Set all:").font(.system(size: 12)).foregroundStyle(Palette.muted)
                        SmallButton(label: "Easy", color: Palette.green) { setAll(.easy) }
                        SmallButton(label: "Medium", color: Palette.blue) { setAll(.medium) }
                        SmallButton(label: "Hard", color: Palette.red) { setAll(.hard) }
                    }
                    ForEach(vm.settings.difficulties.indices, id: \.self) { i in
                        HStack {
                            Text(botNames[i]).foregroundStyle(Palette.text).frame(width: 56, alignment: .leading)
                            Picker(botNames[i], selection: $vm.settings.difficulties[i]) {
                                ForEach(Difficulty.allCases) { d in Text(d.label).tag(d) }
                            }
                            .pickerStyle(.segmented)
                        }
                    }
                    Text(Difficulty.allCases.map { "\($0.label) — \($0.profile.nickname): \($0.profile.description)" }
                        .joined(separator: "\n"))
                        .font(.system(size: 11)).foregroundStyle(Palette.muted)
                }
                SetupSection(title: "Mode") {
                    Picker("Mode", selection: $vm.settings.tournament) {
                        Text("Cash game").tag(false)
                        Text("Tournament").tag(true)
                    }
                    .pickerStyle(.segmented)
                    if vm.settings.tournament {
                        Stepper(value: $vm.settings.blindInterval, in: 1...100) {
                            Text("Blinds double every \(vm.settings.blindInterval) hands").foregroundStyle(Palette.text)
                        }
                    } else {
                        Text("Fixed blinds. Leave whenever you like.").font(.system(size: 12))
                            .foregroundStyle(Palette.muted)
                    }
                }
                SetupSection(title: "Bot speed") {
                    Picker("Bot speed", selection: $vm.settings.speed) {
                        ForEach(BotSpeed.allCases) { s in Text(s.label).tag(s) }
                    }
                    .pickerStyle(.segmented)
                }
                SetupSection(title: "Extras") {
                    Toggle("Coach tips (win chance, pot odds, hints)", isOn: $vm.settings.coach).tint(Palette.gold)
                    Toggle("Animations", isOn: $vm.settings.animations).tint(Palette.gold)
                }
                .foregroundStyle(Palette.text)

                if attempted {
                    ForEach(vm.settings.problems, id: \.self) { p in
                        Text(p).font(.system(size: 13)).foregroundStyle(Palette.red)
                    }
                }
                Button {
                    attempted = true
                    vm.start()
                } label: {
                    Text("Deal me in  ▶").font(.system(size: 18, weight: .bold)).foregroundStyle(Palette.text)
                        .frame(maxWidth: .infinity).padding(.vertical, 16)
                        .background(Palette.green, in: RoundedRectangle(cornerRadius: 10))
                }
                .buttonStyle(.plain)
                .padding(.vertical, 8)
            }
            .padding(16)
        }
        .background(Palette.bg)
        .scrollDismissesKeyboard(.interactively)
    }

    private func setAll(_ d: Difficulty) {
        vm.settings.difficulties = vm.settings.difficulties.map { _ in d }
    }
}

private struct SetupSection<Content: View>: View {
    let title: String
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.system(size: 14, weight: .bold)).foregroundStyle(Palette.text)
            content
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Palette.panel, in: RoundedRectangle(cornerRadius: 12))
    }
}

private struct NumberField: View {
    let label: String
    @Binding var value: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.system(size: 11)).foregroundStyle(Palette.muted)
            TextField(label, value: $value, format: .number)
                .keyboardType(.numberPad)
                .textFieldStyle(.roundedBorder)
        }
    }
}
