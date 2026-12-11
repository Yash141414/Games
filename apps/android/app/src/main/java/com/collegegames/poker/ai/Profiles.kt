package com.collegegames.poker.ai

enum class Difficulty(val label: String) {
    EASY("Easy"),
    MEDIUM("Medium"),
    HARD("Hard");

    val profile: BotProfile get() = PROFILES.getValue(this)
}

data class BotProfile(
    val difficulty: Difficulty,
    val nickname: String,
    val description: String,
    // Easy bot action weights (call/check, raise, fold)
    val callWeight: Double = 0.70,
    val raiseWeight: Double = 0.15,
    val foldWeight: Double = 0.15,
    // Monte Carlo rollouts per decision (Hard bot)
    val simulationsHoldem: Int = 0,
    val simulationsOmaha: Int = 0,
    // Chance to bluff when the spot allows it
    val bluffFrequency: Double = 0.0,
    // How much late position lowers the equity needed to raise
    val latePositionBonus: Double = 0.0,
)

val PROFILES: Map<Difficulty, BotProfile> = mapOf(
    Difficulty.EASY to BotProfile(
        difficulty = Difficulty.EASY,
        nickname = "The Fish",
        description = "Calls almost everything, rarely raises, plays at random.",
    ),
    Difficulty.MEDIUM to BotProfile(
        difficulty = Difficulty.MEDIUM,
        nickname = "The Regular",
        description = "Solid basic poker: starting-hand strength and pot odds.",
        bluffFrequency = 0.05,
    ),
    Difficulty.HARD to BotProfile(
        difficulty = Difficulty.HARD,
        nickname = "The Shark",
        description = "Aggressive, positional, uses Monte Carlo equity and EV.",
        simulationsHoldem = 300,
        simulationsOmaha = 150,
        bluffFrequency = 0.18,
        latePositionBonus = 0.08,
    ),
)
