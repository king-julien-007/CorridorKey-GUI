CorridorKey GUI

A glassmorphic desktop front end for CorridorKey 2.0's infer.py. Queue clips, tune settings, run batches and preview results without touching the command line.

!<Screenshot 2026-11-28 233452.png>
Features
Drag & drop queue: drop clips, folders of clips, or frame sequences (EXR / PNG / JPG) anywhere in the window.
Hint handling: auto-detects <clip>_AlphaHint.mp4 and <clip>FrameHint.png next to each clip, or set a hint per clip (image = first-frame hint, video = full hint video).
Every infer.py option in one place: hints, outputs, input/test mode, memory, encoding, and paths. Flags left at their documented default are not passed.
Outputs: alpha matte, foreground, checker review and RGBA cutout, as video or EXR sequences.
Memory control: auto window sizing from free VRAM, or manual Hann chunk/stride with a low-VRAM mode.
Preview player: scrub and play Input / Alpha / FG / Check / Cutout from a small ffmpeg proxy strip (a review aid, not a real-time player).
Batch friendly: skips clips that already have output, can continue after a failure, and shows live progress and logs.
Copy command: copies the exact infer.py command for the selected clip.
Glass UI: frosted panels over a blurred wallpaper, with a warm accent.
Appearance settings: built-in wallpapers (Ember, Aurora, Midnight, Forest) or your own custom background image, plus glass blur, glass tint, background dim and accent colour (Ember, Violet, Aqua, Rose).
Requirements
Python 3.9+
PyQt6
ffmpeg on your PATH
A working CorridorKey 2.0 checkout (this GUI calls its infer.py)
