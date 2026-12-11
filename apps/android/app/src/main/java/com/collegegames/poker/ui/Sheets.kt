package com.collegegames.poker.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.collegegames.poker.engine.HandEvaluator
import com.collegegames.poker.engine.PlayerStats
import com.collegegames.poker.engine.Street

private fun logColor(kind: LogKind): Color = when (kind) {
    LogKind.FOLD -> PokerColors.Muted
    LogKind.RAISE -> PokerColors.Gold
    LogKind.WIN, LogKind.GOOD -> PokerColors.Green
    LogKind.INFO -> PokerColors.SkyBlue
    LogKind.BAD -> PokerColors.Red
    LogKind.STREET -> PokerColors.Lilac
    LogKind.HAND -> PokerColors.Gold
    LogKind.ACTION -> PokerColors.Text
}

@Composable
private fun SheetTitle(text: String, subtitle: String = "") {
    Text(text, color = PokerColors.Gold, fontSize = 20.sp, fontWeight = FontWeight.Bold)
    if (subtitle.isNotEmpty()) Text(subtitle, color = PokerColors.Muted, fontSize = 12.sp)
    Spacer(Modifier.height(8.dp))
}

@Composable
fun LogSheet(lines: List<LogLine>) {
    val listState = rememberLazyListState()
    LaunchedEffect(lines.size) { if (lines.isNotEmpty()) listState.scrollToItem(lines.size - 1) }
    Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
        SheetTitle("Hand history")
        LazyColumn(state = listState, modifier = Modifier.heightIn(max = 520.dp)) {
            items(lines) { line ->
                val bold = line.kind == LogKind.HAND || line.kind == LogKind.WIN
                Text(line.text, color = logColor(line.kind), fontSize = 13.sp,
                    fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal,
                    modifier = Modifier.padding(vertical = 2.dp))
            }
        }
    }
}

@Composable
fun StatsSheet(stats: List<PlayerStats>, summary: Pair<Int, Int>, humanName: String) {
    Column(Modifier.padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
        SheetTitle("Session stats", "${summary.first} hands played  ·  biggest pot ${fmt(summary.second)}")
        if (stats.isEmpty()) {
            Text("Stats appear after the first hand.", color = PokerColors.Muted)
            return
        }
        val columns = listOf("Player" to 76.dp, "Style" to 118.dp, "Hands" to 50.dp, "Won" to 44.dp, "Win %" to 52.dp,
            "VPIP" to 48.dp, "PFR" to 46.dp, "AF" to 40.dp, "Showdowns" to 78.dp, "Biggest" to 64.dp, "Net" to 64.dp)
        Column(Modifier.horizontalScroll(rememberScrollState())) {
            StatsRow(columns.map { it.first }, columns.map { it.second }, PokerColors.Text, header = true)
            HorizontalDivider(color = PokerColors.PanelLight)
            for (st in stats) {
                val af = if (st.aggression.isInfinite()) "∞" else String.format(java.util.Locale.US, "%.1f", st.aggression)
                val color = when {
                    st.net > 0 -> PokerColors.Green
                    st.net < 0 -> Color(0xFFFF8A8A)
                    else -> PokerColors.Text
                }
                StatsRow(
                    listOf(st.name, st.style, "${st.hands}", "${st.handsWon}", "${st.winRate.toInt()}%", "${st.vpip.toInt()}%",
                        "${st.pfr.toInt()}%", af, "${st.showdownsWon}/${st.showdowns}", fmt(st.biggestPot), signed(st.net)),
                    columns.map { it.second }, color, bold = st.name == humanName,
                )
            }
        }
        Spacer(Modifier.height(10.dp))
        Text(
            "VPIP = how often a player puts chips in before the flop by choice. PFR = how often they raise before " +
                "the flop. AF (aggression) = bets and raises per call; above 1.5 is aggressive. Showdowns = won / reached.",
            color = PokerColors.Muted, fontSize = 11.sp,
        )
    }
}

@Composable
private fun StatsRow(cells: List<String>, widths: List<Dp>, color: Color, header: Boolean = false, bold: Boolean = false) {
    Row(Modifier.padding(vertical = 5.dp)) {
        cells.forEachIndexed { i, cell ->
            Text(
                cell, color = if (header) PokerColors.Muted else color, fontSize = 12.sp, maxLines = 1,
                fontWeight = if (header || bold) FontWeight.Bold else FontWeight.Normal,
                textAlign = if (i <= 1) TextAlign.Start else TextAlign.End,
                modifier = Modifier.width(widths[i]).padding(horizontal = 3.dp),
            )
        }
    }
}

@Composable
fun ReviewSheet(review: HandReview?, humanName: String) {
    Column(
        Modifier
            .padding(horizontal = 16.dp)
            .padding(bottom = 24.dp)
            .verticalScroll(rememberScrollState()),
    ) {
        if (review == null) {
            SheetTitle("Hand review")
            Text("Finish a hand first — then you can review it here.", color = PokerColors.Muted)
            return
        }
        SheetTitle("Hand #${review.handNumber} review")
        Column(
            Modifier.fillMaxWidth().background(PokerColors.Felt, RoundedCornerShape(12.dp)).padding(12.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Board", color = Color(0xFFD7F0DF), fontWeight = FontWeight.Bold, modifier = Modifier.width(64.dp))
                for (i in 0 until 5) {
                    if (i < review.board.size) CardFace(review.board[i], 34.dp) else EmptySlot(34.dp)
                    Spacer(Modifier.width(4.dp))
                }
            }
            val foldedOn = review.actions.filter { it.kind == "fold" }.associate { it.player to it.street }
            for (name in review.players) {
                HorizontalDivider(color = PokerColors.FeltLine, modifier = Modifier.padding(vertical = 8.dp))
                val hole = review.holeCards[name].orEmpty()
                val mine = review.actions.filter { it.player == name }
                val won = review.winnings[name] ?: 0
                val net = won - (mine.filter { it.kind != "refund" }.sumOf { it.amount } -
                    mine.filter { it.kind == "refund" }.sumOf { it.amount })
                val (outcome, outcomeColor) = when {
                    won > 0 -> ("won ${fmt(won)}" + (review.descriptions[name]?.let { " with $it" } ?: "")) to PokerColors.Gold
                    name in foldedOn -> "folded ${streetPhrase(foldedOn.getValue(name))}" to Color(0xFFCFD8D3)
                    else -> "lost with ${review.descriptions[name] ?: "—"}" to Color(0xFFFFB4B4)
                }
                val would = if (name in foldedOn && review.board.size >= 3 && hole.isNotEmpty()) {
                    val score = if (review.isOmaha) HandEvaluator.evaluateOmaha(hole, review.board)
                    else HandEvaluator.evaluate(hole + review.board)
                    HandEvaluator.handName(score)
                } else ""
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(name, fontWeight = FontWeight.Bold, fontSize = 14.sp, maxLines = 1,
                        color = when {
                            won > 0 -> PokerColors.Gold
                            name == humanName -> PokerColors.Green
                            else -> Color.White
                        },
                        modifier = Modifier.width(64.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy((-8).dp), modifier = Modifier.width(96.dp)) {
                        hole.forEach { CardFace(it, if (hole.size > 2) 26.dp else 32.dp) }
                    }
                    Column(Modifier.padding(start = 8.dp)) {
                        Text(outcome, color = outcomeColor, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                        Text(
                            buildAnnotatedString {
                                withStyle(SpanStyle(color = if (net > 0) PokerColors.Green else if (net < 0) Color(0xFFFF8A8A) else Color(0xFFCFD8D3))) {
                                    append("net ${signed(net)}")
                                }
                                if (would.isNotEmpty()) {
                                    withStyle(SpanStyle(color = Color(0xFFA7C4B1), fontStyle = FontStyle.Italic)) {
                                        append("   would have had $would")
                                    }
                                }
                            },
                            fontSize = 11.sp,
                        )
                    }
                }
            }
        }
        Spacer(Modifier.height(12.dp))
        val boardAt = mapOf(Street.PREFLOP to 0, Street.FLOP to 3, Street.TURN to 4, Street.RIVER to 5)
        var street: Street? = null
        for (a in review.actions) {
            if (a.street != street) {
                street = a.street
                val shown = review.board.take(boardAt.getValue(a.street)).joinToString(" ")
                Text("${a.street.label.uppercase()}  $shown", color = PokerColors.Lilac, fontWeight = FontWeight.Bold,
                    fontSize = 13.sp, modifier = Modifier.padding(top = 6.dp))
            }
            val color = when (a.kind) {
                "fold" -> PokerColors.Muted
                "bet", "raise" -> PokerColors.Gold
                else -> PokerColors.Text
            }
            Text(
                buildAnnotatedString {
                    withStyle(SpanStyle(color = if (a.player == humanName) PokerColors.Green else color)) { append(a.player) }
                    withStyle(SpanStyle(color = color)) { append(" ${describeRecord(a)}") }
                },
                fontSize = 13.sp, modifier = Modifier.padding(start = 12.dp, top = 1.dp),
            )
        }
    }
}

private fun streetPhrase(street: Street) = when (street) {
    Street.PREFLOP -> "before the flop"
    Street.FLOP -> "on the flop"
    Street.TURN -> "on the turn"
    Street.RIVER -> "on the river"
}

@Composable
fun GameOverDialog(phase: Phase.GameOver, onStats: () -> Unit, onPlayAgain: () -> Unit) {
    AlertDialog(
        onDismissRequest = {},
        title = { Text("Final standings", color = PokerColors.Gold, fontWeight = FontWeight.Bold) },
        text = {
            Column {
                Text("${phase.hands} hands played", color = PokerColors.Muted, fontSize = 12.sp)
                Spacer(Modifier.height(8.dp))
                for (s in phase.standings) {
                    Row(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                        Text(s.name, color = PokerColors.Text, modifier = Modifier.weight(1f))
                        Text(fmt(s.chips), color = PokerColors.Text, modifier = Modifier.width(72.dp), textAlign = TextAlign.End)
                        Text(signed(s.profit), modifier = Modifier.width(72.dp), textAlign = TextAlign.End,
                            color = if (s.profit > 0) PokerColors.Green else if (s.profit < 0) PokerColors.Red else PokerColors.Text)
                    }
                }
            }
        },
        confirmButton = { TextButton(onPlayAgain) { Text("Play again") } },
        dismissButton = { TextButton(onStats) { Text("Session stats") } },
    )
}
