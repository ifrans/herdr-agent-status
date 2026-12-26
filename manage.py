"""Install, preview, configure and remove Herdr Agent Status."""

import argparse
import fcntl
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

from agent_status import DEFAULTS, Animation, pool, validate
from runtime import HOME, ID, ROOT, SETTINGS, api, busy, start, stop

CFG = (
    Path(os.getenv("HERDR_CONFIG_PATH") or HOME / "config.toml").expanduser().resolve()
)
BEGIN = "# >>> herdr-agent-status "
END = "# <<< herdr-agent-status"
MARKERS = {"token": '"state_icon"', "append": ""}


def digest(body):
    return hashlib.sha256(body.encode()).hexdigest()


def restore(text):
    if BEGIN not in text and END not in text:
        return text
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise ValueError(
            "Ambiguous Agent Status markers. Restore the config backup first."
        )
    before, rest = text.split(BEGIN)
    header, rest = rest.split("\n", 1)
    kind, check = header.split()
    body, after = rest.split(END)
    if kind not in MARKERS or digest(body) != check or not after.startswith("\n"):
        raise ValueError(
            "The generated Agent Status block was edited. Preserve your changes before restoring."
        )
    if kind == "append":
        before = before.removesuffix("\n")
    return before + MARKERS[kind] + after[1:]


def render(text, animation):
    base = restore(text)
    original = tomllib.loads(base)
    sidebar = original.get("ui", {}).get("sidebar", {})
    agents = sidebar.get("agents", {})
    cells = animation.layout()
    if "agents" not in sidebar:
        kind = "append"
        before = base + "\n"
        after = ""
        body = (
            "[ui.sidebar.agents]\nrows = [[\n    "
            + cells
            + ', "machine", "workspace", "tab"], ["agent"]]\n'
        )
    else:
        kind = "token"
        # Only replace one unstyled field in a conventional rows array.
        table = re.search(r"(?m)^\s*\[ui\.sidebar\.agents\][ \t]*(?:#.*)?\r?$", base)
        rows = agents.get("rows", [])
        if not table or sum(row.count("state_icon") for row in rows) != 1:
            raise ValueError(
                'Expected a single plain "state_icon" under [ui.sidebar.agents].'
            )
        tail = base[table.end() :]
        boundary = re.search(r"(?m)^\s*\[[A-Za-z_]", tail)
        section = tail[: boundary.start()] if boundary else tail
        match = list(re.finditer(r'"state_icon"', section))
        if len(match) != 1:
            raise ValueError("Ambiguous state_icon. No settings changed.")
        off = table.end() + match[0].start()
        before, after = base[:off], base[off + len(MARKERS[kind]) :]
        body = "    " + cells + "\n"
    out = before + BEGIN + kind + " " + digest(body) + "\n" + body + END + "\n" + after
    parsed = tomllib.loads(out)
    # Confirm the inserted cells landed in the intended array, not a comment.
    new = parsed["ui"]["sidebar"]["agents"]["rows"]
    if any(len(row) > 16 for row in new):
        raise ValueError(
            "Too many sidebar fields. Reduce the presets in use or shorten the row."
        )
    expected = tomllib.loads("cells=[" + cells + "]")["cells"]
    if kind == "token":
        wanted = [
            [part for t in row for part in (expected if t == "state_icon" else [t])]
            for row in rows
        ]
        if new != wanted:
            raise ValueError("Unsupported sidebar layout. No settings changed.")
    if restore(out) != base:
        raise ValueError("Cannot restore this layout safely.")
    return out


def cli(*args):
    return subprocess.check_output(
        [os.getenv("HERDR_BIN_PATH") or "herdr", *args], text=True
    )


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
    try:
        if path.exists():
            shutil.copymode(path, temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def settings():
    return validate(
        json.loads((SETTINGS if SETTINGS.exists() else DEFAULTS).read_text())
    )


def choose(data, name):
    names = list(data["presets"])
    if name is None:
        current = data["active"]
        index = -1 if current == "random" else names.index(current)
        name = names[(index + 1) % len(names)]
    if name not in names and name != "random":
        raise ValueError("Unknown preset. Choose " + ", ".join([*names, "random"]))
    data["active"] = name


def preview(data):
    if data["active"] == "random":
        data = {**data, "active": random.choice(pool(data))}
    anim = Animation({**data, "agents": {}})
    start_at = time.monotonic()
    while time.monotonic() - start_at < anim.seconds["working"] * 2:
        mark = anim.sample("working", time.monotonic() - start_at)
        r, g, b = bytes.fromhex(mark[2][1:])
        print(
            f"\r\033[38;2;{r};{g};{b}m{mark[1][0]}\033[0m  {data['active']}",
            end="",
            flush=True,
        )
        time.sleep(1 / data["fps"])
    print()


def restore_file(path, old):
    if old is None:
        path.unlink(missing_ok=True)
    else:
        atomic(path, old)


def apply(command, name=None, palette=None):
    removing = command in ("remove", "restore")
    original = CFG.read_bytes() if CFG.exists() else None
    text = (original or b"").decode()
    old = SETTINGS.read_bytes() if SETTINGS.exists() else None
    data = None if removing else settings()
    changed = command in ("next", "use", "palette")
    if changed:
        if command == "palette":
            palette = name
        else:
            choose(data, name)
        if palette is not None:
            data["palette"] = palette
        if BEGIN not in text:
            raise ValueError("Run install or configure first.")
    new = restore(text) if removing else render(text, Animation(data))
    plugins = api("plugin.list")["plugins"]
    item = next((p for p in plugins if p["plugin_id"] == ID), None)
    if item and Path(item["plugin_root"]).resolve() != ROOT:
        raise ValueError("Another Agent Status checkout is active.")
    if not removing and any(
        p["plugin_id"] in ("local.herdr-pulse", "herdr-pulse", "herdr-prism")
        for p in plugins
    ):
        raise ValueError("Remove the older Herdr Pulse or Prism build first.")
    if not item and command not in ("install", "remove", "restore"):
        raise ValueError("Link the plugin first.")
    if item and not item["enabled"] and not removing:
        raise ValueError("Enable herdr-agent-status first.")
    if original is not None and text != new and BEGIN not in text:
        backup = CFG.with_name(CFG.name + ".pre-agent-status-" + str(time.time_ns()))
        atomic(backup, original)
        print("Backup", backup)
    linked = False
    running = busy()
    try:
        stop()
        if not removing and (changed or old is None):
            atomic(
                SETTINGS,
                (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode(),
            )
        if text != new:
            if (CFG.read_bytes() if CFG.exists() else None) != original:
                raise ValueError("Herdr config changed during installation.")
            atomic(CFG, new.encode())
            cli("config", "check")
        if not item and not removing:
            cli("plugin", "link", str(ROOT), "--enabled")
            linked = True
        if text != new:
            cli("server", "reload-config")
        if not removing:
            start()
        elif item and command == "remove":
            cli("plugin", "unlink", ID)
    except BaseException:
        if text != new and CFG.exists() and CFG.read_bytes() == new.encode():
            restore_file(CFG, original)
        if not removing:
            restore_file(SETTINGS, old)
        if linked:
            cli("plugin", "unlink", ID)
        cli("server", "reload-config")
        if running:
            start()
        raise
    print(
        "Native sidebar restored"
        if removing
        else "Active preset " + data["active"] + " / " + data.get("palette", "preset")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "install",
            "remove",
            "configure",
            "restore",
            "start",
            "list",
            "use",
            "next",
            "pick",
            "palette",
            "open",
            "preview",
        ],
    )
    parser.add_argument("name", nargs="?")
    args = parser.parse_args()
    if (args.command in ("use", "palette") and not args.name) or (
        args.name and args.command not in ("use", "preview", "palette")
    ):
        parser.error("Expected use NAME, palette NAME or preview [NAME].")
    if args.command == "open":
        cli("plugin", "pane", "open", "--plugin", ID, "--entrypoint", "picker")
        return
    palette = None
    if args.command == "pick":
        from picker import pick

        choice = pick(settings())
        if choice is None:
            return
        args.name, palette = choice
        args.command = "use"
    if args.command in ("list", "preview"):
        data = settings()
        if args.name:
            choose(data, args.name)
        if args.command == "preview":
            preview(data)
        else:
            for name, spec in data["presets"].items():
                print(
                    "*" if name == data["active"] else " ",
                    name,
                    spec["mode"],
                    spec["frames"],
                    str(spec["seconds"]) + "s",
                )
            print("*" if data["active"] == "random" else " ", "random per task")
        return
    if args.command == "start":
        if CFG.exists() and BEGIN in CFG.read_text() and SETTINGS.exists():
            stop()
            start()
        return
    SETTINGS.parent.mkdir(exist_ok=True, parents=True)
    with (SETTINGS.parent / "manage.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        apply(args.command, args.name, palette)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as e:
        sys.exit("Agent Status: " + str(e))
