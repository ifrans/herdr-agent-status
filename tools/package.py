"""Create a source zip from a local git tree. Exclude development secrets and caches."""

import subprocess
import tomllib
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
version = tomllib.loads((root / "herdr-plugin.toml").read_text())["version"]
prefix = "herdr-agent-status-" + version
out = root / "dist" / (prefix + ".zip")
out.parent.mkdir(exist_ok=True)
subprocess.run(
    [
        "git",
        "archive",
        "--format=zip",
        "--prefix=" + prefix + "/",
        "-o",
        str(out),
        "HEAD",
    ],
    cwd=root,
    check=True,
)
with ZipFile(out) as archive:
    assert archive.testzip() is None
    assert prefix + "/herdr-plugin.toml" in archive.namelist()
print(out)
