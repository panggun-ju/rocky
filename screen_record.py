"""Screen capture: full desktop + 1:1 Rocky vicinity (two MP4s, same timeline).

Uses mss for capture and imageio/ffmpeg for MP4. No audio. Falls back if deps missing.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Callable

log = logging.getLogger(__name__)

BBoxFn = Callable[[], tuple[int, int, int, int]]


def compute_square_capture_region(
    screen_w: int,
    screen_h: int,
    win_left: int,
    win_top: int,
    win_right: int,
    win_bottom: int,
    *,
    padding: int = 20,
    padding_x: int | None = None,
    padding_y: int | None = None,
    min_side: int = 400,
) -> tuple[int, int, int]:
    """Return (left, top, side) in screen pixels: a 1:1 square that fits on the monitor.

    The pet window (Rocky + 말풍선이 들어 있는 tk 창) is padded, then covered by the
    smallest square whose side is at least ``min_side``. The square is centered on the
    padded window, then shifted so it stays within [0, screen_w]×[0, screen_h]. If Rocky
    is near the bottom (작업표시줄 근처), the square moves upward as needed so the full
    window stays inside; same for left/right/top edges.
    """
    px = padding if padding_x is None else padding_x
    py = padding if padding_y is None else padding_y
    wl = win_left - px
    wt = win_top - py
    wr = win_right + px
    wb = win_bottom + py

    bw = max(1, wr - wl)
    bh = max(1, wb - wt)
    side = max(bw, bh, min_side)
    side = min(side, screen_w, screen_h)

    cx = (wl + wr) // 2
    cy = (wt + wb) // 2

    left = cx - side // 2
    top = cy - side // 2

    left = max(0, min(left, screen_w - side))
    top = max(0, min(top, screen_h - side))

    if wl < left:
        left = max(0, wl)
    if wt < top:
        top = max(0, wt)
    if wr > left + side:
        left = min(screen_w - side, wr - side)
    if wb > top + side:
        top = min(screen_h - side, wb - side)

    left = max(0, min(left, screen_w - side))
    top = max(0, min(top, screen_h - side))

    return int(left), int(top), int(side)


class PairedScreenRecorder:
    """One thread: each tick grabs full screen + near-Rocky square → two MP4 writers (synced)."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_recording(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(
        self,
        output_path_full: str,
        output_path_near: str,
        screen_w: int,
        screen_h: int,
        near_bbox_fn: BBoxFn,
        fps: float = 24.0,
    ) -> bool:
        if self.is_recording:
            return False
        try:
            import mss  # noqa: F401
            import imageio.v2 as imageio  # noqa: F401
        except ImportError as e:
            log.error("Recording needs mss and imageio: %s", e)
            return False

        for p in (output_path_full, output_path_near):
            d = os.path.dirname(os.path.abspath(p))
            if d:
                os.makedirs(d, exist_ok=True)

        self._stop.clear()
        sw, sh = int(screen_w), int(screen_h)

        def run() -> None:
            import numpy as np
            import imageio.v2 as imageio
            import mss

            frame_interval = 1.0 / fps
            writer_full = None
            writer_near = None
            try:
                with mss.mss() as sct:
                    writer_full = imageio.get_writer(
                        output_path_full,
                        fps=fps,
                        codec="libx264",
                        ffmpeg_params=["-pix_fmt", "yuv420p"],
                    )
                    writer_near = imageio.get_writer(
                        output_path_near,
                        fps=fps,
                        codec="libx264",
                        ffmpeg_params=["-pix_fmt", "yuv420p"],
                    )
                    log.info(
                        "Dual recording started (full + near) → %s | %s @ %.1f fps",
                        output_path_full,
                        output_path_near,
                        fps,
                    )
                    full_mon = {"left": 0, "top": 0, "width": sw, "height": sh}

                    while not self._stop.is_set():
                        t0 = time.perf_counter()
                        left, top, w, h = near_bbox_fn()
                        if w <= 0 or h <= 0 or w != h:
                            log.error("Invalid near bbox %s", (left, top, w, h))
                            break
                        w = h = min(w, h)
                        near_mon = {
                            "left": int(left),
                            "top": int(top),
                            "width": int(w),
                            "height": int(h),
                        }
                        shot_f = np.array(sct.grab(full_mon))
                        shot_n = np.array(sct.grab(near_mon))
                        writer_full.append_data(shot_f[:, :, [2, 1, 0]])
                        writer_near.append_data(shot_n[:, :, [2, 1, 0]])
                        elapsed = time.perf_counter() - t0
                        wait = frame_interval - elapsed
                        if wait > 0:
                            time.sleep(wait)
            except Exception as e:
                log.exception("Dual recording failed: %s", e)
            finally:
                if writer_full is not None:
                    writer_full.close()
                if writer_near is not None:
                    writer_near.close()
                log.info("Dual recording saved: %s | %s", output_path_full, output_path_near)

        self._thread = threading.Thread(
            target=run, daemon=True, name="RockyDualScreenRecord"
        )
        self._thread.start()
        return True

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
