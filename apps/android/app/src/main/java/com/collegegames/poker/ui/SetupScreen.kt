package com.collegegames.poker.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.collegegames.poker.ai.Difficulty
import com.collegegames.poker.engine.Variant

@Composable
fun SetupScreen(settings: Settings, onChange: ((Settings) -> Settings) -> Unit, onStart: () -> Unit) {
    var attempted by remember { mutableStateOf(false) }
    val problems = settings.problems()
    Column(
        Modifier
            .fillMaxSize()
            .background(PokerColors.Bg)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Spacer(Modifier.height(12.dp))
        Text("♠ ♥  POKER  ♦ ♣", color = PokerColors.Gold, fontSize = 30.sp, fontWeight = FontWeight.Bold)
        Text("Texas Hold'em · Omaha · bots from Fish to Shark", color = PokerColors.Muted, fontSize = 13.sp)
        Spacer(Modifier.height(16.dp))

        Section("Game") {
            ChipRow(Variant.entries, settings.variant, { if (it == Variant.HOLDEM) "Hold'em · No-Limit" else "Omaha · Pot-Limit" }) { v ->
                onChange { s ->
                    val max = MAX_BOTS.getValue(v)
                    s.copy(variant = v, difficulties = s.difficulties.take(max))
                }
            }
        }
        Section("Your name") {
            OutlinedTextField(
                value = settings.playerName,
                onValueChange = { text -> onChange { it.copy(playerName = text.take(14)) } },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
        }
        Section("Chips") {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                NumberField("Starting stack", settings.startingStack, Modifier.weight(1.3f)) { v -> onChange { it.copy(startingStack = v) } }
                NumberField("Small blind", settings.smallBlind, Modifier.weight(1f)) { v -> onChange { it.copy(smallBlind = v) } }
                NumberField("Big blind", settings.bigBlind, Modifier.weight(1f)) { v -> onChange { it.copy(bigBlind = v) } }
            }
        }
        Section("Bots") {
            val max = MAX_BOTS.getValue(settings.variant)
            Row(verticalAlignment = Alignment.CenterVertically) {
                SmallButton("−", PokerColors.PanelLight) {
                    onChange { it.copy(difficulties = it.difficulties.dropLast(1).ifEmpty { it.difficulties }) }
                }
                Text("${settings.difficulties.size}", color = PokerColors.Text, fontSize = 18.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.padding(horizontal = 16.dp))
                SmallButton("+", PokerColors.PanelLight) {
                    onChange { if (it.difficulties.size < max) it.copy(difficulties = it.difficulties + Difficulty.MEDIUM) else it }
                }
                Spacer(Modifier.width(12.dp))
                Text("up to $max", color = PokerColors.Muted, fontSize = 12.sp)
            }
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("Set all:", color = PokerColors.Muted, fontSize = 12.sp)
                for ((d, color) in listOf(Difficulty.EASY to PokerColors.Green, Difficulty.MEDIUM to PokerColors.Blue,
                    Difficulty.HARD to PokerColors.Red)) {
                    SmallButton(d.label, color) { onChange { s -> s.copy(difficulties = s.difficulties.map { d }) } }
                }
            }
            settings.difficulties.forEachIndexed { i, d ->
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 4.dp)) {
                    Text(BOT_NAMES[i], color = PokerColors.Text, modifier = Modifier.width(56.dp))
                    ChipRow(Difficulty.entries, d, { it.label }) { nd ->
                        onChange { s -> s.copy(difficulties = s.difficulties.toMutableList().also { it[i] = nd }) }
                    }
                }
            }
            Text(
                Difficulty.entries.joinToString("\n") { "${it.label} — ${it.profile.nickname}: ${it.profile.description}" },
                color = PokerColors.Muted, fontSize = 11.sp, modifier = Modifier.padding(top = 6.dp),
            )
        }
        Section("Mode") {
            ChipRow(listOf(false, true), settings.tournament, { if (it) "Tournament" else "Cash game" }) { t ->
                onChange { it.copy(tournament = t) }
            }
            if (settings.tournament) {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 6.dp)) {
                    Text("Blinds double every", color = PokerColors.Muted, fontSize = 13.sp)
                    Spacer(Modifier.width(8.dp))
                    SmallButton("−", PokerColors.PanelLight) { onChange { it.copy(blindInterval = maxOf(1, it.blindInterval - 1)) } }
                    Text("${settings.blindInterval}", color = PokerColors.Text, fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 12.dp))
                    SmallButton("+", PokerColors.PanelLight) { onChange { it.copy(blindInterval = minOf(100, it.blindInterval + 1)) } }
                    Text("  hands", color = PokerColors.Muted, fontSize = 13.sp)
                }
            } else {
                Text("Fixed blinds. Leave whenever you like.", color = PokerColors.Muted, fontSize = 12.sp,
                    modifier = Modifier.padding(top = 4.dp))
            }
        }
        Section("Bot speed") {
            ChipRow(BotSpeed.entries, settings.speed, { it.label }) { sp -> onChange { it.copy(speed = sp) } }
        }
        Section("Extras") {
            ToggleRow("Coach tips (win chance, pot odds, hints)", settings.coach) { v -> onChange { it.copy(coach = v) } }
            ToggleRow("Animations", settings.animations) { v -> onChange { it.copy(animations = v) } }
        }

        if (attempted && problems.isNotEmpty()) {
            problems.forEach { Text(it, color = PokerColors.Red, fontSize = 13.sp) }
        }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = { attempted = true; if (problems.isEmpty()) onStart() },
            colors = ButtonDefaults.buttonColors(containerColor = PokerColors.Green, contentColor = PokerColors.Text),
            shape = RoundedCornerShape(10.dp),
            modifier = Modifier.fillMaxWidth().height(54.dp),
        ) { Text("Deal me in  ▶", fontSize = 18.sp, fontWeight = FontWeight.Bold) }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .padding(bottom = 10.dp)
            .background(PokerColors.Panel, RoundedCornerShape(12.dp))
            .padding(12.dp),
    ) {
        Text(title, color = PokerColors.Text, fontWeight = FontWeight.Bold, fontSize = 14.sp)
        Spacer(Modifier.height(6.dp))
        content()
    }
}

@Composable
private fun <T> ChipRow(options: List<T>, selected: T, label: (T) -> String, onSelect: (T) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        for (option in options) {
            FilterChip(
                selected = option == selected,
                onClick = { onSelect(option) },
                label = { Text(label(option), fontSize = 12.sp) },
                colors = FilterChipDefaults.filterChipColors(
                    selectedContainerColor = PokerColors.Gold,
                    selectedLabelColor = PokerColors.CardBlack,
                    labelColor = PokerColors.Text,
                ),
            )
        }
    }
}

@Composable
private fun NumberField(label: String, value: Int, modifier: Modifier, onValue: (Int) -> Unit) {
    var text by remember(value) { mutableStateOf(value.toString()) }
    OutlinedTextField(
        value = text,
        onValueChange = { t ->
            text = t.filter(Char::isDigit).take(7)
            onValue(text.toIntOrNull() ?: 0)
        },
        label = { Text(label, fontSize = 11.sp) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
        modifier = modifier,
    )
}

@Composable
private fun ToggleRow(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Text(label, color = PokerColors.Text, fontSize = 13.sp, modifier = Modifier.weight(1f))
        Switch(checked, onChange, colors = SwitchDefaults.colors(checkedTrackColor = PokerColors.Gold,
            checkedThumbColor = PokerColors.CardBlack))
    }
}
