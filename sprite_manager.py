"""Sprite management for Rocky - handles 256x256 sprite sheets."""

from __future__ import annotations

import os
import logging
from typing import Optional
from PIL import Image, ImageTk, ImageFilter
import tkinter as tk

from config import SPRITES_DIR

log = logging.getLogger(__name__)


def clean_alpha(img: Image.Image) -> Image.Image:
    """Clean up alpha channel edges for smoother boundaries.
    
    Applies threshold to remove semi-transparent pixels and
    smooths jagged edges.
    """
    if img.mode != 'RGBA':
        return img
    
    # Split channels
    r, g, b, a = img.split()
    
    # Apply threshold to alpha - remove semi-transparent pixels
    # Keep only pixels with alpha > 30 (cleaner edges)
    a = a.point(lambda x: 255 if x > 30 else 0, '1')
    
    # Convert to mode 'L' for filtering
    a = a.convert('L')
    
    # Apply slight blur then threshold again for smoother edges
    a = a.filter(ImageFilter.GaussianBlur(radius=0.5))
    a = a.point(lambda x: 255 if x > 128 else 0, '1')
    
    # Convert back to 'L' for final alpha
    a = a.convert('L')
    
    # Merge back
    img = Image.merge('RGBA', (r, g, b, a))
    
    return img


class SpriteAnimation:
    """Manages a single animation sequence."""
    
    def __init__(self, frames: list[Image.Image], frame_delay_ms: int = 200):
        self.frames = frames
        self.frame_delay_ms = frame_delay_ms
        self.current_frame = 0
        self.last_update_time = 0
        self._tk_images: list[ImageTk.PhotoImage] = []
        
    def get_tk_image(self, frame_idx: int, flip: bool = False) -> Optional[ImageTk.PhotoImage]:
        """Get Tkinter-compatible image for frame, optionally flipped horizontally.
        
        Args:
            frame_idx: Frame index to get
            flip: If True, flip the image horizontally (for facing left)
        """
        if not self.frames or frame_idx >= len(self.frames):
            return None
        
        # Cache key includes flip state
        cache_key = (frame_idx, flip)
        
        while len(self._tk_images) <= frame_idx:
            self._tk_images.append({})
        
        if cache_key not in self._tk_images[frame_idx]:
            img = self.frames[frame_idx]
            if flip:
                img = img.transpose(Image.FLIP_LEFT_RIGHT)
            self._tk_images[frame_idx][cache_key] = ImageTk.PhotoImage(img)
        
        return self._tk_images[frame_idx][cache_key]
    
    def update(self, current_time_ms: int) -> bool:
        """Update animation frame. Returns True if frame changed."""
        if current_time_ms - self.last_update_time >= self.frame_delay_ms:
            self.last_update_time = current_time_ms
            return True
        return False


class LookAroundAnimation(SpriteAnimation):
    """Look around animation - plays forward (1-11) when occasionally looking around."""
    
    def __init__(self, frames: list[Image.Image]):
        super().__init__(frames, frame_delay_ms=200)
        self.is_playing = False
    
    def start(self):
        """Start the look around animation."""
        self.is_playing = True
        self.current_frame = 0
    
    def stop(self):
        """Stop and reset to first frame."""
        self.is_playing = False
        self.current_frame = 0
    
    def get_current_frame(self) -> int:
        """Get current frame index and advance if playing."""
        if not self.is_playing:
            return 0  # Return first frame (idle pose) when not playing
        
        frame = self.current_frame
        self.current_frame += 1
        
        # Animation finished
        if self.current_frame >= len(self.frames):
            self.stop()
            return len(self.frames) - 1
            
        return frame
    
    def is_finished(self) -> bool:
        """Check if look around animation has finished."""
        return self.is_playing == False and self.current_frame == 0


class WalkAnimation(SpriteAnimation):
    """Walk animation - ping-pong (12-13-14-13-12)."""
    
    def __init__(self, frames: list[Image.Image]):
        # frames should be [12, 13, 14] (indices 0, 1, 2)
        super().__init__(frames, frame_delay_ms=200)
        self.direction = 1
        self.current_frame = 0
    
    def get_current_frame(self) -> int:
        """Get current frame index and advance in ping-pong manner."""
        frame = self.current_frame
        
        # Ping-pong: 0 -> 1 -> 2 -> 1 -> 0 -> 1...
        self.current_frame += self.direction
        
        if self.current_frame >= len(self.frames):
            self.current_frame = len(self.frames) - 2
            self.direction = -1
        elif self.current_frame < 0:
            self.current_frame = 1
            self.direction = 1
            
        return frame


class ThumbsUpAnimation(SpriteAnimation):
    """Thumbs up animation - plays once and holds last frame for 3 seconds total."""
    
    TOTAL_DURATION_MS: int = 3000  # Total 3 seconds for thumbs up
    
    def __init__(self, frames: list[Image.Image]):
        super().__init__(frames, frame_delay_ms=200)
        self._started_at: int = 0
        self._is_playing: bool = False
    
    def start(self, current_time_ms: int):
        """Start the thumbs up animation."""
        self._started_at = current_time_ms
        self._is_playing = True
        self.current_frame = 0
    
    def get_current_frame(self, current_time_ms: int) -> int:
        """Get current frame - plays once then holds last frame."""
        if not self._is_playing:
            return 0
        
        elapsed = current_time_ms - self._started_at
        
        # Calculate which frame we should be on
        frame_duration = 200  # 200ms per frame
        frame_idx = elapsed // frame_duration
        
        # Clamp to last frame once animation reaches end
        if frame_idx >= len(self.frames):
            return len(self.frames) - 1
        
        return frame_idx
    
    def is_finished(self, current_time_ms: int) -> bool:
        """Check if thumbs up duration (3 seconds) has passed."""
        if not self._is_playing:
            return True
        elapsed = current_time_ms - self._started_at
        return elapsed >= self.TOTAL_DURATION_MS
    
    def reset(self):
        """Reset animation state."""
        self._is_playing = False
        self.current_frame = 0


class RockySprites:
    """Manages all Rocky sprite animations."""
    
    def __init__(self, sprite_size: int = 256):
        self.sprite_size = sprite_size
        self.look_around: Optional[LookAroundAnimation] = None
        self.walk: Optional[WalkAnimation] = None
        self.thumbs_up: Optional[ThumbsUpAnimation] = None
        
        self._load_sprites()
    
    def _load_sprites(self):
        """Load sprite frames from files."""
        sprite_path = os.path.join(SPRITES_DIR, "rocky_sprites.png")
        
        if not os.path.exists(sprite_path):
            log.warning(f"Sprite sheet not found: {sprite_path}")
            return
        
        try:
            sheet = Image.open(sprite_path).convert("RGBA")
            
            # Extract frames
            # Assuming horizontal layout: frames 1-20 side by side
            look_around_frames = []
            walk_frames = []
            thumbs_frames = []
            
            for i in range(20):
                x = i * 256  # Original sprite size in sheet
                frame = sheet.crop((x, 0, x + 256, 256))
                
                # Clean up alpha channel edges
                frame = clean_alpha(frame)
                
                # Resize to target size
                if self.sprite_size != 256:
                    frame = frame.resize((self.sprite_size, self.sprite_size), Image.Resampling.LANCZOS)
                
                if i < 11:  # 0-10: look around (frames 1-11)
                    look_around_frames.append(frame)
                elif i < 14:  # 11-13: walk (frames 12-14)
                    walk_frames.append(frame)
                else:  # 14-19: thumbs up (frames 15-20)
                    thumbs_frames.append(frame)
            
            self.look_around = LookAroundAnimation(look_around_frames)
            self.walk = WalkAnimation(walk_frames)
            self.thumbs_up = ThumbsUpAnimation(thumbs_frames, hold_duration_ms=2000)
            
            log.info(f"Loaded sprites: look_around({len(look_around_frames)}), walk({len(walk_frames)}), thumbs({len(thumbs_frames)})")
            
        except Exception as e:
            log.error(f"Failed to load sprites: {e}")
    
    def is_loaded(self) -> bool:
        """Check if sprites are loaded."""
        return self.look_around is not None and len(self.look_around.frames) > 0
