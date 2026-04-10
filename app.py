"""Rocky Desktop Pet - Main application.

Rocky from Project Hail Mary wanders around your desktop and reacts
to what's on your screen using Gemini AI.

Keyboard Controls:
    S — Force screenshot and reaction
    Space — Pause / Resume
    Escape or Q — Close app (quit)
"""

from __future__ import annotations

import atexit
import logging
import os
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox

from config import (BASE_DIR, TRANSPARENT_COLOR, UPDATE_MS, SPRITE_SCALE, CHAR_BASE_W, CHAR_BASE_H,
    WINDOW_PADDING_X, WINDOW_PADDING_Y,
    RECORD_SQUARE_PAD_X, RECORD_SQUARE_PAD_Y, RECORD_SQUARE_MIN_SIDE)
from sprite_gen import ensure_sprites_exist
from character import Character, State
from behaviors import ScreenshotReactionBehavior, SpeechReactionScheduler
from win_api import enable_dpi_awareness, IS_WINDOWS
from screen_record import PairedScreenRecorder, compute_square_capture_region

log = logging.getLogger(__name__)


class RockyApp:
    """Main application: Rocky from Project Hail Mary walks across the desktop."""

    def __init__(self, windowed: bool = False):
        self.windowed = windowed
        self.paused = False

        enable_dpi_awareness()
        ensure_sprites_exist()

        self.root = tk.Tk()
        self.root.title("Rocky")

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()

        # Window size includes padding for speech bubble
        self.sprite_w = CHAR_BASE_W * SPRITE_SCALE + WINDOW_PADDING_X * 2
        self.sprite_h = CHAR_BASE_H * SPRITE_SCALE + WINDOW_PADDING_Y * 2

        if windowed:
            self._setup_windowed()
        else:
            self._setup_floating()

        canvas_w = 800 if windowed else self.sprite_w
        canvas_h = 600 if windowed else self.sprite_h
        canvas_bg = "#333333" if windowed else TRANSPARENT_COLOR

        self.canvas = tk.Canvas(
            self.root, width=canvas_w, height=canvas_h,
            bg=canvas_bg, highlightthickness=0,
        )
        self.canvas.pack()

        self.character = Character(
            self.canvas,
            screen_w=self.screen_w,
            screen_h=self.screen_h,
            floating=not windowed,
            playfield_w=canvas_w if windowed else None,
            playfield_h=canvas_h if windowed else None,
        )

        # Speech / AI reaction timing (SCREENSHOT_INTERVAL_*); wander uses Character + WANDER_* only.
        self.screenshot_behavior = ScreenshotReactionBehavior(
            self.character,
            schedule_on_main=lambda fn: self.root.after(0, fn),
        )
        self.speech_scheduler = SpeechReactionScheduler(
            self.character,
            [self.screenshot_behavior],
        )

        # Keyboard bindings
        self._bind_keys()

        atexit.register(self._cleanup)
        self._tray_icon = None
        self._recorder = PairedScreenRecorder()
        self._intro_recorder = PairedScreenRecorder()
        self._intro_auto_paths: tuple[str, str] | None = None
        self._intro_autorecord_scheduled = False
        self._setup_tray()

    # ------------------------------------------------------------------
    # Window setup
    # ------------------------------------------------------------------

    def _setup_floating(self):
        """Small borderless window that follows the character across the full screen."""
        self.root.overrideredirect(True)
        self.root.wm_attributes("-topmost", True)

        if IS_WINDOWS:
            self.root.wm_attributes("-transparentcolor", TRANSPARENT_COLOR)

        self.root.config(bg=TRANSPARENT_COLOR)
        self.root.geometry(f"{self.sprite_w}x{self.sprite_h}+100+100")
        log.info("Floating window: %dx%d (full screen)", self.sprite_w, self.sprite_h)

    def _setup_windowed(self):
        self.root.geometry("800x600+100+100")
        self.root.resizable(False, False)

    # ------------------------------------------------------------------
    # Keyboard controls
    # ------------------------------------------------------------------

    def _bind_keys(self):
        """Bind keys on both root and canvas, and use bind_all so keys work without focus."""
        for widget in (self.root, self.canvas):
            widget.bind("<KeyPress-s>", self._key_screenshot)
            widget.bind("<space>", self._key_pause)
            widget.bind("<Escape>", self._key_quit)
            widget.bind("<KeyPress-q>", self._key_quit)
        self.root.focus_set()
        self.canvas.focus_set()
        self.root.bind_all("<KeyPress-s>", self._key_screenshot)
        self.root.bind_all("<space>", self._key_pause)
        self.root.bind_all("<Escape>", self._key_quit)
        self.root.bind_all("<KeyPress-q>", self._key_quit)
        self.root.bind_all("<KeyPress-r>", self._key_toggle_record)
        self.root.bind_all("<KeyPress-R>", self._key_toggle_record)
        
        # Mouse bindings for dragging
        self.canvas.bind("<ButtonPress-1>", self._on_mouse_press)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_release)
        
        # Track mouse velocity for throwing
        self._last_mouse_x = 0
        self._last_mouse_y = 0
        self._last_mouse_time = 0
        self._throw_vx = 0.0
        self._throw_vy = 0.0
        
        log.info("Keyboard bindings: S=screenshot, R=record, Space=pause, Esc/Q=quit")
        log.info("Mouse: Click and drag to pick up Rocky!")

    def _screen_xy_from_event(self, event) -> tuple[int, int]:
        if self.windowed:
            return int(event.x), int(event.y)
        wx = self.root.winfo_x()
        wy = self.root.winfo_y()
        return int(wx + event.x), int(wy + event.y)

    def _on_mouse_press(self, event):
        """Handle mouse press - check if clicking on character."""
        if self.paused:
            return
        
        # In floating mode, event coordinates are relative to the small canvas
        # The character is always at the center of the canvas
        canvas_cx = self.sprite_w // 2
        canvas_cy = self.sprite_h // 2
        
        # Check if click is near the center (where character is)
        tolerance = 80
        dx = event.x - canvas_cx
        dy = event.y - canvas_cy
        
        if abs(dx) < tolerance and abs(dy) < tolerance:
            screen_x, screen_y = self._screen_xy_from_event(event)
            self.character.start_drag(screen_x, screen_y)
            self._last_mouse_x = screen_x
            self._last_mouse_y = screen_y
            self._last_mouse_time = time.time()
            self._throw_vx = 0.0
            self._throw_vy = 0.0
            log.info("Rocky picked up!")

    def _on_mouse_drag(self, event):
        """Handle mouse drag - move character with mouse and track velocity."""
        if self.character.is_dragged:
            screen_x, screen_y = self._screen_xy_from_event(event)
            
            # Calculate mouse velocity for throwing
            # First calculate displacement from last position, then update
            current_time = time.time()
            dt = current_time - self._last_mouse_time
            
            # Only update tracking if enough time has passed (avoid division by very small dt)
            if dt > 0.01:  # At least 10ms
                # Calculate velocity before updating position
                dx = screen_x - self._last_mouse_x
                dy = screen_y - self._last_mouse_y
                
                # Store velocity for throwing (pixels per second)
                self._throw_vx = dx / dt
                self._throw_vy = dy / dt
                
                # Now update last position
                self._last_mouse_x = screen_x
                self._last_mouse_y = screen_y
                self._last_mouse_time = current_time
            
            self.character.update_drag(screen_x, screen_y)
            
            # Update window position to follow character
            if not self.windowed:
                wx = int(self.character.x - self.sprite_w // 2)
                wy = int(self.character.y - self.sprite_h // 2)
                try:
                    self.root.geometry(f"+{wx}+{wy}")
                except tk.TclError:
                    pass

    def _on_mouse_release(self, event):
        """Handle mouse release - drop character with throw velocity."""
        if not self.character.is_dragged:
            return

        rx, ry = self._screen_xy_from_event(event)
        t = time.time()
        dt = t - self._last_mouse_time
        if dt < 0.008:
            dt = 0.008

        dx = rx - self._last_mouse_x
        dy = ry - self._last_mouse_y
        scale = 0.38
        throw_vx = (dx / dt) * scale
        throw_vy = (dy / dt) * scale

        vx_drag = getattr(self, "_throw_vx", 0.0)
        vy_drag = getattr(self, "_throw_vy", 0.0)
        throw_vx = 0.55 * throw_vx + 0.45 * vx_drag

        max_v = 38
        throw_vx = max(-max_v, min(max_v, throw_vx))
        throw_vy = max(-max_v, min(max_v, throw_vy))

        self.character.end_drag(throw_vx, throw_vy)

    def _key_screenshot(self, event=None):
        if self.paused:
            return
        log.info("Key: force screenshot and reaction")
        self.speech_scheduler.force_trigger(self.screenshot_behavior)
        return "break"

    def _key_pause(self, event=None):
        self._toggle_pause()
        return "break"

    def _key_quit(self, event=None):
        log.info("Key: close window")
        self._cleanup()
        self.root.quit()
        self.root.destroy()
        return "break"

    def _pet_window_screen_rect(self) -> tuple[int, int, int, int]:
        """Rocky+말풍선이 그려진 영역의 화면 좌표 (left, top, right, bottom)."""
        self.root.update_idletasks()
        if self.windowed:
            rx = self.root.winfo_rootx()
            ry = self.root.winfo_rooty()
            cw = self.canvas.winfo_width()
            ch = self.canvas.winfo_height()
            return rx, ry, rx + cw, ry + ch
        wl = int(self.character.x - self.sprite_w // 2)
        wt = int(self.character.y - self.sprite_h // 2)
        return wl, wt, wl + self.sprite_w, wt + self.sprite_h

    def _recording_bbox(self) -> tuple[int, int, int, int]:
        l, t, r, b = self._pet_window_screen_rect()
        left, top, side = compute_square_capture_region(
            self.screen_w, self.screen_h, l, t, r, b,
            padding_x=RECORD_SQUARE_PAD_X,
            padding_y=RECORD_SQUARE_PAD_Y,
            min_side=RECORD_SQUARE_MIN_SIDE,
        )
        return left, top, side, side

    def _toggle_recording(self) -> None:
        if self._recorder.is_recording:
            self._recorder.stop()
            log.info("Screen recording stopped")
            return
        out_dir = os.path.join(BASE_DIR, "recordings")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path_full = os.path.join(out_dir, f"rocky_full_{ts}.mp4")
        path_near = os.path.join(out_dir, f"rocky_near_{ts}.mp4")
        if not self._recorder.start(
            path_full,
            path_near,
            self.screen_w,
            self.screen_h,
            self._recording_bbox,
        ):
            messagebox.showerror(
                "Rocky",
                "화면 녹화를 시작할 수 없습니다.\n"
                "터미널에서 다음을 실행하세요:\n"
                "pip install mss imageio imageio-ffmpeg numpy",
            )
            return
        log.info(
            "Screen recording started (full+near) → %s | %s (R 또는 트레이에서 중지)",
            path_full,
            path_near,
        )

    def _key_toggle_record(self, event=None):
        self._toggle_recording()
        return "break"

    # ------------------------------------------------------------------
    # System tray
    # ------------------------------------------------------------------

    def _setup_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw

            icon_img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            draw = ImageDraw.Draw(icon_img)
            draw.rectangle((8, 8, 56, 56), fill=(245, 240, 230),
                           outline=(0, 0, 0), width=3)
            draw.ellipse((18, 16, 32, 30), fill=(245, 240, 230),
                         outline=(0, 0, 0), width=2)
            draw.ellipse((34, 14, 46, 26), fill=(245, 240, 230),
                         outline=(0, 0, 0), width=2)
            draw.arc((20, 32, 44, 48), 0, 180, fill=(0, 0, 0), width=2)

            menu = pystray.Menu(
                pystray.MenuItem("Pause / Resume", self._toggle_pause),
                pystray.MenuItem("Screenshot & React", self._force_screenshot),
                pystray.MenuItem(
                    "화면 녹화 시작/중지 (R)",
                    self._toggle_record_from_tray,
                ),
                pystray.MenuItem("Quit", self._quit_from_tray),
            )
            self._tray_icon = pystray.Icon("Rocky", icon_img,
                                           "Rocky", menu)
            tray_thread = threading.Thread(target=self._tray_icon.run,
                                          daemon=True)
            tray_thread.start()
            log.info("System tray icon created")
        except ImportError:
            log.info("pystray not available; use Ctrl+C or task manager to quit")
        except Exception as e:
            log.warning("Failed to create tray icon: %s", e)

    def _toggle_pause(self, icon=None, item=None):
        self.paused = not self.paused
        log.info("Paused: %s", self.paused)

    def _force_screenshot(self, icon=None, item=None):
        """Force a screenshot from the tray menu."""
        self.speech_scheduler.force_trigger(self.screenshot_behavior)

    def _toggle_record_from_tray(self, icon=None, item=None):
        self.root.after(0, self._toggle_recording)

    def _quit_from_tray(self, icon=None, item=None):
        self._cleanup()
        self.root.after(0, self.root.destroy)

    def _cleanup(self):
        self._recorder.stop()
        self._intro_recorder.stop()

    def _try_start_intro_autorecord(self) -> None:
        if self.character.state != State.INTRO:
            return
        if self._intro_recorder.is_recording:
            return
        out_dir = os.path.join(BASE_DIR, "recordings")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path_full = os.path.join(out_dir, f"rocky_intro_full_{ts}.mp4")
        path_near = os.path.join(out_dir, f"rocky_intro_near_{ts}.mp4")
        if not self._intro_recorder.start(
            path_full,
            path_near,
            self.screen_w,
            self.screen_h,
            self._recording_bbox,
        ):
            log.warning("Intro auto-record skipped (install mss, imageio, imageio-ffmpeg)")
            return
        self._intro_auto_paths = (path_full, path_near)
        log.info("Intro auto-record started → %s | %s", path_full, path_near)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def _update(self):
        if not self._intro_autorecord_scheduled:
            self._intro_autorecord_scheduled = True
            self._try_start_intro_autorecord()

        if not self.paused:
            self.character.update()
            self.speech_scheduler.update()

        if (
            self._intro_auto_paths
            and self._intro_recorder.is_recording
            and self.character.state != State.INTRO
        ):
            self._intro_recorder.stop()
            pf, pn = self._intro_auto_paths
            log.info("Intro auto-record finished → %s | %s", pf, pn)
            self._intro_auto_paths = None

        if not self.windowed:
            wx = int(self.character.x - self.sprite_w // 2)
            wy = int(self.character.y - self.sprite_h // 2)
            try:
                self.root.geometry(f"+{wx}+{wy}")
            except tk.TclError:
                pass

        self.root.after(UPDATE_MS, self._update)

    def run(self):
        log.info("Rocky starting! Screen: %dx%d, Windowed: %s",
                 self.screen_w, self.screen_h, self.windowed)
        log.info("Controls: S=screenshot, R=record square, Space=pause, Esc/Q=quit")
        self.root.after(UPDATE_MS, self._update)
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            log.info("Interrupted by user")
        finally:
            self._cleanup()
