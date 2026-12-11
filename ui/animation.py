"""A tiny tween engine for tkinter canvases.

An animation is a list of *steps* played one after another. Each step is a
list of ``Tween`` objects that run at the same time (with optional delays
for staggering). Every frame the animator clears its canvas tag and asks each
tween to draw itself at its eased progress ``t`` between 0 and 1.
"""

from __future__ import annotations

import time
import tkinter as tk
from typing import Callable, Optional, Sequence


def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class Tween:
    def __init__(
        self,
        duration_ms: float,
        draw: Callable[[float], None],
        delay_ms: float = 0.0,
        hold: bool = True,
        ease: Callable[[float], float] = ease_out,
    ):
        self.duration = max(1.0, duration_ms)
        self.draw = draw
        self.delay = delay_ms
        self.hold = hold  # keep drawing the last frame until the whole animation ends
        self.ease = ease

    @property
    def end(self) -> float:
        return self.delay + self.duration


class Animator:
    def __init__(self, canvas: tk.Canvas, tag: str = "anim", frame_ms: int = 16):
        self.canvas = canvas
        self.tag = tag
        self.frame_ms = frame_ms
        self._steps: list[list[Tween]] = []
        self._current: list[Tween] = []
        self._finished: list[Tween] = []
        self._step_start = 0.0
        self._after_id: Optional[str] = None
        self._on_done: Optional[Callable[[], None]] = None
        self.busy = False

    def play(self, steps: Sequence[Sequence[Tween]], on_done: Optional[Callable[[], None]] = None) -> None:
        self.cancel()
        self._steps = [list(s) for s in steps if s]
        self._finished = []
        self._on_done = on_done
        if not self._steps:
            if on_done:
                on_done()
            return
        self.busy = True
        self._next_step()

    def cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.canvas.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._steps, self._current, self._finished = [], [], []
        self.busy = False
        try:
            self.canvas.delete(self.tag)
        except tk.TclError:
            pass

    def _next_step(self) -> None:
        if not self._steps:
            self._finish()
            return
        self._current = self._steps.pop(0)
        self._step_start = time.perf_counter()
        self._tick()

    def _finish(self) -> None:
        self.busy = False
        self._after_id = None
        self._current, self._finished = [], []
        try:
            self.canvas.delete(self.tag)
        except tk.TclError:
            return
        callback, self._on_done = self._on_done, None
        if callback:
            callback()

    def _tick(self) -> None:
        self._after_id = None
        elapsed = (time.perf_counter() - self._step_start) * 1000
        try:
            self.canvas.delete(self.tag)
            for tween in self._finished:
                if tween.hold:
                    tween.draw(1.0)
            done = True
            for tween in self._current:
                local = (elapsed - tween.delay) / tween.duration
                if local < 0:
                    done = False
                elif local >= 1:
                    if tween.hold:
                        tween.draw(1.0)
                else:
                    done = False
                    tween.draw(tween.ease(local))
        except tk.TclError:  # the window was closed mid-animation
            self.busy = False
            return
        if done:
            self._finished.extend(self._current)
            self._next_step()
        else:
            self._after_id = self.canvas.after(self.frame_ms, self._tick)
