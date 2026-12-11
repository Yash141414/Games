package com.collegegames.poker.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

object PokerColors {
    val Bg = Color(0xFF14181D)
    val Panel = Color(0xFF1D232A)
    val PanelLight = Color(0xFF2B333D)
    val Text = Color(0xFFE8EAED)
    val Muted = Color(0xFF8B949E)
    val Felt = Color(0xFF1D6E3F)
    val FeltDark = Color(0xFF134D2B)
    val FeltLine = Color(0xFF2A8A52)
    val Rail = Color(0xFF5B3A1F)
    val RailDark = Color(0xFF3A2410)
    val Gold = Color(0xFFF5C542)
    val Orange = Color(0xFFFF9F43)
    val Red = Color(0xFFD64545)
    val Green = Color(0xFF3FB768)
    val Blue = Color(0xFF3D7BE0)
    val Purple = Color(0xFF8E5BD6)
    val Lilac = Color(0xFFC9A0FF)
    val SkyBlue = Color(0xFF7FB3FF)
    val CardRed = Color(0xFFD32F2F)
    val CardBlack = Color(0xFF1B1B1B)
    val CardBack = Color(0xFF27489A)
    val CardBackInner = Color(0xFF2F58B8)
    val CardBackLine = Color(0xFF9BB3E8)
}

@Composable
fun PokerTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = PokerColors.Gold,
            onPrimary = PokerColors.CardBlack,
            secondary = PokerColors.Green,
            background = PokerColors.Bg,
            onBackground = PokerColors.Text,
            surface = PokerColors.Panel,
            onSurface = PokerColors.Text,
            surfaceVariant = PokerColors.PanelLight,
            onSurfaceVariant = PokerColors.Muted,
            surfaceContainerLow = PokerColors.Panel,
            surfaceContainer = PokerColors.Panel,
            surfaceContainerHigh = PokerColors.PanelLight,
        ),
        content = content,
    )
}
