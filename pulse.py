"""Animation sampling and Herdr sidebar rules share the same frame definitions."""

import json
import math
import random
import re
import unicodedata
from pathlib import Path

DEFAULTS = Path(__file__).with_name("pulse.json")
STATES = ("working", "blocked", "done")
# 8 working banks, 2 each for blocked and done, plus idle. Leave 3 row
# positions for machine, workspace and tab in Herdr's 16-token limit.
KEYS = [f"hp_{s}{b}" for s in STATES for b in range(8 if s == "working" else 2)] + [
    "hp_rest"
]


def pool(data):
    return data.get("random_pool", list(data["presets"]))


def completion(data):
    return {
        "hold_seconds": 5,
        "fade_seconds": data["done"][0],
        "until_seen": True,
        **data.get("completion", {}),
    }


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
        and presets
        and "random" not in presets
        and data["active"] in (*presets, "random"),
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
    agents = data.get("agents", {})
    check(
        isinstance(agents, dict)
        and all(
            k
            and k.isprintable()
            and k == k.casefold()
            and isinstance(v, str)
            and v in (*presets, "random")
            for k, v in agents.items()
        ),
        "agents",
    )
    choices = pool(data)
    check(
        isinstance(choices, list)
        and choices
        and all(isinstance(x, str) and x in presets for x in choices)
        and len(set(choices)) == len(choices),
        "random_pool",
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
    check(isinstance(data.get("completion", {}), dict), "completion")
    c = completion(data)
    check(
        type(c["hold_seconds"]) in (int, float)
        and 0 <= c["hold_seconds"] <= 3600
        and duration(c["fade_seconds"])
        and type(c["until_seen"]) is bool,
        "completion",
    )
    return data


def rgb(a, b, t):
    def ch(s, i):
        return int(s[i : i + 2], 16)

    return "#" + "".join(
        "%02X" % round(ch(a, i) * (1 - t) + ch(b, i) * t) for i in (1, 3, 5)
    )


def wave(t):
    return (1 - math.cos(math.tau * t)) / 2


def make_frame(key, symbol, shade, index):
    suffix = "".join(chr(0x200B if index & (1 << bit) else 0x2060) for bit in range(4))
    return f"hp_{key}{index // 16}", symbol + suffix, shade


class Animation:
    """Compile all concurrently usable presets into one fixed sidebar layout."""

    def __init__(self, data):
        self.data = validate(data)
        self.completion = completion(data)
        self.default = pool(data)[0] if data["active"] == "random" else data["active"]
        self.seconds = {
            "working": data["presets"][self.default]["seconds"],
            "blocked": data["blocked"][0],
            "done": self.completion["fade_seconds"],
        }
        names = {data["active"], *data.get("agents", {}).values()}
        if "random" in names:
            names.remove("random")
            names.update(pool(data))
        specs = {k: v for k, v in data["presets"].items() if k in names}
        # Keep every loop frame. When many breathing presets share a row,
        # share the remaining rule budget evenly without dropping any glyph.
        counts = {k: len(v["frames"]) for k, v in specs.items()}
        check(sum(counts.values()) <= 128, "combined animation frames (maximum 128)")
        budget = 128 - sum(counts.values())
        for level in range(2, 33):
            for name, spec in specs.items():
                if budget and spec["mode"] == "breathe" and counts[name] < level:
                    counts[name] += 1
                    budget -= 1
        self.working = {}
        index = 0
        for name, spec in specs.items():
            frames = []
            count = counts[name]
            loop = spec["mode"] == "loop"
            chars = spec["frames"]
            for i in range(count):
                amount = wave(i / count) if loop else i / max(1, count - 1)
                char = chars[i] if loop else chars[round((len(chars) - 1) * amount)]
                frames.append(
                    make_frame("working", char, rgb(*spec["colors"], amount), index)
                )
                index += 1
            self.working[name] = frames
        self.frames = {"working": self.working[self.default]}
        for state in ("blocked", "done"):
            self.frames[state] = [
                make_frame(
                    state, data["icons"][state], rgb(*data[state][1:], i / 31), i
                )
                for i in range(32)
            ]

    def sample(self, status, elapsed, preset=None):
        if status not in self.frames:
            icon = self.data["icons"]["idle" if status == "idle" else "unknown"]
            return "hp_rest", icon, self.data["idle"]
        if status == "working":
            name = preset or self.default
            spec = self.data["presets"][name]
            frames = self.working[name]
            t = max(0, elapsed) / spec["seconds"]
            if spec["mode"] == "loop":
                return frames[int((t % 1) * len(frames))]
        else:
            frames = self.frames[status]
            t = max(0, elapsed) / self.seconds[status]
        amount = max(0, 1 - t) ** 2 if status == "done" else wave(t)
        return frames[round((len(frames) - 1) * amount)]

    def layout(self):
        banks = {}
        for frames in [
            *self.working.values(),
            self.frames["blocked"],
            self.frames["done"],
        ]:
            for key, mark, col in frames:
                banks.setdefault(key, []).append(
                    '{ equals = %s, fg = "%s" }'
                    % (json.dumps(mark, ensure_ascii=False), col)
                )
        cells = [
            '{ token = "$%s", dim = false, rules = [\n      %s\n    ] }'
            % (key, ",\n      ".join(rules))
            for key, rules in banks.items()
        ]
        cells.append('{ token = "$hp_rest", fg = "%s" }' % self.data["idle"])
        return ",\n    ".join(cells)


class Tracker:
    """Track one animation and one completion timer per terminal."""

    def __init__(self, data=None):
        self.history = {}
        self.selections = {}
        self.data = data
        self.policy = completion(data) if data else None

    def prune(self, live):
        for key in self.history.keys() - live:
            del self.history[key]
            self.selections.pop(key, None)

    def update(self, agent, now, fade):
        key = agent.get("terminal_id") or agent["pane_id"]
        status = agent["agent_status"]
        seq = agent.get("completion_seq") or 0
        prev, oldseq, start, finished, unseen = self.history.get(
            key, (None, seq, now, None, False)
        )
        policy = self.policy or {"hold_seconds": fade, "until_seen": True}
        focused = agent.get("focused", status == "idle")
        if status != prev:
            start = now
        if status == "working" and self.data:
            if (
                key not in self.selections
                or prev not in ("blocked", "working")
                or seq > oldseq
            ):
                name = self.data.get("agents", {}).get(
                    (agent.get("agent") or "").casefold(), self.data["active"]
                )
                self.selections[key] = (
                    random.choice(pool(self.data)) if name == "random" else name
                )
        elif status != "blocked":
            self.selections.pop(key, None)
        if status not in ("idle", "done"):
            finished, unseen = None, False
        elif seq > oldseq or prev == "working" or (status == "done" and prev != "done"):
            finished = now
            unseen = policy["until_seen"] and not focused
        if unseen and focused:
            finished, unseen = None, False
        self.history[key] = (status, seq, start, finished, unseen)
        if finished is not None and (unseen or now - finished < policy["hold_seconds"]):
            return "done", now - finished
        return ("idle" if status == "done" else status), now - start
