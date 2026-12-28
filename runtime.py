"""Local Unix socket client and one worker per Herdr server."""

import fcntl
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from agent_status import KEYS, Animation, Tracker

ID = "herdr-agent-status"
ROOT = Path(__file__).resolve().parent
HOME = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "herdr"
SOCK = Path(os.getenv("HERDR_SOCKET_PATH") or HOME / "herdr.sock")
SETTINGS = (
    Path(os.getenv("HERDR_PLUGIN_CONFIG_DIR") or HOME / "plugins/config" / ID)
    / "agent-status.json"
)
LOCK = SOCK.with_name(SOCK.name + ".agent_status.lock")
STOP = SOCK.with_name(SOCK.name + ".agent_status.stop")


def api(method, **params):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2)
        s.connect(str(SOCK))
        s.sendall(
            (
                json.dumps(dict(id="agent_status", method=method, params=params)) + "\n"
            ).encode()
        )
        with s.makefile("rb") as f:
            r = json.loads(f.readline())
        if "error" in r:
            raise RuntimeError(r["error"])
        return r["result"]


def report(kind, target, pair=None):
    tokens = dict.fromkeys(KEYS)
    if pair:
        tokens[pair[0]] = pair[1]
    api(
        f"{kind}.report_metadata",
        source=ID,
        tokens=tokens,
        ttl_ms=4000,
        **{kind + "_id": target},
    )


def busy():
    with LOCK.open("a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def stop():
    if busy():
        STOP.touch()
        for _ in range(100):
            if not busy():
                break
            time.sleep(0.05)
        else:
            raise RuntimeError("Worker did not stop, please retry")
    STOP.unlink(missing_ok=True)


def start():
    if busy():
        return
    STOP.unlink(missing_ok=True)
    env = dict(
        os.environ,
        HERDR_PLUGIN_CONFIG_DIR=str(SETTINGS.parent),
        HERDR_SOCKET_PATH=str(SOCK),
    )
    with (SETTINGS.parent / "worker.log").open("a") as log:
        child = subprocess.Popen(
            [sys.executable, str(ROOT / "runtime.py")],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    for _ in range(60):
        if busy():
            return
        if child.poll() is not None:
            break
        time.sleep(0.05)
    raise RuntimeError(f"Could not start Agent Status. Check {log.name}")


def run():
    animation = Animation(json.loads(SETTINGS.read_text()))
    lock = LOCK.open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    inode = SOCK.stat().st_ino
    trackers = {"pane": Tracker(animation.data)}
    if animation.data.get("spaces"):
        trackers["workspace"] = Tracker(animation.data)
    check_at = 0
    sent = {}
    try:
        while SOCK.exists() and SOCK.stat().st_ino == inode and not STOP.exists():
            now = time.monotonic()
            try:
                if now >= check_at:
                    plugins = api("plugin.list")["plugins"]
                    if not any(p["plugin_id"] == ID and p["enabled"] for p in plugins):
                        break
                    check_at = now + 3
                agents = api("agent.list")["agents"]
            except (OSError, ValueError, RuntimeError):
                time.sleep(0.5)
                continue
            moving = False
            groups = {"pane": agents}
            if "workspace" in trackers:
                try:
                    groups["workspace"] = api("workspace.list")["workspaces"]
                except (OSError, ValueError, RuntimeError):
                    pass  # Keep pane updates running during workspace API errors.
            for kind, items in groups.items():
                tracker = trackers[kind]
                live = set()
                for agent in items:
                    target = (kind, agent[kind + "_id"])
                    live.add(agent.get("terminal_id") or target[1])
                    fade = animation.seconds["done"]
                    state, age = tracker.update(agent, now, fade)
                    pair = animation.sample(
                        state,
                        age,
                        tracker.selections.get(agent.get("terminal_id") or target[1]),
                    )[:2]
                    moving |= state in ("working", "blocked") or (
                        state == "done" and age < fade
                    )
                    if (
                        now - sent.get(target, 0) > 1.8
                        or (agent.get("tokens") or {}).get(pair[0]) != pair[1]
                    ):
                        try:
                            report(*target, pair)
                        except (OSError, ValueError, RuntimeError):
                            continue
                        sent[target] = now
                tracker.prune(live)
                current = {item[kind + "_id"] for item in items}
                for key in list(sent):
                    if key[0] == kind and key[1] not in current:
                        del sent[key]
            time.sleep(
                max(
                    0.005,
                    (1 / animation.data["fps"] if moving else 0.4)
                    - (time.monotonic() - now),
                )
            )
    finally:
        if SOCK.exists() and SOCK.stat().st_ino == inode:
            for target in sent:
                try:
                    report(*target)
                except (ValueError, OSError, RuntimeError):
                    pass
        lock.close()


if __name__ == "__main__":
    run()
