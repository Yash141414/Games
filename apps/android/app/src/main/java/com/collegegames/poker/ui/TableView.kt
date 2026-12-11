package com.collegegames.poker.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.VectorConverter
import androidx.compose.animation.animateColor
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.PlatformTextStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

// --------------------------------------------------------------------------- geometry

/** Distance from a box's centre to its edge in direction (ux, uy). */
private fun edge(ux: Float, uy: Float, halfW: Float, halfH: Float): Float {
    val ax = abs(ux)
    val ay = abs(uy)
    return min(if (ax > 1e-4f) halfW / ax else Float.MAX_VALUE, if (ay > 1e-4f) halfH / ay else Float.MAX_VALUE)
}

class SeatGeom(
    val center: Offset,
    val cardCenters: List<Offset>,
    val cardWidthPx: Float,
    val bet: Offset,
    val dealer: Offset,
)

/** Where everything sits on a table area of [w] x [h] pixels (portrait phone). */
class TableGeometry(val w: Float, val h: Float, private val n: Int, private val holeCount: Int, private val d: Density) {
    private fun dp(v: Float) = v * d.density

    val plateW = dp(86f)
    val plateH = dp(48f)
    val cx = w / 2
    val cy = h * 0.47f
    val feltRx = w * 0.44f
    val feltRy = h * 0.43f

    // The board must fit between the side seats
    val boardCw = minOf((w - 2 * (plateW + dp(12f))) / 5.4f, dp(58f), w * 0.15f)
    val boardCh = boardCw * 1.4f
    private val boardGap = boardCw * 0.1f
    private val boardTotal = 5 * boardCw + 4 * boardGap
    val boardY = cy - boardCh * 0.15f
    val boardRect = Rect(cx - boardTotal / 2, boardY - boardCh / 2, cx + boardTotal / 2, boardY + boardCh / 2)
    val pot = Offset(cx, boardRect.bottom + dp(17f))
    val potChip = Offset(cx - dp(44f), pot.y)
    val stageY = boardRect.top - dp(13f)
    val deckW = dp(26f)
    val deck = Offset(boardRect.left + deckW / 2, boardRect.top - dp(32f))

    fun slot(i: Int) = Offset(cx - boardTotal / 2 + boardCw / 2 + i * (boardCw + boardGap), boardY)

    fun seat(i: Int, human: Boolean): SeatGeom {
        val angle = PI / 2 + i * 2 * PI / n
        val rxS = w / 2 - plateW / 2 - dp(4f)
        val ryS = min(cy, h - cy) - plateH / 2 - dp(4f)
        val sx = cx + rxS * cos(angle).toFloat()
        val sy = cy + ryS * sin(angle).toFloat()
        val dist = hypot(cx - sx, cy - sy).coerceAtLeast(1f)
        val ux = (cx - sx) / dist
        val uy = (cy - sy) / dist
        val plateReach = edge(ux, uy, plateW / 2, plateH / 2)
        // On the plate's outer bottom corner, so a neighbour's button can't sit on the human's cards
        val dealerSide = if (sx < cx - 1f) -1f else 1f
        val dealer = Offset(sx + dealerSide * (plateW / 2 - dp(4f)), sy + plateH / 2 - dp(4f))

        if (human) {
            val cw = minOf(dp(56f), w * 0.14f)
            val ch = cw * 1.4f
            val step = cw * if (holeCount > 2) 0.62f else 1.06f
            val span = step * (holeCount - 1)
            val cardsY = sy - plateH / 2 - ch / 2 - dp(4f)
            return SeatGeom(
                center = Offset(sx, sy),
                cardCenters = List(holeCount) { Offset(sx - span / 2 + it * step, cardsY) },
                cardWidthPx = cw,
                bet = Offset(sx, cardsY - ch / 2 - dp(14f)),
                dealer = dealer,
            )
        }
        // Bots: a small fan of cards tucked against the plate's table side
        val cw = dp(22f)
        val ch = cw * 1.4f
        val step = cw * if (holeCount > 2) 0.48f else 0.72f
        val span = step * (holeCount - 1)
        val below = sy < cy // seats in the top half keep their cards under the plate
        val cardsY = if (below) sy + plateH / 2 + ch / 2 + dp(2f) else sy - plateH / 2 - ch / 2 - dp(2f)
        var bet = Offset(sx + ux * (plateReach + dp(16f)), cardsY + if (below) ch / 2 + dp(14f) else -ch / 2 - dp(14f))
        val guard = boardRect.inflate(dp(10f))
        if (guard.contains(bet)) {
            bet = Offset(bet.x, if (sy < boardRect.center.y) guard.top - dp(4f) else guard.bottom + dp(18f))
        }
        // Keep the chip (drawn from 8dp left of the point to about 40dp right of it) clear of the deck
        val deckGuard = Rect(deck.x - deckW / 2 - dp(44f), deck.y - deckW, deck.x + deckW / 2 + dp(12f), deck.y + deckW)
        if (deckGuard.contains(bet)) {
            bet = Offset(deckGuard.right, bet.y)
        }
        return SeatGeom(
            center = Offset(sx, sy),
            cardCenters = List(holeCount) { Offset(sx - span / 2 + it * step, cardsY) },
            cardWidthPx = cw,
            bet = bet,
            dealer = dealer,
        )
    }
}

private fun lerp(a: Offset, b: Offset, t: Float) = Offset(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t)

/** Places a fixed-size child so its centre sits at [center] (pixels). */
private fun Modifier.centeredAt(center: Offset, widthPx: Float, heightPx: Float) =
    offset { IntOffset((center.x - widthPx / 2).roundToInt(), (center.y - heightPx / 2).roundToInt()) }

// --------------------------------------------------------------------------- table

@Composable
fun TableView(table: TableUi?, animScale: Float, modifier: Modifier = Modifier) {
    BoxWithConstraints(modifier) {
        val density = LocalDensity.current
        val n = table?.seats?.size ?: 1
        val holeCount = table?.holeCount ?: 2
        // A table that is too short for its seats (say, nine players with the coach panel open) is laid
        // out at the height it needs and drawn smaller, so nothing ever has to overlap.
        val scale = (constraints.maxHeight / (minTableHeightDp(n) * density.density)).coerceIn(0.6f, 1f)
        val w = constraints.maxWidth / scale
        val h = constraints.maxHeight / scale
        val geo = remember(w, h, n, holeCount, density) { TableGeometry(w, h, n, holeCount, density) }

        // requiredSize centres the oversized box on this one, and scaling about its centre makes it fit exactly
        Box(
            Modifier
                .requiredSize(with(density) { w.toDp() }, with(density) { h.toDp() })
                .graphicsLayer { scaleX = scale; scaleY = scale },
        ) {
            TableFelt(geo)
            if (table == null) {
                Text("Shuffling up and dealing…", color = PokerColors.Text, fontWeight = FontWeight.Bold,
                    modifier = Modifier.align(Alignment.Center))
            } else {
                with(density) {
                    BoardArea(table, geo, animScale)
                    table.seats.forEachIndexed { i, seat ->
                        key(i) { SeatView(table, i, seat, geo.seat(i, seat.isHuman), geo, animScale) }
                    }
                    ShowdownChips(table, geo, animScale)
                }
            }
        }
    }
}

/** The shortest table (dp) that fits [seats] players without crowding. */
private fun minTableHeightDp(seats: Int) = 300f + 28f * seats

@Composable
private fun TableFelt(geo: TableGeometry) {
    Canvas(Modifier.fillMaxSize()) {
        val rail = 14.dp.toPx()
        drawOval(PokerColors.Rail, Offset(geo.cx - geo.feltRx - rail, geo.cy - geo.feltRy - rail),
            Size((geo.feltRx + rail) * 2, (geo.feltRy + rail) * 2))
        drawOval(PokerColors.RailDark, Offset(geo.cx - geo.feltRx - rail, geo.cy - geo.feltRy - rail),
            Size((geo.feltRx + rail) * 2, (geo.feltRy + rail) * 2), style = Stroke(3.dp.toPx()))
        drawOval(PokerColors.Felt, Offset(geo.cx - geo.feltRx, geo.cy - geo.feltRy), Size(geo.feltRx * 2, geo.feltRy * 2))
        drawOval(PokerColors.FeltDark, Offset(geo.cx - geo.feltRx, geo.cy - geo.feltRy),
            Size(geo.feltRx * 2, geo.feltRy * 2), style = Stroke(3.dp.toPx()))
        drawOval(PokerColors.FeltLine, Offset(geo.cx - geo.feltRx * 0.84f, geo.cy - geo.feltRy * 0.84f),
            Size(geo.feltRx * 1.68f, geo.feltRy * 1.68f), style = Stroke(1.5.dp.toPx()))
    }
}

@Composable
private fun Density.BoardArea(table: TableUi, geo: TableGeometry, animScale: Float) {
    // Deck
    val deckWdp = geo.deckW.toDp()
    for (k in 0 until 3) {
        CardBack(deckWdp, Modifier.centeredAt(geo.deck + Offset(-k * 2f, -k * 2f), geo.deckW, geo.deckW * 1.4f))
    }
    // Stage label
    val stage = if (table.showdown) "SHOWDOWN" else table.street.label.uppercase()
    Text(
        stage, color = Color(0xFFBFE8CF), fontSize = 11.sp, fontWeight = FontWeight.Bold,
        modifier = Modifier.offset { IntOffset(0, (geo.stageY - 8.dp.toPx()).roundToInt()) }.alignCenterX(geo.w),
        textAlign = TextAlign.Center,
    )
    // Board cards
    val cw = geo.boardCw.toDp()
    for (i in 0 until 5) {
        val slot = geo.slot(i)
        if (i < table.board.size) {
            key(table.handNumber, i) {
                val streetStart = if (i < 3) 0 else i
                FlyingCard(
                    from = geo.deck, to = slot, widthPx = geo.boardCw, delayMs = (i - streetStart) * 90,
                    animScale = animScale,
                ) { landed ->
                    PlayingCard(table.board[i], faceUp = landed, width = cw, animScale = animScale)
                }
            }
        } else {
            EmptySlot(cw, Modifier.centeredAt(slot, geo.boardCw, geo.boardCh))
        }
    }
    // Pot
    val potAmount = if (table.showdown) 0 else table.pot
    if (potAmount > 0) {
        Row(
            Modifier.offset { IntOffset(0, (geo.pot.y - 10.dp.toPx()).roundToInt()) }.alignCenterX(geo.w),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Chip(PokerColors.Gold, 16.dp)
            Text("  Pot ${fmt(potAmount)}", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
        }
    }
    if (table.sidePots.isNotEmpty() && !table.showdown) {
        Text(
            table.sidePots.joinToString("  ·  "), color = Color(0xFFD7F0DF), fontSize = 10.sp,
            modifier = Modifier.offset { IntOffset(0, (geo.pot.y + 10.dp.toPx()).roundToInt()) }.alignCenterX(geo.w),
        )
    }
}

/** Centres a wrap-content child horizontally inside a parent [parentWidthPx] wide. */
private fun Modifier.alignCenterX(parentWidthPx: Float): Modifier = layout { measurable, constraints ->
    val placeable = measurable.measure(constraints.copy(minWidth = 0))
    layout(placeable.width, placeable.height) {
        placeable.place(((parentWidthPx - placeable.width) / 2).roundToInt(), 0)
    }
}

private fun Modifier.scaled(scale: Float): Modifier = graphicsLayer {
    scaleX = scale
    scaleY = scale
}

/**
 * A card that slides from [from] to [to] after [delayMs], then reports
 * `landed = true` to its content (used to flip board cards face up).
 */
@Composable
private fun FlyingCard(
    from: Offset,
    to: Offset,
    widthPx: Float,
    delayMs: Int,
    animScale: Float,
    alpha: Float = 1f,
    content: @Composable (landed: Boolean) -> Unit,
) {
    val progress = remember { Animatable(if (animScale > 0f) 0f else 1f) }
    var started by remember { mutableStateOf(animScale <= 0f) }
    LaunchedEffect(Unit) {
        if (animScale > 0f) {
            delay((delayMs / animScale).toLong())
            started = true
            progress.animateTo(1f, tween((260 / animScale).toInt(), easing = FastOutSlowInEasing))
        }
    }
    if (!started) return
    val t = progress.value
    val pos = lerp(from, to, t)
    val scale = 0.75f + 0.25f * t
    Box(
        Modifier
            .centeredAt(pos, widthPx, widthPx * 1.4f)
            .alpha(alpha)
            .scaled(scale),
    ) {
        content(t >= 1f)
    }
}

// --------------------------------------------------------------------------- seats

@Composable
private fun Density.SeatView(table: TableUi, index: Int, seat: SeatUi, g: SeatGeom, geo: TableGeometry, animScale: Float) {
    val out = seat.status == SeatStatus.OUT
    val folded = seat.status == SeatStatus.FOLDED
    val acting = table.acting == seat.name && !table.showdown

    // Hole cards (dealt from the deck, swept away on a fold)
    if (seat.cards.isNotEmpty() && !out) {
        key(table.handNumber) {
            val foldT by animateFloatAsState(
                targetValue = if (folded && !seat.isHuman) 1f else 0f,
                animationSpec = if (animScale > 0f) tween((320 / animScale).toInt()) else snap(),
                label = "fold",
            )
            val nPlayers = table.seats.count { it.status != SeatStatus.OUT }
            val buttonIdx = table.seats.indexOfFirst { it.isButton }.coerceAtLeast(0)
            val dealOrder = ((index - buttonIdx - 1) % table.seats.size + table.seats.size) % table.seats.size
            val cwDp = g.cardWidthPx.toDp()
            seat.cards.forEachIndexed { j, card -> key(j) {
                val target = g.cardCenters.getOrElse(j) { g.cardCenters.last() }
                val swept = lerp(target, Offset(geo.cx, geo.cy), foldT * 0.6f)
                if (foldT < 0.99f) {
                    var lifted by remember { mutableStateOf(false) }
                    val lift by animateFloatAsState(if (lifted) -10.dp.toPx() else 0f, label = "lift")
                    FlyingCard(
                        from = geo.deck, to = swept + Offset(0f, lift), widthPx = g.cardWidthPx,
                        delayMs = (j * nPlayers + dealOrder) * 70, animScale = animScale,
                        alpha = if (seat.isHuman && folded) 0.35f else 1f - foldT,
                    ) {
                        PlayingCard(
                            card, faceUp = seat.showCards, width = cwDp, animScale = animScale,
                            modifier = if (seat.isHuman) Modifier.clickable(
                                interactionSource = remember { MutableInteractionSource() }, indication = null,
                            ) { lifted = !lifted } else Modifier,
                        )
                    }
                }
            } }
        }
    }

    // Name plate
    val winner = seat.won > 0 && table.showdown
    val border = when {
        acting -> pulsingColor(PokerColors.Gold, PokerColors.Orange) // only the acting seat animates
        winner -> PokerColors.Gold
        else -> Color(0xFF3A4048)
    }
    Box(
        Modifier
            .centeredAt(g.center, geo.plateW, geo.plateH)
            .size(geo.plateW.toDp(), geo.plateH.toDp())
            .background(if (out) Color(0xFF1A1D21) else Color(0xFF2A2F36), RoundedCornerShape(12.dp))
            .border(if (acting || winner) 2.5.dp else 1.dp, border, RoundedCornerShape(12.dp)),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            val nameColor = when {
                out || folded -> Color(0xFF6B7280)
                seat.isHuman -> PokerColors.Green
                else -> PokerColors.Text
            }
            Text(seat.name, color = nameColor, fontSize = 11.sp, fontWeight = FontWeight.Bold, maxLines = 1,
                lineHeight = 12.sp)
            Text(if (out) "busted" else fmt(seat.chips), color = if (out) Color(0xFF6B7280) else PokerColors.Gold,
                fontSize = 12.sp, fontWeight = FontWeight.Bold, lineHeight = 13.sp)
            val (status, statusColor) = when {
                seat.handLabel.isNotEmpty() -> seat.handLabel to (if (winner) PokerColors.Gold else PokerColors.Text)
                acting -> (if (seat.isHuman) "Your turn" else "thinking…") to PokerColors.Gold
                seat.status == SeatStatus.ALL_IN -> "ALL-IN" to PokerColors.Red
                folded -> "folded" to PokerColors.Muted
                seat.nickname.isNotEmpty() -> seat.nickname.removePrefix("The ") to PokerColors.Muted
                else -> "" to PokerColors.Muted
            }
            if (status.isNotEmpty()) {
                Text(status, color = statusColor, fontSize = 8.sp, fontWeight = FontWeight.Bold, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, lineHeight = 9.sp, modifier = Modifier.padding(horizontal = 4.dp))
            }
        }
    }

    // Blind and dealer markers
    val blind = if (seat.isSb) "SB" else if (seat.isBb) "BB" else ""
    if (blind.isNotEmpty() && !out) {
        Box(
            Modifier
                .centeredAt(g.center + Offset(-geo.plateW / 2 + 10.dp.toPx(), -geo.plateH / 2), 24.dp.toPx(), 16.dp.toPx())
                .size(24.dp, 16.dp)
                .background(PokerColors.Blue, RoundedCornerShape(8.dp)),
            contentAlignment = Alignment.Center,
        ) {
            Text(blind, color = Color.White, fontSize = 9.sp, fontWeight = FontWeight.Bold, lineHeight = 9.sp,
                style = TextStyle(platformStyle = PlatformTextStyle(includeFontPadding = false)))
        }
    }
    if (seat.isButton) {
        Box(
            Modifier.centeredAt(g.dealer, 18.dp.toPx(), 18.dp.toPx()).size(18.dp)
                .background(Color.White, CircleShape).border(1.dp, Color.Gray, CircleShape),
            contentAlignment = Alignment.Center,
        ) { Text("D", color = PokerColors.CardBlack, fontSize = 9.sp, fontWeight = FontWeight.Bold) }
    }

    // Winnings badge appears once the chips have arrived
    if (winner) {
        key(table.handNumber) {
            val badge = remember { Animatable(if (animScale > 0f) 0f else 1f) }
            LaunchedEffect(Unit) {
                if (animScale > 0f) {
                    delay((900 / animScale).toLong())
                    badge.animateTo(1f, tween(250))
                }
            }
            if (badge.value > 0f) {
                // Centred on the plate edge away from the hole cards, so it covers neither them nor the name
                val cardsAbove = g.cardCenters.first().y < g.center.y
                val badgeDy = if (cardsAbove) geo.plateH / 2 + 6.dp.toPx() else -geo.plateH / 2 - 6.dp.toPx()
                // Above the plate it keeps to the right, clear of the blind tag on the top-left corner
                Box(
                    Modifier
                        .centeredAt(g.center + Offset(0f, badgeDy), 90.dp.toPx(), 20.dp.toPx())
                        .size(90.dp, 20.dp),
                    contentAlignment = if (cardsAbove) Alignment.Center else Alignment.CenterEnd,
                ) {
                    Text(
                        "+${fmt(seat.won)}", color = PokerColors.CardBlack, fontSize = 11.sp, fontWeight = FontWeight.Bold,
                        modifier = Modifier
                            .scaled(badge.value)
                            .background(PokerColors.Gold, RoundedCornerShape(9.dp))
                            .padding(horizontal = 8.dp, vertical = 1.dp),
                    )
                }
            }
        }
    }

    // Bet chip: slides out from the plate, and into the pot when the street ends
    key(table.handNumber) {
        BetChip(
            amount = if (out) 0 else seat.bet,
            from = g.center, at = g.bet, pot = geo.potChip,
            allIn = seat.status == SeatStatus.ALL_IN, animScale = animScale,
        )
    }
}

/** A colour that pulses between [a] and [b]. Call it only while the pulse is wanted. */
@Composable
fun pulsingColor(a: Color, b: Color, periodMs: Int = 450): Color {
    val transition = rememberInfiniteTransition(label = "pulse")
    val color by transition.animateColor(a, b, infiniteRepeatable(tween(periodMs), RepeatMode.Reverse), label = "pulseColor")
    return color
}

@Composable
private fun Density.BetChip(amount: Int, from: Offset, at: Offset, pot: Offset, allIn: Boolean, animScale: Float) {
    val pos = remember { Animatable(from, Offset.VectorConverter) }
    var visible by remember { mutableStateOf(false) }
    var shown by remember { mutableIntStateOf(0) }
    var moving by remember { mutableStateOf(false) }
    LaunchedEffect(amount) {
        if (amount > 0) {
            shown = amount
            if (!visible) {
                pos.snapTo(from)
                visible = true
                if (animScale > 0f) {
                    moving = true
                    pos.animateTo(at, tween((260 / animScale).toInt()))
                    moving = false
                } else {
                    pos.snapTo(at)
                }
            } else {
                pos.snapTo(at)
            }
        } else if (visible) {
            if (animScale > 0f) {
                moving = true
                pos.animateTo(pot, tween((320 / animScale).toInt()))
                moving = false
            }
            visible = false
        }
    }
    if (!visible) return
    // At rest the chip follows the layout, so it stays with its seat when the table is resized
    val p = if (moving) pos.value else at
    Row(
        Modifier.offset { IntOffset((p.x - 8.dp.toPx()).roundToInt(), (p.y - 8.dp.toPx()).roundToInt()) },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Chip(if (allIn) PokerColors.Red else PokerColors.Blue, 16.dp)
        if (!moving) {
            Text(" ${fmt(shown)}", color = Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold,
                modifier = Modifier.background(Color(0x66000000), RoundedCornerShape(6.dp)).padding(horizontal = 3.dp))
        }
    }
}

/** At showdown, chips fly from the pot to each winner. */
@Composable
private fun Density.ShowdownChips(table: TableUi, geo: TableGeometry, animScale: Float) {
    if (!table.showdown || animScale <= 0f) return
    val winners = table.seats.withIndex().filter { it.value.won > 0 }
    if (winners.isEmpty()) return
    key(table.handNumber) {
        val progress = remember { Animatable(0f) }
        var potVisible by remember { mutableStateOf(true) }
        val reveals = table.seats.count { it.showCards && !it.isHuman && it.status != SeatStatus.FOLDED }
        LaunchedEffect(Unit) {
            delay(((reveals * 120 + 300) / animScale).toLong())
            potVisible = false
            progress.animateTo(1f, tween((550 / animScale).toInt(), easing = FastOutSlowInEasing))
        }
        if (potVisible) {
            Row(
                Modifier.offset { IntOffset(0, (geo.pot.y - 10.dp.toPx()).roundToInt()) }.alignCenterX(geo.w),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Chip(PokerColors.Gold, 16.dp)
                Text("  Pot ${fmt(table.potTotal)}", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
            }
        }
        val t = progress.value
        if (t > 0f && t < 1f) {
            for ((i, seat) in winners) {
                val target = geo.seat(i, seat.isHuman).center
                for (c in 0 until 3) {
                    val local = ((t - c * 0.12f) / 0.76f).coerceIn(0f, 1f)
                    if (local in 0.001f..0.999f) {
                        Chip(PokerColors.Gold, 14.dp, Modifier.centeredAt(lerp(geo.potChip, target, local),
                            14.dp.toPx(), 14.dp.toPx()))
                    }
                }
            }
        }
    }
}

