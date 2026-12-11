package com.collegegames.poker.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle

private enum class Sheet { LOG, STATS, REVIEW }

@Composable
fun PokerApp(vm: PokerViewModel) {
    val inGame by vm.inGame.collectAsStateWithLifecycle()
    val settings by vm.settings.collectAsStateWithLifecycle()
    Box(Modifier.fillMaxSize().background(PokerColors.Bg).systemBarsPadding()) {
        if (inGame) TableScreen(vm) else SetupScreen(settings, vm::updateSettings, vm::start)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TableScreen(vm: PokerViewModel) {
    val table by vm.table.collectAsStateWithLifecycle()
    val prompt by vm.prompt.collectAsStateWithLifecycle()
    val phase by vm.phase.collectAsStateWithLifecycle()
    val log by vm.log.collectAsStateWithLifecycle()
    val stats by vm.stats.collectAsStateWithLifecycle()
    val summary by vm.statsSummary.collectAsStateWithLifecycle()
    val lastHand by vm.lastHand.collectAsStateWithLifecycle()
    val coachOn by vm.coachOn.collectAsStateWithLifecycle()
    val animationsOn by vm.animationsOn.collectAsStateWithLifecycle()
    val settings by vm.settings.collectAsStateWithLifecycle()

    var sheet by remember { mutableStateOf<Sheet?>(null) }
    var menuOpen by remember { mutableStateOf(false) }
    var confirmLeave by remember { mutableStateOf(false) }
    val humanName = settings.playerName.trim()
    val animScale = if (animationsOn) settings.speed.animScale else 0f

    BackHandler { if (phase is Phase.GameOver) vm.backToSetup() else confirmLeave = true }

    Column(Modifier.fillMaxSize()) {
        // Top bar
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(table?.title ?: "${settings.variant.title} · ${settings.variant.bettingLabel}",
                    color = PokerColors.Gold, fontWeight = FontWeight.Bold, fontSize = 15.sp, maxLines = 1)
                table?.let {
                    Text("Hand #${it.handNumber}  ·  Blinds ${fmt(it.smallBlind)}/${fmt(it.bigBlind)}",
                        color = PokerColors.Muted, fontSize = 11.sp)
                }
            }
            SmallButton("Log", PokerColors.PanelLight) { sheet = Sheet.LOG }
            Spacer(Modifier.width(4.dp))
            SmallButton("Stats", PokerColors.PanelLight) { sheet = Sheet.STATS }
            Spacer(Modifier.width(4.dp))
            SmallButton("Review", PokerColors.PanelLight) { sheet = Sheet.REVIEW }
            Spacer(Modifier.width(4.dp))
            Box {
                SmallButton("⋮", PokerColors.PanelLight) { menuOpen = true }
                DropdownMenu(menuOpen, onDismissRequest = { menuOpen = false }) {
                    DropdownMenuItem(
                        text = { Text("Coach: ${if (coachOn) "on" else "off"}") },
                        onClick = { vm.toggleCoach() },
                    )
                    DropdownMenuItem(
                        text = { Text("Animations: ${if (animationsOn) "on" else "off"}") },
                        onClick = { vm.toggleAnimations() },
                    )
                    DropdownMenuItem(
                        text = { Text("Leave table") },
                        onClick = { menuOpen = false; confirmLeave = true },
                    )
                }
            }
        }

        TableView(table, animScale, Modifier.weight(1f).fillMaxWidth())

        BottomPanel(
            table = table,
            prompt = prompt,
            phase = phase,
            coachOn = coachOn,
            onAct = vm::act,
            onNext = vm::nextHand,
            onReview = { sheet = Sheet.REVIEW },
            onLeave = { confirmLeave = true },
        )
    }

    sheet?.let { current ->
        ModalBottomSheet(
            onDismissRequest = { sheet = null },
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = current != Sheet.LOG),
            containerColor = PokerColors.Panel,
        ) {
            when (current) {
                Sheet.LOG -> LogSheet(log)
                Sheet.STATS -> StatsSheet(stats, summary, humanName)
                Sheet.REVIEW -> ReviewSheet(lastHand, humanName)
            }
        }
    }

    if (confirmLeave) {
        AlertDialog(
            onDismissRequest = { confirmLeave = false },
            title = { Text("Leave table?") },
            text = { Text("Your current hand will be folded and the session will end.") },
            confirmButton = { TextButton({ confirmLeave = false; vm.leaveTable() }) { Text("Leave") } },
            dismissButton = { TextButton({ confirmLeave = false }) { Text("Stay") } },
        )
    }

    (phase as? Phase.GameOver)?.let { over ->
        if (sheet == null) {
            GameOverDialog(over, onStats = { sheet = Sheet.STATS }, onPlayAgain = vm::backToSetup)
        }
    }
}
