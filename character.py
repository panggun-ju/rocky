"""Rocky character — state machine, movement, sprite animation, speech bubble."""

from __future__ import annotations

import enum
import logging
import math
import random
import time
import tkinter as tk
from PIL import ImageTk

log = logging.getLogger(__name__)

from config import (
    CHAR_BASE_W, CHAR_BASE_H, SPRITE_SCALE, UPDATE_MS,
    WANDER_SPEED_FRACTION,
    WANDER_IDLE_MIN_S, WANDER_IDLE_MAX_S,
    WANDER_WALK_MIN_S, WANDER_WALK_MAX_S,
    LOOK_AROUND_MIN_S, LOOK_AROUND_MAX_S,
    PARTICLE_SPAWN_INTERVAL_S, PARTICLE_LIFETIME_S,
    PARTICLE_COUNT_PER_SPAWN, PARTICLE_COLORS,
    BUBBLE_FONT_SIZE, BUBBLE_PADDING,
    BUBBLE_BG_COLOR, BUBBLE_BORDER_COLOR, BUBBLE_TEXT_COLOR, REACTION_DISPLAY_TIME_S,
)
from sprite_gen import get_rotated_sphere
from sprite_manager import RockySprites


class State(enum.Enum):
    IDLE = "idle"
    WALKING = "walk"
    THUMBS_UP = "thumbs_up"
    INTRO = "intro"


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "born", "color", "canvas_id")

    def __init__(self, x: float, y: float, color: str):
        self.x = x
        self.y = y
        self.vx = random.uniform(-0.5, 0.5)
        self.vy = random.uniform(0.5, 2.0)
        self.born = time.time()
        self.color = color
        self.canvas_id: int | None = None


class Character:
    """Rocky character with state machine, animation, and movement."""

    def __init__(self, canvas: tk.Canvas, screen_w: int, screen_h: int,
                 floating: bool = False,
                 playfield_w: int | None = None,
                 playfield_h: int | None = None):
        self.canvas = canvas
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.floating = floating

        # Horizontal/vertical bounds for physics & walking (full screen in overlay mode)
        if not floating and playfield_w is not None and playfield_h is not None:
            self._bounds_w = playfield_w
            self._bounds_h = playfield_h
            bottom_margin = 24
            self.ground_y = float(playfield_h - bottom_margin - (CHAR_BASE_H * SPRITE_SCALE + 5) // 2)
        else:
            self._bounds_w = screen_w
            self._bounds_h = screen_h
            self.taskbar_height = 50
            self.ground_y = float(screen_h - self.taskbar_height - (CHAR_BASE_H * SPRITE_SCALE + 5) // 2)

        # Display dimensions
        self.display_w = CHAR_BASE_W * SPRITE_SCALE
        self.display_h = CHAR_BASE_H * SPRITE_SCALE + 5

        # Position - start OFF SCREEN for intro (left side)
        self.x = -200  # Start off screen left
        self.y = self.ground_y

        # Movement speeds derived from screen size
        fps = 1000.0 / UPDATE_MS
        long_axis = max(screen_w, screen_h)
        self.wander_speed = WANDER_SPEED_FRACTION * long_axis / fps

        self.vx = 0.0
        self.vy = 0.0
        self.facing_right = True

        # Physics for bouncing
        self.gravity = 1.35
        self.bounce_damping = 0.4
        self.friction = 0.98
        self.is_grounded = True
        
        # Screen edge bounce
        self.wall_bounce_damping = 0.7

        # Drag/Pick up state
        self.is_dragged = False
        self.drag_offset_x = 0
        self.drag_offset_y = 0
        self._drag_start_time: float = 0.0
        self._drag_bubble_shown: bool = False

        # State - start with intro
        self.state = State.INTRO

        # Canvas item
        self._canvas_id: int | None = None

        # Rocky's Sphere (isosphere enclosure)
        self._sphere_canvas_id: int | None = None
        self._sphere_angle: float = 0.0
        self._sphere_rotation_speed: float = 0.15
        self._sphere_img: ImageTk.PhotoImage | None = None
        self._sphere_size: int = 200

        # New sprite system
        self.sprites = RockySprites(sprite_size=180)
        self._current_sprite_frame: int = 0
        self._last_sprite_update: int = 0
        self._sprite_frame_delay: int = 200  # 200ms per frame

        # Animation timing
        self._idle_duration: float = random.uniform(WANDER_IDLE_MIN_S, WANDER_IDLE_MAX_S)
        self._walk_duration: float = random.uniform(WANDER_WALK_MIN_S, WANDER_WALK_MAX_S)
        self._anim_start_time: float = time.time()
        
        # Look around timing (occasional look around during idle)
        self._next_look_around_time: float = time.time() + random.uniform(
            LOOK_AROUND_MIN_S, LOOK_AROUND_MAX_S
        )
        self._is_looking_around: bool = False
        self._look_around_count: int = 0  # Count for thumbs up probability

        # Intro state
        self._intro_target_x: float = self._bounds_w / 2
        self._intro_speed: float = 15.0
        self._intro_message_shown: bool = False

        # Particles
        self._particles: list[Particle] = []
        self._last_particle_spawn = 0.0
        self._particles_enabled = not floating  # particles only in windowed mode

        # Speech bubble
        self._bubble_text: str | None = None
        self._bubble_end_time: float | None = None
        self._bubble_id: int | None = None
        self._bubble_text_id: int | None = None

    def _pick_roll_direction(self):
        """Pick a random horizontal direction for rolling on the ground."""
        # Only horizontal movement
        self.vx = random.choice([-1, 1]) * self.wander_speed
        self.facing_right = self.vx > 0

    def start_drag(self, mouse_x: int, mouse_y: int):
        """Start dragging the character."""
        self.is_dragged = True
        self.drag_offset_x = self.x - mouse_x
        self.drag_offset_y = self.y - mouse_y
        self.vx = 0
        self.vy = 0
        self.is_grounded = False
        
        # Record drag start time for bubble
        self._drag_start_time = time.time()
        self._drag_bubble_shown = False
        
        # Stop any running animations and reset to default pose
        if self.sprites.look_around:
            self.sprites.look_around.stop()
        if self.sprites.thumbs_up:
            self.sprites.thumbs_up.reset()
        self._is_looking_around = False
        self._current_sprite_frame = 0
        
        log.info("Rocky picked up!")

    def update_drag(self, mouse_x: int, mouse_y: int):
        """Update position while being dragged."""
        if self.is_dragged:
            self.x = mouse_x + self.drag_offset_x
            self.y = mouse_y + self.drag_offset_y
            
            # Check if 2 seconds have passed and show bubble
            if not self._drag_bubble_shown:
                elapsed = time.time() - self._drag_start_time
                if elapsed >= 2.0:
                    self._drag_bubble_shown = True
                    import random
                    drag_reactions = [
                        "놀랍다, 놀랍다, 놀랍다!",
                        "무슨 일, 질문?",
                        "날 데리고 가나, 질문?",
                        "공중에 뜬다! 신기하다, 신기하다, 신기하다!",
                        "친구, 조심하라! 떨어진다!",
                    ]
                    self.show_bubble(random.choice(drag_reactions), duration=3.0)

    def end_drag(self, throw_velocity_x: float = 0, throw_velocity_y: float = 0):
        """End dragging - character falls with physics and throw momentum."""
        if self.is_dragged:
            self.is_dragged = False
            self.is_grounded = False
            self.vx = throw_velocity_x
            self.vy = throw_velocity_y
            if self.state not in (State.INTRO, State.THUMBS_UP):
                self.state = State.WALKING
                self._anim_start_time = time.time()
                self._walk_duration = random.uniform(WANDER_WALK_MIN_S, WANDER_WALK_MAX_S)
            log.info("Rocky thrown! vx=%.1f, vy=%.1f", throw_velocity_x, throw_velocity_y)

    def _update_physics(self):
        """Apply physics (gravity and bouncing)."""
        if self.is_dragged:
            return

        # Apply gravity
        if not self.is_grounded:
            self.vy += self.gravity
            self.x += self.vx
            self.y += self.vy

            # Screen edge collision (left/right walls)
            mx = self._halfwidth_margin()
            if self.x < mx:
                self.x = mx
                self.vx = -self.vx * self.wall_bounce_damping  # Bounce off left wall
                log.info("Bounce left wall! vx=%.1f", self.vx)
            elif self.x > self._bounds_w - mx:
                self.x = self._bounds_w - mx
                self.vx = -self.vx * self.wall_bounce_damping  # Bounce off right wall
                log.info("Bounce right wall! vx=%.1f", self.vx)

            # Check ground collision
            if self.y >= self.ground_y:
                self.y = self.ground_y

                if abs(self.vy) > 2:
                    self.vy = -self.vy * self.bounce_damping
                    self.vx *= self.friction
                    self.is_grounded = False
                    log.info("Bounce ground! vy=%.1f, vx=%.1f", self.vy, self.vx)
                else:
                    self.vy = 0
                    self.is_grounded = True
                    if self.state not in (State.INTRO, State.THUMBS_UP):
                        self.state = State.WALKING
                    self.vx *= self.friction
                    if abs(self.vx) < 0.5:
                        self.vx = 0
                        self._anim_start_time = time.time()
                        self._pick_roll_direction()

    def update(self):
        """Update character state, position, and animation."""
        now = time.time()
        current_time_ms = int(now * 1000)

        # Handle drag state
        if self.is_dragged:
            if self.sprites.look_around and self.sprites.look_around.frames:
                self._render_sprite_frame(0)
            self._update_sphere_rotation()
            self._update_bubble(now)
            self._render()
            return

        # Update physics (gravity / bounce while airborne)
        self._update_physics()

        # In the air: do not run walk/idle (they snap y to ground or clear vx)
        if not self.is_grounded:
            self._clamp_position()
            self._update_bubble(now)
            if self.state != State.INTRO:
                self._update_sprite_animation(current_time_ms)
            self._update_sphere_rotation()
            self._render()
            return

        if self.state == State.INTRO:
            self._update_intro(now)
        elif self.state == State.IDLE:
            self._update_idle(now)
        elif self.state == State.WALKING:
            self._update_walk(now)
        elif self.state == State.THUMBS_UP:
            self._update_thumbs_up(now)

        self._clamp_position()

        if self.state != State.INTRO:
            self._update_sprite_animation(current_time_ms)

        self._update_sphere_rotation()

        self._update_bubble(now)
        self._render()

    def _update_intro(self, now: float):
        """Intro animation - move from off-screen to center with walking motion."""
        if not self._intro_message_shown:
            self._intro_message_shown = True
            self.show_bubble("인간 컴퓨터 접근 가능, 질문? 흥미로움.", duration=4.0)
        
        # Use walking animation during intro
        current_time_ms = int(now * 1000)
        if self.sprites.walk:
            frame = self.sprites.walk.get_current_frame()
            self._render_sprite_frame(frame)
        
        # Move quickly toward center
        if self.x < self._intro_target_x:
            self.x += self._intro_speed
            self.facing_right = True
            # Roll sphere while moving
            self._sphere_angle += 0.3
        else:
            # Intro done, start walking
            self.state = State.WALKING
            self._anim_start_time = now
            self._pick_roll_direction()

    def _update_sprite_animation(self, current_time_ms: int):
        """Update the current sprite frame based on state."""
        if current_time_ms - self._last_sprite_update < self._sprite_frame_delay:
            return
        
        self._last_sprite_update = current_time_ms
        
        if self.state == State.IDLE and self.sprites.look_around:
            # Check if we should start looking around
            now = time.time()
            if not self._is_looking_around and now >= self._next_look_around_time:
                self._is_looking_around = True
                self.sprites.look_around.start()
            
            # Get frame from look around animation
            frame = self.sprites.look_around.get_current_frame()
            self._render_sprite_frame(frame)
            
            # Check if look around finished
            if self._is_looking_around and self.sprites.look_around.is_finished():
                self._is_looking_around = False
                self._next_look_around_time = now + random.uniform(
                    LOOK_AROUND_MIN_S, LOOK_AROUND_MAX_S
                )
        
        elif self.state == State.WALKING and self.sprites.walk:
            frame = self.sprites.walk.get_current_frame()
            self._render_sprite_frame(frame)
        
        elif self.state == State.THUMBS_UP and self.sprites.thumbs_up:
            # Start thumbs up if not already playing
            if not self.sprites.thumbs_up._is_playing:
                self.sprites.thumbs_up.start(current_time_ms)
            frame = self.sprites.thumbs_up.get_current_frame(current_time_ms)
            self._render_sprite_frame(frame)
            # Check if thumbs up is done
            if self.sprites.thumbs_up.is_finished(current_time_ms):
                self.sprites.thumbs_up.reset()
                self.state = State.IDLE
                self._anim_start_time = time.time()
                self._next_look_around_time = time.time() + random.uniform(
                    LOOK_AROUND_MIN_S, LOOK_AROUND_MAX_S
                )
        
        else:
            # Default: show first idle frame (static pose)
            if self.sprites.look_around and self.sprites.look_around.frames:
                self._render_sprite_frame(0)

    def _render_sprite_frame(self, frame_idx: int):
        """Render a specific sprite frame."""
        # This will be called during _render
        self._current_sprite_frame = frame_idx

    def _update_walk(self, now: float):
        """Walk state - roll left and right (only when grounded)."""
        if not self.is_grounded:
            return
        self.x += self.vx
        self.y = self.ground_y
        
        # Bounce off edges
        mx = self._halfwidth_margin()
        if self.x < mx:
            self.x = mx
            self.vx = abs(self.vx)
            self.facing_right = True
        elif self.x > self._bounds_w - mx:
            self.x = self._bounds_w - mx
            self.vx = -abs(self.vx)
            self.facing_right = False
        
        if self.vx != 0:
            self.facing_right = self.vx > 0

        if abs(self.vx) > self.wander_speed * 1.5:
            self.vx *= 0.992
        
        # Check if walk duration is over (데던지기 슬라이드 중엔 타이머 연장)
        if now - self._anim_start_time >= self._walk_duration:
            if abs(self.vx) > self.wander_speed * 2.0:
                self._anim_start_time = now
            else:
                self.state = State.IDLE
                self._anim_start_time = now
                self._idle_duration = random.uniform(WANDER_IDLE_MIN_S, WANDER_IDLE_MAX_S)
                self.vx = 0

    def _update_thumbs_up(self, now: float):
        """Thumbs up state - sprite animation handles timing."""
        if not self.sprites.thumbs_up:
            self.state = State.IDLE
            self._anim_start_time = now
            self._next_look_around_time = now + random.uniform(
                LOOK_AROUND_MIN_S, LOOK_AROUND_MAX_S
            )

    def _update_idle(self, now: float):
        """Idle state - stand still."""
        if not self.is_grounded:
            return
        self.vx = 0
        self.vy = 0
        self.y = self.ground_y

        if now - self._anim_start_time >= self._idle_duration:
            # Check if we should do thumbs up (1 in 4 chance after look around)
            self._look_around_count += 1
            if self._look_around_count >= 4 and random.random() < 0.25:
                self.state = State.THUMBS_UP
                self._look_around_count = 0  # Reset counter
            else:
                self.state = State.WALKING
                self._anim_start_time = now
                self._walk_duration = random.uniform(WANDER_WALK_MIN_S, WANDER_WALK_MAX_S)
                self._pick_roll_direction()

    def _halfwidth_margin(self) -> int:
        return max(self.display_w // 2, self.sprites.sprite_size // 2) + 10

    def _clamp_position(self):
        """Clamp character position to screen bounds."""
        mx = self._halfwidth_margin()
        self.x = max(mx, min(self._bounds_w - mx, self.x))
        
        # Vertical bounds - only clamp when grounded
        if self.is_grounded:
            # Keep sprite at ground level
            self.y = self.ground_y

    def _update_sphere_rotation(self):
        """Update the sphere rotation based on movement direction."""
        # Don't rotate when idle
        if self.state == State.IDLE:
            return
        
        # Rotate based on facing direction and movement state
        if self.state == State.WALKING:
            # Moving: rotate based on facing direction
            if self.facing_right:
                # Clockwise rotation when moving right
                self._sphere_angle += self._sphere_rotation_speed
            else:
                # Counter-clockwise rotation when moving left
                self._sphere_angle -= self._sphere_rotation_speed
        
        # Keep angle within 0-2π range to prevent overflow
        self._sphere_angle %= (2 * math.pi)

    # ------------------------------------------------------------------
    # Particles
    # ------------------------------------------------------------------

    def _update_particles(self, now: float):
        if not self._particles_enabled:
            return

        moving = self.state == State.WALKING
        
        if moving and now - self._last_particle_spawn >= PARTICLE_SPAWN_INTERVAL_S:
            self._spawn_particles()
            self._last_particle_spawn = now

        alive = []
        for p in self._particles:
            age = now - p.born
            if age > PARTICLE_LIFETIME_S:
                if p.canvas_id is not None:
                    self.canvas.delete(p.canvas_id)
                continue
            p.x += p.vx
            p.y += p.vy
            # Fade: reduce size with age
            r = max(1, int(3 * (1.0 - age / PARTICLE_LIFETIME_S)))
            if p.canvas_id is None:
                p.canvas_id = self.canvas.create_oval(
                    p.x - r, p.y - r, p.x + r, p.y + r,
                    fill=p.color, outline="",
                )
            else:
                self.canvas.coords(
                    p.canvas_id,
                    p.x - r, p.y - r, p.x + r, p.y + r,
                )
            alive.append(p)
        self._particles = alive

    def _spawn_particles(self):
        # 이제 (x, y)가 스프라이트 하단 5px 지점이므로, 
        # 연필 팁은 x 기준으로는 중앙, y 기준으로는 (x, y)보다 약간 위(예: 5px 위)에 위치함
        for _ in range(PARTICLE_COUNT_PER_SPAWN):
            px = self.x + random.uniform(-10, 10)
            py = self.y - 5 + random.uniform(-3, 3)
            color = random.choice(PARTICLE_COLORS)
            self._particles.append(Particle(px, py, color))

    def clear_particles(self):
        """Remove all active particles from canvas."""
        for p in self._particles:
            if p.canvas_id is not None:
                self.canvas.delete(p.canvas_id)
        self._particles.clear()

    def _render(self):
        """Render the character using new sprite system."""
        # Get current sprite frame based on state
        sprite_img = None
        
        # Determine if we need to flip (facing left)
        flip = not self.facing_right
        
        # INTRO state uses walking animation
        if self.state == State.INTRO and self.sprites.walk:
            frame = self._current_sprite_frame
            sprite_img = self.sprites.walk.get_tk_image(frame, flip=flip)
        elif self.state == State.IDLE and self.sprites.look_around:
            frame = self._current_sprite_frame
            sprite_img = self.sprites.look_around.get_tk_image(frame, flip=flip)
        elif self.state == State.WALKING and self.sprites.walk:
            frame = self._current_sprite_frame
            sprite_img = self.sprites.walk.get_tk_image(frame, flip=flip)
        elif self.state == State.THUMBS_UP and self.sprites.thumbs_up:
            frame = self._current_sprite_frame
            sprite_img = self.sprites.thumbs_up.get_tk_image(frame, flip=flip)
        else:
            # Default to first frame (static idle pose)
            if self.sprites.look_around and self.sprites.look_around.frames:
                sprite_img = self.sprites.look_around.get_tk_image(0, flip=flip)
        
        if not sprite_img:
            return
        
        if self.floating:
            canvas_w = int(self.canvas.winfo_width())
            canvas_h = int(self.canvas.winfo_height())
            rx = canvas_w // 2
            ry = canvas_h // 2
        else:
            rx = int(self.x)
            ry = int(self.y) - (self.display_h // 2)
        
        if self._canvas_id is None:
            self._canvas_id = self.canvas.create_image(
                rx, ry, image=sprite_img, anchor=tk.CENTER
            )
        else:
            self.canvas.coords(self._canvas_id, rx, ry)
            self.canvas.itemconfig(self._canvas_id, image=sprite_img)
        
        # Render Rocky's sphere above the character
        self._render_sphere(rx, ry)

    def _render_sphere(self, char_x: int, char_y: int):
        """Render the isosphere sphere centered on the character."""
        # Generate rotated sphere image
        sphere_pil = get_rotated_sphere(self._sphere_angle, self._sphere_size)
        self._sphere_img = ImageTk.PhotoImage(sphere_pil)
        
        # Position sphere centered on the character
        # Sphere center = Character center
        sphere_x = char_x
        sphere_y = char_y
        
        if self._sphere_canvas_id is None:
            self._sphere_canvas_id = self.canvas.create_image(
                sphere_x, sphere_y,
                image=self._sphere_img,
                anchor=tk.CENTER
            )
        else:
            self.canvas.coords(self._sphere_canvas_id, sphere_x, sphere_y)
            self.canvas.itemconfig(self._sphere_canvas_id, image=self._sphere_img)
        
        # Ensure sphere is above character
        if self._canvas_id:
            self.canvas.tag_raise(self._sphere_canvas_id, self._canvas_id)

    def update_cursor_target(self, cx: int, cy: int):
        """Update the chase target to current cursor position (called each frame)."""
        # Not used in current implementation
        pass

    # ------------------------------------------------------------------
    # Speech bubble
    # ------------------------------------------------------------------

    def show_bubble(self, text: str, duration: float = None):
        """Show a speech bubble with the given text.
        
        Args:
            text: Text to display in the bubble
            duration: How long to show the bubble (seconds). Default from config.
        """
        self._bubble_text = text
        self._bubble_end_time = time.time() + (duration or REACTION_DISPLAY_TIME_S)
        
    def _update_bubble(self, now: float):
        """Update speech bubble display."""
        # Remove bubble if expired
        if self._bubble_end_time and now >= self._bubble_end_time:
            self._hide_bubble()
            return
        
        # Create or update bubble if we have text
        if self._bubble_text:
            self._render_bubble()
    
    def _hide_bubble(self):
        """Hide the speech bubble."""
        if self._bubble_id is not None:
            self.canvas.delete(self._bubble_id)
            self._bubble_id = None
        if self._bubble_text_id is not None:
            self.canvas.delete(self._bubble_text_id)
            self._bubble_text_id = None
        
        self._bubble_text = None
        self._bubble_end_time = None
    
    def _render_bubble(self):
        """Render the speech bubble near the character with dynamic sizing."""
        if not self._bubble_text:
            return
        
        # Get canvas dimensions
        canvas_w = int(self.canvas.winfo_width())
        canvas_h = int(self.canvas.winfo_height())
        
        # Calculate position - bubble appears above the character
        char_cx = canvas_w // 2
        char_cy = canvas_h // 2
        
        # Text wrapping - calculate optimal line breaks
        import textwrap
        
        # 한글은 영어보다 넓게 표시되므로 글자 수 제한
        # 폰트 크기 11 기준, 한글 한 글자 약 11-13px
        char_width = BUBBLE_FONT_SIZE + 2  # 약 13px per char
        
        # 목표 말풍선 너비 (100~300px 사이)
        target_width = min(300, max(100, len(self._bubble_text) * char_width // 2))
        
        # 글자 수로 줄바꿈 계산 (한글 기준 한 줄 약 18-24자)
        chars_per_line = max(10, min(24, target_width // char_width))
        
        wrapped_lines = []
        for line in self._bubble_text.split('\n'):
            wrapped_lines.extend(textwrap.wrap(line, width=chars_per_line))
        
        if not wrapped_lines:
            wrapped_lines = [self._bubble_text[:30]]
        
        # 최대 4줄로 제한 (늘어난 말풍선 크기에 맞춤)
        if len(wrapped_lines) > 4:
            wrapped_lines = wrapped_lines[:4]
            wrapped_lines[-1] = wrapped_lines[-1][:22] + "..."
        
        text_str = '\n'.join(wrapped_lines)
        
        # 실제 텍스트 크기 계산
        max_line_len = max(len(line) for line in wrapped_lines) if wrapped_lines else 10
        line_count = len(wrapped_lines)
        
        # 말풍선 크기 계산 (텍스트 크기 + 여백)
        # 한글은 고정폭으로 계산 (글자당 약 13px)
        text_width_px = max_line_len * char_width
        text_height_px = line_count * (BUBBLE_FONT_SIZE + 4)  # 줄 간격 포함
        
        # 말풍선 크기 = 텍스트 크기 + 패딩
        bubble_width = text_width_px + BUBBLE_PADDING * 2
        bubble_height = text_height_px + BUBBLE_PADDING * 2
        
        # 최소/최대 크기 제한 (늘어난 크기 반영)
        bubble_width = max(60, min(320, bubble_width))
        bubble_height = max(30, min(140, bubble_height))
        
        # Position bubble above the character (always, since we keep character away from top)
        bubble_cx = char_cx
        bubble_top = char_cy - (self.display_h // 2) - bubble_height - 20
        
        # Calculate bubble rectangle
        bubble_left = bubble_cx - bubble_width // 2
        bubble_right = bubble_left + bubble_width
        bubble_bottom = bubble_top + bubble_height
        
        # Clamp horizontally to canvas bounds
        margin = 5
        if bubble_left < margin:
            bubble_left = margin
            bubble_right = bubble_left + bubble_width
        if bubble_right > canvas_w - margin:
            bubble_right = canvas_w - margin
            bubble_left = max(margin, bubble_right - bubble_width)
        
        # Clamp to top edge - ensure bubble doesn't go above canvas
        if bubble_top < margin:
            bubble_top = margin
            bubble_bottom = bubble_top + bubble_height
        
        # Draw bubble background
        if self._bubble_id is None:
            self._bubble_id = self.canvas.create_rectangle(
                bubble_left, bubble_top, bubble_right, bubble_bottom,
                fill=BUBBLE_BG_COLOR,
                outline=BUBBLE_BORDER_COLOR,
                width=2,
            )
        else:
            self.canvas.coords(
                self._bubble_id,
                bubble_left, bubble_top, bubble_right, bubble_bottom,
            )
        
        # Draw text (centered in bubble)
        text_x = (bubble_left + bubble_right) // 2
        text_y = (bubble_top + bubble_bottom) // 2
        
        if self._bubble_text_id is None:
            self._bubble_text_id = self.canvas.create_text(
                text_x, text_y,
                text=text_str,
                font=("Consolas", BUBBLE_FONT_SIZE, "bold"),  # Monospace tech font
                fill=BUBBLE_TEXT_COLOR,
                anchor=tk.CENTER,
                justify=tk.CENTER,
            )
        else:
            self.canvas.coords(self._bubble_text_id, text_x, text_y)
            self.canvas.itemconfig(self._bubble_text_id, text=text_str, font=("Consolas", BUBBLE_FONT_SIZE, "bold"))
        
        # Ensure bubble is on top (above sphere and character)
        if self._sphere_canvas_id:
            self.canvas.tag_raise(self._bubble_id, self._sphere_canvas_id)
        if self._canvas_id:
            self.canvas.tag_raise(self._bubble_id, self._canvas_id)
        
        # Ensure text is on top of bubble
        self.canvas.tag_raise(self._bubble_text_id, self._bubble_id)

