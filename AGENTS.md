# Rocky Desktop Pet

## Cursor Cloud specific instructions

### Overview
Rocky is a Python (tkinter) desktop pet that runs as a transparent always-on-top overlay on Windows. On Linux/macOS it runs in `--windowed` mode for development/testing.

### Running
- `python main.py --windowed` for development (shows dark background window)
- `python main.py` for full overlay mode (Windows only — transparent click-through overlay)

### Dependencies
- `pip install -r requirements.txt` (Pillow, pystray, google-genai; pywin32 auto-included on Windows only)
- `python3-tk` system package is required (not included in some minimal Python installs)

### Keyboard Controls (in-app)
- `S` — Force screenshot and AI reaction
- `Space` — Pause / Resume
- `Escape` or `Q` — Close app (quit)

### Mouse Controls
- Click and drag Rocky to pick him up
- Throw by releasing while moving the mouse

### Key caveats
- The transparent overlay (`-transparentcolor`) only works on Windows. On Linux, use `--windowed`.
- System tray icon requires GTK on Linux — expect a warning if GTK is unavailable; the app still runs fine without it.
- Sprites must be provided at `assets/sprites/rocky_sprites.png`
- The sprite sheet layout: 20 frames, 256x256 each, horizontal
  - Frames 1-11: Look around animation
  - Frames 12-14: Walk animation  
  - Frames 15-20: Thumbs up animation

### Testing
- Run `python main.py --windowed` and verify the character appears and walks around.
- Press `S` to test AI screenshot reaction.
- Try dragging and throwing Rocky with the mouse.
- No automated test suite exists yet; testing is manual/visual.
