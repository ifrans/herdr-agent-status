"""Animation sampling and Herdr sidebar rules share the same frame definitions."""

import json
import math
import re
import unicodedata
from pathlib import Path

DEFAULTS = Path(__file__).with_name("pulse.json")
STATES = ("working", "blocked", "done")
KEYS = ["hp_" + s + str(b) for s in STATES for b in range(2)] + ["hp_rest"]


def check(condition, field):
    if not condition:
        raise ValueError(f"Invalid or missing {field} in pulse.json")


def glyphs(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 32
        and all(
            c.isprintable()
            and not c.isspace()
            and not unicodedata.category(c).startswith("M")
            and unicodedata.east_asian_width(c) not in ("W", "F")
            for c in value
        )
    )


def color(value):
    return isinstance(value, str) and re.fullmatch("#[0-9A-Fa-f]{6}", value)


def duration(value):
    return type(value) in (int, float) and 0.2 <= value <= 60


def validate(data):
    check(isinstance(data, dict), "configuration")
    check(type(data.get("fps")) is int and 5 <= data["fps"] <= 30, "fps (5–30)")
    presets = data.get("presets")
    check(
        isinstance(presets, dict)
        and isinstance(data.get("active"), str)
        and data["active"] in presets,
        "active preset",
    )
    for name, spec in presets.items():
        check(name and name.isprintable() and isinstance(spec, dict), "preset name")
        check(
            spec.get("mode") in ("loop", "breathe")
            and glyphs(spec.get("frames"))
            and duration(spec.get("seconds")),
            name,
        )
        colors = spec.get("colors")
        check(
            isinstance(colors, list) and len(colors) == 2 and all(map(color, colors)),
            name + " colors",
        )
    icons = data.get("icons")
    for name in ("blocked", "done", "idle", "unknown"):
        check(
            isinstance(icons, dict)
            and glyphs(icons.get(name))
            and len(icons[name]) == 1,
            "icons." + name,
        )
    for name in ("blocked", "done"):
        seq = data.get(name)
        check(
            isinstance(seq, list)
            and len(seq) == 3
            and duration(seq[0])
            and all(map(color, seq[1:])),
            name,
        )
    check(color(data.get("idle")), "idle color")
    return data


def rgb(a, b, t):
    def ch(s, i):
        return int(s[i : i + 2], 16)

    return "#" + "".join(
        "%02X" % round(ch(a, i) * (1 - t) + ch(b, i) * t) for i in (1, 3, 5)
    )


def wave(t):
    return (1 - math.cos(math.tau * t)) / 2


class Animation:
    def __init__(self, data):
        self.data = validate(data)
        spec = data["presets"][data["active"]]
        self.loop = spec["mode"] == "loop"
        self.seconds = {
            "working": spec["seconds"],
            "blocked": data["blocked"][0],
            "done": data["done"][0],
        }
        self.frames = {}
        for state in STATES:
            working = state == "working"
            chars = spec["frames"] if working else data["icons"][state]
            low, high = spec["colors"] if working else data[state][1:]
            loop = working and self.loop
            count = len(chars) if loop else 32
            frames = []
            for i in range(count):
                amount = wave(i / count) if loop else i / 31
                symbol = chars[i] if loop else chars[round((len(chars) - 1) * amount)]
                # Four invisible bits select one of 16 rules in a color bank.
                suffix = "".join(
                    chr(0x200B if i & (1 << bit) else 0x2060) for bit in range(4)
                )
                frames.append(
                    (f"hp_{state}{i // 16}", symbol + suffix, rgb(low, high, amount))
                )
            self.frames[state] = frames

    def sample(self, status, elapsed):
        if status not in self.frames:
            icon = self.data["icons"]["idle" if status == "idle" else "unknown"]
            return "hp_rest", icon, self.data["idle"]
        t = max(0, elapsed) / self.seconds[status]
        frames = self.frames[status]
        if status == "working" and self.loop:
            n = int((t % 1) * len(frames))
        else:
            n = round(31 * (max(0, 1 - t) ** 2 if status == "done" else wave(t)))
        return frames[n]

    def layout(self):
        cells = []
        for frames in self.frames.values():
            for start in range(0, len(frames), 16):
                rules = []
                for key, mark, col in frames[start : start + 16]:
                    rules.append(
                        '{ equals = %s, fg = "%s" }'
                        % (json.dumps(mark, ensure_ascii=False), col)
                    )
                cells.append(
                    '{ token = "$%s", dim = false, rules = [\n      %s\n    ] }'
                    % (key, ",\n      ".join(rules))
                )
        cells.append('{ token = "$hp_rest", fg = "%s" }' % self.data["idle"])
        return ",\n    ".join(cells)


class Tracker:
    """Track completion separately from idle, including focused panes."""

    def __init__(self):
        self.history = {}

    def update(self, agent, now, fade):
        key = agent.get("terminal_id") or agent["pane_id"]
        status = agent["agent_status"]
        seq = agent.get("completion_seq") or 0
        prev, oldseq, start, finished = self.history.get(key, (None, seq, now, None))
        if status != prev:
            start = now
        if status not in ("idle", "done"):
            finished = None
        elif (
            seq > oldseq
            or prev == "working"
            or (status == "done" and prev not in (None, "done"))
        ):
            finished = now
        self.history[key] = (status, seq, start, finished)
        if finished is not None and (status == "done" or now - finished < fade):
            return "done", now - finished
        if status == "done":
            return "done", fade
        return status, now - start
