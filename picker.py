"""Live, keyboard-driven terminal preview."""

import os
import select
import shutil
import sys
import termios
import time
import tty

from agent_status import PALETTES, Animation, pool


def key(fd, delay):
    if not select.select([fd], [], [], delay)[0]:
        return None
    c = os.read(fd, 1)
    if c == b"\x1b":
        for _ in range(2):
            if not select.select([fd], [], [], 0.05)[0]:
                return b"\x1b"
            c += os.read(fd, 1)
    return c


def pick(data):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Open the picker in an interactive terminal.")
    palettes = [k for k in PALETTES if k != "custom" or data.get("custom_colors")]
    palette = data.get("palette", "preset")
    names = [*data["presets"], "random"]

    def preview(selected):
        return {
            name: Animation({**data, "palette": selected, "active": name, "agents": {}})
            for name in data["presets"]
        }

    animations = preview(palette)
    cursor = names.index(data["active"])
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    start = time.monotonic()
    try:
        tty.setcbreak(fd)
        print("\033[?1049h\033[?25l\033[2J", end="")
        while True:
            elapsed = time.monotonic() - start
            width, height = shutil.get_terminal_size()
            size = max(1, height - 3)
            top = max(0, min(cursor - size // 2, len(names) - size))
            lines = [f"  AGENT STATUS   /   ← {palette} →"[: width - 1], ""]
            for i, name in enumerate(names[top : top + size], top):
                current = "*" if name == data["active"] else " "
                selected = ">" if cursor == i else " "
                if name == "random":
                    preset = pool(data)[int(elapsed / 2) % len(pool(data))]
                    info = "per task"
                else:
                    preset = name
                    info = f"{data['presets'][name]['seconds']:g}s"
                _, mark, color = animations[preset].sample("working", elapsed)
                rgb = ";".join(map(str, bytes.fromhex(color[1:])))
                title = f"{name:<16} {info}"[: max(1, width - 10)]
                lines.append(
                    f" {selected}{current}  \033[38;2;{rgb}m{mark[0]}\033[0m  {title}"
                )
            lines.append("  ↑↓ style  ←→ palette  Enter apply  Esc cancel"[: width - 1])
            print("\033[H" + "\033[K\r\n".join(lines) + "\033[J", end="", flush=True)
            c = key(fd, 1 / data["fps"])
            if c in (b"", b"q", b"\x1b", b"\x03"):
                return None
            if c in (b"\r", b"\n"):
                return names[cursor], palette
            if c in (b"\x1b[C", b"\x1bOC", b"l", b"\x1b[D", b"\x1bOD", b"h"):
                step = 1 if c in (b"\x1b[C", b"\x1bOC", b"l") else -1
                palette = palettes[(palettes.index(palette) + step) % len(palettes)]
                animations = preview(palette)
            if c in (b"k", b"\x1b[A", b"\x1bOA"):
                cursor = (cursor - 1) % len(names)
            if c in (b"j", b"\x1b[B", b"\x1bOB"):
                cursor = (cursor + 1) % len(names)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print("\033[?25h\033[?1049l", end="", flush=True)
