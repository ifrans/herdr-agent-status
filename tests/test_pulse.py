import json
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

import manage
from pulse import DEFAULTS, Animation, Tracker, validate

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

    def test_breath_reverses(self):
        anim = Animation(defaults())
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
            settings = Path(folder) / "pulse.json"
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


if __name__ == "__main__":
    unittest.main()
