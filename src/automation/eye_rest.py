"""The interactive "Rest your eyes" (20-20-20) routine.

    "Time to rest your eyes. Look 20 feet away for 20 seconds."
    "Boss, I'm starting the count."  1 … 20, one number per second
    "Time's finished, Boss, you can work now."

Saying "stop" (or "Aven, stop") while it counts mutes the numbers; the 20 seconds keep running
silently and the finish line still comes on time. Every line is a pre-rendered clip, so the
count keeps a steady one-second beat, and the microphone stays open between numbers to hear "stop".
"""

import logging
import random
import re
import threading
import time
from typing import Callable, List

logger = logging.getLogger("aven")

SECONDS = 20
INTRO = "Time to rest your eyes. Look 20 feet away for 20 seconds."
TITLES = ("Boss", "Sir")
_STOP_RE = re.compile(r"^(?:(?:hey|ok|okay)\s+)?(?:aven\s+)?(?:please\s+)?(?:stop|stop it|stop counting|stop the count|"
                      r"enough|quiet|be quiet|shush|mute|silence)(?:\s+(?:please|now|aven))*$")


def start_line(title: str) -> str:
    return f"{title}, I'm starting the count."


def finish_line(title: str) -> str:
    return f"Time's finished, {title}, you can work now."


def phrases() -> List[str]:
    """Every line the routine can say, for the clip cache."""
    lines = [INTRO] + [str(n) for n in range(1, SECONDS + 1)]
    for title in TITLES:
        lines += [start_line(title), finish_line(title)]
    return lines


def is_stop(text: str) -> bool:
    """"stop", "Aven, stop", "okay stop please" — said on its own while the count runs."""
    words = re.sub(r"[^a-z ]+", " ", (text or "").lower())
    return bool(_STOP_RE.match(" ".join(words.split())))


class EyeRestRoutine:
    def __init__(self, voice, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        """`voice` needs play_phrase(text, wait=True, gate_mic=True) and set_barge_in(on)."""
        self.voice = voice
        self._clock = clock
        self._sleep = sleep
        self._active = threading.Event()
        self._muted = threading.Event()
        self.title = TITLES[0]

    @property
    def active(self) -> bool:
        return self._active.is_set()

    @property
    def counting_aloud(self) -> bool:
        return self.active and not self._muted.is_set()

    def start(self) -> bool:
        """Run the routine in the background. False when one is already running."""
        if self._active.is_set():
            return False
        self._active.set()
        self._muted.clear()
        self.title = random.choice(TITLES)
        threading.Thread(target=self._run, name="eye-rest", daemon=True).start()
        return True

    def hush(self) -> bool:
        """"Stop" heard: no more numbers, but the timer keeps going. True if it was counting aloud."""
        if not self.counting_aloud:
            return False
        self._muted.set()
        self.voice.set_barge_in(False)
        logger.info("👀 Eye rest: counting muted, timer still running")
        return True

    def _wait_until(self, deadline: float) -> None:
        left = deadline - self._clock()
        if left > 0:
            self._sleep(left)

    def _run(self) -> None:
        try:
            logger.info("👀 Eye rest: 20-20-20 break started")
            self.voice.play_phrase(INTRO, wait=True)
            self.voice.play_phrase(start_line(self.title), wait=True)
            # The mic listens between numbers (for "stop"), so the count isn't gated like normal speech
            self.voice.set_barge_in(True)
            start = self._clock()
            for n in range(1, SECONDS + 1):
                self._wait_until(start + n - 1)
                if not self._muted.is_set():
                    self.voice.play_phrase(str(n), wait=False, gate_mic=False)
            self._wait_until(start + SECONDS)
            self.voice.set_barge_in(False)
            self.voice.play_phrase(finish_line(self.title), wait=True)
            logger.info("👀 Eye rest: finished")
        except Exception as e:
            logger.error(f"Eye rest routine failed: {e}", exc_info=True)
        finally:
            self.voice.set_barge_in(False)
            self._active.clear()
