# Contributing to Herdr Agent Status

Keep the runtime dependency-free and preserve user edits outside the generated sidebar block. For new presets, include the frame sequence and a short description of how the animation looks in a real terminal. Avoid glyphs that occupy multiple cells.

## Development checks

Run from the repository root with Python 3.11 or newer.

```sh
python3 -m unittest discover -s tests -v
sh launch.sh preview wave
python3 tools/smoke.py
```

The last command requires Herdr TUI 0.9.5 on PATH. It creates a disposable HOME and checks the socket path before starting a temporary server. It creates a local shell pane, reports synthetic agent states and verifies that removal restores the initial configuration byte for byte. No model credentials are needed.

With Ruff installed, run `ruff check .` and `ruff format --check .`. For the optional README illustration, install Pillow in a development environment and run `python3 -m tools.demo`. Set DEMO_FONT to a monospace font such as DejaVu Sans Mono if Menlo is unavailable. The GIF uses fictional tasks.

## Changes and reports

Include the Herdr and Python versions, operating system, terminal and the smallest relevant sidebar snippet. Remove identifying paths and titles. Do not upload entire logs, personal config directories or agent histories. Include before and after examples for changes to rendering or installation.

Keep the manifest version and changelog in sync. Before tagging a release, run the smoke test from a clean checkout, test server restart, check the rendered README in both languages and confirm that the release archive contains no user configuration.
