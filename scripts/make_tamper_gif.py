"""Generate docs/assets/tamper-demo.gif from the REAL tamper demo output.

Runs examples/tamper_demo.py, captures its stdout, and renders the lines
appearing one by one in a light terminal-style animation. The GIF shows
only output the demo actually produced. Requires Pillow (dev only).

Run:  python scripts/make_tamper_gif.py
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets" / "tamper-demo.gif"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BG = (250, 250, 247)
PANEL = (255, 255, 255)
BORDER = (214, 222, 220)
TEXT = (31, 41, 40)
TEAL = (14, 124, 134)
RED = (190, 40, 40)
GREEN = (22, 128, 74)
WIDTH, PAD, LINE_H, FONT_SIZE = 880, 22, 24, 16


def demo_lines() -> list[str]:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "examples" / "tamper_demo.py")],
        capture_output=True, text=True, check=True,
    )
    lines = ["$ python examples/tamper_demo.py"]
    for raw in proc.stdout.strip().splitlines():
        lines.extend(textwrap.wrap(raw, width=86) or [""])
    return lines


def colour(line: str) -> tuple:
    if line.startswith("$"):
        return TEAL
    if "-> PASS" in line:
        return GREEN
    if "-> FAIL" in line or line.startswith("tamper:"):
        return RED
    return TEXT


def main() -> None:
    lines = demo_lines()
    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    height = PAD * 2 + LINE_H * (len(lines) + 1)
    frames, durations = [], []
    for shown in range(1, len(lines) + 1):
        img = Image.new("RGB", (WIDTH, height), BG)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [8, 8, WIDTH - 8, height - 8], radius=12,
            fill=PANEL, outline=BORDER, width=2,
        )
        draw.text((PAD, PAD - 4), "AgentTrust — tamper-evident evidence",
                  font=font, fill=TEAL)
        for i, line in enumerate(lines[:shown]):
            draw.text((PAD, PAD + LINE_H * (i + 1)), line,
                      font=font, fill=colour(line))
        frames.append(img)
        # Hold longer on the PASS / FAIL verdict lines and the final frame.
        last = lines[shown - 1]
        durations.append(1600 if "->" in last else 700)
    durations[-1] = 2600
    OUT.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        OUT, save_all=True, append_images=frames[1:],
        duration=durations, loop=0, optimize=True,
    )
    total = sum(durations) / 1000
    print(f"wrote {OUT} ({len(frames)} frames, {total:.1f}s, "
          f"{OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
