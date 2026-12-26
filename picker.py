"""Live, keyboard-driven terminal preview."""

import os
import select
import shutil
import sys
import termios
import time
import tty

from pulse import Animation, pool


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
    animations = {
        name: Animation({**data, "active": name, "agents": {}})
        for name in data["presets"]
    }
    names = [*animations, "random"]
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
            lines = ["  PULSE   /   Working animation"[: width - 1], ""]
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
            lines.append(
                "  ↑↓ move   Enter apply   Esc cancel   * current"[: width - 1]
            )
            print("\033[H" + "\033[K\r\n".join(lines) + "\033[J", end="", flush=True)
            c = key(fd, 1 / data["fps"])
            if c in (b"", b"q", b"\x1b", b"\x03"):
                return None
            if c in (b"\r", b"\n"):
                return names[cursor]
            if c in (b"k", b"\x1b[A", b"\x1bOA"):
                cursor = (cursor - 1) % len(names)
            if c in (b"j", b"\x1b[B", b"\x1bOB"):
                cursor = (cursor + 1) % len(names)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print("\033[?25h\033[?1049l", end="", flush=True)
