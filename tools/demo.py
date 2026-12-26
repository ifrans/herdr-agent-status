"""Build the README illustration with Pillow and a local monospace font."""

import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from pulse import DEFAULTS, Animation

font_path = os.getenv("DEMO_FONT", "/System/Library/Fonts/Menlo.ttc")


def font(size):
    return ImageFont.truetype(font_path, size)


label, body, head, icon = map(font, [17, 22, 25, 28])
base = Image.new("RGB", (1060, 366), "#141720")
d = ImageDraw.Draw(base)
d.text((43, 28), "HERDR PULSE", font=head, fill="#F3EDE6")
d.text(
    (1014, 32),
    "AGENT STATUS   /   LIVE PRESETS",
    font=label,
    anchor="ra",
    fill="#9AABBD",
)
d.line((43, 82, 1015, 82), fill="#373C48", width=2)
d.line((541, 117, 541, 321), fill="#373C48", width=2)
data = json.loads(DEFAULTS.read_text())
anims = {name: Animation({**data, "active": name}) for name in data["presets"]}


def write(x, y, label):
    d.text((x, y), label, font=body, fill="#DBE0EA", anchor="lm")


for i, (state, task) in enumerate(
    [
        ("working", "Index source files"),
        ("blocked", "Waiting for approval"),
        ("done", "Tests passed"),
        ("idle", "Ready"),
    ]
):
    write(94, 133 + i * 55, task)
for i, name in enumerate(anims):
    write(643, 133 + i * 55, name)
    d.text(
        (1008, 133 + i * 55),
        f"{anims[name].seconds['working']:.1f} s",
        font=label,
        fill="#9AABBD",
        anchor="rm",
    )


def render(t):
    image = base.copy()
    draw = ImageDraw.Draw(image)

    def put(x, y, sample):
        _, symbol, col = sample
        # Menlo lacks braille on some macOS versions.
        dots = ord(symbol[0]) - 0x2800
        if 0 <= dots <= 255:
            for bit, (dx, dy) in enumerate(
                [(-4, -9), (-4, -3), (-4, 3), (4, -9), (4, -3), (4, 3), (-4, 9), (4, 9)]
            ):
                if dots & (1 << bit):
                    draw.ellipse(
                        (x + dx - 2, y + dy - 2, x + dx + 2, y + dy + 2), fill=col
                    )
            return
        draw.text((x, y), symbol[0], font=icon, anchor="mm", fill=col)

    for i, status in enumerate(["working", "blocked", "done", "idle"]):
        put(55, 133 + i * 55, anims["star"].sample(status, t))
    for i, anim in enumerate(anims.values()):
        put(597, 133 + i * 55, anim.sample("working", t))
    return image


frames = [render(i / 20) for i in range(108)]
out = Path(__file__).resolve().parents[1] / "docs" / "preview.gif"
frames[0].save(
    out, save_all=True, append_images=frames[1:], duration=50, loop=0, optimize=True
)
