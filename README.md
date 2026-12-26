# Herdr Pulse

[繁體中文](README.zh-TW.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)

A single animated status light for each agent in the [Herdr TUI](https://herdr.dev). See which task is running, which needs input and which just finished, without opening the pane.

![Animated illustration of the four agent states and the star, dots, pulse and wave presets](docs/preview.gif)

*Illustration generated from the animation engine. One working preset is active at a time. Actual glyphs and spacing depend on your terminal.*

| Mark | Meaning |
| --- | --- |
| ✻ | Working. Pick a breathing star, rotating dots, a cyan light or a wave. |
| ? | Waiting for input. The amber question mark pulses every three seconds. |
| ✓ | Finished. A green check fades to a steady green while Herdr reports done. |
| ○ | Idle. A focused task that goes straight to idle briefly shows a check first. |
| · | Unknown status. |

## Try a preset

Run from the project directory. Previewing writes no configuration and works without a Herdr server.

```sh
sh launch.sh list
sh launch.sh preview star
sh launch.sh preview dots
```

## Install a local checkout

Use **Herdr TUI 0.9.5**, Python 3.11 or newer, and a truecolor terminal. No Python packages, custom fonts or patches to Herdr are required. Tested on macOS with Ghostty. Linux is a target for testing. Use the default local session.

1. Keep the project folder in a permanent location. Herdr links to this directory.
2. With the Herdr server running, open a shell in this folder and run the following command.

```sh
sh launch.sh install
```

The installer backs up an existing Herdr config before the first edit. It replaces one plain `"state_icon"` in the Agents rows or adds a default Agents section when none exists. It validates and reloads the configuration. Other sidebar rows, themes and keys stay in place. A complex custom layout may need manual adjustment. Per-agent row overrides continue to take precedence.

**Upgrading from the local 0.2 prototype?** Save your old `pulse.json`, run `python3 manage.py remove` in that old folder, then install this version. The old and new plugins should not run together.

### Already installed with Herdr’s plugin manager?

Run `herdr plugin action invoke herdr-pulse.configure` once to opt in to the sidebar edit. Use the same action after changing personal settings. To remove a managed install, run `herdr plugin action invoke herdr-pulse.restore`, wait until the original sidebar returns, then run `herdr plugin uninstall herdr-pulse`. Do not link a second copy.

## Change the animation

```sh
sh launch.sh use dots
sh launch.sh next
```

From any directory, use `herdr plugin action invoke herdr-pulse.next`. Pulse reloads its worker and sidebar rules on a switch. Your terminal sessions stay open.

Edit `pulse.json` in the directory printed by `herdr plugin config-dir herdr-pulse`. The file in the repository supplies defaults. Add a member inside `presets` such as the one below, then run `sh launch.sh use mint`.

```json
"mint": {
  "mode": "breathe",
  "frames": "·✧✦",
  "seconds": 2.0,
  "colors": ["#276756", "#89F5C5"]
}
```

- `breathe` moves forward and back with a cosine brightness curve. A single character keeps its shape.
- `loop` plays the sequence in order. Use the same two colors for constant brightness.
- Choose 1–32 single-cell characters, a cycle of 0.2–60 seconds and two six-digit RGB colors. Avoid emoji and double-width glyphs. Frames can be skipped if a cycle is too short.
- `fps` limits sampling to 5–30 Hz. The default is 24. The `icons`, `blocked`, `done` and `idle` settings control other states. Apply edits with `sh launch.sh configure`.

## Remove

```sh
sh launch.sh remove
```

Run this **before deleting the checkout**. The command stops the worker, restores the original status field and unlinks the plugin. Personal presets and backups stay on disk. If you edited the generated block, Pulse refuses to overwrite it. Save your edits, restore the block from a known copy, or merge from the `config.toml.pre-pulse-*` backup.

## How it works

One Python process reads the local agent list through Herdr's Unix socket. It writes display metadata only. Two banks of up to 16 color rules per status use invisible characters to select shades. Herdr controls the separator after the icon. With no animation, polling slows to once every 400 ms. A missing worker's tokens expire after four seconds. Run `sh launch.sh configure` to restart it.

Pulse does not read terminal scrollback or send anything over the network. Herdr's agent list can include titles and working directories. The worker uses IDs, lifecycle state, completion counters and display tokens. Check `worker.log` in the plugin config directory for startup errors. Redact local paths before sharing logs.

This is an independent community project. See [release notes](CHANGELOG.md) and the [MIT license](LICENSE).
