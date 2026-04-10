"""Rocky behaviors: screenshot capture and AI reaction generation."""

from __future__ import annotations

import logging
import random
import time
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
    """Captures screenshots periodically and shows Rocky's reactions.
    
    Every 18-22 seconds, captures a screenshot and sends it to Gemini API
    to get Rocky's reaction, then displays it as a speech bubble.
    """

    def __init__(self, character: Character):
        self.character = character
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
                # Capture screenshot
                log.info("Capturing screenshot for Rocky analysis...")
                screenshot = ImageGrab.grab()
                
                # Get Rocky's reaction
                reaction = self._rocky_ai.analyze_screenshot(screenshot)
                
                # Show reaction on character
                if reaction:
                    log.info(f"Rocky says: {reaction}")
                    self.character.show_bubble(reaction)
                    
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

class ActionScheduler:
    """Manages Rocky's screenshot/reaction behavior scheduling.
    
    Simplified version that only handles the screenshot behavior.
    """

    def __init__(self, character: Character, behaviors: list):
        self.character = character
        self.behaviors = behaviors
        self._current_behavior = None

    def update(self):
        """Called every frame. Updates all behaviors."""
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
