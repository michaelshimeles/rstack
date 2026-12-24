import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "before-and-after/scripts/upload-and-copy.sh"


def run(tmp_path, tools=(), curl="echo 200 image/png", **env):
    """Run the script with only the given stub commands on PATH next to the system ones."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stubs = {"curl": curl, **dict(tools)}
    for name, body in stubs.items():
        (bin_dir / name).write_text(f"#!/bin/bash\n{body}\n")
        (bin_dir / name).chmod(0o755)
    for name in ("before.png", "after.png"):
        (tmp_path / name).write_bytes(b"png")
    path = f"{bin_dir}:/usr/bin:/bin"
    return subprocess.run(
        [str(SCRIPT), "before.png", "after.png", "--markdown"],
        cwd=tmp_path, env={"PATH": path, "HOME": str(tmp_path), **env}, capture_output=True, text=True,
    )


def test_uses_your_upload_command(tmp_path):
    result = run(tmp_path, {"up": 'echo uploading; echo "https://img.example/$(basename "$1")"'}, IMAGE_UPLOAD_COMMAND="up")
    assert result.returncode == 0, result.stderr
    assert "![Before](https://img.example/before.png) | ![After](https://img.example/after.png)" in result.stdout


def test_uses_boring_upload_when_it_is_installed(tmp_path):
    result = run(tmp_path, {"boring-upload": 'echo "https://img.example/$(basename "$1")"'})
    assert "![Before](https://img.example/before.png)" in result.stdout


def test_stops_when_no_uploader_is_set_up(tmp_path):
    result = run(tmp_path)
    assert result.returncode == 1
    assert "IMAGE_UPLOAD_COMMAND" in result.stderr
    assert "![" not in result.stdout


@pytest.mark.parametrize("answer", ["404 text/html", "500 text/plain", "200 text/html"])
@pytest.mark.parametrize("broken", ["before", "after"])
def test_prints_no_table_when_either_image_does_not_load(tmp_path, answer, broken):
    curl = f'case "$*" in *{broken}.png) echo "{answer}";; *) echo "200 image/png";; esac'
    result = run(tmp_path, {"up": 'echo "https://img.example/$(basename "$1")"'}, curl=curl, IMAGE_UPLOAD_COMMAND="up")
    assert result.returncode == 1
    assert "does not load as an image" in result.stderr
    assert "![" not in result.stdout


def test_follows_redirects_when_it_checks_an_image(tmp_path):
    curl = 'case " $* " in *" -sL "*) echo "200 image/png";; *) echo "302 ";; esac'
    result = run(tmp_path, {"up": "echo https://img.example/x.png"}, curl=curl, IMAGE_UPLOAD_COMMAND="up")
    assert result.returncode == 0, result.stderr


def test_stops_when_the_uploader_prints_no_url(tmp_path):
    result = run(tmp_path, {"up": "echo uploads disabled"}, IMAGE_UPLOAD_COMMAND="up")
    assert result.returncode != 0
    assert "![" not in result.stdout
