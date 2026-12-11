package com.collegegames.poker

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.viewmodel.compose.viewModel
import com.collegegames.poker.ui.PokerApp
import com.collegegames.poker.ui.PokerTheme
import com.collegegames.poker.ui.PokerViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            PokerTheme {
                val vm: PokerViewModel = viewModel()
                PokerApp(vm)
            }
        }
    }
}
