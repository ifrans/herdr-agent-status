import json
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

import manage
from agent_status import DEFAULTS, Animation, Tracker, validate

BASE = """onboarding = false
[ui.sidebar.agents]
# Personal settings
row_gap=1
rows=[["state_icon", "workspace", "agent"], ["terminal_title_stripped"]]

[ui.sidebar.spaces]
rows=[["state_icon","workspace"]]
"""


def defaults():
    return json.loads(DEFAULTS.read_text())


class SampleTests(unittest.TestCase):
    def test_all_frames_have_matching_colors(self):
        for name in defaults()["presets"]:
            data = defaults()
            data["active"] = name
            anim = Animation(data)
            tokens = tomllib.loads("cells=[" + anim.layout() + "]")["cells"]
            rules = {}
            for token in tokens:
                self.assertLessEqual(len(token.get("rules", [])), 16)
                for rule in token.get("rules", []):
                    rules[token["token"][1:], rule["equals"]] = rule["fg"]
            for state in anim.frames:
                for key, mark, color in anim.frames[state]:
                    self.assertEqual(color, rules[key, mark])

    def test_color_cycle(self):
        a = Animation(defaults())
        self.assertEqual(a.sample("working", 0)[2], a.sample("working", 6)[2])
        self.assertNotEqual(a.sample("working", 0)[2], a.sample("working", 1.8)[2])
        self.assertEqual(a.sample("working", 0)[1][0], a.sample("working", 1.8)[1][0])
        b = Animation(
            {
                **defaults(),
                "active": "pulse",
                "palette": "custom",
                "custom_colors": ["#0088FF", "#EE4477"],
                "color_cycle_seconds": 4,
            }
        )
        self.assertEqual(b.sample("working", 0)[2], "#0088FF")
        self.assertEqual(b.sample("working", 2)[2], "#EE4477")
        for state in ("idle", "blocked", "done"):
            self.assertEqual(a.sample(state, 0.3), b.sample(state, 0.3))

    def test_orange_on_selected_row(self):
        anim = Animation({**defaults(), "palette": "claude"})

        # Ghostty can replace low-contrast colors on the gray selection.
        def luminance(color):
            return sum(
                weight * ((value / 255 + 0.055) / 1.055) ** 2.4
                for weight, value in zip(
                    (0.2126, 0.7152, 0.0722), bytes.fromhex(color[1:])
                )
            )

        for _, _, color in anim.working["star"]:
            ratio = (luminance(color) + 0.05) / (luminance("#666666") + 0.05)
            self.assertGreaterEqual(ratio, 2.5)

    def test_invalid_palette(self):
        for change in (
            dict(palette="missing"),
            dict(custom_colors=["#FFFFFF", "bad"]),
            dict(color_cycle_seconds=0),
        ):
            with self.assertRaises(ValueError):
                Animation({**defaults(), **change})

    def test_breath_reverses(self):
        anim = Animation({**defaults(), "palette": "preset"})
        self.assertEqual(anim.sample("working", 0), anim.sample("working", 1.8))
        self.assertEqual(anim.sample("working", 0.9)[2], "#FFAB76")
        self.assertEqual(anim.sample("blocked", 0)[1][0], "?")
        self.assertEqual(anim.sample("done", 12)[2], "#53B989")
        self.assertEqual(anim.sample("idle", 0)[1], "○")

    def test_loop_preserves_repeated_frames(self):
        data = defaults()
        data["active"] = "wave"
        anim = Animation(data)
        spec = data["presets"]["wave"]
        self.assertEqual(
            "".join(
                anim.sample(
                    "working", (n + 0.5) * spec["seconds"] / len(spec["frames"])
                )[1][0]
                for n in range(len(spec["frames"]))
            ),
            spec["frames"],
        )

    def test_custom(self):
        data = defaults()
        data["presets"]["mint"] = dict(
            mode="breathe", frames="·✧✦", seconds=2, colors=["#276756", "#89F5C5"]
        )
        manage.choose(data, "mint")
        self.assertEqual(Animation(data).sample("working", 1)[1][0], "✦")
        manage.choose(data, None)
        self.assertEqual(data["active"], "star")

    def test_invalid_input(self):
        for bad in [
            dict(frames=""),
            dict(frames="界"),
            dict(frames="a" * 33),
            dict(mode="bad"),
            dict(seconds=0),
            dict(colors=["#zzz", "#123456"]),
        ]:
            data = defaults()
            data["presets"]["star"].update(bad)
            with self.assertRaises(ValueError):
                validate(data)
        for bad in [
            dict(active="missing"),
            dict(fps=99),
            dict(idle='" invalid'),
            dict(icons={}),
        ]:
            with self.assertRaises(ValueError):
                validate({**defaults(), **bad})

    def test_completion_per_terminal(self):
        t = Tracker()

        def show(now, s, seq=0, key="one"):
            return t.update(
                dict(terminal_id=key, pane_id="p", agent_status=s, completion_seq=seq),
                now,
                1.5,
            )[0]

        self.assertEqual(show(0, "idle", 3), "idle")
        self.assertEqual(show(1, "working", 3), "working")
        self.assertEqual(show(2, "idle", 4), "done")
        self.assertEqual(show(2, "idle", 4, "two"), "idle")
        self.assertEqual(show(4, "idle", 4), "idle")
        self.assertEqual(show(5, "done", 5), "done")
        self.assertEqual(show(60, "done", 5), "done")
        self.assertEqual(show(61, "idle", 5), "idle")
        self.assertEqual(show(62, "blocked", 5), "blocked")


class InstallTests(unittest.TestCase):
    def test_round_trip(self):
        for text in ["", "onboarding = false", BASE, BASE.replace("\n", "\r\n")]:
            anim = Animation(defaults())
            installed = manage.render(text, anim)
            self.assertEqual(manage.render(installed, anim), installed)
            self.assertEqual(manage.restore(installed), text)

    def test_spaces_opt_in_and_restore(self):
        icons = ", ".join(
            '{ token = "$icon_' + state + '", fg = "#abcdef" }'
            for state in ("working", "blocked", "done", "idle", "unknown")
        )
        custom = BASE.replace('"state_icon","workspace"', icons + ',"workspace"')
        enabled = Animation(dict(defaults(), spaces=True))
        disabled = Animation(defaults())
        for text in ("", BASE, custom, custom.replace("\n", "\r\n")):
            original = manage.render(text, disabled)
            installed = manage.render(original, enabled)
            sidebar = tomllib.loads(installed)["ui"]["sidebar"]
            for panel in ("agents", "spaces"):
                self.assertEqual(sidebar[panel]["rows"][0][0]["token"], "$hp_working0")
            self.assertEqual(manage.render(installed, enabled), installed)
            self.assertEqual(manage.render(installed, disabled), original)
            self.assertEqual(manage.restore(installed), text)
            with self.assertRaises(ValueError):
                manage.restore(installed.replace("$hp_rest", "$edited"))

    def test_reject_unsupported_spaces(self):
        with self.assertRaises(ValueError):
            validate(dict(defaults(), spaces="off"))
        custom = BASE.replace('"state_icon","workspace"', '"$other","workspace"')
        with self.assertRaises(ValueError):
            manage.render(custom, Animation(dict(defaults(), spaces=True)))

    def test_workspace_timers_are_independent(self):
        tracker = Tracker(defaults())
        first = dict(workspace_id="w1", agent_status="working", focused=False)
        second = dict(workspace_id="w2", agent_status="idle", focused=True)
        self.assertEqual(tracker.update(first, 0, 1)[0], "working")
        first["agent_status"] = "done"
        self.assertEqual(tracker.update(first, 1, 1)[0], "done")
        self.assertEqual(tracker.update(second, 10, 1)[0], "idle")
        self.assertEqual(tracker.update(first, 10, 1)[0], "done")
        first["focused"] = True
        self.assertEqual(tracker.update(first, 11, 1)[0], "idle")

    def test_unrelated_edits_survive(self):
        txt = manage.render(BASE, Animation(defaults())).replace(
            "row_gap=1", "row_gap=0"
        )
        self.assertEqual(manage.restore(txt), BASE.replace("row_gap=1", "row_gap=0"))

    def test_refuse_edits_in_block(self):
        txt = manage.render(BASE, Animation(defaults())).replace(
            "$hp_rest", "$different"
        )
        with self.assertRaises(ValueError):
            manage.restore(txt)

    def test_refuse_conflicts(self):
        for text in [
            BASE.replace('"state_icon"', '"workspace"'),
            BASE.replace("row_gap=1", '# "state_icon"'),
            BASE.replace("state_icon", "bad"),
        ]:
            with self.assertRaises(ValueError):
                manage.render(text, Animation(defaults()))

    def test_failed_validation_rolls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = Path(folder) / "config.toml"
            settings = Path(folder) / "agent-status.json"
            cfg.write_text(BASE)

            def cli(*args):
                if args[0] == "config":
                    raise subprocess.CalledProcessError(1, "test")

            with patch.multiple(
                manage,
                CFG=cfg,
                SETTINGS=settings,
                api=lambda *_: dict(plugins=[]),
                busy=lambda: False,
                stop=lambda: None,
                cli=cli,
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    manage.apply("install")
                self.assertEqual(cfg.read_text(), BASE)
                self.assertFalse(settings.exists())


class PresetTests(unittest.TestCase):
    def test_all_in_one_layout(self):
        data = defaults()
        data.update(active="random", random_pool=list(data["presets"]))
        anim = Animation(data)
        rows = tomllib.loads(manage.render("", anim))["ui"]["sidebar"]["agents"]["rows"]
        self.assertLessEqual(len(rows[0]), 16)
        self.assertEqual(len(anim.working), 12)
        rules = {
            (cell["token"][1:], rule["equals"]): rule["fg"]
            for cell in rows[0]
            if isinstance(cell, dict)
            for rule in cell.get("rules", [])
        }
        for frames in anim.working.values():
            for key, mark, col in frames:
                self.assertEqual(rules[key, mark], col)
        manage.choose(data, None)
        self.assertEqual(data["active"], "star")

    def test_random_per_task(self):
        data = defaults()
        data.update(active="random", agents={"codex": "moon"})
        t = Tracker(data)
        a = dict(agent="Claude", pane_id="a", agent_status="working")
        with patch(
            "agent_status.random.choice", side_effect=["dots", "pulse"]
        ) as choice:
            for status in ("working", "working", "blocked", "working"):
                t.update({**a, "agent_status": status}, 0, 1.5)
                self.assertEqual(t.selections["a"], "dots")
            t.update({**a, "agent": "Codex", "pane_id": "b"}, 1, 1.5)
            self.assertEqual(t.selections["b"], "moon")
            t.update({**a, "agent_status": "idle"}, 2, 1.5)
            t.update(a, 3, 1.5)
            self.assertEqual(t.selections["a"], "pulse")
            self.assertEqual(choice.call_count, 2)
            t.prune({"b"})
            self.assertEqual(t.selections, {"b": "moon"})

    def test_focus_and_timer(self):
        t = Tracker(defaults())

        def state(now, status, focus):
            return t.update(
                dict(pane_id="a", focused=focus, agent_status=status), now, 1.5
            )[0]

        state(0, "working", True)
        self.assertEqual(state(1, "idle", True), "done")
        self.assertEqual(state(5.99, "idle", True), "done")
        self.assertEqual(state(6, "idle", True), "idle")
        state(7, "working", False)
        self.assertEqual(state(8, "done", False), "done")
        self.assertEqual(state(90, "done", False), "done")
        self.assertEqual(state(91, "idle", True), "idle")
        self.assertEqual(state(92, "idle", False), "idle")

    def test_bad_settings(self):
        for change in (
            dict(agents={"codex": "missing"}),
            dict(random_pool=[]),
            dict(random_pool=["unknown"]),
            dict(completion={"hold_seconds": -1}),
            dict(completion={"until_seen": 1}),
        ):
            with self.assertRaises(ValueError):
                Animation({**defaults(), **change})
        data = defaults()
        data.update(active="random", random_pool=list(data["presets"]))
        for spec in data["presets"].values():
            spec["frames"] = "x" * 32
        with self.assertRaises(ValueError):
            Animation(data)


if __name__ == "__main__":
    unittest.main()
