import SwiftUI

extension Color {
    init(hex: UInt32) {
        self.init(red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255)
    }
}

enum Palette {
    static let bg = Color(hex: 0x14181D)
    static let panel = Color(hex: 0x1D232A)
    static let panelLight = Color(hex: 0x2B333D)
    static let text = Color(hex: 0xE8EAED)
    static let muted = Color(hex: 0x8B949E)
    static let felt = Color(hex: 0x1D6E3F)
    static let feltDark = Color(hex: 0x134D2B)
    static let feltLine = Color(hex: 0x2A8A52)
    static let rail = Color(hex: 0x5B3A1F)
    static let railDark = Color(hex: 0x3A2410)
    static let gold = Color(hex: 0xF5C542)
    static let orange = Color(hex: 0xFF9F43)
    static let red = Color(hex: 0xD64545)
    static let green = Color(hex: 0x3FB768)
    static let blue = Color(hex: 0x3D7BE0)
    static let purple = Color(hex: 0x8E5BD6)
    static let lilac = Color(hex: 0xC9A0FF)
    static let skyBlue = Color(hex: 0x7FB3FF)
    static let cardRed = Color(hex: 0xD32F2F)
    static let cardBlack = Color(hex: 0x1B1B1B)
    static let cardBack = Color(hex: 0x27489A)
    static let cardBackInner = Color(hex: 0x2F58B8)
    static let cardBackLine = Color(hex: 0x9BB3E8)
    static let plate = Color(hex: 0x2A2F36)
    static let plateOut = Color(hex: 0x1A1D21)
    static let plateBorder = Color(hex: 0x3A4048)
    static let dimText = Color(hex: 0x6B7280)
}

func logColor(_ kind: LogKind) -> Color {
    switch kind {
    case .fold: return Palette.muted
    case .raise, .hand: return Palette.gold
    case .win, .good: return Palette.green
    case .info: return Palette.skyBlue
    case .bad: return Palette.red
    case .street: return Palette.lilac
    case .action: return Palette.text
    }
}
