# Changelog

## 0.5.0

- Added optional workspace status in Spaces with `sh launch.sh spaces on`. Switch it off to restore the previous workspace layout, including standard Icons fields.

## 0.4.1

- Brightened the orange palette for gray selection backgrounds in Ghostty.

- Renamed the plugin to Herdr Agent Status. Use `herdr-agent-status.pick` to open the picker.

## 0.4.0 (local prototype)

- Renamed Herdr Pulse to Herdr Prism, with plugin ID `herdr-prism` and settings in `prism.json`.
- Added RGB palettes with independent cycle timing and left/right preview controls.

## 0.3.0 (local prototype)

- Added twelve built-in animations, a live picker, per-agent overrides and a random pool.
- Added a five-second completion check with a 1.5-second fade and persistent unseen checks.
- Added a two-cycle preview that works without installing the plugin.
- Moved personal presets to the directory reported by `herdr plugin config-dir herdr-pulse`.
- Added support for a default sidebar and a reversible edit for customized Agents rows.
- Added config validation, rollback, a cooperative worker stop and a check for hand-edited blocks.
- Added an isolated Herdr smoke test, unit tests, a terminal animation demo and Traditional Chinese documentation.

### Migration from 0.2

The prototype used the plugin ID `local.herdr-pulse` and edited its own checkout. Save any custom presets, remove the prototype using its own copy of `manage.py` and then install 0.3. Apply compatible presets in the new personal settings file. The new plugin does not replace the running prototype automatically.

## 0.2.0 (local prototype)

Added named presets and a next-animation action.

## 0.1.0 (local prototype)

Introduced per-pane RGB status lights and a completion fade.
