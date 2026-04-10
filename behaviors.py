"""Rocky behaviors: screenshot capture and AI reaction (speech) timing.

Locomotion (idle / walk / look-around) is entirely in Character; this module
only decides when to capture the screen and push new bubble text. UI updates
from the worker thread are marshalled onto the Tk main thread.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from threading import Thread

from PIL import ImageGrab

from config import (
    SCREENSHOT_INTERVAL_MIN_S, SCREENSHOT_INTERVAL_MAX_S,
)
from character import Character
from rocky_ai import get_rocky_ai

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Screenshot & Reaction Behavior
# ---------------------------------------------------------------------------

class ScreenshotReactionBehavior:
    """Periodic screen capture + AI line → speech bubble.

    Scheduling uses SCREENSHOT_INTERVAL_* only. Character wander uses WANDER_*
    in config and internal timers; the two are not coupled.
    """

    def __init__(
        self,
        character: Character,
        schedule_on_main: Callable[[Callable[[], None]], None] | None = None,
    ):
        self.character = character
        self._schedule_on_main = schedule_on_main
        self.active = False
        self.available = True
        self._next_screenshot_time = time.time() + random.uniform(
            SCREENSHOT_INTERVAL_MIN_S, SCREENSHOT_INTERVAL_MAX_S
        )
        self._is_processing = False
        self._rocky_ai = get_rocky_ai()

    @property
    def delay_range(self) -> tuple[float, float]:
        return SCREENSHOT_INTERVAL_MIN_S, SCREENSHOT_INTERVAL_MAX_S

    def update(self):
        """Called every frame. Checks if it's time for a new screenshot."""
        if self._is_processing:
            return
        
        now = time.time()
        
        # Check if it's time for a screenshot
        if now >= self._next_screenshot_time:
            self._capture_and_react()
            self._schedule_next_screenshot()

    def _capture_and_react(self):
        """Capture screenshot and get Rocky's reaction in a background thread."""
        if self._is_processing:
            return
        
        self._is_processing = True
        
        def process():
            try:
                log.info("Capturing screenshot for Rocky analysis...")
                screenshot = ImageGrab.grab()
                reaction = self._rocky_ai.analyze_screenshot(screenshot)
                if reaction:
                    log.info("Rocky says: %s", reaction)

                    def apply_bubble():
                        self.character.show_bubble(reaction)

                    if self._schedule_on_main:
                        self._schedule_on_main(apply_bubble)
                    else:
                        apply_bubble()
            except Exception as e:
                log.error(f"Error in screenshot/reaction: {e}")
            finally:
                self._is_processing = False
        
        # Run in background thread to avoid blocking UI
        thread = Thread(target=process, daemon=True)
        thread.start()

    def _schedule_next_screenshot(self):
        """Schedule the next screenshot capture."""
        delay = random.uniform(SCREENSHOT_INTERVAL_MIN_S, SCREENSHOT_INTERVAL_MAX_S)
        self._next_screenshot_time = time.time() + delay
        log.info(f"Next screenshot in {delay:.1f}s")

    def trigger(self, on_complete: callable = None):
        """Force trigger an immediate screenshot and reaction."""
        self._capture_and_react()
        if on_complete:
            on_complete()

    def cancel(self):
        """Cancel any ongoing processing."""
        self._is_processing = False


# ---------------------------------------------------------------------------
# Action Scheduler — simplified for Rocky
# ---------------------------------------------------------------------------

class SpeechReactionScheduler:
    """Ticks speech/reaction behaviors each frame.

    Independent of Character.update(): locomotion is not gated on this.
    """

    def __init__(self, character: Character, behaviors: list):
        self.character = character
        self.behaviors = behaviors
        self._current_behavior = None

    def update(self):
        for b in self.behaviors:
            b.update()

    def force_trigger(self, behavior):
        """Force trigger a specific behavior immediately."""
        self._current_behavior = behavior
        behavior.trigger()

    def stop_current(self):
        """Stop the current action if any."""
        if self._current_behavior:
            self._current_behavior.cancel()
            self._current_behavior = None
