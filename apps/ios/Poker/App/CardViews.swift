import SwiftUI

struct CardFaceView: View {
    let card: Card
    let width: CGFloat

    var body: some View {
        let color = card.suit.isRed ? Palette.cardRed : Palette.cardBlack
        ZStack(alignment: .topLeading) {
            RoundedRectangle(cornerRadius: width * 0.12)
                .fill(Color(white: 0.985))
                .overlay(RoundedRectangle(cornerRadius: width * 0.12).stroke(Color(white: 0.72), lineWidth: 1))
                .shadow(color: .black.opacity(0.4), radius: 2, x: 1, y: 2)
            VStack(alignment: .leading, spacing: -width * 0.06) {
                Text(card.faceLabel).font(.system(size: width * 0.30, weight: .bold))
                Text(card.suit.symbol).font(.system(size: width * 0.24))
            }
            .foregroundStyle(color)
            .padding(.leading, width * 0.08)
            .padding(.top, width * 0.04)
            Text(card.suit.symbol)
                .font(.system(size: width * 0.52))
                .foregroundStyle(color)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .offset(x: width * 0.08, y: width * 0.14)
        }
        .frame(width: width, height: width * 1.4)
    }
}

struct CardBackView: View {
    let width: CGFloat

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: width * 0.12)
                .fill(Palette.cardBack)
                .overlay(RoundedRectangle(cornerRadius: width * 0.12).stroke(.white, lineWidth: 1.5))
                .shadow(color: .black.opacity(0.4), radius: 2, x: 1, y: 2)
            RoundedRectangle(cornerRadius: width * 0.07)
                .fill(Palette.cardBackInner)
                .overlay(RoundedRectangle(cornerRadius: width * 0.07).stroke(Palette.cardBackLine, lineWidth: 1))
                .padding(width * 0.1)
            if width >= 20 {
                Text("♠").font(.system(size: width * 0.38)).foregroundStyle(Palette.cardBackLine)
            }
        }
        .frame(width: width, height: width * 1.4)
    }
}

/// A card rotated `angle` degrees around its vertical axis. Because it is
/// Animatable, SwiftUI interpolates the angle and the face swaps in exactly
/// when the card is edge-on.
struct FlipCard: View, Animatable {
    let card: Card?
    let width: CGFloat
    var angle: Double

    var animatableData: Double {
        get { angle }
        set { angle = newValue }
    }

    var body: some View {
        Group {
            if angle < 90, let card {
                CardFaceView(card: card, width: width)
            } else {
                CardBackView(width: width).rotation3DEffect(.degrees(180), axis: (x: 0, y: 1, z: 0))
            }
        }
        .rotation3DEffect(.degrees(angle), axis: (x: 0, y: 1, z: 0), perspective: 0.4)
    }
}

/// A playing card that flips whenever `faceUp` changes.
struct PlayingCardView: View {
    let card: Card?
    let faceUp: Bool
    let width: CGFloat
    let animScale: Double

    var body: some View {
        FlipCard(card: card, width: width, angle: faceUp && card != nil ? 0 : 180)
            .animation(animScale > 0 ? .easeInOut(duration: 0.3 / animScale) : nil, value: faceUp)
    }
}

struct EmptySlotView: View {
    let width: CGFloat

    var body: some View {
        RoundedRectangle(cornerRadius: width * 0.12)
            .stroke(Palette.feltLine, style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
            .frame(width: width, height: width * 1.4)
    }
}

struct ChipView: View {
    let color: Color
    var size: CGFloat = 14

    var body: some View {
        Circle()
            .fill(color)
            .overlay(Circle().stroke(.white, lineWidth: 2))
            .overlay(Circle().stroke(.white.opacity(0.7), style: StrokeStyle(lineWidth: 1, dash: [2, 2])).padding(size * 0.25))
            .frame(width: size, height: size)
    }
}
