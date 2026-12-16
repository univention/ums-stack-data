# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""
Regression tests for the copy step of the init container `load-internal-plugins`.

The shell side runs the command the chart used to run, with the paths substituted.
"""

import functools
import os
import shlex
import stat
import subprocess
import sys

import pytest

MTIME_NS = 1_600_000_000_123_456_789
DIR_MTIME_NS = 1_500_000_000_000_000_000


def copy_with_shell(data_loader_dir, source, target):
    script = f"mkdir -p {shlex.quote(str(target))}\ncp -RLv --preserve=all {shlex.quote(str(source))}/* {shlex.quote(str(target))}\n"
    return subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=False)


def copy_with_python(data_loader_dir, source, target):
    script = data_loader_dir / "load-internal-plugins.py"
    assert script.is_file(), f"{script} is missing"
    return subprocess.run(
        [sys.executable, str(script), str(source), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(params=[copy_with_shell, copy_with_python], ids=["shell", "python"])
def copy(request, data_loader_dir):
    return functools.partial(request.param, data_loader_dir)


def _write(path, content, mode, mtime_ns=MTIME_NS):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)
    os.utime(path, ns=(mtime_ns, mtime_ns))


@pytest.fixture
def config_map_volume(tmp_path):
    """
    The layout the kubelet writes for a ConfigMap volume:
    top-level keys are symlinks into `..data`, which links to a timestamped directory.
    """
    volume = tmp_path / "join-data"
    timestamped = volume / "..2026_12_16_09_00_00.123456789"
    _write(timestamped / "00-first.yaml", "first\n", 0o644)
    _write(timestamped / "10-script.sh", "second\n", 0o755)
    _write(timestamped / "20-private.yaml", "third\n", 0o600)
    (volume / "..data").symlink_to(timestamped.name)
    for name in ("00-first.yaml", "10-script.sh", "20-private.yaml"):
        (volume / name).symlink_to(f"..data/{name}")
    return volume


@pytest.fixture
def tree_volume(tmp_path):
    """Nested directories, a symlinked directory and hidden entries at each level."""
    volume = tmp_path / "source"
    elsewhere = tmp_path / "elsewhere"
    _write(volume / "plugins/nested/deeper/module.py", "module\n", 0o640)
    _write(volume / "plugins/.nested-hidden", "hidden\n", 0o644)
    _write(elsewhere / "linked/inside.yaml", "inside\n", 0o604)
    _write(volume / ".hidden-top-level", "skipped\n", 0o644)
    (volume / "linked-dir").symlink_to(elsewhere / "linked")
    for directory in (volume / "plugins/nested/deeper", volume / "plugins/nested", elsewhere / "linked"):
        directory.chmod(0o750)
        os.utime(directory, ns=(DIR_MTIME_NS, DIR_MTIME_NS))
    return volume


def _tree(root):
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


def test_copies_config_map_keys_as_regular_files(copy, config_map_volume, tmp_path):
    target = tmp_path / "target/udm-data-loader"

    result = copy(config_map_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _tree(target) == ["00-first.yaml", "10-script.sh", "20-private.yaml"]
    for name, content in [("00-first.yaml", "first\n"), ("10-script.sh", "second\n"), ("20-private.yaml", "third\n")]:
        copied = target / name
        assert not copied.is_symlink()
        assert copied.is_file()
        assert copied.read_text() == content


def test_preserves_file_modes_and_mtimes(copy, config_map_volume, tmp_path):
    target = tmp_path / "target"

    result = copy(config_map_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    modes = {name: stat.S_IMODE((target / name).stat().st_mode) for name in _tree(target)}
    assert modes == {"00-first.yaml": 0o644, "10-script.sh": 0o755, "20-private.yaml": 0o600}
    for name in modes:
        assert (target / name).stat().st_mtime_ns == MTIME_NS, name


def test_copies_nested_and_symlinked_directories(copy, tree_volume, tmp_path):
    target = tmp_path / "target"

    result = copy(tree_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _tree(target) == [
        "linked-dir",
        "linked-dir/inside.yaml",
        "plugins",
        "plugins/.nested-hidden",
        "plugins/nested",
        "plugins/nested/deeper",
        "plugins/nested/deeper/module.py",
    ]
    assert not (target / "linked-dir").is_symlink()
    assert (target / "linked-dir/inside.yaml").read_text() == "inside\n"
    assert (target / "plugins/nested/deeper/module.py").read_text() == "module\n"


def test_preserves_modes_and_mtimes_in_nested_directories(copy, tree_volume, tmp_path):
    target = tmp_path / "target"

    result = copy(tree_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    expected = {
        "plugins/nested/deeper/module.py": (0o640, MTIME_NS),
        "linked-dir/inside.yaml": (0o604, MTIME_NS),
        "plugins/nested": (0o750, DIR_MTIME_NS),
        "plugins/nested/deeper": (0o750, DIR_MTIME_NS),
        "linked-dir": (0o750, DIR_MTIME_NS),
    }
    for name, (mode, mtime_ns) in expected.items():
        copied = (target / name).stat()
        assert (stat.S_IMODE(copied.st_mode), copied.st_mtime_ns) == (mode, mtime_ns), name


def test_creates_missing_parents_of_the_target(copy, config_map_volume, tmp_path):
    target = tmp_path / "missing/parent/udm-data-loader"

    result = copy(config_map_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _tree(target) == ["00-first.yaml", "10-script.sh", "20-private.yaml"]


def test_copies_into_an_existing_target(copy, config_map_volume, tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "00-first.yaml").write_text("stale\n")
    (target / "unrelated.yaml").write_text("kept\n")

    result = copy(config_map_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (target / "00-first.yaml").read_text() == "first\n"
    assert (target / "unrelated.yaml").read_text() == "kept\n"


def test_fails_when_the_source_is_missing(copy, tmp_path):
    result = copy(tmp_path / "missing", tmp_path / "target")

    assert result.returncode != 0


def test_python_copies_an_empty_source_into_a_new_target(data_loader_dir, tmp_path):
    # Deliberate change: the shell glob found nothing to copy and cp failed on the literal `SOURCE/*`.
    source = tmp_path / "join-data"
    (source / "..data").mkdir(parents=True)
    target = tmp_path / "target/udm-data-loader"

    result = copy_with_python(data_loader_dir, source, target)

    assert result.returncode == 0, result.stdout + result.stderr
    assert target.is_dir()
    assert _tree(target) == []
