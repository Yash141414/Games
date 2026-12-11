package com.collegegames.poker.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.collegegames.poker.engine.Card

/**
 * A playing card that flips (rotates around the vertical axis) whenever
 * [faceUp] changes. A null [card] always shows its back.
 */
@Composable
fun PlayingCard(card: Card?, faceUp: Boolean, width: Dp, animScale: Float, modifier: Modifier = Modifier) {
    val showFace = faceUp && card != null
    val rotation by animateFloatAsState(
        targetValue = if (showFace) 0f else 180f,
        animationSpec = if (animScale > 0f) tween((300 / animScale).toInt()) else snap(),
        label = "flip",
    )
    Box(
        modifier
            .size(width, width * 1.4f)
            .graphicsLayer {
                rotationY = rotation
                cameraDistance = 14f * density
            },
    ) {
        if (rotation <= 90f && card != null) {
            CardFace(card, width)
        } else {
            CardBack(width, Modifier.graphicsLayer { rotationY = 180f })
        }
    }
}

@Composable
fun CardFace(card: Card, width: Dp, modifier: Modifier = Modifier) {
    val color = if (card.suit.isRed) PokerColors.CardRed else PokerColors.CardBlack
    val shape = RoundedCornerShape(width * 0.12f)
    val w = width.value
    Box(
        modifier
            .size(width, width * 1.4f)
            .shadow(3.dp, shape)
            .background(Color(0xFFFBFBF8), shape)
            .border(1.dp, Color(0xFFB9B9B2), shape),
    ) {
        Column(Modifier.padding(start = (w * 0.08f).dp, top = (w * 0.03f).dp)) {
            Text(card.faceLabel, color = color, fontWeight = FontWeight.Bold, fontSize = (w * 0.30f).sp,
                lineHeight = (w * 0.32f).sp)
            Text(card.suit.symbol, color = color, fontSize = (w * 0.24f).sp, lineHeight = (w * 0.26f).sp)
        }
        Text(
            card.suit.symbol, color = color, fontSize = (w * 0.52f).sp,
            modifier = Modifier.align(Alignment.Center).padding(start = (w * 0.12f).dp, top = (w * 0.22f).dp),
        )
    }
}

@Composable
fun CardBack(width: Dp, modifier: Modifier = Modifier) {
    val shape = RoundedCornerShape(width * 0.12f)
    Box(
        modifier
            .size(width, width * 1.4f)
            .shadow(3.dp, shape)
            .background(PokerColors.CardBack, shape)
            .border(1.5.dp, Color.White, shape)
            .padding(width * 0.1f),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier
                .fillMaxSize()
                .background(PokerColors.CardBackInner, RoundedCornerShape(width * 0.07f))
                .border(1.dp, PokerColors.CardBackLine, RoundedCornerShape(width * 0.07f)),
            contentAlignment = Alignment.Center,
        ) {
            if (width >= 20.dp) Text("♠", color = PokerColors.CardBackLine, fontSize = (width.value * 0.38f).sp)
        }
    }
}

/** An empty board slot, drawn as a dashed outline. */
@Composable
fun EmptySlot(width: Dp, modifier: Modifier = Modifier) {
    Box(
        modifier
            .size(width, width * 1.4f)
            .border(1.dp, PokerColors.FeltLine, RoundedCornerShape(width * 0.12f)),
    )
}

@Composable
fun Chip(color: Color, size: Dp = 14.dp, modifier: Modifier = Modifier) {
    Box(
        modifier
            .size(size)
            .background(color, CircleShape)
            .border(2.dp, Color.White, CircleShape)
            .padding(size * 0.25f)
            .border(1.dp, Color.White.copy(alpha = 0.7f), CircleShape),
    )
}
