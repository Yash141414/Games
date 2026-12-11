package com.collegegames.poker.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.collegegames.poker.ai.Advice
import com.collegegames.poker.engine.Action
import com.collegegames.poker.engine.Decision
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

@Composable
fun BottomPanel(
    table: TableUi?,
    prompt: PromptUi?,
    phase: Phase,
    coachOn: Boolean,
    onAct: (Decision) -> Unit,
    onNext: () -> Unit,
    onReview: () -> Unit,
    onLeave: () -> Unit,
) {
    // Collapsed by default so the table keeps its height; remembered between turns
    var coachExpanded by rememberSaveable { mutableStateOf(false) }
    Column(
        Modifier
            .fillMaxWidth()
            .background(PokerColors.Panel)
            .padding(horizontal = 12.dp, vertical = 8.dp),
    ) {
        when {
            phase is Phase.Between -> BetweenBar(phase, onNext, onReview, onLeave)
            prompt != null -> {
                var hintShown by remember(prompt) { mutableStateOf(false) }
                CoachCard(prompt, coachOn, coachExpanded, { coachExpanded = !coachExpanded }, hintShown) { hintShown = true }
                ActionBar(prompt, table, if (hintShown && coachOn) prompt.advice else null, onAct)
            }
            else -> {
                Text("Waiting for the other players…", color = PokerColors.Muted, fontSize = 13.sp,
                    modifier = Modifier.padding(vertical = 6.dp))
                CoachCard(null, coachOn, coachExpanded, { coachExpanded = !coachExpanded }, hintShown = false) {}
            }
        }
    }
}

// --------------------------------------------------------------------------- coach

@Composable
private fun CoachCard(
    prompt: PromptUi?,
    coachOn: Boolean,
    expanded: Boolean,
    onToggle: () -> Unit,
    hintShown: Boolean,
    onHint: () -> Unit,
) {
    val advice = prompt?.advice
    Column(
        Modifier
            .fillMaxWidth()
            .padding(bottom = 6.dp)
            .background(PokerColors.Bg, RoundedCornerShape(10.dp))
            .padding(10.dp),
    ) {
        Row(Modifier.fillMaxWidth().clickable(onClick = onToggle), verticalAlignment = Alignment.CenterVertically) {
            Text("COACH", color = PokerColors.Muted, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.weight(1f))
            if (advice != null && coachOn) {
                val good = if (advice.needed > 0) advice.equity >= advice.needed else advice.equity >= 0.35
                Text("Win ~${(advice.equity * 100).roundToInt()}%", color = if (good) PokerColors.Green else PokerColors.Red,
                    fontSize = 12.sp, fontWeight = FontWeight.Bold)
                if (advice.needed > 0) {
                    Text("  ·  need ${(advice.needed * 100).roundToInt()}%", color = PokerColors.Muted, fontSize = 12.sp)
                }
                Spacer(Modifier.width(8.dp))
            }
            Text(if (expanded) "▾" else "▸", color = PokerColors.Muted, fontSize = 12.sp)
        }
        AnimatedVisibility(expanded, enter = expandVertically(), exit = shrinkVertically()) {
            Column(Modifier.padding(top = 6.dp)) {
                when {
                    !coachOn -> Text("The coach is switched off. Turn it on from the ⋮ menu.", color = PokerColors.Muted,
                        fontSize = 12.sp)
                    advice == null -> Text(
                        if (prompt == null) "The coach will weigh in on your turn." else "The coach joins in from your next decision.",
                        color = PokerColors.Muted, fontSize = 12.sp,
                    )
                    else -> AdviceBody(advice, hintShown, onHint)
                }
            }
        }
    }
}

@Composable
private fun AdviceBody(advice: Advice, hintShown: Boolean, onHint: () -> Unit) {
    val good = if (advice.needed > 0) advice.equity >= advice.needed else advice.equity >= 0.35
    val barColor = if (good) PokerColors.Green else PokerColors.Red
    Canvas(Modifier.fillMaxWidth().height(14.dp)) {
        val r = 4.dp.toPx()
        drawRoundRect(PokerColors.PanelLight, size = size, cornerRadius = androidx.compose.ui.geometry.CornerRadius(r))
        drawRoundRect(barColor, size = Size(size.width * advice.equity.toFloat().coerceIn(0.01f, 1f), size.height),
            cornerRadius = androidx.compose.ui.geometry.CornerRadius(r))
        if (advice.needed > 0) {
            val x = size.width * advice.needed.toFloat()
            drawLine(Color.White, Offset(x, -2f), Offset(x, size.height + 2f), strokeWidth = 2.dp.toPx())
        }
    }
    if (advice.needed > 0) {
        Text("need ${(advice.needed * 100).roundToInt()}% to call", color = PokerColors.Muted, fontSize = 10.sp,
            modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.End)
    }
    Text(advice.verdict, color = PokerColors.Text, fontSize = 12.sp, modifier = Modifier.padding(top = 2.dp))
    if (advice.startingHand.isNotEmpty()) {
        Text(advice.startingHand, color = PokerColors.Muted, fontSize = 11.sp)
    }
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 4.dp)) {
        SmallButton(if (hintShown) "Hint shown" else "Hint", PokerColors.Blue, onHint)
        if (hintShown) {
            Text(advice.hintText, color = PokerColors.Gold, fontSize = 12.sp, fontWeight = FontWeight.Bold,
                modifier = Modifier.padding(start = 8.dp))
        }
    }
}

// --------------------------------------------------------------------------- actions

@Composable
private fun ActionBar(prompt: PromptUi, table: TableUi?, hint: Advice?, onAct: (Decision) -> Unit) {
    val s = prompt.state
    val haptics = LocalHapticFeedback.current
    LaunchedEffect(prompt) { haptics.performHapticFeedback(HapticFeedbackType.LongPress) }
    val low = minOf(s.minRaiseTo, s.maxRaiseTo)
    var raise by remember(prompt) { mutableIntStateOf(low) }
    var confirmFold by remember { mutableStateOf(false) }
    LaunchedEffect(hint) {
        if (hint != null && hint.hint.action == Action.RAISE && s.canRaise) raise = hint.hint.amount.coerceIn(low, s.maxRaiseTo)
    }
    val highlight = hint?.hint?.action

    val info = buildList {
        add("Pot ${fmt(s.pot)}")
        if (s.toCall > 0) add("To call ${fmt(s.toCall)}")
        add("Stack ${fmt(s.stack)}")
        table?.yourHand?.takeIf { it.isNotEmpty() }?.let { add(it) }
    }.joinToString("  ·  ")
    Text("Your turn  ·  $info", color = PokerColors.Text, fontSize = 12.sp, modifier = Modifier.padding(bottom = 6.dp))

    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
        ActionButton("Fold", PokerColors.Red, Modifier.weight(1f), highlight == Action.FOLD) {
            if (s.toCall == 0) confirmFold = true else onAct(Decision(Action.FOLD))
        }
        val callLabel = when {
            s.toCall == 0 -> "Check"
            s.toCall >= s.stack -> "Call all-in ${fmt(s.toCall)}"
            else -> "Call ${fmt(s.toCall)}"
        }
        ActionButton(callLabel, PokerColors.Green, Modifier.weight(1.4f),
            highlight == Action.CALL || highlight == Action.CHECK) {
            onAct(Decision(if (s.toCall == 0) Action.CHECK else Action.CALL))
        }
        val allInLabel = if (s.isOmaha && s.maxRaiseTo < s.allInTotal) "Pot ${fmt(s.maxRaiseTo)}" else "All-in ${fmt(s.allInTotal)}"
        ActionButton(allInLabel, PokerColors.Purple, Modifier.weight(1.4f), highlight == Action.ALL_IN, enabled = s.canRaise) {
            onAct(Decision(Action.ALL_IN))
        }
    }

    if (s.canRaise) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().padding(top = 6.dp)) {
            SmallButton("Min", PokerColors.PanelLight) { raise = low }
            Spacer(Modifier.width(4.dp))
            SmallButton("½ Pot", PokerColors.PanelLight) {
                raise = (s.currentBet + (s.pot + s.toCall) / 2).coerceIn(low, s.maxRaiseTo)
            }
            Spacer(Modifier.width(4.dp))
            SmallButton("Pot", PokerColors.PanelLight) { raise = (s.currentBet + s.pot + s.toCall).coerceIn(low, s.maxRaiseTo) }
            Spacer(Modifier.weight(1f))
            SmallButton("−", PokerColors.PanelLight) { raise = (raise - s.bigBlind).coerceIn(low, s.maxRaiseTo) }
            Text(fmt(raise), color = PokerColors.Text, fontWeight = FontWeight.Bold, fontSize = 14.sp,
                textAlign = TextAlign.Center, modifier = Modifier.width(64.dp))
            SmallButton("+", PokerColors.PanelLight) { raise = (raise + s.bigBlind).coerceIn(low, s.maxRaiseTo) }
        }
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
            Slider(
                value = raise.toFloat(),
                onValueChange = { raise = it.roundToInt().coerceIn(low, s.maxRaiseTo) },
                valueRange = low.toFloat()..maxOf(low, s.maxRaiseTo).toFloat(),
                enabled = s.maxRaiseTo > low,
                colors = SliderDefaults.colors(thumbColor = PokerColors.Gold, activeTrackColor = PokerColors.Gold,
                    inactiveTrackColor = PokerColors.PanelLight),
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            val word = if (s.currentBet == 0) "Bet" else "Raise to"
            ActionButton("$word ${fmt(raise)}", PokerColors.Gold, Modifier.width(140.dp), highlight == Action.RAISE,
                textColor = PokerColors.CardBlack) {
                onAct(if (raise >= s.allInTotal) Decision(Action.ALL_IN) else Decision(Action.RAISE, raise))
            }
        }
    }

    if (confirmFold) {
        AlertDialog(
            onDismissRequest = { confirmFold = false },
            title = { Text("Fold?") },
            text = { Text("You can check for free. Fold anyway?") },
            confirmButton = { TextButton({ confirmFold = false; onAct(Decision(Action.FOLD)) }) { Text("Fold") } },
            dismissButton = { TextButton({ confirmFold = false }) { Text("Keep playing") } },
        )
    }
}

@Composable
private fun BetweenBar(phase: Phase.Between, onNext: () -> Unit, onReview: () -> Unit, onLeave: () -> Unit) {
    if (phase.youWon > 0) {
        Text("You won ${fmt(phase.youWon)} this hand!", color = PokerColors.Green, fontWeight = FontWeight.Bold, fontSize = 14.sp)
    }
    for (line in phase.lines) {
        Text(line, color = PokerColors.Gold, fontSize = 12.sp, fontWeight = FontWeight.Bold)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth().padding(top = 8.dp)) {
        ActionButton(if (phase.final) "See results ▶" else "Next hand ▶", PokerColors.Green, Modifier.weight(1.4f), onClick = onNext)
        ActionButton("Review", PokerColors.Blue, Modifier.weight(1f), onClick = onReview)
        if (!phase.final) ActionButton("Leave", PokerColors.PanelLight, Modifier.weight(1f), onClick = onLeave)
    }
}

@Composable
fun ActionButton(
    label: String,
    color: Color,
    modifier: Modifier = Modifier,
    highlighted: Boolean = false,
    enabled: Boolean = true,
    textColor: Color = Color.White,
    onClick: () -> Unit,
) {
    var highlightOn by remember(highlighted) { mutableStateOf(highlighted) }
    LaunchedEffect(highlighted) {
        if (highlighted) {
            delay(2500)
            highlightOn = false
        }
    }
    Button(
        onClick = onClick,
        enabled = enabled,
        colors = ButtonDefaults.buttonColors(containerColor = color, contentColor = textColor,
            disabledContainerColor = color.copy(alpha = 0.35f), disabledContentColor = textColor.copy(alpha = 0.5f)),
        shape = RoundedCornerShape(8.dp),
        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 10.dp),
        // The glow only animates while this button is the coach's suggestion
        modifier = modifier.then(
            if (highlightOn) Modifier.border(3.dp, pulsingColor(PokerColors.Gold, Color.White, 350), RoundedCornerShape(8.dp))
            else Modifier
        ),
    ) {
        Text(label, fontWeight = FontWeight.Bold, fontSize = 13.sp, maxLines = 1, textAlign = TextAlign.Center)
    }
}

@Composable
fun SmallButton(label: String, color: Color, onClick: () -> Unit) {
    Text(
        label, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold,
        modifier = Modifier
            .background(color, RoundedCornerShape(6.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 10.dp, vertical = 6.dp),
    )
}
