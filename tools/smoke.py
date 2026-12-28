"""Exercise a real Herdr server under a temporary HOME with synthetic agent states."""

import json
import os
import pty
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test(home):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "XDG_"))}
    env.update(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / ".config"),
        XDG_STATE_HOME=str(home / ".state"),
        XDG_CACHE_HOME=str(home / ".cache"),
        SHELL="/bin/sh",
        PATH=str(Path(sys.executable).parent) + ":" + env["PATH"],
    )
    config = home / ".config/herdr/config.toml"
    config.parent.mkdir(parents=True)
    config.write_text('onboarding = false\n[ui]\nstatus_indicators = "symbols"\n')
    original = config.read_bytes()

    def command(*args):
        return subprocess.check_output(args, env=env, cwd=home, text=True, timeout=12)

    def herdr(*args):
        return command("herdr", *args)

    def agent_status(*args):
        return command(sys.executable, str(ROOT / "manage.py"), *args)

    def wait(check):
        for _ in range(140):
            if check():
                return
            time.sleep(0.075)
        raise AssertionError("Timeout waiting for " + str(check))

    sock = config.with_name("herdr.sock")
    if str(sock) not in herdr("status", "server"):
        raise RuntimeError("Cannot verify test isolation")
    server = subprocess.Popen(["herdr", "server"], env=env, cwd=home)
    try:
        wait(sock.exists)
        agent_status("install")
        agent_status("spaces", "on")
        herdr("config", "check")
        pane = json.loads(
            herdr(
                "workspace",
                "create",
                "--label",
                "Sample",
                "--cwd",
                str(home),
                "--focus",
            )
        )["result"]["root_pane"]["pane_id"]

        def report(state):
            herdr(
                "pane",
                "report-agent",
                pane,
                "--source",
                "smoke",
                "--agent",
                "codex",
                "--state",
                state,
            )

        def space_glyph():
            spaces = json.loads(herdr("workspace", "list"))["result"]["workspaces"]
            for space in spaces:
                if space["focused"]:
                    return next(
                        (
                            v[0]
                            for k, v in (space.get("tokens") or {}).items()
                            if k.startswith("hp_")
                        ),
                        "",
                    )
            return ""

        def glyph():
            for a in json.loads(herdr("agent", "list"))["result"]["agents"]:
                if a["pane_id"] == pane:
                    return next(
                        (
                            v[0]
                            for k, v in a.get("tokens", {}).items()
                            if k.startswith("hp_")
                        ),
                        "",
                    )
            return ""

        report("working")
        wait(lambda: glyph() in set("✢✳✻✽"))
        wait(lambda: space_glyph() in set("✢✳✻✽"))
        agent_status("spaces", "off")
        wait(lambda: not space_glyph())
        agent_status("spaces", "on")
        herdr("plugin", "action", "invoke", "herdr-agent-status.next")
        wait(lambda: glyph() in set("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"))
        herdr("plugin", "action", "invoke", "herdr-agent-status.pick")
        master, slave = pty.openpty()
        try:
            with subprocess.Popen(
                [sys.executable, str(ROOT / "manage.py"), "pick"],
                env=env,
                cwd=home,
                stdin=slave,
                stdout=slave,
            ) as proc:
                try:
                    assert select.select([master], [], [], 5)[0]
                    assert b"AGENT STATUS" in os.read(master, 8192)
                    os.write(master, b"\x1b[B\x1b[B\x1b[C\r")

                    def exited():
                        if select.select([master], [], [], 0.05)[0]:
                            os.read(master, 8192)
                        return proc.poll() is not None

                    wait(exited)
                    assert proc.returncode == 0
                finally:
                    if proc.poll() is None:
                        proc.kill()
        finally:
            os.close(master)
            os.close(slave)
        wait(lambda: glyph() in set("▁▂▃▄▅▆▇█"))
        report("blocked")
        wait(lambda: glyph() == "?")
        wait(lambda: space_glyph() == "?")
        report("working")
        wait(lambda: glyph() in set("▁▂▃▄▅▆▇█"))
        report("idle")
        wait(lambda: glyph() == "✓")
        wait(lambda: space_glyph() == "✓")
        wait(lambda: glyph() == "○")
        workspace = json.loads(herdr("agent", "list"))["result"]["agents"][0][
            "workspace_id"
        ]
        herdr("workspace", "create", "--cwd", str(home), "--focus")
        report("working")
        wait(lambda: glyph() in set("▁▂▃▄▅▆▇█"))
        report("idle")
        wait(lambda: glyph() == "✓")
        time.sleep(5.5)
        assert glyph() == "✓"
        herdr("workspace", "focus", workspace)
        wait(lambda: glyph() == "○")
        herdr("server", "stop")
        server.wait(timeout=5)
        server = subprocess.Popen(["herdr", "server"], env=env, cwd=home)
        wait(sock.exists)
        pane = json.loads(herdr("workspace", "create", "--cwd", str(home), "--focus"))[
            "result"
        ]["root_pane"]["pane_id"]
        report("working")
        wait(lambda: glyph() in set("▁▂▃▄▅▆▇█"))
        wait(lambda: space_glyph() in set("▁▂▃▄▅▆▇█"))
        settings = config.parent / "plugins/config/herdr-agent-status/agent-status.json"
        data = json.loads(settings.read_text())
        assert data["palette"] == "aurora"
        data.update(
            active="random", random_pool=list(data["presets"]), agents={"codex": "moon"}
        )
        settings.write_text(json.dumps(data))
        agent_status("configure")
        herdr("config", "check")
        wait(lambda: glyph() in set("◐◓◑◒"))
        agent_status("remove")
        wait(lambda: not glyph())
        wait(lambda: not space_glyph())
        assert config.read_bytes() == original
        assert not json.loads(herdr("plugin", "list", "--json"))["result"]["plugins"]
        print(
            "PASS: isolated install, next, picker, per-agent override, state transitions, restart and exact restore"
        )
    finally:
        try:
            if sock.exists():
                herdr("server", "stop")
            server.wait(timeout=4)
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=4)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hp-", dir="/tmp") as tmp:
        test(Path(tmp))
