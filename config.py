"""Rocky Desktop Pet - Configuration."""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SPRITES_DIR = os.path.join(BASE_DIR, "assets", "sprites")

# Display
SPRITE_SCALE = 1
TRANSPARENT_COLOR = "#010101"
UPDATE_MS = 33  # ~30 FPS

# Character sprite base size (before scaling)
CHAR_BASE_W = 120
CHAR_BASE_H = 120

# Window padding for speech bubble (additional space around character)
WINDOW_PADDING_X = 150  # horizontal padding for bubble
WINDOW_PADDING_Y = 80   # vertical padding for bubble

# ---------------------------------------------------------------------------
# Locomotion only (Character: idle / walk / look-around / thumbs-up).
# Timers live inside Character; unrelated to speech / screenshot below.
# ---------------------------------------------------------------------------
# Wandering (1.5x speed)
WANDER_SPEED_FRACTION = 0.12  # slightly faster roll on the ground
WANDER_DIR_CHANGE_MIN_S = 2.0
WANDER_DIR_CHANGE_MAX_S = 5.0
IDLE_PAUSE_CHANCE = 0.4  # 40% chance to idle (reserved; character uses phase durations below)
IDLE_PAUSE_MIN_S = 2.0   # idle at least 2 seconds
IDLE_PAUSE_MAX_S = 5.0   # idle up to 5 seconds

# Ground idle / walk phase lengths (seconds) — shorter idle + longer walk = more roaming
WANDER_IDLE_MIN_S = 3.0
WANDER_IDLE_MAX_S = 5.5
WANDER_WALK_MIN_S = 3.0
WANDER_WALK_MAX_S = 5.0
LOOK_AROUND_MIN_S = 2.0
LOOK_AROUND_MAX_S = 4.5

# Animation timing (frames per second for sprite animation)
ANIM_FPS = 8

# ---------------------------------------------------------------------------
# Speech / screen reaction only (when to capture + call AI + show bubble).
# Does not control walk/idle; bubble is display-only on the Character.
# ---------------------------------------------------------------------------
SCREENSHOT_INTERVAL_MIN_S = 18
SCREENSHOT_INTERVAL_MAX_S = 30
REACTION_DISPLAY_TIME_S = 5.0

# 1:1 screen recording (around Rocky window)
RECORD_SQUARE_PAD_X = 10
RECORD_SQUARE_PAD_Y = 22
RECORD_SQUARE_MIN_SIDE = 372

# Speech bubble settings - Project Hail Mary inspired colors
# Dark space theme with cyan/amber accents
BUBBLE_FONT_SIZE = 11
BUBBLE_MAX_WIDTH = 320
BUBBLE_MAX_HEIGHT = 140
BUBBLE_PADDING = 10
# Dark space blue background (inspired by movie's space scenes)
BUBBLE_BG_COLOR = "#1a2332"
# Cyan/teal border (sci-fi HUD feel)
BUBBLE_BORDER_COLOR = "#00d4aa"
# Bright cyan text (high contrast on dark bg)
BUBBLE_TEXT_COLOR = "#e0f7fa"

# Particle effect (for walking animation)
PARTICLE_SPAWN_INTERVAL_S = 0.15
PARTICLE_LIFETIME_S = 0.6
PARTICLE_COUNT_PER_SPAWN = 2
PARTICLE_COLORS = ["#888888", "#999999", "#777777", "#AAAAAA"]

# Sprite sheet (--sheet / sprite_gen.load_sprite_set fallback) — matches sprite_gen row order
SPRITE_SHEET_COLS = 4
SPRITE_SHEET_BG = (255, 0, 255, 255)
SPRITE_SHEET_LAYOUT = [
    ("idle", 2),
    ("walk", 4),
    ("chase", 4),
    ("erase", 4),
    ("draw", 4),
    ("approach", 4),
    ("pencil_press", 4),
    ("lurk", 2),
    ("doodle", 4),
]
